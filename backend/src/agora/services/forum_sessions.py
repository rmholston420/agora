"""SOC 3.1–3.3 — bounded FORUM session lifecycle (ADR-0061, Option A).

A "session" is a ``Run(kind=forum_session)`` row (no separate session table).
The lifecycle is ``FORUM -> FORUM_CLOSING -> DONE``:

* ``FORUM`` is the only agent-dispatchable phase;
* ``FORUM_CLOSING`` is SYSTEM-ONLY — it MUST NOT dispatch models (SOC 3.1),
  so the whole close path (summary -> finalize) commits from already-committed
  records with **zero model calls**;
* a completed session lands ``runs.state=completed, phase=DONE`` with a
  deterministic ``forum_session_summaries`` row (NOT a ``synthesis_artifact``).

Authority: ADR-0061 D8 (Option A, operator-approved at SOC-G0 2026-11-25).
ADR-0039's unbounded ``OPEN_FORUM`` phase is retired — it is never produced
here. The ``open_forum`` ROOM MODE stays Deferred until SOC-G2
(``AGORA_SOC_FORUM_ENABLED``, base spec row 142); this service is the
mechanism SOC-G2 enables. Research/debate runs are never touched: every
method here requires ``run.kind == forum_session`` (or the ``open_forum`` room
mode for creation).

House pattern: every domain change flows through
:class:`agora.services.mutations.MutationService` as one logical effect
(locks -> receipt -> validation -> apply -> event -> receipt) — there is no
other write path. Stable §7.2 effect keys make retries idempotent.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core import social as soc
from agora.core.budgets import derive_deadlines
from agora.core.errors import DomainError, ErrorCode, not_found
from agora.db.models import (
    Activation,
    Agent,
    ContextBundle,
    ForumSessionSummary,
    ModelCall,
    Post,
    Proposal,
    Room,
    RoomMember,
    RoomMode,
    RoomStatus,
    Run,
    RunMember,
    RunState,
    SdxModelLineage,
    SdxRoleAssignment,
    Thread,
    WakeItem,
    WakeState,
)
from agora.services.budgets import active_wall, sync_pause_state
from agora.services.mutations import MutationRequest, MutationResult, MutationService
from agora.settings import AgoraSettings
from agora.social.roles import DUTY_INSTRUCTIONS_V1, instruction_hash

#: SOC 3.1: forum phases (strings mirror ``soc.ForumPhase``).
FORUM_PHASE = soc.ForumPhase.FORUM.value
FORUM_CLOSING_PHASE = soc.ForumPhase.FORUM_CLOSING.value
DONE_PHASE = soc.ForumPhase.DONE.value

#: SOC 3.2: the run kind for bounded sessions (``runs.kind``).
FORUM_SESSION_KIND = soc.RunKind.FORUM_SESSION.value

#: §3.3 hold reasons used here (subset of ``soc.RENEWAL_HOLD_REASONS``).
HOLD_FAILURE = "failure"

#: SOC 3.1: members are FROZEN per session. 1-32 enabled agents (spec §3.1).
FORUM_MEMBERS_MIN = 1
FORUM_MEMBERS_MAX = 32

#: Coordinator actor for system-only forum effects (matches protocol.py).
COORDINATOR_ACTOR = "protocol-coordinator"


def _validation(message: str, details: dict[str, Any] | None = None) -> DomainError:
    return DomainError(ErrorCode.validation_error, message, details=details)


def mode_not_enabled_error() -> DomainError:
    """SOC / base spec row 142: the Deferred mode gate, explicit (422)."""
    return DomainError(
        ErrorCode.mode_not_enabled,
        "the open_forum mode is Deferred until SOC-G2 (enable AGORA_SOC_FORUM_ENABLED)",
    )


@dataclass
class SessionCloseResult:
    """Outcome of one bounded-session close (assertable in tests)."""

    run_id: str
    reason: str
    summary_id: str
    state: str
    phase: str
    model_call_count: int


class ForumSessionService:
    """Bounded FORUM session lifecycle (SOC 3.1–3.2). DB-bound, one per app."""

    def __init__(self, session_factory: Any, settings: AgoraSettings) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._svc = MutationService(session_factory)

    # --- shared helpers --------------------------------------------------------

    def mode_enabled(self) -> bool:
        return soc.forum_mode_enabled(soc_forum_enabled=self._settings.AGORA_SOC_FORUM_ENABLED)

    @staticmethod
    def _policy_snapshot(room: Room) -> dict[str, Any]:
        """SOC 3.2: the session freezes the CURRENT policy. SOC-3 creates no
        operator policy versions yet (SOC-10), so the frozen snapshot is the
        §4.1 default table; the row carries the ``forum_policy_versions`` /
        charter references when one exists (null in SOC-3)."""
        return {
            "source": "defaults" if room.current_policy_version_id is None else "policy_version",
            "policy_version_id": room.current_policy_version_id,
            "charter_version_id": room.current_charter_version_id,
            "policy": soc.default_policy(),
        }

    @staticmethod
    def _session_budget(policy: dict[str, Any]) -> dict[str, Any]:
        """SOC 4.1 session ceilings -> the frozen run budget. The session wall
        budget counts ACTIVE time (§11.6 pause-aware)."""
        return {
            "max_wall_seconds": int(policy.get("session_max_wall_seconds", 3600)),
            "max_tokens": int(policy.get("session_max_tokens", 50000)),
            "max_activations": int(policy.get("session_max_activations", 12)),
        }

    @staticmethod
    async def _sdx_snapshot(
        session: AsyncSession, *, room_id: str, member_agent_ids: list[str], enabled: bool
    ) -> dict[str, Any]:
        """SDX §10.2 / ADR-SDX-001: freeze roles + lineage fingerprints into the
        session snapshot. The controller checks role membership from THIS frozen
        set (never from live rows), so an assignment that lands mid-session
        applies at the next boundary — the snapshot is the boundary.

        ``enabled=False`` returns an empty marker and reads nothing (the
        SDX-off path stays byte-identical to SRC-1.0)."""
        if not enabled:
            return {"enabled": False, "roles": {}, "lineages": {}}
        assignments = (
            (
                await session.execute(
                    select(SdxRoleAssignment).where(
                        SdxRoleAssignment.room_id == room_id,
                        SdxRoleAssignment.starts_at.is_not(None),
                        (SdxRoleAssignment.ends_at.is_(None))
                        | (SdxRoleAssignment.ends_at > datetime.now(UTC)),
                    )
                )
            )
            .scalars()
            .all()
        )
        roles: dict[str, list[dict[str, Any]]] = {}
        for a in assignments:
            body = DUTY_INSTRUCTIONS_V1.get(a.role_key)
            roles.setdefault(a.agent_id, []).append(
                {
                    "role_key": a.role_key,
                    "role_version": a.role_version,
                    "assignment_id": str(a.id),
                    "assigned_by": f"{a.assigned_by_kind}:{a.assigned_by_ref or ''}",
                    # Freeze the v1 duty-instruction body + hash so the context
                    # builder renders the FROZEN trusted section (ADR-0066 D3:
                    # membership + instructions come from the snapshot, never
                    # from live rows). member/newcomer carry no duty body.
                    "instruction": body,
                    "instruction_hash": instruction_hash(body) if body else None,
                }
            )
        lineages: dict[str, str] = {}
        if member_agent_ids:
            agent_rows = (
                (await session.execute(select(Agent).where(Agent.id.in_(member_agent_ids)))).scalars().all()
            )
            profile_version_ids = [a.current_profile_version for a in agent_rows]
            profile_version_ids = [v for v in profile_version_ids if v is not None]
            if profile_version_ids:
                lin_rows = (
                    (
                        await session.execute(
                            select(SdxModelLineage).where(
                                SdxModelLineage.profile_version_id.in_(profile_version_ids)
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                version_by_agent = {str(a.id): a.current_profile_version for a in agent_rows}
                lineage_by_version = {str(ln.profile_version_id): ln for ln in lin_rows}
                for agent_id, pvid in version_by_agent.items():
                    lin = lineage_by_version.get(str(pvid))
                    if lin is not None:
                        lineages[agent_id] = lin.fingerprint
        return {"enabled": True, "roles": roles, "lineages": lineages}

    @staticmethod
    async def _counts(session: AsyncSession, run_id: str) -> dict[str, int]:
        """Committed-record counts for the deterministic summary (SOC 3.2).

        Threads carry the origin-session ``run_id``; a proposal links to its
        session through its origin thread (SOC 5.3 has no direct session FK on
        proposals). Model calls link through the context bundle's activation
        (bundles are per-activation). Everything here is a read of COMMITTED
        rows — no model output."""
        thread_ids = list((await session.execute(select(Thread.id).where(Thread.run_id == run_id))).scalars())
        post_rows = (
            await session.execute(
                select(Post.id).where((Post.run_id == run_id) | (Post.origin_session_run_id == run_id))
            )
        ).all()
        posts = len({r[0] for r in post_rows})
        if thread_ids:
            proposals = (
                await session.execute(
                    select(func.count())
                    .select_from(Proposal)
                    .where(Proposal.origin_thread_id.in_(thread_ids))
                )
            ).scalar_one()
        else:
            proposals = 0
        activations = (
            await session.execute(
                select(func.count()).select_from(Activation).where(Activation.run_id == run_id)
            )
        ).scalar_one()
        members = (
            await session.execute(
                select(func.count()).select_from(RunMember).where(RunMember.run_id == run_id)
            )
        ).scalar_one()
        calls = (
            await session.execute(
                select(ModelCall.usage)
                .select_from(ModelCall)
                .join(ContextBundle, ModelCall.context_bundle_id == ContextBundle.id)
                .join(Activation, ContextBundle.activation_id == Activation.id)
                .where(Activation.run_id == run_id)
            )
        ).all()
        tokens_in = 0
        tokens_out = 0
        for (usage,) in calls:
            u = usage or {}
            tokens_in += int(u.get("prompt_tokens") or 0)
            tokens_out += int(u.get("completion_tokens") or 0)
        return {
            "member_count": int(members),
            "thread_count": len(thread_ids),
            "post_count": posts,
            "proposal_count": int(proposals),
            "activation_count": int(activations),
            "model_call_count": len(calls),
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
        }

    async def _run_effect(self, req: MutationRequest) -> MutationResult | DomainError:
        """Normalize both failure surfaces to a RETURNED DomainError (house
        pattern from :class:`agora.services.protocol.ProtocolCoordinator`)."""
        try:
            return await self._svc.execute(req)
        except DomainError as exc:
            return exc

    @staticmethod
    async def _nonterminal_session(session: AsyncSession, room_id: str) -> Run | None:
        rows = (
            await session.execute(
                select(Run).where(
                    Run.room_id == room_id,
                    Run.kind == FORUM_SESSION_KIND,
                    Run.state.in_([RunState.active, RunState.awaiting_operator]),
                )
            )
        ).scalars()
        return next(iter(rows), None)

    # --- create (SOC 3.1) ------------------------------------------------------

    async def create_session(self, *, room_id: str) -> dict[str, Any] | DomainError:
        """Create a bounded FORUM session: freeze members (1-32, no mandatory
        roles) + the current policy/charter + ``default_policy()`` snapshot;
        create ``Run(kind=forum_session, phase=FORUM)``; room -> running with
        ``active_run_id`` / ``last_session_run_id``. Fails when a nonterminal
        session already exists or the mode gate is closed.

        SOC-3 creates sessions only through an operator command (SOC-5 wires
        demand-driven ``auto_renew`` creation on top of this method)."""
        if not self.mode_enabled():
            raise mode_not_enabled_error()

        holder: dict[str, Any] = {"run_id": "", "member_count": 0}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            if room.mode is not RoomMode.open_forum:
                raise _validation(f"create_session requires an open_forum room (room is {room.mode.value})")
            existing = await self._nonterminal_session(session, room_id)
            if existing is not None:
                raise _validation(
                    "a nonterminal forum session already exists",
                    details={"existing_run_id": existing.id},
                )
            members = list(
                (await session.execute(select(RoomMember).where(RoomMember.room_id == room_id))).scalars()
            )
            if not FORUM_MEMBERS_MIN <= len(members) <= FORUM_MEMBERS_MAX:
                raise _validation(
                    f"open_forum sessions require {FORUM_MEMBERS_MIN}-{FORUM_MEMBERS_MAX} members "
                    f"(got {len(members)})",
                    details={"member_count": len(members)},
                )
            agent_rows = (
                await session.execute(select(Agent).where(Agent.id.in_([m.agent_id for m in members])))
            ).scalars()
            agents = {a.id: a for a in agent_rows}
            if len(agents) != len(members):
                raise _validation("one or more forum members do not reference a known agent")
            snapshot = self._policy_snapshot(room)
            # SDX S1 (T1.4): freeze roles + lineage fingerprints at the
            # session boundary (ADR-SDX-001). SDX-off: empty marker, no reads.
            snapshot["sdx"] = await self._sdx_snapshot(
                session,
                room_id=room_id,
                member_agent_ids=[m.agent_id for m in members],
                enabled=self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS,
            )
            policy = snapshot["policy"]
            budget = self._session_budget(policy)
            run = Run(
                room_id=room_id,
                state=RunState.active,
                phase=FORUM_PHASE,
                kind=FORUM_SESSION_KIND,
                config_snapshot={
                    "mode": room.mode.value,
                    "kind": FORUM_SESSION_KIND,
                    "members": [
                        {
                            "agent_id": m.agent_id,
                            "role": m.protocol_role.value,
                            "stance": m.initial_stance,
                        }
                        for m in members
                    ],
                    "budget": budget,
                    "auto_phase_exit": False,  # forum: no research phase-exit chain
                    "composition_issues": [],
                },
                budget=budget,
                started_at=datetime.now(UTC),
                forum_policy_snapshot=snapshot,
            )
            research_deadline, hard_deadline = derive_deadlines(budget)
            run.research_deadline = research_deadline
            run.hard_deadline = hard_deadline
            session.add(run)
            await session.flush()
            for m in members:
                agent = agents[m.agent_id]
                participation = {
                    "role": soc.ForumRole.PARTICIPANT.value,
                    "permissions": sorted(f.value for f in soc.PARTICIPANT_DEFAULT_PERMISSIONS),
                }
                session.add(
                    RunMember(
                        run_id=run.id,
                        agent_id=m.agent_id,
                        frozen_role=m.protocol_role,
                        instruction_version_id=agent.current_instruction_version,
                        profile_version_id=agent.current_profile_version,
                        tool_permissions={},
                        stance=m.initial_stance,
                        forum_participation=participation,
                    )
                )
            room.status = RoomStatus.running
            room.active_run_id = run.id
            room.last_session_run_id = run.id
            holder["run_id"] = run.id
            holder["member_count"] = len(members)
            await session.flush()

        payload: dict[str, Any] = {"run_id": holder["run_id"], "member_count": 0}

        async def apply_with_payload(session: AsyncSession) -> None:
            await apply(session)
            # The receipt stores THIS dict as the result (house rule), so the
            # created run id must be in it before commit (replay recovery).
            payload["run_id"] = holder["run_id"]
            payload["member_count"] = holder["member_count"]

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"forum:{room_id}:session:create",
                input={"create_session": {"room_id": room_id}},
                actor_type="operator",
                actor_id="operator",
                event_type="forum.session_started",
                payload=payload,
                apply=apply_with_payload,
            )
        )
        if isinstance(result, DomainError):
            return result
        return {
            # ADR-0043 shape: on an idempotent REPLAY ``apply`` did not run, so
            # ``payload`` (the closure-local) may hold the pre-apply placeholder
            # — the authoritative run id is the SAVED receipt result.
            "run_id": (result.result or payload)["run_id"],
            "phase": FORUM_PHASE,
            "member_count": (result.result or payload)["member_count"],
            "accepted": True,
        }

    # --- close (SOC 3.1/3.2) ---------------------------------------------------

    @staticmethod
    async def _commit_close(
        session: AsyncSession, run: Run, room: Room, reason: str
    ) -> tuple[ForumSessionSummary, int, float | None]:
        """The SOC 3.2 close WORK inside an open transaction (steps 1-5):
        fence -> FORUM_CLOSING -> deterministic summary -> finalize.

        Shared by :meth:`close_session` (standalone effect) and the §3.3
        control applies (stop/archive — which run inside the COMMAND effect's
        own transaction and therefore must NOT nest another MutationService
        effect). Requires the caller to hold the room row lock. Returns
        (summary, model_call_count, duration)."""
        if run.state not in (RunState.active, RunState.awaiting_operator):
            raise _validation(f"session is already terminal (state={run.state.value})")
        if run.phase not in (FORUM_PHASE, FORUM_CLOSING_PHASE):
            raise _validation(f"session is not in a closable phase (phase={run.phase!r})")
        # Step 1: lock + fence. The epoch bump fences in-flight activations
        # (INV-6 commit gate); pending/claimed wakes are dropped so no
        # further forum dispatch can start after this commits.
        room.control_epoch += 1
        wakes = (
            (
                await session.execute(
                    select(WakeItem).where(
                        WakeItem.run_id == run.id,
                        WakeItem.state.in_([WakeState.pending, WakeState.claimed]),
                    )
                )
            )
            .scalars()
            .all()
        )
        for w in wakes:
            w.state = WakeState.dropped
        if room.active_run_id == run.id:
            await sync_pause_state(session, room, paused=False)
        if run.started_at is not None:
            run.wall_elapsed_seconds = active_wall(run)
        # Step 3: the deterministic summary from COMMITTED records.
        counts = await ForumSessionService._counts(session, run.id)
        duration = (
            (datetime.now(UTC) - run.started_at).total_seconds() if run.started_at is not None else None
        )
        summary_payload = soc.forum_summary_payload(
            run_id=run.id, room_id=room.id, reason=reason, **counts, duration_seconds=duration
        )
        existing_summary = (
            await session.execute(select(ForumSessionSummary).where(ForumSessionSummary.run_id == run.id))
        ).scalar_one_or_none()
        if existing_summary is None:
            existing_summary = ForumSessionSummary(
                run_id=run.id,
                committed_seq=room.last_seq,
                payload=summary_payload,
                resource_uncertainty={"uncertain": dict(run.uncertain or {})},
            )
            session.add(existing_summary)
            await session.flush()
        # Step 2 + 4: FORUM_CLOSING (system-only, NO model dispatch) ->
        # finalize to DONE WITHOUT additional model calls.
        run.phase = FORUM_CLOSING_PHASE
        run.phase_generation += 1
        run.state = RunState.completed
        run.phase = DONE_PHASE
        run.stop_reason = reason
        run.ended_at = datetime.now(UTC)
        room.active_run_id = None
        room.last_session_run_id = run.id
        return existing_summary, counts["model_call_count"], duration

    async def close_session(self, *, run_id: str, reason: str) -> SessionCloseResult | DomainError:
        """Close a bounded session deterministically (SOC 3.2 steps 1-5):
        lock + fence (epoch bump, pending wakes dropped) -> ``FORUM ->
        FORUM_CLOSING`` (system-only, **no model dispatch**) -> deterministic
        :class:`ForumSessionSummary` from committed records -> finalize
        ``runs.state=completed, phase=DONE`` with the reason -> threads and
        proposals left intact. Idempotent when already terminal (returns the
        committed summary)."""
        if reason not in soc.CLOSURE_REASONS:
            raise _validation(f"unknown forum closure reason {reason!r}")

        # Room id + idempotent fast path (already terminal -> committed result).
        async with self._session_factory() as session:
            run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
            if run is not None and run.state in (RunState.completed, RunState.failed):
                summary = (
                    await session.execute(
                        select(ForumSessionSummary).where(ForumSessionSummary.run_id == run_id)
                    )
                ).scalar_one_or_none()
                if summary is not None:
                    return SessionCloseResult(
                        run_id=run_id,
                        reason=reason,
                        summary_id=summary.id,
                        state=run.state.value,
                        phase=run.phase,
                        model_call_count=int((summary.payload or {}).get("model_call_count", 0)),
                    )
        if run is None:
            raise not_found("run")
        room_id = run.room_id

        holder: dict[str, Any] = {"summary_id": "", "model_calls": 0}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            run = (
                await session.execute(select(Run).where(Run.id == run_id).with_for_update())
            ).scalar_one_or_none()
            if run is None or run.room_id != room.id:
                raise not_found("run")
            if run.kind != FORUM_SESSION_KIND:
                raise _validation(f"close_session requires a forum_session run (run is {run.kind!r})")
            summary, model_calls, duration = await ForumSessionService._commit_close(
                session, run, room, reason
            )
            # D5 (ADR-SDX-015): a CLEAN close returns the room to its default
            # state — no active run AND no "running" status (the T-SDX-50 soak
            # left the room reporting running with no active run). The failure
            # / stop / archive paths deliberately set paused + a persistent
            # renewal hold; a clean close holds nothing, so idle is correct.
            if room.status in (RoomStatus.running, RoomStatus.stepping):
                room.status = RoomStatus.idle
            holder["summary_id"] = summary.id
            holder["model_calls"] = model_calls
            holder["duration"] = duration
            # The event payload dict is THIS SAME object (house rule: apply
            # mutates the payload the receipt/event stores), so the committed
            # summary id + call count land on the durable event.
            payload["summary_id"] = summary.id
            payload["model_call_count"] = model_calls
            payload["duration_seconds"] = duration
            await session.flush()

        payload: dict[str, Any] = {
            "run_id": run_id,
            "summary_id": "",
            "reason": reason,
            "model_call_count": 0,
            "duration_seconds": None,
        }
        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"run:{run_id}:forum:close:{reason}",
                input={"close_session": {"run_id": run_id, "reason": reason}},
                actor_type="system",
                actor_id=COORDINATOR_ACTOR,
                run_id=run_id,
                event_type="forum.session_closed",
                payload=payload,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return SessionCloseResult(
            run_id=run_id,
            reason=reason,
            summary_id=holder["summary_id"],
            state=RunState.completed.value,
            phase=DONE_PHASE,
            model_call_count=holder["model_calls"],
        )

    # --- failure finalization (SOC 3.3) ---------------------------------------

    @staticmethod
    async def commit_failure(session: AsyncSession, run: Run, room: Room, reason: str = "failure") -> None:
        """§3.3 Failure path, INSIDE a caller-owned transaction (the worker
        failure hook + the command applies): the failed session finalizes as
        ``runs.state=failed`` with the reason (SOC 3.2: "a failure uses the
        existing failed state with a reason" — never a green close), the room
        is fenced, and the PERSISTENT renewal hold is set — no infinite
        restart loop. Idempotent for an already-terminal session (the hold is
        still set). Requires the caller to hold the room row lock."""
        if reason not in soc.RENEWAL_HOLD_REASONS:
            raise _validation(f"unknown renewal hold reason {reason!r}")
        if run.kind != FORUM_SESSION_KIND:
            raise _validation(f"failure hook requires a forum_session run (run is {run.kind!r})")
        if run.state in (RunState.active, RunState.awaiting_operator):
            room.control_epoch += 1
            wakes = (
                (
                    await session.execute(
                        select(WakeItem).where(
                            WakeItem.run_id == run.id,
                            WakeItem.state.in_([WakeState.pending, WakeState.claimed]),
                        )
                    )
                )
                .scalars()
                .all()
            )
            for w in wakes:
                w.state = WakeState.dropped
            if room.active_run_id == run.id:
                await sync_pause_state(session, room, paused=False)
            if run.started_at is not None:
                run.wall_elapsed_seconds = active_wall(run)
            run.phase = FORUM_CLOSING_PHASE
            run.phase_generation += 1
            run.state = RunState.failed
            run.phase = DONE_PHASE
            run.stop_reason = reason
            run.ended_at = datetime.now(UTC)
        room.renewal_hold_reason = HOLD_FAILURE
        if room.status in (RoomStatus.running, RoomStatus.stepping):
            room.status = RoomStatus.paused
        room.active_run_id = None
        await sync_pause_state(session, room, paused=True)
        await session.flush()

    # --- renewal (SOC 3.2/3.3) --------------------------------------------------

    async def can_renew(self, *, room_id: str) -> dict[str, Any] | DomainError:
        """Wrap core :func:`soc.session_can_renew` against committed room state:
        a persistent renewal hold blocks renewal (timer ticks cannot clear
        it); ``auto_renew`` must be enabled in the frozen policy; the prior
        session must be terminal. Pure-read: no effect."""
        async with self._session_factory() as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                raise not_found("room")
            hold = room.renewal_hold_reason
            # §4.1 default auto_renew=false; the frozen policy of the room's
            # latest session is the source of truth (default table when no
            # operator policy version exists — SOC-3).
            policy = await self._latest_policy(session, room)
            auto_renew = bool(policy.get("auto_renew", False))
            prior_terminal = True
            if room.last_session_run_id is not None:
                last = (
                    await session.execute(select(Run).where(Run.id == room.last_session_run_id))
                ).scalar_one_or_none()
                prior_terminal = last is not None and last.state in (RunState.completed, RunState.failed)
        return {
            "room_id": room_id,
            "can_renew": soc.session_can_renew(
                renewal_hold_reason=hold,
                auto_renew=auto_renew,
                prior_session_terminal=prior_terminal,
            ),
            "renewal_hold_reason": hold,
            "auto_renew": auto_renew,
        }

    @staticmethod
    async def _latest_policy(session: AsyncSession, room: Room) -> dict[str, Any]:
        """The frozen policy of the room's LATEST session (empty when none):
        the source of truth for ``auto_renew`` on renewal checks."""
        row = (
            await session.execute(
                select(Run.forum_policy_snapshot)
                .where(Run.room_id == room.id, Run.kind == FORUM_SESSION_KIND)
                .order_by(Run.created_at.desc())
                .limit(1)
            )
        ).first()
        if row is None:
            return {}
        return (row[0] or {}).get("policy") or {}
