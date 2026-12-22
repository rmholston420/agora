"""T4.6 — production §14.5 phase-exit driver (spec §14.3/§14.5/§18.1/§18.3).

The T3.7 protocol coordinator applies the pure transition table, but
ADR-0010 kept transitions service-level: nothing in production called
``transition`` past the run-start frame trigger, so research runs parked
in their phase. This module is the production caller. Every worker tick it
evaluates, for each ACTIVE run that opted in at start
(``config_snapshot["auto_phase_exit"]``), the §14.5 exhaustion rule and
advances at most ONE step:

* A research phase is exhausted when the run has NO pending/claimed wake
  item AND NO queued/running activation left. The scheduler creates the
  activation in the same transaction that claims its wakes, so the joint
  check cannot observe a gap (a claimed wake always has its activation,
  and an in-flight activation is counted directly).
* PUBLISH is a system phase (no agent wake, §14.5 publication is
  system-controlled) — it is exhausted the moment no activation is
  in flight and advances immediately.
* An exhausted SYNTHESIS exits through the T3.7 proven closure chain:
  build the :class:`~agora.protocol.transitions.GapReportInput` from
  authoritative state while the run is STILL in SYNTHESIS (so the closure
  is explicitly labeled partial per §18.3 — the fake run never produces a
  supported finding), then transition on ``synthesis_complete`` and
  persist the closure exactly once (``run:<id>:closure``).

Per-run opt-in: runs that did not opt in park in whichever phase the
operator reached (T4.5 pause/step/kill acceptance relies on this). Room
execution status is authoritative — a paused/stepping/held room is never
advanced (the ``transition`` apply re-checks running/stepping anyway).
At most one transition per run per pass; a concurrent generation race
surfaces as a validation ``DomainError`` the driver drops and retries on
the next tick.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import DomainError
from agora.db.models import (
    ActionOutcome,
    Activation,
    ActivationState,
    Agent,
    Post,
    PostKind,
    ProtocolRole,
    Room,
    RoomStatus,
    Run,
    RunState,
    SynthesisArtifact,
    WakeItem,
    WakeState,
)
from agora.protocol import transitions as T
from agora.protocol.transitions import TransitionReason
from agora.services.budgets import hard_deadline_crossed, research_exhausted
from agora.services.protocol import ProtocolCoordinator


@dataclass
class PhaseExitReport:
    """Summary of one driver pass — assertable in tests."""

    considered: int = 0
    advanced: int = 0
    closed: int = 0
    skipped: int = 0


class PhaseExitDriver:
    """One §14.5 phase-exit pass per tick; idempotent and hold-safe."""

    def __init__(self, session_factory: Callable[[], AsyncSession]) -> None:
        self._session_factory = session_factory
        self._coord = ProtocolCoordinator(session_factory)

    async def run_pass(self) -> PhaseExitReport:
        """Evaluate the exhaustion rule for every opt-in active run and
        advance at most one step per run. Never raises: a per-run failure
        is a skip retried on the next tick."""
        report = PhaseExitReport()
        candidates: list[tuple[str, str, str, bool, str]] = []
        async with self._session_factory() as session:
            rows = (await session.execute(select(Run).where(Run.state == RunState.active))).scalars().all()
            for run in rows:
                snap = run.config_snapshot or {}
                if not snap.get("auto_phase_exit"):
                    continue  # per-run opt-in (T4.6): parking runs stay put
                room = (
                    await session.execute(select(Room).where(Room.id == run.room_id))
                ).scalar_one_or_none()
                if room is None or room.status is not RoomStatus.running:
                    continue  # paused/stepping/held/completed — never advanced
                if room.active_run_id != run.id:
                    continue
                phase = run.phase
                if phase in T.TERMINAL_PHASES or phase not in T.ALL_PHASES:
                    continue
                pending_wakes = (
                    await session.execute(
                        select(func.count())
                        .select_from(WakeItem)
                        .where(
                            WakeItem.run_id == run.id,
                            WakeItem.state.in_([WakeState.pending, WakeState.claimed]),
                        )
                    )
                ).scalar_one()
                in_flight = (
                    await session.execute(
                        select(func.count())
                        .select_from(Activation)
                        .where(
                            Activation.run_id == run.id,
                            Activation.state.in_([ActivationState.queued, ActivationState.running]),
                        )
                    )
                ).scalar_one()
                if hard_deadline_crossed(run) and not in_flight:
                    # §11.6: the run's absolute hard deadline has been
                    # crossed — no further inference is allowed anywhere.
                    # In-flight work is not forgiven (it settles on
                    # completion); once it drains, the driver fast-forwards
                    # the run through the transition chain with reserved
                    # resources (§15.4) and the closure may only be labeled
                    # partial (§18.3).
                    candidates.append((run.id, room.id, phase, False, "hard_deadline"))
                    continue
                if pending_wakes or in_flight:
                    # §11.6 hard-exhaustion exception (T-BUD-3): if a research
                    # budget is exhausted (tokens / active wall / research
                    # deadline), the run moves to SYNTHESIS even with pending
                    # wakes — no further inference is allowed for research, so
                    # the driver transitions (and the coordinator fences the
                    # leftover research wakes) instead of parking forever.
                    if in_flight:
                        continue  # in-flight work settles first; retry next tick
                    if research_exhausted(run) is not None:
                        candidates.append((run.id, room.id, phase, False, "exhausted"))
                        continue
                    continue  # phase not exhausted — the scheduler owns it
                has_frame = (
                    await session.execute(
                        select(Post.id).where(Post.room_id == room.id, Post.kind == PostKind.framing).limit(1)
                    )
                ).first() is not None
                mode = "complete"
                if phase == T.SYNTHESIS and await self._synthesis_rejected(session, run.id):
                    # §18.3 (T8.5 + smoke-run gap): the model ATTEMPTED a
                    # synthesis that produced NO valid artifact — either the
                    # §18.2 gate rejected it (a recorded
                    # machine_reason='validation_error' outcome) or the
                    # synthesizer activation FAILED outright (every attempt
                    # invalid_output -> workflow dead, no outcome row). Either
                    # way that is a FAILED synthesis — it must not close green
                    # (RERUN 2 and the smoke run both closed DONE with 0
                    # artifacts). Route the close through the fallback path. A
                    # run whose synthesizer completed (yielded / labeled
                    # partial) or that never ran one (the T46/fake chain) has
                    # no such fingerprint and stays synthesis_complete.
                    mode = "rejected_synthesis"
                candidates.append((run.id, room.id, phase, has_frame, mode))

        for run_id, room_id, phase, has_frame, mode in candidates:
            report.considered += 1
            try:
                outcome = await self._advance(room_id, run_id, phase, has_frame, mode)
            except Exception:  # noqa: BLE001 — one run's failure must not kill the loop
                log_exc = logging.getLogger("agora.phase_exit")
                log_exc.exception("phase-exit pass: advancing %s failed (retry next tick)", run_id)
                outcome = None
            if outcome is None:
                report.skipped += 1
            elif outcome == "closed":
                report.closed += 1
            else:
                report.advanced += 1
        return report

    async def _advance(self, room_id: str, run_id: str, phase: str, has_frame: bool, mode: str) -> str | None:
        """Advance one run one step. Returns ``"advanced"``, ``"closed"``,
        or ``None`` (skip this tick — a race or validation the next tick
        retries)."""
        if phase == T.SYNTHESIS:
            # §18.3: a run that reaches the synthesis close through HARD
            # EXHAUSTION (the §11.6 absolute deadline crossed — no further
            # inference is allowed) has NOT produced a valid synthesis. It
            # enters AWAITING_OPERATOR (never labeled successful) and renders
            # the deterministic partial report. The same fallback applies when
            # the model ATTEMPTED a synthesis that the §18.2 gate rejected
            # (``rejected_synthesis`` mode — T8.5): a failed synthesis is never
            # labeled successful. A run that reached synthesis the ordinary way
            # and never attempted a rejected synthesis closes to DONE on
            # synthesis_complete.
            fallback = mode == "hard_deadline" or mode == "rejected_synthesis"
            return await self._close(room_id, run_id, fallback=fallback)
        if mode == "hard_deadline":
            # §11.6: the absolute hard deadline has been crossed — no more
            # inference anywhere in the run. A research phase moves to
            # SYNTHESIS on the exhaustion reason (fencing the leftover
            # research wakes); the synthesis close is handled above.
            moved = await self._coord.transition(
                room_id=room_id,
                run_id=run_id,
                reason=TransitionReason.research_exhaustion,
                fence_wakes=True,
            )
            return None if isinstance(moved, DomainError) else "advanced"
        if mode == "exhausted":
            # §11.6 / T-BUD-3: a research budget (tokens / active wall /
            # research deadline) is exhausted — no further research inference
            # is allowed, so the run moves to SYNTHESIS on
            # ``research_exhaustion`` (the coordinator fences the leftover
            # research wakes inside the transition).
            moved = await self._coord.transition(
                room_id=room_id,
                run_id=run_id,
                reason=TransitionReason.research_exhaustion,
                fence_wakes=True,
            )
            return None if isinstance(moved, DomainError) else "advanced"
        if phase == T.FRAMING:
            if not has_frame:
                return None  # the operator/chair frames — not the driver's call
            moved = await self._coord.transition(
                room_id=room_id, run_id=run_id, reason=TransitionReason.frame_accepted
            )
        elif phase == T.FOLLOWUP:
            # §14.6: classify from authoritative state — a qualifying round
            # (verified evidence / claim version / new assessment since the
            # completed cross-exam entry) repeats the round within the cap;
            # no-information rounds exit to SYNTHESIS (phase_complete /
            # rounds_exhausted / cap_reached).
            moved = await self._coord.classify_round_for(room_id=room_id, run_id=run_id)
        else:
            # INDEPENDENT / PUBLISH / CROSS_EXAM leave on phase_complete.
            moved = await self._coord.transition(
                room_id=room_id, run_id=run_id, reason=TransitionReason.phase_complete
            )
        if isinstance(moved, DomainError):
            return None
        return "advanced"

    async def _synthesis_rejected(self, session: AsyncSession, run_id: str) -> bool:
        """True iff the run ATTEMPTED a synthesis that the §18.2 gate rejected
        and NO synthesis artifact persisted — the recorded fingerprint of a
        *failed* synthesis (§18.3).

        ``machine_reason='validation_error'`` on an ``action_outcomes`` row is
        raised ONLY in the synthesis apply path (``controller._apply_submit_
        synthesis``), so it is a precise signal that a ``submit_synthesis``
        was attempted and semantically rejected. A run that never called
        ``submit_synthesis`` (the T46/fake chain, the T46-ADVANCE close) has
        no such outcome and returns False (stays ``synthesis_complete``). A
        run that got one synthesis through the gate has an artifact and
        returns False (genuinely complete).

        §18.3 (smoke-run gap): a synthesis can also FAIL without ever reaching
        the §18.2 gate — every attempt ``invalid_output`` kills the workflow
        before any ``action_outcome`` row is written, so the gate-rejection
        count is 0 yet NO artifact persisted. That is the same "failed
        synthesis" signal, caught independently by ``_synthesizer_failed``.
        """
        artifacts = (
            await session.execute(
                select(func.count()).select_from(SynthesisArtifact).where(SynthesisArtifact.run_id == run_id)
            )
        ).scalar_one()
        if artifacts > 0:
            return False  # a valid synthesis persisted — genuinely complete
        rejected = (
            await session.execute(
                select(func.count())
                .select_from(ActionOutcome)
                .join(Activation, Activation.id == ActionOutcome.activation_id)
                .where(
                    Activation.run_id == run_id,
                    ActionOutcome.state == "rejected",
                    ActionOutcome.machine_reason == "validation_error",
                )
            )
        ).scalar_one()
        return (
            rejected > 0
            or await self._synthesizer_failed(session, run_id)
            or await self._synthesizer_never_submitted(session, run_id)
        )

    async def _synthesizer_never_submitted(self, session: AsyncSession, run_id: str) -> bool:
        """True iff a synthesizer activation ran to a terminal state
        (completed or failed) and NO synthesis artifact persisted — the
        third recorded fingerprint of a *failed* synthesis (§18.3).

        §23 v7 (2026-12-21): a synthesizer can COMPLETE having only
        emitted tool_requests and never called ``submit_synthesis``.
        The gate-rejection check cannot see it (no attempt reached the
        §18.2 gate) and ``_synthesizer_failed`` cannot see it (the
        activation state is ``completed``, not ``failed``), so the run
        closed green as ``synthesis_complete`` with nothing in it.
        A successful submit always persists an artifact (and a rejected
        one writes a ``validation_error`` outcome), so terminal
        synthesizer + zero artifacts + no validation_error means the
        synthesis never happened. A run that never ran a synthesizer
        (the T46 fake chain) returns False.
        """
        terminal = (
            await session.execute(
                select(func.count())
                .select_from(Activation)
                .join(Agent, Agent.id == Activation.agent_id)
                .where(
                    Activation.run_id == run_id,
                    Agent.default_role == ProtocolRole.synthesizer,
                    Activation.state.in_([ActivationState.completed, ActivationState.failed]),
                )
            )
        ).scalar_one()
        if terminal == 0:
            return False
        artifacts = (
            await session.execute(
                select(func.count()).select_from(SynthesisArtifact).where(SynthesisArtifact.run_id == run_id)
            )
        ).scalar_one()
        if artifacts > 0:
            return False
        rejected = (
            await session.execute(
                select(func.count())
                .select_from(ActionOutcome)
                .join(Activation, Activation.id == ActionOutcome.activation_id)
                .where(
                    Activation.run_id == run_id,
                    ActionOutcome.state == "rejected",
                    ActionOutcome.machine_reason == "validation_error",
                )
            )
        ).scalar_one()
        return rejected == 0

    async def _synthesizer_failed(self, session: AsyncSession, run_id: str) -> bool:
        """True iff a synthesizer activation for this run FAILED (workflow
        death — e.g. every attempt ``invalid_output``) and NO synthesis
        artifact persisted — the second recorded fingerprint of a *failed*
        synthesis (§18.3, smoke run 01a20d8d-7faa, 2026-11-24).

        A workflow that dies from repeated invalid output writes NO
        ``action_outcome`` row (the batch never parsed), so the gate-rejection
        check above cannot see it — but the activation's ``state='failed'``
        plus the absent artifact is the same durable signal: the model
        ATTEMPTED a synthesis and it produced nothing valid. A run whose
        synthesizer completed (yielded, or a labeled-partial close) and a run
        that never ran a synthesizer (the T46 fake chain) return False.
        """
        failed = (
            await session.execute(
                select(func.count())
                .select_from(Activation)
                .join(Agent, Agent.id == Activation.agent_id)
                .where(
                    Activation.run_id == run_id,
                    Agent.default_role == ProtocolRole.synthesizer,
                    Activation.state == ActivationState.failed,
                )
            )
        ).scalar_one()
        if failed == 0:
            return False
        artifacts = (
            await session.execute(
                select(func.count()).select_from(SynthesisArtifact).where(SynthesisArtifact.run_id == run_id)
            )
        ).scalar_one()
        return artifacts == 0

    async def _close(self, room_id: str, run_id: str, *, fallback: bool = False) -> str | None:
        """The T3.7 proven closure chain (T-GAP), driven in production:
        gap input from authoritative state -> terminal transition -> persist
        the closure exactly once.

        §18.3 (T6.4): ``fallback=True`` (hard exhaustion) routes through
        ``synthesis_fallback`` -> AWAITING_OPERATOR instead of
        ``synthesis_complete`` -> DONE: the run did not produce a valid
        synthesis, so it is never labeled successful. The gap report is the
        same deterministic ledger-based partial report either way (it is
        built from stored state, so ``partial`` is True in both cases)."""
        inp = await self._coord.gap_report_input(room_id=room_id, run_id=run_id)
        if isinstance(inp, DomainError):
            return None
        reason = TransitionReason.synthesis_fallback if fallback else TransitionReason.synthesis_complete
        moved = await self._coord.transition(room_id=room_id, run_id=run_id, reason=reason)
        if isinstance(moved, DomainError):
            return None
        report = await self._coord.persist_closure(room_id=room_id, run_id=run_id, report_input=inp)
        if isinstance(report, DomainError):
            return None
        self._log_report(report, fallback=fallback)
        return "closed"

    @staticmethod
    def _log_report(report: dict[str, Any], *, fallback: bool = False) -> None:
        log = logging.getLogger("agora.phase_exit")
        gaps = report.get("Evidence gaps", [])
        log.info(
            "closure persisted: %d gap(s), %d supported finding(s)%s",
            len(gaps),
            len(report.get("Supported findings", [])),
            " [§18.3 fallback -> AWAITING_OPERATOR]" if fallback else "",
        )
