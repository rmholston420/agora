"""Agent CRUD (spec §7.1, §16.2; T2.2).

- GET/POST `/api/agents` — list/create.
- GET/PATCH `/api/agents/{id}` — inspect; PATCH creates a NEW immutable
  instruction version when `instructions` changes (sha256-pinned), moves
  `current_instruction_version`, and updates mutable config fields. Optimistic
  `expected_version` (409 on drift).

§7.1: all domain effects use `services/mutations.py`. Config CRUD is
`config_scope` (no room lock, no room_seq event) but still runs the full
receipt/idempotency/transaction path. The idempotency CommandReceipt is
stored inside the same transaction as the domain change (via `apply`).
"""

from __future__ import annotations

import hashlib
from typing import Any, cast

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.api import common
from agora.api.schemas import AgentCreate, AgentOut, AgentPatch
from agora.core.errors import DomainError, ErrorCode, version_conflict
from agora.db.models import Agent, AgentInstructionVersion, GlobalAuditEvent, ModelProfileVersion
from agora.db.session import session_scope
from agora.services.mutations import MutationRequest, MutationService

router = APIRouter(prefix="/api/agents", tags=["agents"])


def _mutation_service(request: Request) -> MutationService:
    return cast(MutationService, request.app.state.mutation_service)


def _instruction_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _weakened_tools(old: dict[str, Any], new: dict[str, Any]) -> list[str]:
    """§15.6: tool names whose grant changed in a WEAKENING direction.

    The grant map is ``{tool: bool | int}`` (booleans grant a tool; a numeric
    value is a cap, e.g. max results). A change weakens when a tool is newly
    granted, re-enabled, or its cap is raised. Removals / cap reductions are
    tightening and never require approval.
    """
    weakened: list[str] = []
    for tool in sorted(set(old) | set(new)):
        o = old.get(tool)
        n = new.get(tool)
        if o == n:
            continue
        if isinstance(o, bool) or isinstance(n, bool):
            if bool(n) and not bool(o):
                weakened.append(tool)
        else:
            # Numeric caps: raising (or enabling from absent/zero) weakens.
            o_num = int(o) if isinstance(o, (int, float)) and not isinstance(o, bool) else 0
            n_num = int(n) if isinstance(n, (int, float)) and not isinstance(n, bool) else 0
            if n_num > o_num:
                weakened.append(tool)
    return weakened


def _agent_out(a: Agent, *, iv: AgentInstructionVersion | None) -> dict[str, Any]:
    return {
        "id": a.id,
        "handle": a.handle,
        "display_name": a.display_name,
        "default_role": a.default_role,
        "enabled": a.enabled,
        "current_instruction_version": iv.version if iv else None,
        "instruction_sha256": iv.sha256 if iv else None,
        "profile_version_id": a.current_profile_version,
        "tool_permissions": a.tool_permissions,
    }


async def _instruction_version(session: AsyncSession, agent: Agent) -> AgentInstructionVersion | None:
    if agent.current_instruction_version is None:
        return None
    return (
        await session.execute(
            select(AgentInstructionVersion).where(
                AgentInstructionVersion.id == agent.current_instruction_version
            )
        )
    ).scalar_one_or_none()


async def _ensure_profile_version(session: AsyncSession, profile_version_id: str) -> None:
    v = (
        await session.execute(select(ModelProfileVersion).where(ModelProfileVersion.id == profile_version_id))
    ).scalar_one_or_none()
    if v is None:
        raise common.validation_http("profile_version_id does not reference a known model profile version")


@router.get("", response_model=list[AgentOut])
async def list_agents(request: Request) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        rows = (await session.execute(select(Agent).order_by(Agent.handle))).scalars().all()
        # Batch the instruction-version lookup: one IN-query for all current
        # versions instead of one round-trip per agent (the list endpoint is
        # the most contention-exposed read on the shared dev DB).
        iv_ids = [a.current_instruction_version for a in rows if a.current_instruction_version is not None]
        iv_rows: dict[str, AgentInstructionVersion] = {}
        if iv_ids:
            iv_rows = {
                iv.id: iv
                for iv in (
                    await session.execute(
                        select(AgentInstructionVersion).where(AgentInstructionVersion.id.in_(iv_ids))
                    )
                ).scalars()
            }
        out: list[dict[str, Any]] = []
        for a in rows:
            out.append(_agent_out(a, iv=iv_rows.get(a.current_instruction_version or "")))
        return out


