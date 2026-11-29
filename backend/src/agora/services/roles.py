"""SDX Phase S1 (ADR-SDX-001): participation-role service.

Operator-facing role assignment / ending, the room roster read, and the
catalog seed. All mutations ride the mutation service (room lock, room_seq
event, receipt, idempotency). Rules enforced from :mod:`agora.social.roles`
(the same rules the controller re-checks from the session snapshot —
never from model output).

Gated by ``AGORA_FEATURE_SOCIAL_DYNAMICS`` (default false): when off, every
mutation returns ``sdx_not_enabled`` and the roster/catalog reads still
work (tables may exist unused, spec §10.3).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import (
    Agent,
    Room,
    SdxRoleAssignment,
    SdxRoleDefinition,
    SdxRoleInstructionVersion,
    SdxRoleRotationPolicy,
)
from agora.db.session import session_scope
from agora.services.mutations import MutationRequest, MutationService
from agora.settings import AgoraSettings
from agora.social.roles import (
    DUTY_INSTRUCTIONS_V1,
    ROLE_CATALOG_V1,
    active_roles_snapshot,
    check_assignment,
    instruction_hash,
)


def _not_enabled() -> DomainError:
    from agora.core.errors import ErrorCode

    return DomainError(ErrorCode.mode_not_enabled, "AGORA_FEATURE_SOCIAL_DYNAMICS is off")


def _validation(msg: str) -> DomainError:
    from agora.core.errors import ErrorCode

    return DomainError(ErrorCode.validation_error, msg)


def _denied(code: Any, msg: str, details: dict[str, Any] | None = None) -> DomainError:
    return DomainError(code, msg, details=details)


class RoleService:
    def __init__(self, *, mutation_service: MutationService, settings: AgoraSettings) -> None:
        self._mutations = mutation_service
        self._settings = settings

    # --- gating -------------------------------------------------------------

    def enabled(self) -> bool:
        return self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS

    # --- catalog seed (idempotent, config-scoped) ---------------------------

    async def ensure_catalog(self, session: AsyncSession) -> int:
        """Idempotently seed the v1 role catalog + instruction versions.

        Returns the number of roles present after the seed. Called at boot
        (composition root) so operator endpoints never 404 on an empty
        catalog. A version already present is left untouched (immutable).
        """
        for role_key, spec in ROLE_CATALOG_V1.items():
            exists = (
                await session.execute(
                    select(SdxRoleDefinition.id).where(
                        SdxRoleDefinition.role_key == role_key, SdxRoleDefinition.version == 1
                    )
                )
            ).first()
            if exists is not None:
                continue
            instruction_version_id = None
            if role_key in DUTY_INSTRUCTIONS_V1:
                body = DUTY_INSTRUCTIONS_V1[role_key]
                row = SdxRoleInstructionVersion(role_key=role_key, body=body, hash=instruction_hash(body))
                session.add(row)
                await session.flush()
                instruction_version_id = row.id
            session.add(
                SdxRoleDefinition(
                    role_key=role_key,
                    version=1,
                    extra_actions=list(spec["extra_actions"]),
                    max_holders=int(spec["max_holders"]),
                    instruction_version_id=instruction_version_id,
                )
            )
            await session.flush()
        return len(ROLE_CATALOG_V1)

    # --- reads --------------------------------------------------------------

    async def roster(self, request: Request, room_id: str) -> dict[str, Any]:
        """Room role roster (spec §14.5): active + pending assignments."""
        async with session_scope(request.app.state.session_factory) as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                from agora.core.errors import ErrorCode

                raise DomainError(ErrorCode.not_found, f"room not found: {room_id}")
            rows = (
                (
                    await session.execute(
                        select(SdxRoleAssignment)
                        .where(SdxRoleAssignment.room_id == room_id)
                        .order_by(SdxRoleAssignment.created_at)
                    )
                )
                .scalars()
                .all()
            )
            now = datetime.now(UTC)

            def _out(r: SdxRoleAssignment, state: str) -> dict[str, Any]:
                return {
                    "id": r.id,
                    "agent_id": r.agent_id,
                    "role_key": r.role_key,
                    "role_version": r.role_version,
                    "starts_at": r.starts_at.isoformat(),
                    "ends_at": r.ends_at.isoformat() if r.ends_at else None,
                    "assigned_by_kind": r.assigned_by_kind,
                    "assigned_by_ref": r.assigned_by_ref,
                    "ended_reason": r.ended_reason,
                    "state": state,
                }

            active: list[dict[str, Any]] = []
            pending: list[dict[str, Any]] = []
            for r in rows:
                if r.ends_at is not None and r.ends_at <= now:
                    continue
                state = "active" if r.starts_at <= now else "pending"
                (active if state == "active" else pending).append(_out(r, state))
            # active agents per role (for max-holder display)
            return {"room_id": room_id, "active": active, "pending": pending}

    # --- mutations ----------------------------------------------------------

    async def assign(
        self,
        *,
        room_id: str,
        agent_id: str,
        role_key: str,
        key: str,
        req_hash: str,
    ) -> dict[str, Any] | DomainError:
        """Assign a role to an agent (operator). Takes effect at the next
        forum-session boundary (starts_at = now; the frozen session
        snapshot picks it up on the next session, T-SDX-02)."""
        if not self.enabled():
            return _not_enabled()
        holder: dict[str, Any] = {}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            agent = (await session.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
            if agent is None:
                raise _validation(f"agent not found: {agent_id}")
            definition = (
                await session.execute(
                    select(SdxRoleDefinition).where(
                        SdxRoleDefinition.role_key == role_key, SdxRoleDefinition.version == 1
                    )
                )
            ).scalar_one_or_none()
            if definition is None:
                raise _validation(f"unknown role: {role_key}")

            now = datetime.now(UTC)
            rows = (
                (await session.execute(select(SdxRoleAssignment).where(SdxRoleAssignment.room_id == room.id)))
                .scalars()
                .all()
            )
            raw = [
                {
                    "agent_id": r.agent_id,
                    "role_key": r.role_key,
                    "starts_at": r.starts_at,
                    "ends_at": r.ends_at,
                    "_now": now,
                }
                for r in rows
            ]
            room_roles = active_roles_snapshot(raw)
            check = check_assignment(role_key, room_roles, agent_id)
            if not check.ok:
                raise _validation(f"role assignment rejected: {check.reason}")

            # Close any overlapping ACTIVE assignment for the same
            # (agent, role) (idempotent re-assign = no-op extension).
            for r in rows:
                if r.agent_id == agent_id and r.role_key == role_key and r.ends_at is None:
                    r.ends_at = now
                    r.ended_reason = "reassigned"

            role_def = ROLE_CATALOG_V1[role_key]
            assignment = SdxRoleAssignment(
                room_id=room.id,
                agent_id=agent_id,
                role_key=role_key,
                role_version=1,
                starts_at=now,
                ends_at=None,
                assigned_by_kind="operator",
                assigned_by_ref="operator",
            )
            session.add(assignment)
            await session.flush()
            holder.update(
                {
                    "room_id": room.id,
                    "agent_id": agent_id,
                    "role_key": role_key,
                    "assignment_id": assignment.id,
                    "starts_at": now.isoformat(),
                    "purpose": role_def["purpose"],
                    "accepted": True,
                }
            )

        result = await self._mutations.execute(
            MutationRequest(
                room_id=room_id,
                effect_key=f"sdx.role.assign:{room_id}:{agent_id}:{role_key}:{key}",
                input={"sdx.role.assign": {"room_id": room_id, "agent_id": agent_id, "role_key": role_key}},
                actor_type="operator",
                actor_id="operator",
                event_type="sdx.role.assigned",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    async def end(
        self, *, room_id: str, assignment_id: str, reason: str, key: str, req_hash: str
    ) -> dict[str, Any] | DomainError:
        """End an active role assignment (append + end, never delete)."""
        if not self.enabled():
            return _not_enabled()
        holder: dict[str, Any] = {}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            assignment = (
                await session.execute(
                    select(SdxRoleAssignment).where(
                        SdxRoleAssignment.id == assignment_id,
                        SdxRoleAssignment.room_id == room.id,
                    )
                )
            ).scalar_one_or_none()
            if assignment is None:
                raise _validation(f"role assignment not found: {assignment_id}")
            if assignment.ends_at is not None:
                raise _validation("role assignment already ended")
            now = datetime.now(UTC)
            assignment.ends_at = now
            assignment.ended_reason = reason
            await session.flush()
            holder.update(
                {
                    "room_id": room.id,
                    "assignment_id": assignment.id,
                    "role_key": assignment.role_key,
                    "agent_id": assignment.agent_id,
                    "ends_at": now.isoformat(),
                    "ended_reason": reason,
                    "accepted": True,
                }
            )

        result = await self._mutations.execute(
            MutationRequest(
                room_id=room_id,
                effect_key=f"sdx.role.end:{room_id}:{assignment_id}:{key}",
                input={"sdx.role.end": {"room_id": room_id, "assignment_id": assignment_id}},
                actor_type="operator",
                actor_id="operator",
                event_type="sdx.role.ended",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    # --- role rotation policies (§3.2 / §11.2 / §13; T1.6) -------------------

    @staticmethod
    def _policy_out(p: Any) -> dict[str, Any]:
        return {
            "id": str(p.id),
            "room_id": str(p.room_id),
            "role_key": p.role_key,
            "version": p.version,
            "rule": p.rule,
            "approved_by_operator_at": p.approved_by_operator_at,
            "created_at": p.created_at,
        }

    async def list_rotation_policies(self, request: Request, room_id: str) -> dict[str, Any]:
        """§13 GET /rooms/{id}/role-rotation-policies: approved policy versions
        for the room (newest per role first)."""
        async with session_scope(request.app.state.session_factory) as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                from agora.core.errors import ErrorCode

                raise DomainError(ErrorCode.not_found, f"room not found: {room_id}")
            rows = (
                (
                    await session.execute(
                        select(SdxRoleRotationPolicy)
                        .where(SdxRoleRotationPolicy.room_id == room_id)
                        .order_by(SdxRoleRotationPolicy.role_key, SdxRoleRotationPolicy.version.desc())
                    )
                )
                .scalars()
                .all()
            )
            return {"room_id": str(room.id), "policies": [self._policy_out(p) for p in rows]}

    async def approve_rotation_policy(
        self,
        *,
        room_id: str,
        role_key: str,
        rule: dict[str, Any],
        key: str,
        req_hash: str,
    ) -> dict[str, Any] | DomainError:
        """§11.2: operator approves a NEW version of a role rotation policy.
        Versions are append-only; the newest approved version governs rotation
        at session boundaries. The rule is the operator's (validated keys:
        the built-in dissenter/steward selectors plus their parameters)."""
        if not self.enabled():
            return _not_enabled()
        if role_key not in ROLE_CATALOG_V1:
            return _denied(ErrorCode.validation_error, f"unknown role_key {role_key!r}")
        allowed_rule_keys = {"selector", "seed", "tiebreak"}
        if not isinstance(rule, dict) or set(rule) - allowed_rule_keys:
            return _denied(
                ErrorCode.validation_error,
                f"rotation rule keys must be a subset of {sorted(allowed_rule_keys)}",
                details={"rule": rule},
            )
        if "selector" in rule and rule["selector"] not in ("least_represented_family", "default"):
            return _denied(ErrorCode.validation_error, "unknown rotation selector")
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            from datetime import UTC, datetime

            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _denied(ErrorCode.not_found, "room not found", details={"room_id": room_id})
            latest = (
                await session.execute(
                    select(SdxRoleRotationPolicy.version)
                    .where(
                        SdxRoleRotationPolicy.room_id == room_id,
                        SdxRoleRotationPolicy.role_key == role_key,
                    )
                    .order_by(SdxRoleRotationPolicy.version.desc())
                    .limit(1)
                )
            ).scalar_one_or_none() or 0
            policy = SdxRoleRotationPolicy(
                room_id=room_id,
                role_key=role_key,
                version=latest + 1,
                rule=rule,
                approved_by_operator_at=datetime.now(UTC),
            )
            session.add(policy)
            await session.flush()
            holder.update(
                {
                    "room_id": room_id,
                    "role_key": role_key,
                    "version": policy.version,
                    "accepted": True,
                }
            )

        result = await self._mutations.execute(
            MutationRequest(
                room_id=room_id,
                effect_key=f"sdx.role.policy:{room_id}:{role_key}:{key}",
                input={
                    "sdx.role.policy": {
                        "room_id": room_id,
                        "role_key": role_key,
                        "rule": rule,
                    }
                },
                actor_type="operator",
                actor_id="operator",
                event_type="sdx.policy.approved",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder
