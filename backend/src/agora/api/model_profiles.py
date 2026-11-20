"""Model profile CRUD (spec §7.1, §16.2; T2.2).

- GET/POST `/api/model-profiles` — list/create.
- GET/PATCH `/api/model-profiles/{id}` — inspect; PATCH creates a NEW
  immutable configuration version (never mutates the old one) and moves
  `current_version` to it, with optimistic `expected_version` (409 on drift).
- POST `/api/model-profiles/{id}/capability-test` — 503 until T7.x wires the
  capability runtime (T2.2: "run execution remains pending until runtime is
  wired"; stable machine error, not a stub success).

§7.1: all domain effects use `services/mutations.py`. Config CRUD is
`config_scope` (no room lock, no room_seq event) but still runs the full
receipt/idempotency/transaction path. The idempotency CommandReceipt is
stored inside the same transaction as the domain change (via `apply`), so a
receipt can never commit without its domain row.
"""

from __future__ import annotations

import hashlib
from typing import Any, cast

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.api import common
from agora.api.schemas import ModelProfileCreate, ModelProfileOut, ModelProfilePatch
from agora.core.errors import DomainError, version_conflict
from agora.db.models import ModelProfile, ModelProfileVersion
from agora.db.session import session_scope
from agora.services.mutations import MutationRequest, MutationService

router = APIRouter(prefix="/api/model-profiles", tags=["model-profiles"])

capability_reports_router = APIRouter(prefix="/api/capability-reports", tags=["model-profiles"])

_PROFILE_FIELDS = (
    "endpoint",
    "model_id",
    "temperature",
    "top_p",
    "input_limit",
    "output_limit",
    "output_mode",
)


def _mutation_service(request: Request) -> MutationService:
    return cast(MutationService, request.app.state.mutation_service)


def _version_config(v: ModelProfileVersion) -> dict[str, Any]:
    return {
        "version": v.version,
        "endpoint": v.endpoint,
        "model_id": v.model_id,
        "temperature": v.temperature,
        "top_p": v.top_p,
        "input_limit": v.input_limit,
        "output_limit": v.output_limit,
        "output_mode": v.output_mode.value,
        "fingerprint": v.fingerprint,
    }


def _fingerprint(fields: dict[str, Any]) -> str:
    raw = ":".join(f"{k}={fields[k]}" for k in sorted(fields))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


async def _profile_out(session: AsyncSession, profile_id: str) -> dict[str, Any]:
    d = await _full_profile(session, profile_id)
    if d is None:
        raise common.not_found_http("model profile")
    return d


async def _full_profile(session: AsyncSession, profile_id: str) -> dict[str, Any] | None:
    """Full ModelProfileOut-shaped dict for one profile (None if absent).

    Single source of the wire shape: used by GET/PATCH/POST responses AND by
    idempotency receipts, so a replay returns byte-identical content to the
    original (§16.2)."""
    p = (
        await session.execute(select(ModelProfile).where(ModelProfile.id == profile_id))
    ).scalar_one_or_none()
    if p is None:
        return None
    d: dict[str, Any] = {
        "id": p.id,
        "name": p.name,
        "enabled": p.enabled,
        "current_version": None,
        "current_version_id": None,
        "current_config": None,
    }
    if p.current_version is not None:
        v = (
            await session.execute(
                select(ModelProfileVersion).where(ModelProfileVersion.id == p.current_version)
            )
        ).scalar_one_or_none()
        if v is not None:
            d["current_version"] = v.version
            d["current_version_id"] = v.id
            d["current_config"] = _version_config(v)
    return d


@router.get("", response_model=list[ModelProfileOut])
async def list_profiles(request: Request) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        rows = (await session.execute(select(ModelProfile).order_by(ModelProfile.name))).scalars().all()
        out: list[dict[str, Any]] = []
        for p in rows:
            d: dict[str, Any] = {
                "id": p.id,
                "name": p.name,
                "enabled": p.enabled,
                "current_version": None,
                "current_version_id": None,
                "current_config": None,
            }
            if p.current_version is not None:
                v = (
                    await session.execute(
                        select(ModelProfileVersion).where(ModelProfileVersion.id == p.current_version)
                    )
                ).scalar_one_or_none()
                if v is not None:
                    d["current_version"] = v.version
                    d["current_version_id"] = v.id
                    d["current_config"] = _version_config(v)
            out.append(d)
        return out


@router.post("", status_code=201, response_model=ModelProfileOut)
async def create_profile(body: ModelProfileCreate, request: Request) -> Any:
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash(body.model_dump(mode="json"))
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="model_profile.create",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay

    outcome: dict[str, Any] = {}

    async def apply(session: AsyncSession) -> None:
        clash = (
            await session.execute(select(ModelProfile).where(ModelProfile.name == body.name))
        ).scalar_one_or_none()
        if clash is not None:
            raise common.validation_http(f"model profile name already exists: {body.name}")
        profile = ModelProfile(name=body.name)
        session.add(profile)
        await session.flush()
        fields = {k: getattr(body, k) for k in _PROFILE_FIELDS}
        fields["output_mode"] = body.output_mode.value
        version = ModelProfileVersion(
            profile_id=profile.id,
            version="1",
            endpoint=body.endpoint,
            model_id=body.model_id,
            temperature=body.temperature,
            top_p=body.top_p,
            input_limit=body.input_limit,
            output_limit=body.output_limit,
            output_mode=body.output_mode,
            fingerprint=_fingerprint(fields),
        )
        session.add(version)
        await session.flush()
        profile.current_version = version.id
        await session.flush()
        # Receipt body = the full wire shape (identical to the first response),
        # so a replay is byte-identical to the original (§16.2).
        body_out = await _profile_out(session, profile.id)
        outcome.update(body_out)
        await common.store_command_receipt(
            session,
            effect_key=common.command_effect_key("model_profile.create", key),
            idempotency_key=key,
            request_hash=req_hash,
            command_kind="model_profile.create",
            original_response={"status_code": 201, "body": body_out},
        )

    result = await _mutation_service(request).execute(
        MutationRequest(
            room_id="",  # config-scoped: no room involved
            effect_key=common.command_effect_key("model_profile.create", key),
            input={"model_profile.create": body.model_dump(mode="json")},
            actor_type="operator",
            actor_id="operator",
            event_type="config.model_profile_created",
            payload=outcome or {"name": body.name},
            apply=apply,
            config_scope=True,
        )
    )
    if isinstance(result, DomainError):
        raise result
    async with session_scope(request.app.state.session_factory) as session:
        return await _profile_out(session, outcome["id"])


@router.get("/{profile_id}", response_model=ModelProfileOut)
async def get_profile(profile_id: str, request: Request) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        return await _profile_out(session, profile_id)


@router.patch("/{profile_id}", response_model=ModelProfileOut)
async def patch_profile(profile_id: str, body: ModelProfilePatch, request: Request) -> Any:
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash(body.model_dump(mode="json"))
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="model_profile.patch",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay

    outcome: dict[str, Any] = {}

    async def apply(session: AsyncSession) -> None:
        p = (
            await session.execute(select(ModelProfile).where(ModelProfile.id == profile_id).with_for_update())
        ).scalar_one_or_none()
        if p is None:
            raise common.not_found_http("model profile")
        cur = None
        if p.current_version is not None:
            cur = (
                await session.execute(
                    select(ModelProfileVersion).where(ModelProfileVersion.id == p.current_version)
                )
            ).scalar_one_or_none()
        if cur is None:
            raise common.validation_http("profile has no configuration version to patch")
        if cur.version != body.expected_version:
            raise version_conflict("model profile", body.expected_version, cur.version)
        new_fields: dict[str, Any] = {
            "endpoint": cur.endpoint,
            "model_id": cur.model_id,
            "temperature": cur.temperature,
            "top_p": cur.top_p,
            "input_limit": cur.input_limit,
            "output_limit": cur.output_limit,
            "output_mode": cur.output_mode,
        }
        changed = False
        for f in _PROFILE_FIELDS:
            val = getattr(body, f)
            if val is not None:
                new_fields[f] = val.value if f == "output_mode" else val
                changed = True
        if not changed:
            raise common.validation_http("PATCH must change at least one field")
        # New immutable version (PATCH = create new configuration version, §16.2).
        version_num = int(cur.version) + 1
        fp_fields = dict(new_fields)
        fp_fields["output_mode"] = new_fields["output_mode"].value
        nv = ModelProfileVersion(
            profile_id=p.id,
            version=str(version_num),
            endpoint=new_fields["endpoint"],
            model_id=new_fields["model_id"],
            temperature=new_fields["temperature"],
            top_p=new_fields["top_p"],
            input_limit=new_fields["input_limit"],
            output_limit=new_fields["output_limit"],
            output_mode=new_fields["output_mode"],
            fingerprint=_fingerprint(fp_fields),
        )
        session.add(nv)
        await session.flush()
        p.current_version = nv.id
        # Receipt body = the full wire shape (identical to the first response).
        body_out = await _profile_out(session, p.id)
        outcome.update(body_out)
        await common.store_command_receipt(
            session,
            effect_key=common.command_effect_key("model_profile.patch", key),
            idempotency_key=key,
            request_hash=req_hash,
            command_kind="model_profile.patch",
            original_response={"status_code": 200, "body": body_out},
        )

    result = await _mutation_service(request).execute(
        MutationRequest(
            room_id="",  # config-scoped: no room involved
            effect_key=common.command_effect_key("model_profile.patch", key),
            input={"model_profile.patch": profile_id, **body.model_dump(mode="json")},
            actor_type="operator",
            actor_id="operator",
            event_type="config.model_profile_updated",
            payload=outcome or {"profile_id": profile_id},
            apply=apply,
            config_scope=True,
        )
    )
    if isinstance(result, DomainError):
        raise result
    async with session_scope(request.app.state.session_factory) as session:
        return await _profile_out(session, outcome["id"])


@router.post("/{profile_id}/capability-test", status_code=202)
async def capability_test(profile_id: str, request: Request) -> Any:
    # T2.2: run execution pending until T7.x runtime; stable 503 machine code.
    raise common.unavailable_http("capability test runtime (pending T7.x)")


@capability_reports_router.get("/{report_id}")
async def get_capability_report(report_id: str, request: Request) -> Any:
    # T2.2: report reads pending until the T7.x capability suite writes rows;
    # stable 503 machine code until then (spec §16.2 route shape preserved).
    raise common.unavailable_http("capability reports (pending T7.x)")