@router.post("", status_code=201, response_model=AgentOut)
async def create_agent(body: AgentCreate, request: Request) -> Any:
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash(body.model_dump(mode="json"))
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="agent.create",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay

    outcome: dict[str, Any] = {}

    async def apply(session: AsyncSession) -> None:
        clash = (await session.execute(select(Agent).where(Agent.handle == body.handle))).scalar_one_or_none()
        if clash is not None:
            raise common.validation_http(f"agent handle already exists: {body.handle}")
        agent = Agent(
            handle=body.handle,
            display_name=body.display_name,
            default_role=body.role,
            tool_permissions=body.tool_permissions,
        )
        session.add(agent)
        await session.flush()
        iv: AgentInstructionVersion | None = None
        if body.instructions is not None:
            iv = AgentInstructionVersion(
                agent_id=agent.id,
                version="1",
                text=body.instructions,
                sha256=_instruction_sha(body.instructions),
            )
            session.add(iv)
            await session.flush()
            agent.current_instruction_version = iv.id
        if body.profile_version_id is not None:
            await _ensure_profile_version(session, body.profile_version_id)
            agent.current_profile_version = body.profile_version_id
        body_out = _agent_out(agent, iv=iv)
        outcome.update(body_out)
        await common.store_command_receipt(
            session,
            effect_key=common.command_effect_key("agent.create", key),
            idempotency_key=key,
            request_hash=req_hash,
            command_kind="agent.create",
            original_response={"status_code": 201, "body": body_out},
        )

    result = await _mutation_service(request).execute(
        MutationRequest(
            room_id="",  # config-scoped: no room involved
            effect_key=common.command_effect_key("agent.create", key),
            input={"agent.create": body.model_dump(mode="json")},
            actor_type="operator",
            actor_id="operator",
            event_type="config.agent_created",
            payload=outcome or {"handle": body.handle},
            apply=apply,
            config_scope=True,
        )
    )
    if isinstance(result, DomainError):
        raise result
    return outcome


@router.get("/{agent_id}", response_model=AgentOut)
async def get_agent(agent_id: str, request: Request) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        a = (await session.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
        if a is None:
            raise common.not_found_http("agent")
        return _agent_out(a, iv=await _instruction_version(session, a))


@router.patch("/{agent_id}", response_model=AgentOut)
async def patch_agent(agent_id: str, body: AgentPatch, request: Request) -> Any:
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash(body.model_dump(mode="json"))
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind="agent.patch",
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    if replay is not None:
        return replay

    outcome: dict[str, Any] = {}

    async def apply(session: AsyncSession) -> None:
        a = (
            await session.execute(select(Agent).where(Agent.id == agent_id).with_for_update())
        ).scalar_one_or_none()
        if a is None:
            raise common.not_found_http("agent")
        cur_iv: AgentInstructionVersion | None = await _instruction_version(session, a)
        if body.expected_version is not None and (
            (cur_iv is None) or (cur_iv.version != body.expected_version)
        ):
            raise version_conflict(
                "agent instructions",
                body.expected_version,
                cur_iv.version if cur_iv else "none",
            )
        if body.display_name is not None:
            a.display_name = body.display_name
        if body.enabled is not None:
            a.enabled = body.enabled
        if body.tool_permissions is not None:
            old_perms = a.tool_permissions or {}
            new_perms = body.tool_permissions
            weakened = _weakened_tools(old_perms, new_perms)
            if weakened and not body.require_permission_approval:
                # §15.6: changes WEAKENING permissions require operator
                # approval. Reject (403) with the exact tools named, so the
                # operator can re-issue with require_permission_approval=true
                # (which is then durably audited).
                raise common.http_error(
                    ErrorCode.permission_denied,
                    "tool_permissions change weakens permissions and requires operator approval",
                    details={
                        "reason": "permission_weakening_requires_approval",
                        "weakened_tools": weakened,
                        "hint": "re-issue with require_permission_approval=true",
                    },
                )
            a.tool_permissions = new_perms
            if weakened:
                # The §15.6 audited approval (the config-surface audit row —
                # agent config is config_scope, so there is no room event).
                session.add(
                    GlobalAuditEvent(
                        actor_type="operator",
                        actor_id="operator",
                        event_type="config.agent_permission_weakening_approved",
                        payload={
                            "agent_id": a.id,
                            "weakened_tools": weakened,
                            "old": old_perms,
                            "new": new_perms,
                            "idempotency_key": key,
                        },
                    )
                )
        if body.profile_version_id is not None:
            await _ensure_profile_version(session, body.profile_version_id)
            a.current_profile_version = body.profile_version_id
        if body.instructions is not None and body.instructions != (cur_iv.text if cur_iv else None):
            ver = (int(cur_iv.version) + 1) if cur_iv else 1
            iv = AgentInstructionVersion(
                agent_id=a.id,
                version=str(ver),
                text=body.instructions,
                sha256=_instruction_sha(body.instructions),
            )
            session.add(iv)
            await session.flush()
            a.current_instruction_version = iv.id
            cur_iv = iv
        body_out = _agent_out(a, iv=cur_iv)
        outcome.update(body_out)
        await common.store_command_receipt(
            session,
            effect_key=common.command_effect_key("agent.patch", key),
            idempotency_key=key,
            request_hash=req_hash,
            command_kind="agent.patch",
            original_response={"status_code": 200, "body": body_out},
        )

    result = await _mutation_service(request).execute(
        MutationRequest(
            room_id="",  # config-scoped: no room involved
            effect_key=common.command_effect_key("agent.patch", key),
            input={"agent.patch": agent_id, **body.model_dump(mode="json")},
            actor_type="operator",
            actor_id="operator",
            event_type="config.agent_updated",
            payload=outcome or {"agent_id": agent_id},
            apply=apply,
            config_scope=True,
        )
    )
    if isinstance(result, DomainError):
        raise result
    return outcome
