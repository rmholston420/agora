"""SOC 8.2 — research launch bridge (SOC 1.0 §11.2/§11.3/§11.5, ADR-0061 §15).

Consumes a PENDING ``research_authorizations`` row and, in ONE atomic, replay-safe
transaction spanning TWO rooms, creates the CHILD research/debate room + run +
members + known-forum exposure rows + budget envelope, emits the three correlated
events (``research.launched`` on the origin room, ``room.created``/``run.started``
on the child room), and consumes the authorization — all in one commit.

Design (SOC-8 task packet, decisions 3-4):
- **Dedicated multi-room primitive** (:meth:`MutationService.execute_multi_room`),
  not a plain ``execute`` call: ``execute`` locks ONE room and emits ONE primary
  event at that room's next seq; the launch spans two rooms + three events.
- **Preallocated stable child IDs** (§11.2): the child room/run IDs are
  generated with ``new_id()`` and persisted on the launch row BEFORE any child
  write, so a replay (same effect key + input) recreates the SAME ids — no
  orphaned room on retry. The ids are globally-unique UUIDv7, so the child-room
  row lock taken before ``apply`` is a no-op for a fresh launch.
- **§11.5 machine codes** are module constants (the event payload's
  ``error_code`` is a ``BoundedText``, not an enum). A launch failure is a
  RETURNED ``DomainError`` (uniform surface); the launch row is recorded as
  ``failed`` (a separate committed fact) and the authorization is NOT consumed
  (it stays pending until expiry or revocation).
- **§23**: SOC-8 does not touch the research protocol. The child run is created
  FRAMING with the budget envelope + the operator framing post, mirroring
  ``start_run``; the FRAMING seed is dispatched post-commit (a best-effort
  protocol-runtime effect, NOT part of the atomic launch transaction).

The launch is the ``hybrid`` feature (base spec §1.4 row 143), gated on
``AGORA_SOC_HYBRID_ENABLED`` (SOC-G4). House convention (SOC-7): the fail-closed
mode gate RAISES; every other pre-transaction denial is RETURNED.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core import social as soc
from agora.core.budgets import derive_deadlines
from agora.core.errors import DomainError, ErrorCode, not_found
from agora.core.ids import new_id
from agora.db.models import (
    Agent,
    Post,
    PostKind,
    ProtocolRole,
    ResearchAuthorization,
    ResearchLaunch,
    ResearchLaunchExposure,
    Room,
    RoomMember,
    RoomMode,
    RoomStatus,
    Run,
    RunMember,
    RunState,
    SystemState,
    Visibility,
)
from agora.services.composition import MemberSpec, framing_actor, validate_composition
from agora.services.mutations import (
    SYSTEM_STATE_ID,
    CorrelatedEvent,
    MultiRoomRequest,
    MutationService,
)
from agora.settings import AgoraSettings

#: §11.5: stable machine codes for launch failure (the event's ``error_code``).
COMPOSITION_INVALID = "composition_invalid"
MODE_NOT_ENABLED = "mode_not_enabled"
KILL_IN_PROGRESS = "kill_in_progress"
CHILD_ROOM_COLLISION = "child_room_collision"
AUTHORIZATION_TERMINAL = "authorization_terminal"
AUTHORIZATION_NOT_FOUND = "authorization_not_found"
AUTHORIZATION_EXPIRED = "authorization_expired"

#: The operator actor identity for launch effects.
OPERATOR_ACTOR = "operator"

#: §14.3 default phase caps (activations per unit) — the child run's snapshot.
_DEFAULT_PHASE_CAPS: dict[str, int] = {
    "framing": 2,
    "independent": 3,
    "cross_exam": 2,
    "followup": 2,
    "synthesis": 2,
}


@dataclass
class LaunchResult:
    """Outcome of a launch (assertable in tests)."""

    launch_id: str
    authorization_id: str
    child_room_id: str
    child_run_id: str
    replayed: bool = False


@dataclass
class LaunchFailure:
    """A §11.5 launch failure (the authorization is NOT consumed)."""

    launch_id: str
    authorization_id: str
    error_code: str


def _role(name: str) -> ProtocolRole:
    """Map a payload role string to its ``ProtocolRole`` (raise on unknown)."""
    try:
        return ProtocolRole(name)
    except ValueError:
        from agora.api.schemas import normalize_role

        try:
            return normalize_role(name)
        except ValueError as exc:
            raise _launch_failure(COMPOSITION_INVALID) from exc


class ResearchLaunchService:
    """SOC 11.2 cross-room atomic launch (consume authorization -> child room)."""

    def __init__(self, session_factory: Any, settings: AgoraSettings) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._mutation = MutationService(session_factory)

    def mode_enabled(self) -> bool:
        return soc.hybrid_mode_enabled(soc_hybrid_enabled=self._settings.AGORA_SOC_HYBRID_ENABLED)

    def _mode_not_enabled(self) -> DomainError:
        return DomainError(
            ErrorCode.mode_not_enabled,
            "the hybrid launch bridge is Deferred until SOC-G4 (enable AGORA_SOC_HYBRID_ENABLED)",
        )

    # --- the launch -----------------------------------------------------------

    async def launch(
        self,
        *,
        authorization_id: str,
        operator_actor: str = OPERATOR_ACTOR,
    ) -> LaunchResult | DomainError:
        """§11.2: consume a PENDING authorization into a child room + run in one
        atomic two-room transaction. Returns ``LaunchResult`` on success/replay
        or a ``DomainError`` (a §11.5 machine code on a launch failure)."""
        if not self.mode_enabled():
            raise self._mode_not_enabled()
        # Pre-read (read-only): the authorization is IMMUTABLE once pending (its
        # launch_payload is the exact frozen payload), so the event payloads +
        # input can be built from it before the transaction. ``apply`` re-locks
        # and re-validates authoritatively (state / expiry / hold / composition).
        pre = await self._pre_read_authorization(authorization_id)
        if isinstance(pre, DomainError):
            return pre
        payload: dict[str, Any] = dict(pre["launch_payload"])
        origin_room_id: str = pre["room_id"]
        auth_sha: str = pre["payload_sha256"]

        child_room_id = new_id()
        child_run_id = new_id()
        launch_id = new_id()
        child_mode_str = str(payload.get("child_mode") or "research")
        child_title = str(payload.get("child_title") or f"launch:{child_room_id[:8]}")
        brief = str(payload.get("brief") or "")
        agent_count = len(payload.get("members") or [])

        async def apply(session: AsyncSession) -> None:
            # 1. authorization: PENDING + unexpired + unconsumed (authoritative
            #    under lock). The partial unique (one non-terminal launch per
            #    authorization) is the concurrency authority; this is the
            #    readable surface.
            auth = (
                await session.execute(
                    select(ResearchAuthorization)
                    .where(ResearchAuthorization.id == authorization_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if auth is None:
                raise not_found("research_authorization")
            if auth.state != "pending":
                raise _launch_failure(AUTHORIZATION_TERMINAL)
            now = datetime.now(UTC)
            if auth.expires_at is not None and soc.authorization_expired(expires_at=auth.expires_at, now=now):
                raise _launch_failure(AUTHORIZATION_EXPIRED)
            # 2. child room mode gate: a child can only be research/debate.
            child_mode_str = str(auth.launch_payload.get("child_mode"))
            if child_mode_str not in ("research", "debate"):
                raise _launch_failure(COMPOSITION_INVALID)
            child_mode = RoomMode(child_mode_str)
            # 3. global scheduling hold (the launch creates a new run) — system
            #    state was locked first in canonical order, so this read is
            #    fence-consistent with the kill that set the hold.
            system = (
                await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
            ).scalar_one()
            if system.scheduling_hold:
                raise _launch_failure(KILL_IN_PROGRESS)
            # 4. resolve members + validate composition BEFORE any child write.
            members_spec = auth.launch_payload.get("members") or []
            if not (isinstance(members_spec, list) and 3 <= len(members_spec) <= 6):
                raise _launch_failure(COMPOSITION_INVALID)
            specs: list[MemberSpec] = []
            agent_rows: dict[str, Agent] = {}
            for m in members_spec:
                if not isinstance(m, dict) or not m.get("agent_id"):
                    raise _launch_failure(COMPOSITION_INVALID)
                agent = agent_rows.get(m["agent_id"])
                if agent is None:
                    agent = (
                        await session.execute(
                            select(Agent).where(Agent.id == m["agent_id"]).with_for_update()
                        )
                    ).scalar_one_or_none()
                    if agent is None or not agent.enabled:
                        raise _launch_failure(COMPOSITION_INVALID)
                    agent_rows[m["agent_id"]] = agent
                try:
                    specs.append(MemberSpec(agent_id=agent.id, role=_role(m["role"])))
                except DomainError:
                    raise _launch_failure(COMPOSITION_INVALID) from None
            issues = validate_composition(child_mode, specs)
            if issues:
                raise _launch_failure(COMPOSITION_INVALID)
            # 5. PREALLOCATE the stable child ids on the launch row BEFORE any
            #    child write (the launch row is the durable record + replay
            #    anchor). Only the *_preallocated (non-FK) columns are set now:
            #    the child_room_id / child_run_id FK columns are bound in step
            #    10, AFTER the child room/run rows exist. status requested ->
            #    launched at commit.
            launch = ResearchLaunch(
                id=launch_id,
                authorization_id=authorization_id,
                origin_room_id=origin_room_id,
                origin_proposal_id=auth.proposal_id,
                child_room_id_preallocated=child_room_id,
                child_run_id_preallocated=child_run_id,
                status="requested",
                payload_sha256=auth.payload_sha256,
                errors={},
            )
            session.add(launch)
            await session.flush()
            # 6. child room + members.
            room = Room(
                id=child_room_id,
                title=child_title,
                topic=brief,
                mode=child_mode,
                status=RoomStatus.idle,
                last_seq=0,
            )
            session.add(room)
            await session.flush()
            for sp in specs:
                session.add(RoomMember(room_id=child_room_id, agent_id=sp.agent_id, protocol_role=sp.role))
            await session.flush()
            # 7. child run + members + budget envelope + deadlines (§11.6).
            framing_actor_name = framing_actor(child_mode, specs)
            budget = auth.launch_payload.get("budget") or {}
            research_deadline, hard_deadline = derive_deadlines(budget)
            run = Run(
                id=child_run_id,
                room_id=child_room_id,
                state=RunState.active,
                phase="FRAMING",
                phase_generation=1,
                round=0,
                config_snapshot={
                    "mode": child_mode.value,
                    "framing_actor": framing_actor_name,
                    "members": [{"agent_id": sp.agent_id, "role": sp.role.value} for sp in specs],
                    "budget": budget,
                    "phase_caps": dict(_DEFAULT_PHASE_CAPS),
                    "auto_phase_exit": False,
                    "composition_issues": [],
                    "launch_id": launch_id,
                    "publication_policy": auth.launch_payload.get("publication_policy"),
                },
                budget=budget,
                started_at=now,
            )
            run.research_deadline = research_deadline
            run.hard_deadline = hard_deadline
            session.add(run)
            await session.flush()
            for sp in specs:
                agent = agent_rows[sp.agent_id]
                session.add(
                    RunMember(
                        run_id=child_run_id,
                        agent_id=sp.agent_id,
                        frozen_role=sp.role,
                        instruction_version_id=agent.current_instruction_version,
                        profile_version_id=agent.current_profile_version,
                        tool_permissions=auth.launch_payload.get("grants") or {},
                    )
                )
            # 8. §11.3 known-forum exposure per (launch, agent): the agent
            #    enters the child known to the origin room + snapshot.
            brief_sha = soc.canonical_payload_sha256({"brief": brief}) if brief else None
            snapshot_seq = int(auth.launch_payload.get("origin_snapshot_seq", 0))
            for sp in specs:
                session.add(
                    ResearchLaunchExposure(
                        id=new_id(),
                        launch_id=launch_id,
                        agent_id=sp.agent_id,
                        known_exposures=[f"room:{origin_room_id}@seq{snapshot_seq}"],
                        summary=f"Launched into {child_mode.value} child from room {origin_room_id}.",
                        unknown=False,
                        brief_sha256=brief_sha,
                    )
                )
            await session.flush()
            # 9. operator framing post (the brief) — the child's FRAMING exit
            #    trigger, mirroring start_run's frame-accepted path.
            session.add(
                Post(
                    id=new_id(),
                    room_id=child_room_id,
                    run_id=child_run_id,
                    author="operator",
                    kind=PostKind.framing,
                    body=brief,
                    visibility=Visibility.room,
                )
            )
            await session.flush()
            # 10. activate the child room + CONSUME the authorization. The child
            #    room/run now exist (steps 6/7), so the launch row's FK columns
            #    can be bound to the preallocated ids (same txn, already flushed).
            room.status = RoomStatus.running
            room.active_run_id = child_run_id
            auth.state = "consumed"
            auth.consumed_launch_id = launch_id
            launch.child_room_id = child_room_id
            launch.child_run_id = child_run_id
            launch.status = "launched"
            await session.flush()

        req = MultiRoomRequest(
            room_ids=(origin_room_id, child_room_id),
            effect_key=f"cmd:operator:research.launch:{authorization_id}",
            input={"launch": authorization_id, "sha": auth_sha},
            actor_type="operator",
            actor_id=operator_actor,
            events=(
                CorrelatedEvent(
                    room_id=origin_room_id,
                    event_type="research.launched",
                    payload={
                        "launch_id": launch_id,
                        "authorization_id": authorization_id,
                        "child_room_id": child_room_id,
                        "child_run_id": child_run_id,
                        "payload_sha256": auth_sha,
                    },
                ),
                CorrelatedEvent(
                    room_id=child_room_id,
                    event_type="room.created",
                    payload={"title": child_title, "mode": child_mode_str},
                ),
                CorrelatedEvent(
                    room_id=child_room_id,
                    event_type="run.started",
                    run_id=child_run_id,
                    payload={
                        "run_id": child_run_id,
                        "phase": "FRAMING",
                        "phase_generation": 1,
                        "round": 0,
                        "agent_count": max(agent_count, 1),
                    },
                ),
            ),
            result={
                "launch_id": launch_id,
                "authorization_id": authorization_id,
                "child_room_id": child_room_id,
                "child_run_id": child_run_id,
            },
            apply=apply,
        )
        try:
            result = await self._mutation.execute_multi_room(req)
        except DomainError as exc:
            # A §11.5 launch failure (or a pre-transaction denial): record the
            # failed launch as a SEPARATE committed fact; the authorization
            # stays pending (the multi-room txn rolled back).
            await self._record_failure(authorization_id, exc, origin_room_id)
            return exc
        if isinstance(result, DomainError):
            return result
        # Post-commit: seed the child's FRAMING (a best-effort protocol-runtime
        # effect, NOT part of the atomic launch). The run row already carries
        # phase=FRAMING; the seed creates the framing assignment + wake.
        # The Durable receipt result carries the authoritative ids — the original
        # ones on a replay (where the freshly-generated new_id() values above are
        # discarded), the freshly-created ones on a first launch.
        stored = result.result or {}
        child_room = str(stored["child_room_id"])
        child_run = str(stored["child_run_id"])
        await self._seed_child_framing(child_room, child_run)
        return LaunchResult(
            launch_id=str(stored["launch_id"]),
            authorization_id=str(stored["authorization_id"]),
            child_room_id=child_room,
            child_run_id=child_run,
            replayed=result.replayed,
        )

    # --- helpers --------------------------------------------------------------

    async def _pre_read_authorization(self, authorization_id: str) -> dict[str, Any] | DomainError:
        async with self._session_factory() as session:
            auth = (
                await session.execute(
                    select(ResearchAuthorization).where(ResearchAuthorization.id == authorization_id)
                )
            ).scalar_one_or_none()
        if auth is None:
            return not_found("research_authorization")
        return {
            "room_id": auth.room_id,
            "launch_payload": auth.launch_payload or {},
            "payload_sha256": auth.payload_sha256,
        }

    async def _record_failure(self, authorization_id: str, exc: DomainError, origin_room_id: str) -> None:
        """§11.5: record a failed launch + emit ``research.launch_failed`` on the
        origin room (a separate committed fact; the authorization is NOT
        consumed — it stays pending until expiry or revocation)."""
        code = _failure_code(exc)
        if code == AUTHORIZATION_NOT_FOUND:
            # No durable origin to emit on (pre-read denial) — nothing to record.
            return
        failed_launch_id = new_id()
        detail = str(exc)

        async def apply(session: AsyncSession) -> None:
            session.add(
                ResearchLaunch(
                    id=failed_launch_id,
                    authorization_id=authorization_id,
                    origin_room_id=origin_room_id,
                    status="failed",
                    payload_sha256="",
                    errors={"error_code": code, "detail": detail},
                )
            )
            await session.flush()

        req = MultiRoomRequest(
            room_ids=(origin_room_id,),
            effect_key=f"cmd:operator:research.launch_failed:{authorization_id}:{code}",
            input={"launch_failed": authorization_id, "code": code},
            actor_type="operator",
            actor_id=OPERATOR_ACTOR,
            events=(
                CorrelatedEvent(
                    room_id=origin_room_id,
                    event_type="research.launch_failed",
                    payload={
                        "launch_id": failed_launch_id,
                        "authorization_id": authorization_id,
                        "error_code": code,
                    },
                ),
            ),
            result={
                "launch_id": failed_launch_id,
                "authorization_id": authorization_id,
                "code": code,
            },
            apply=apply,
        )
        try:
            await self._mutation.execute_multi_room(req)
        except BaseException:
            # Best-effort durable failure record: the denial already returned to
            # the caller; a record failure must not mask it.
            raise

    async def _seed_child_framing(self, child_room_id: str, child_run_id: str) -> None:
        """Post-commit protocol-runtime seeding (mirrors ``start_run``): seed the
        child's FRAMING, and because the launch created an operator framing post,
        dispatch the frame-accepted transition (FRAMING -> INDEPENDENT) so the
        child's investigator entry is seeded and the scheduler consumes it.
        BOTH are best-effort: the atomic launch already committed, so a seed or
        transition failure must not fail the launch (the frame-accepted driver
        is the authoritative production caller for the transition)."""
        try:
            from agora.services.protocol import ProtocolCoordinator

            coordinator = ProtocolCoordinator(self._session_factory)
            await coordinator.dispatch_run_start(room_id=child_room_id, run_id=child_run_id)
            from agora.protocol.transitions import TransitionReason

            await coordinator.transition(
                room_id=child_room_id, run_id=child_run_id, reason=TransitionReason.frame_accepted
            )
        except BaseException:
            return

    # --- reads -----------------------------------------------------------------

    async def get_launch(self, *, launch_id: str) -> dict[str, Any] | None:
        async with self._session_factory() as session:
            row = (
                await session.execute(select(ResearchLaunch).where(ResearchLaunch.id == launch_id))
            ).scalar_one_or_none()
        if row is None:
            return None
        return {
            "id": row.id,
            "authorization_id": row.authorization_id,
            "origin_room_id": row.origin_room_id,
            "child_room_id": row.child_room_id,
            "child_run_id": row.child_run_id,
            "status": row.status,
            "payload_sha256": row.payload_sha256,
            "errors": row.errors or {},
        }

    async def launches_for_authorization(self, *, authorization_id: str) -> list[dict[str, Any]]:
        async with self._session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(ResearchLaunch).where(ResearchLaunch.authorization_id == authorization_id)
                    )
                )
                .scalars()
                .all()
            )
        return [
            {
                "id": r.id,
                "status": r.status,
                "child_room_id": r.child_room_id,
                "child_run_id": r.child_run_id,
                "errors": r.errors or {},
            }
            for r in rows
        ]


# --- module helpers --------------------------------------------------------------


def _launch_failure(code: str) -> DomainError:
    """A §11.5 launch-failure denial (raised inside the apply closure; the
    caller's ``except DomainError`` normalizes it to a returned surface + the
    durable failure record)."""
    return DomainError(
        ErrorCode.validation_error, f"research launch failed: {code}", details={"error_code": code}
    )


def _failure_code(exc: DomainError) -> str:
    """The stable §11.5 machine code for a launch denial."""
    details = exc.details or {}
    code = details.get("error_code")
    if isinstance(code, str) and code:
        return code
    if exc.code is ErrorCode.not_found:
        return AUTHORIZATION_NOT_FOUND
    if exc.code is ErrorCode.mode_not_enabled:
        return MODE_NOT_ENABLED
    return COMPOSITION_INVALID
