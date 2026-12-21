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
import json
import uuid
from typing import Any, cast

from fastapi import APIRouter, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.api import common
from agora.api.schemas import (
    ModelControlVerificationOut,
    ModelControlVerifyIn,
    ModelProfileCreate,
    ModelProfileOut,
    ModelProfilePatch,
    SdxLineageUpdate,
)
from agora.core.errors import DomainError, version_conflict
from agora.db.models import (
    CapabilityReport,
    CapabilityTestJob,
    CommandReceipt,
    CommandState,
    ModelControlVerification,
    ModelProfile,
    ModelProfileVersion,
    SdxModelLineage,
)
from agora.db.session import session_scope
from agora.llm import capability_tests as ct
from agora.llm import sampling as _sampling_api
from agora.services.mutations import MutationRequest, MutationService
from agora.settings import AgoraSettings, endpoint_in_trust_domain
from agora.social.lineage import compute_fingerprint, sampling_class_for

router = APIRouter(prefix="/api/model-profiles", tags=["model-profiles"])

capability_reports_router = APIRouter(prefix="/api/capability-reports", tags=["model-profiles"])

# SDX §13 (T1.2/T1.3): lineage surface.
model_lineages_router = APIRouter(prefix="/api/model-lineages", tags=["model-lineages"])

_PROFILE_FIELDS = (
    "endpoint",
    "model_id",
    "temperature",
    "top_p",
    "input_limit",
    "output_limit",
    "output_mode",
    # ADR-0078: the §7 lattice (None = not set = excluded from the
    # fingerprint, so existing profiles keep a byte-identical fingerprint).
    "top_k",
    "min_p",
    "repeat_penalty",
    "presence_penalty",
    "frequency_penalty",
    "seed",
    "chat_template_kwargs",
    "required_verified_controls",
)


def _mutation_service(request: Request) -> MutationService:
    return cast(MutationService, request.app.state.mutation_service)


def _version_config(v: ModelProfileVersion) -> dict[str, Any]:
    cfg: dict[str, Any] = {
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
    # ADR-0078: the §7 lattice — emitted only when set (None stays absent so
    # existing profiles keep the pre-lattice wire shape).
    if v.top_k is not None:
        cfg["top_k"] = v.top_k
    if v.min_p is not None:
        cfg["min_p"] = v.min_p
    if v.repeat_penalty is not None:
        cfg["repeat_penalty"] = v.repeat_penalty
    if v.presence_penalty is not None:
        cfg["presence_penalty"] = v.presence_penalty
    if v.frequency_penalty is not None:
        cfg["frequency_penalty"] = v.frequency_penalty
    if v.seed is not None:
        cfg["seed"] = v.seed
    if v.chat_template_kwargs is not None:
        cfg["chat_template_kwargs"] = dict(v.chat_template_kwargs)
    if v.required_verified_controls is not None:
        cfg["required_verified_controls"] = list(v.required_verified_controls)
    return cfg


def _fingerprint(fields: dict[str, Any]) -> str:
    # ADR-0078: skip None (not-set lattice) and canonicalize dicts/lists so
    # the fingerprint is a stable function of the SET configuration. Existing
    # profiles (all lattice NULL) hash exactly the 7 legacy fields -> a
    # byte-identical fingerprint, so their §21.5 capability reports keep
    # matching (CFG-006: a new profile version must not mutate old records;
    # and a NULL-lattice PATCH of an existing profile is a no-op here).
    items = []
    for k in sorted(fields):
        val = fields[k]
        if val is None:
            continue
        if isinstance(val, (dict, list)):
            val = json.dumps(val, sort_keys=True, separators=(",", ":"))
        items.append(f"{k}={val}")
    raw = ":".join(items)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _lineage_row(
    version: ModelProfileVersion,
    *,
    family: str,
    weights_id: str,
    quant: str,
    runtime: str,
    system_prompt_hash: str,
) -> SdxModelLineage:
    """SDX §4.1 (T1.2): build the immutable lineage row for a profile version.

    ``family`` is operator-declared; ``weights_id`` is the declared weights
    identity (file SHA-256 or repo+revision). ``system_prompt_hash`` is
    operator-supplied (the trusted instruction bundle hash); absent → empty
    (the fingerprint still distinguishes weights/runtime/sampling).
    """
    return SdxModelLineage(
        profile_version_id=version.id,
        family=family,
        weights_id=weights_id,
        quant=quant,
        runtime=runtime,
        system_prompt_hash=system_prompt_hash,
        sampling_class=sampling_class_for(version.temperature or 0.0, version.top_p or 1.0),
        fingerprint=compute_fingerprint(
            family=family,
            weights_id=weights_id,
            quant=quant,
            runtime=runtime,
            system_prompt_hash=system_prompt_hash,
            sampling_class=sampling_class_for(version.temperature or 0.0, version.top_p or 1.0),
        ),
    )


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
        return True
    except (ValueError, AttributeError, TypeError):
        return False


async def _resolve_profile_ref(session: AsyncSession, ref: str) -> str:
    """Resolve a profile reference to its UUID id (T8.6).

    Accepts the canonical UUID id, or a unique profile name (ergonomics:
    ``GET /api/model-profiles/dev-default`` without a list-route round-trip).
    A non-UUID ref must never reach the id lookup — the ``id`` column is
    Postgres UUID-typed, so an unparseable ref there is a 500, not a 404.
    A name that matches no profile is a 404."""
    if _is_uuid(ref):
        return ref
    p = (await session.execute(select(ModelProfile).where(ModelProfile.name == ref))).scalar_one_or_none()
    if p is None:
        raise common.not_found_http("model profile")
    return p.id


def _validate_endpoint_trust(request: Request, endpoint: str) -> None:
    """ADR-0041 (P9.6): the profile endpoint is a DISPATCH target, so it is
    SEC-4-gated at the operator surface — http(s) to a loopback or
    operator-trusted host. Dispatch re-validates (defense in depth), but
    rejecting here keeps an egress vector out of the table at all."""
    settings = cast("AgoraSettings", request.app.state.settings)
    if not endpoint_in_trust_domain(settings, endpoint):
        raise common.validation_http(
            f"profile endpoint must be a trust-domain URL (loopback or "
            f"AGORA_TRUSTED_LOCAL_HOSTS): {endpoint!r} is not admitted"
        )


async def _profile_out(session: AsyncSession, profile_id: str) -> dict[str, Any]:
    d = await _full_profile(session, profile_id)
    if d is None:
        raise common.not_found_http("model profile")
    return d


def _ts(value: Any) -> str | None:
    return value.isoformat() if hasattr(value, "isoformat") else (str(value) if value is not None else None)


async def _latest_report(session: AsyncSession, profile_version_id: str) -> dict[str, Any] | None:
    """Most recent fingerprinted capability report for a profile version
    (T7.1). Carries the usability + per-test results so failing/unknown
    states are visible on the profile (spec §21.5 acceptance)."""
    row = (
        (
            await session.execute(
                select(CapabilityReport)
                .where(CapabilityReport.profile_version_id == profile_version_id)
                .order_by(CapabilityReport.tested_at.desc(), CapabilityReport.created_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    if row is None:
        return None
    return {
        "id": row.id,
        "selected_mode": row.selected_mode,
        "usable": row.usable,
        "suite_version": row.suite_version,
        "server_fingerprint": row.server_fingerprint,
        "runtime_fingerprint": row.runtime_fingerprint,
        "tested_at": _ts(row.tested_at),
        "test_results": row.test_results,
        # SOC-11 11d: which action family this report tested (the dispatch
        # gate keys on it — a research report does not authorize forum runs).
        "family": row.family,
    }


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
        "latest_capability_report": None,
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
            d["latest_capability_report"] = await _latest_report(session, v.id)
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
                "latest_capability_report": None,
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
                    d["latest_capability_report"] = await _latest_report(session, v.id)
            out.append(d)
        return out


@router.post("", status_code=201, response_model=ModelProfileOut)
async def create_profile(body: ModelProfileCreate, request: Request) -> Any:
    # P9.6/ADR-0041: SEC-4 at the operator surface — the endpoint is a
    # dispatch target, so a non-trust-domain URL is rejected before it is
    # stored (and before any receipt/idempotency state is written).
    _validate_endpoint_trust(request, body.endpoint)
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
            # ADR-0078: the §7 lattice (None = not set).
            top_k=fields["top_k"],
            min_p=fields["min_p"],
            repeat_penalty=fields["repeat_penalty"],
            presence_penalty=fields["presence_penalty"],
            frequency_penalty=fields["frequency_penalty"],
            seed=fields["seed"],
            chat_template_kwargs=fields["chat_template_kwargs"],
            required_verified_controls=fields["required_verified_controls"],
            fingerprint=_fingerprint(fields),
        )
        session.add(version)
        await session.flush()
        # SDX §4.1 (T1.2): operator-declared lineage → immutable fingerprint
        # row for this profile version. No family declared → no row (the
        # feature can be layered onto pre-existing profiles via the
        # lineage endpoint below / backfill).
        if body.family is not None:
            session.add(
                _lineage_row(
                    version,
                    family=body.family,
                    weights_id=body.weights_id or "",
                    quant=body.quant or "",
                    runtime=body.runtime or "",
                    system_prompt_hash=body.system_prompt_hash or "",
                )
            )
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


# --- SDX §13/§4.1 (T1.2/T1.3): lineage surface ----------------------------------


@model_lineages_router.get("")
async def list_lineages(request: Request, limit: int | None = Query(default=None, ge=1, le=5000)) -> Any:
    """SDX §13: lineage fingerprints, with family + cluster composition.

    Read-only; no operator auth required for the LIST (the data is declared
    config, not secret). The console MUST show family as DECLARED, not
    verified (ADR-SDX-002). Newest first; ``limit`` bounds the page (the
    dev DB holds thousands of rows — the console wants the recent tail),
    ``total`` is the unbounded count so the caller can tell the two apart.
    """
    async with session_scope(request.app.state.session_factory) as session:
        rows = (
            await session.execute(
                select(SdxModelLineage, ModelProfileVersion, ModelProfile)
                .join(
                    ModelProfileVersion,
                    SdxModelLineage.profile_version_id == ModelProfileVersion.id,
                )
                .join(ModelProfile, ModelProfileVersion.profile_id == ModelProfile.id)
                .order_by(SdxModelLineage.created_at.desc())
            )
        ).all()
        total = len(rows)
        if limit is not None:
            rows = rows[:limit]
        items = [
            {
                "profile_id": prof.id,
                "profile_name": prof.name,
                "profile_version_id": ver.id,
                "profile_version": ver.version,
                "family": lg.family,
                "weights_id": lg.weights_id,
                "quant": lg.quant,
                "runtime": lg.runtime,
                "system_prompt_hash": lg.system_prompt_hash,
                "sampling_class": lg.sampling_class,
                "fingerprint": lg.fingerprint,
                "declared": True,
            }
            for lg, ver, prof in rows
        ]
        return {"items": items, "count": len(items), "total": total}


@router.put("/{profile_id}/lineage", status_code=201)
async def set_lineage(profile_id: str, body: SdxLineageUpdate, request: Request) -> Any:
    """SDX §4.1 (T1.2 backfill/correction): record the operator-declared
    lineage for the profile's CURRENT version.

    Immutable per version: if the current version already has a lineage row
    the endpoint rejects with ``lineage_already_set`` — a correction is a
    PATCH (new version) followed by this call. Idempotent on replay.
    """
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash(body.model_dump(mode="json"))
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="model_profile.lineage",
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
            raise common.validation_http(f"model profile not found: {profile_id}")
        ver = (
            await session.execute(
                select(ModelProfileVersion).where(ModelProfileVersion.id == p.current_version)
            )
        ).scalar_one_or_none()
        if ver is None:
            raise common.validation_http("profile has no current version")
        prior = (
            await session.execute(select(SdxModelLineage).where(SdxModelLineage.profile_version_id == ver.id))
        ).scalar_one_or_none()
        if prior is not None:
            raise common.validation_http(
                "lineage_already_set: correction requires a new profile version (PATCH)"
            )
        row = _lineage_row(
            ver,
            family=body.family,
            weights_id=body.weights_id or "",
            quant=body.quant or "",
            runtime=body.runtime or "",
            system_prompt_hash=body.system_prompt_hash or "",
        )
        session.add(row)
        await session.flush()
        outcome.update(
            {
                "profile_id": p.id,
                "profile_version_id": ver.id,
                "family": row.family,
                "weights_id": row.weights_id,
                "quant": row.quant,
                "runtime": row.runtime,
                "system_prompt_hash": row.system_prompt_hash,
                "sampling_class": row.sampling_class,
                "fingerprint": row.fingerprint,
            }
        )
        await common.store_command_receipt(
            session,
            effect_key=common.command_effect_key("model_profile.lineage", key),
            idempotency_key=key,
            request_hash=req_hash,
            command_kind="model_profile.lineage",
            original_response={"status_code": 201, "body": outcome},
        )

    result = await _mutation_service(request).execute(
        MutationRequest(
            room_id="",  # config-scoped: no room involved
            effect_key=common.command_effect_key("model_profile.lineage", key),
            input={"model_profile.lineage": {"profile_id": profile_id, **body.model_dump(mode="json")}},
            actor_type="operator",
            actor_id="operator",
            event_type="config.model_profile_lineage_set",
            payload=outcome or {"profile_id": profile_id},
            apply=apply,
            config_scope=True,
        )
    )
    if isinstance(result, DomainError):
        raise result
    return outcome


@router.get("/{profile_id}", response_model=ModelProfileOut)
async def get_profile(profile_id: str, request: Request) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        profile_id = await _resolve_profile_ref(session, profile_id)
        return await _profile_out(session, profile_id)


@router.patch("/{profile_id}", response_model=ModelProfileOut)
async def patch_profile(profile_id: str, body: ModelProfilePatch, request: Request) -> Any:
    # P9.6/ADR-0041: SEC-4 at the operator surface — a NEW version carrying a
    # changed endpoint is a dispatch target; reject non-trust-domain URLs
    # before it is stored (or any receipt/idempotency state is written).
    if body.endpoint is not None:
        _validate_endpoint_trust(request, body.endpoint)
    # T8.6: resolve a name ref to its canonical UUID BEFORE receipt state, so
    # the receipt is keyed on the id (replays of either form hit the same key).
    async with session_scope(request.app.state.session_factory) as session:
        profile_id = await _resolve_profile_ref(session, profile_id)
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
            # ADR-0078: carry the §7 lattice forward (a NULL-lattice body
            # field leaves it unchanged; a set one overrides).
            "top_k": cur.top_k,
            "min_p": cur.min_p,
            "repeat_penalty": cur.repeat_penalty,
            "presence_penalty": cur.presence_penalty,
            "frequency_penalty": cur.frequency_penalty,
            "seed": cur.seed,
            "chat_template_kwargs": cur.chat_template_kwargs,
            "required_verified_controls": cur.required_verified_controls,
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
            # ADR-0078: the §7 lattice, carried forward / overridden above.
            top_k=new_fields["top_k"],
            min_p=new_fields["min_p"],
            repeat_penalty=new_fields["repeat_penalty"],
            presence_penalty=new_fields["presence_penalty"],
            frequency_penalty=new_fields["frequency_penalty"],
            seed=new_fields["seed"],
            chat_template_kwargs=new_fields["chat_template_kwargs"],
            required_verified_controls=new_fields["required_verified_controls"],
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
async def capability_test(
    profile_id: str,
    request: Request,
    family: str = "research",
) -> Any:
    """§16.2: authorized asynchronous capability run.

    Creates a durable ``capability_test_jobs`` row in the SAME transaction
    as the command receipt (202 + job reference); the worker leases the
    job and runs the fingerprinted §21.5 suite against the profile's live
    endpoint. The operator's HTTP response never waits on ~70 model calls.
    Live authorization is enforced at execution time (§21.5): a worker that
    is not running with AGORA_LIVE=1 + AGORA_LIVE_AUTH terminal-denies the
    job with ``live_not_authorized`` — the stable machine error.

    §21.5 (SOC-11 11d): ``family`` selects the action grammar under test —
    ``research`` (ActionBatch / wire v1, the default, the round of record) or
    ``forum`` (ForumActionBatch / wire v2). The stored report carries the
    family so the dispatch gate (family-aware) never lets a research report
    unblock a forum run, or vice versa.
    """
    key = common.require_idempotency_key(request)
    try:
        family = ct._family_norm(family)
    except ValueError as exc:
        raise common.validation_http(str(exc)) from exc
    # §21.5 (SOC-11 11d): the family is part of the request identity for the
    # NON-DEFAULT family — a forum run for a profile is a DIFFERENT command
    # from a research one (different report row, different dispatch gate).
    # The research family keeps the historical bodyless hash so every
    # existing research receipt/replay is byte-identical (round of record).
    if family == "research":
        req_hash = common.canonical_json_hash({})  # bodyless command: key-scoped
    else:
        req_hash = common.canonical_json_hash({"family": family})
    # T8.6: resolve a name ref to its canonical UUID BEFORE the effect_key /
    # receipt, so a name-form and id-form of the same profile share one key.
    async with session_scope(request.app.state.session_factory) as session:
        profile_id = await _resolve_profile_ref(session, profile_id)
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="model_profile.capability-test",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay

    job_id = str(uuid.uuid4())
    captured: list[dict[str, Any]] = []

    async def apply(session: AsyncSession) -> None:
        p = (
            await session.execute(select(ModelProfile).where(ModelProfile.id == profile_id).with_for_update())
        ).scalar_one_or_none()
        if p is None:
            raise common.not_found_http("model profile")
        if p.current_version is None:
            raise common.validation_http("profile has no configuration version to test")
        # §16.2: the accepted 202 body carries the command id — the receipt's
        # own id. The receipt id is the PK, so build the receipt FIRST (flush
        # assigns the id), then create the job row in the SAME transaction:
        # job + receipt commit atomically (a job exists iff the command was
        # accepted), and the stored original_response is byte-identical to
        # the first response (replays replay it).
        receipt = CommandReceipt(
            authenticated_scope="operator",
            idempotency_key=key,
            request_hash=req_hash,
            command_kind="model_profile.capability-test",
            state=CommandState.accepted,
            original_response={},  # filled below after the flush
            job_ref=job_id,
        )
        session.add(receipt)
        await session.flush()
        body = {
            "profile_id": p.id,
            "profile_version_id": p.current_version,
            "job_ref": job_id,
            "command_id": receipt.id,
            "family": family,
            "accepted": True,
            "state": "accepted",
        }
        receipt.original_response = {"status_code": 202, "body": body}
        session.add(
            CapabilityTestJob(
                id=job_id,
                profile_version_id=p.current_version,
                idempotency_key=key,
                family=family,
                state="pending",
                attempts=0,
            )
        )
        captured.append(body)

    result = await _mutation_service(request).execute(
        MutationRequest(
            room_id="",  # config-scoped: no room involved
            effect_key=common.command_effect_key("model_profile.capability-test", key),
            input={"model_profile.capability-test": profile_id},
            actor_type="operator",
            actor_id="operator",
            event_type="config.capability_test_accepted",
            payload={"profile_id": profile_id, "job_ref": job_id},
            apply=apply,
            config_scope=True,
        )
    )
    if isinstance(result, DomainError):
        raise result
    assert captured, "apply committed but did not capture the 202 body"
    return captured[0]


@capability_reports_router.get("/{report_id}")
async def get_capability_report(report_id: str, request: Request) -> Any:
    """§16.2: report and fingerprint.

    Returns the fingerprinted §21.5 result — selected mode, per-test
    results (with the honest unknowns), usability, and the block reason —
    so failing/unknown states are visible (spec T7.1 acceptance)."""
    async with session_scope(request.app.state.session_factory) as session:
        row = (
            await session.execute(select(CapabilityReport).where(CapabilityReport.id == report_id))
        ).scalar_one_or_none()
        if row is None:
            raise common.not_found_http("capability report")
        return {
            "id": row.id,
            "profile_version_id": row.profile_version_id,
            "selected_mode": row.selected_mode,
            "usable": row.usable,
            "suite_version": row.suite_version,
            "server_fingerprint": row.server_fingerprint,
            "runtime_fingerprint": row.runtime_fingerprint,
            "tested_at": _ts(row.tested_at),
            "created_at": _ts(row.created_at),
            "test_results": row.test_results,
            # SOC-11 11d: which action family this report tested (the
            # dispatch gate keys on it — a research report does not
            # authorize forum runs, or vice versa).
            "family": row.family,
        }


# --- ADR-0079: sampling-control verification records ----------------------------


def _verification_out(row: ModelControlVerification, version: ModelProfileVersion) -> dict[str, Any]:
    """Wire shape for one verification record, with the live transfer check.

    ``lane_match`` is a RELEVANCE flag, not an effect flag: it is True only
    when the record was measured on the version's CURRENT dispatch target
    (endpoint + model_id, lane/model transfer rule). A record measured on
    another lane/model is returned with ``lane_match: false`` so its evidence
    is never read as applying here.

    Note the split from "opens the gate": the ADR-0078 gate opens a control
    only when ``lane_match`` AND ``verdict == "verified"`` (``sampling.
    record_opens_gate``). So a ``not_verified`` record on the correct lane
    still shows ``lane_match: true`` — it is relevant evidence, it simply
    concludes the control does not work. The read surface reports the
    relevance; the verdict field carries the conclusion."""
    out: dict[str, Any] = {
        "id": row.id,
        "profile_version_id": row.profile_version_id,
        "control": row.control,
        "verdict": row.verdict,
        "reason": row.reason,
        "evidence": row.evidence,
        "lane": row.lane,
        "model": row.model,
        "run_utc": row.run_utc,
        "created_at": _ts(row.created_at),
    }
    out["lane_match"] = _sampling_api.lane_matches(
        row.lane, version.endpoint
    ) and _sampling_api.model_matches(row.model, version.model_id)
    return out


@router.get("/{profile_id}/verifications", response_model=list[ModelControlVerificationOut])
async def list_verifications(profile_id: str, request: Request) -> Any:
    """ADR-0079: the verification records for a profile's CURRENT version.

    Read-only. Each record carries ``lane_match`` — a RELEVANCE flag, True
    only when the record's lane/model match the version's dispatch target
    (the lane/model transfer rule). A record on a different lane/model is
    returned (audit trail) with ``lane_match: false`` so its evidence is never
    read as applying here. The gate opens a control only when
    ``lane_match`` AND ``verdict == "verified"``; a ``not_verified`` record on
    the correct lane shows ``lane_match: true`` (relevant) but opens nothing
    (the verdict concludes the control does not work)."""
    async with session_scope(request.app.state.session_factory) as session:
        profile_id = await _resolve_profile_ref(session, profile_id)
        p = (
            await session.execute(select(ModelProfile).where(ModelProfile.id == profile_id))
        ).scalar_one_or_none()
        if p is None or p.current_version is None:
            raise common.not_found_http("model profile with a configuration version")
        version = (
            await session.execute(
                select(ModelProfileVersion).where(ModelProfileVersion.id == p.current_version)
            )
        ).scalar_one_or_none()
        if version is None:
            raise common.not_found_http("model profile configuration version")
        rows = (
            (
                await session.execute(
                    select(ModelControlVerification)
                    .where(ModelControlVerification.profile_version_id == version.id)
                    .order_by(ModelControlVerification.created_at.asc(), ModelControlVerification.id.asc())
                )
            )
            .scalars()
            .all()
        )
        return [_verification_out(r, version) for r in rows]


@router.post("/{profile_id}/verify-control", status_code=201, response_model=ModelControlVerificationOut)
async def verify_control(profile_id: str, body: ModelControlVerifyIn, request: Request) -> Any:
    """ADR-0079: record one behavioral A/B verdict for a sampling control.

    Persists the evidence the ADR-0078 gate's verified-set reads. Idempotent
    (house rule — Idempotency-Key required; replay returns the original
    record byte-identical). The verdict is stored VERBATIM — including
    ``not_verified`` (the audit trail of what does NOT work) — but only a
    ``verified`` verdict whose lane/model match the version's dispatch target
    opens the gate (lane/model transfer rule, ``sampling.record_opens_gate``).
    A re-measured profile is a NEW immutable version row (ADR-0078 PATCH
    semantics) that starts with no records, so a required control re-blocks
    until re-verified — no TTL or invalidation needed.
    """
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash(body.model_dump(mode="json"))
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="model_profile.verify-control",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay

    captured: list[dict[str, Any]] = []

    async def apply(session: AsyncSession) -> None:
        p = (
            await session.execute(select(ModelProfile).where(ModelProfile.id == profile_id).with_for_update())
        ).scalar_one_or_none()
        if p is None or p.current_version is None:
            raise common.validation_http("model profile has no configuration version to verify against")
        version = (
            await session.execute(
                select(ModelProfileVersion).where(ModelProfileVersion.id == p.current_version)
            )
        ).scalar_one_or_none()
        if version is None:
            raise common.validation_http("model profile configuration version is missing")
        record = ModelControlVerification(
            profile_version_id=version.id,
            control=body.control,
            verdict=body.verdict,
            reason=body.reason,
            evidence=body.evidence,
            lane=body.lane,
            model=body.model,
            run_utc=body.run_utc,
        )
        session.add(record)
        await session.flush()
        body_out = _verification_out(record, version)
        captured.append(body_out)
        await common.store_command_receipt(
            session,
            effect_key=common.command_effect_key("model_profile.verify-control", key),
            idempotency_key=key,
            request_hash=req_hash,
            command_kind="model_profile.verify-control",
            original_response={"status_code": 201, "body": body_out},
        )

    async with session_scope(request.app.state.session_factory) as session:
        profile_id = await _resolve_profile_ref(session, profile_id)

    result = await _mutation_service(request).execute(
        MutationRequest(
            room_id="",  # config-scoped: no room involved
            effect_key=common.command_effect_key("model_profile.verify-control", key),
            input={
                "model_profile.verify-control": {
                    "profile_id": profile_id,
                    **body.model_dump(mode="json"),
                }
            },
            actor_type="operator",
            actor_id="operator",
            event_type="config.model_control_verified",
            payload={"profile_id": profile_id, "control": body.control, "verdict": body.verdict},
            apply=apply,
            config_scope=True,
        )
    )
    if isinstance(result, DomainError):
        raise result
    assert captured, "apply committed but did not capture the 201 body"
    return captured[0]
