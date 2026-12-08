"""T3.6 — scheduler transaction (spec §11.2).

The scheduler turns pending wake items into queued activations in ONE
atomic transaction per pass:

    check holds -> lock room -> verify run state/epoch/budget/capacity
    -> select eligible wakes (FOR UPDATE SKIP LOCKED)
    -> coalesce compatible wakes per agent
    -> reserve (capacity counts under the room lock)
    -> consume a step permit if the room is stepping
    -> create activation + outbox intent + event
    -> commit

Two-process correctness (spec §11.2: "a process-local counter or semaphore
alone is insufficient") comes from:

* a global ``pg_advisory_xact_lock`` for the whole pass — two scheduler
  processes are serialized, so capacity counts (row counts under the room
  lock) cannot race into an over-allocation (T-SLOT-1 applies to
  activation capacity as well as the inference gate);
* ``FOR UPDATE SKIP LOCKED`` wake selection — a wake claimed by one
  process is invisible to the other;
* the room row lock — activation capacity per room and step-permit
  consumption (INV-18: one permit authorizes at most one activation) are
  decided under it.

ADR-0061 (SOC-3, Option A): ``scheduled`` wakes remain ELIGIBLE but the
ADR-0039 cadence producer (``runtime/open_forum.py``) is RETIRED from the
worker — nothing creates ``scheduled`` wakes until SOC-5 repurposes
``open_forum.py`` demand-driven. The eligibility branch stays so the
repurposed producer needs no scheduler change (§11.2 still holds: only
open-forum rooms create them, so they never cause an unauthorized
activation in research/debate rooms).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.ids import new_id
from agora.db.models import (
    Activation,
    ActivationState,
    Event,
    Outbox,
    Room,
    RoomMember,
    RoomStatus,
    Run,
    RunMember,
    RunState,
    SystemState,
    WakeItem,
    WakeState,
)
from agora.services.budgets import hard_deadline_crossed, research_exhausted
from agora.services.moderation import MODERATION_WAKE_REASON, review_within_allowance
from agora.services.mutations import SYSTEM_STATE_ID
from agora.settings import AgoraSettings

#: One global advisory key for the scheduling pass (xact-scoped).
SCHEDULER_ADVISORY_KEY = 0xA7A7

#: Wake reasons that are currently eligible (§11.2). P9.4 / ADR-0039:
#: ``scheduled`` is now eligible — it was "disabled until open-forum
#: support", and the open-forum scheduler is that support. Only
#: open-forum rooms ever create ``scheduled`` wakes, so research/debate
#: behavior is unchanged (§11.2 "they must not cause unauthorized
#: activations" holds: OPEN_FORUM is an agent phase and nothing else
#: produces these wakes).
_ELIGIBLE_REASONS = (
    "phase_entry",
    "assignment",
    "mention",
    "objection_received",
    "evidence_added",
    "operator",
    "scheduled",
    # SDX S4 / spec §12.1: semantic moderation reviews (the moderation
    # service creates them only when AGORA_FEATURE_SOCIAL_DYNAMICS is on;
    # with the flag off no such wake can exist, so eligibility is inert).
    # Claimed under the SEPARATE moderation allowance (T-SDX-27), not the
    # social bucket.
    "moderation_review",
)

#: Outbox intent kind the dispatcher (T3.6 §11.4) turns into a workflow
#: enqueue with the stable ID ``act:<activation_id>``.
OUTBOX_ACTIVATION_KIND = "activation.enqueue"

#: §11.5 default run limits (used when the run's frozen budget omits a key).
DEFAULT_MAX_ACTIVATIONS = 200

#: §18.3 (T6.4): at most two SYNTHESIS-phase activations per run, within the
#: reserved synthesis budget. The cap is on ACTIVATIONS CREATED for the run
#: (not currently active): a synthesis activation that failed still counts
#: against the allowance so the run cannot loop synthesis forever. Once the
#: cap is reached the run's synthesis wakes stay pending and the phase-exit
#: driver closes the run through the deterministic partial-closure chain
#: (§18.3 "after failure or hard exhaustion, render a deterministic
#: ledger-based partial report").
MAX_SYNTHESIS_ACTIVATIONS = 2


@dataclass
class SchedulingReport:
    """Summary of one scheduler pass — assertable in tests."""

    scheduled: int = 0
    held: bool = False
    wake_items_claimed: int = 0
    activations: list[str] = field(default_factory=list)


class Scheduler:
    """§11.2: the wake->activation scheduler transaction."""

    def __init__(
        self,
        settings: AgoraSettings,
        session_factory: Callable[[], AsyncSession],
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory

    async def run_once(self, *, limit_rooms: int = 20) -> SchedulingReport:
        """One scheduler pass. Returns the report; never raises on capacity
        limits (those simply leave wakes pending)."""
        report = SchedulingReport()
        async with self._session_factory() as session:
            try:
                # Two-process serialization for the whole pass (§11.2).
                await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": SCHEDULER_ADVISORY_KEY})
                system = (
                    await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
                ).scalar_one()
                if system.scheduling_hold or system.thermal_hold:
                    report.held = True
                    await session.commit()
                    return report
                rooms = (
                    (
                        await session.execute(
                            select(Room.id)
                            .where(
                                Room.id.in_(
                                    select(WakeItem.room_id).where(WakeItem.state == WakeState.pending)
                                ),
                                # A paused room can never be scheduled (gate 3
                                # in _schedule_room) — yet its phase_entry wake
                                # stays pending forever (resume/step create
                                # fresh wakes; the original is never reused).
                                # Without this filter a pile of paused rooms
                                # from timed-out e2e runs permanently fills
                                # the limit_rooms scan window (ORDER BY id),
                                # starving every newer room's wakes — the
                                # "worker not live" failures on the shared
                                # dev DB. Paused rooms drop out of the scan
                                # the instant they pause.
                                Room.status != RoomStatus.paused,
                            )
                            .order_by(Room.id)
                        )
                    )
                    .scalars()
                    .all()
                )
                for room_id in rooms[:limit_rooms]:
                    if await self._schedule_room(session, room_id, report):
                        continue
                    # room at capacity / ineligible: stay pending
                await session.commit()
            except BaseException:
                await session.rollback()
                raise
        return report

    # --- per-room transaction body --------------------------------------------

    async def _schedule_room(self, session: AsyncSession, room_id: str, report: SchedulingReport) -> bool:
        # A room can be deleted (operator teardown, test cleanup) between the
        # pass-level scan and this locked re-read — that is normal churn, not
        # an error: skip it. (scalar_one here would raise NoResultFound and
        # kill the worker loop mid-pass.)
        room = (
            await session.execute(select(Room).where(Room.id == room_id).with_for_update())
        ).scalar_one_or_none()
        if room is None:
            return False
        system = (
            await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
        ).scalar_one()

        # 1. Persistent holds (rechecked under the room lock: a kill that
        #    committed between the pass-level check and now must fence).
        if system.scheduling_hold or system.thermal_hold:
            report.held = True
            return False

        # 2. Global + per-room activation capacity (counts under the room
        #    lock; the pass-level advisory lock serializes processes).
        global_active = (
            await session.execute(
                select(func.count())
                .select_from(Activation)
                .where(Activation.state.in_([ActivationState.queued, ActivationState.running]))
            )
        ).scalar_one()
        if global_active >= self._settings.AGORA_GLOBAL_ACTIVATION_SLOTS:
            return False
        room_active = (
            await session.execute(
                select(func.count())
                .select_from(Activation)
                .where(
                    Activation.room_id == room.id,
                    Activation.state.in_([ActivationState.queued, ActivationState.running]),
                )
            )
        ).scalar_one()
        room_capacity = self._settings.AGORA_ROOM_MAX_CONCURRENT - room_active
        if room_capacity <= 0:
            return False

        # 3. Run state + epoch + budget. A paused room never schedules new
        #    activations: in-flight (queued/running) work is fenced by the
        #    epoch bump + the INV-6 commit gate (T-EPOCH-1/2), and resume
        #    schedules fresh wakes. (T4.5: pause must observably block posts.)
        if room.status is RoomStatus.paused:
            return False
        run: Run | None = None
        if room.active_run_id is not None:
            run = (
                await session.execute(select(Run).where(Run.id == room.active_run_id))
            ).scalar_one_or_none()
        if run is None or run.state not in (RunState.active, RunState.awaiting_operator):
            return False  # no eligible run: wakes stay pending
        # §11.6: the operator's hard deadline is an absolute stop — it
        # blocks ALL wakes, including moderation reviews (T-SDX-27 isolates
        # the token budget, not the operator stop).
        if hard_deadline_crossed(run):
            return False

        # 4. Eligible pending wakes (FOR UPDATE SKIP LOCKED, §11.2).
        wakes = (
            (
                await session.execute(
                    select(WakeItem)
                    .where(
                        WakeItem.room_id == room.id,
                        WakeItem.state == WakeState.pending,
                        WakeItem.reason.in_(_ELIGIBLE_REASONS),
                    )
                    .order_by(WakeItem.priority.desc(), WakeItem.created_at, WakeItem.id)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        if not wakes:
            return False

        # SDX S4 / spec §12.1 (T-SDX-27): moderation reviews draw from the
        # SEPARATE ``moderation_daily_tokens`` allowance — research-budget
        # exhaustion (tokens / active wall / max_activations) blocks only the
        # non-moderation wakes. A flood must not starve the review meant to
        # stop it.
        mod_wakes = [w for w in wakes if w.reason == MODERATION_WAKE_REASON]
        other_wakes = [w for w in wakes if w.reason != MODERATION_WAKE_REASON]
        if other_wakes:
            # Frozen run budget: the runs.budget column is the authoritative
            # operator-supplied limit (run-start stores it there);
            # config_snapshot may carry the same under "budget" for older
            # rows — prefer the column.
            budget = dict(run.budget or {})
            if not budget:
                budget = dict(run.config_snapshot.get("budget") or {})
            max_activations = int(budget.get("max_activations", DEFAULT_MAX_ACTIVATIONS))
            run_activations = (
                await session.execute(
                    select(func.count()).select_from(Activation).where(Activation.run_id == run.id)
                )
            ).scalar_one()
            # §11.6 / T-BUD: research budget exhausted -> the non-moderation
            # wakes stay pending; the phase-exit driver owns the transition
            # (research -> SYNTHESIS on ``research_exhaustion``; the
            # driver's hard-deadline path completes the chain).
            # §18.3 (T6.4): the SYNTHESIS phase gets at most two activations
            # per run (within the reserved synthesis budget). A count of
            # CREATED activations (any state): a failed synthesis still
            # consumed its allowance. Past the cap the synthesis wakes stay
            # pending and the phase-exit driver closes the run with a
            # partial ledger report.
            synth_over = (
                run.phase == "SYNTHESIS"
                and (
                    await session.execute(
                        select(func.count())
                        .select_from(Activation)
                        .where(
                            Activation.run_id == run.id,
                            Activation.frozen_config_refs["phase"].astext == "SYNTHESIS",
                        )
                    )
                ).scalar_one()
                >= MAX_SYNTHESIS_ACTIVATIONS
            )
            if research_exhausted(run) is not None or run_activations >= max_activations or synth_over:
                other_wakes = []
        if not mod_wakes and not other_wakes:
            return False
        wakes = mod_wakes + other_wakes

        # 5. Coalesce compatible wakes per agent, respecting the per-agent
        #    cooldown and the one-active-per-room-agent invariant.
        # SDX S4: moderation_review wakes are NEVER merged with other
        # reasons in one activation — the §8.3 review context (norms, post,
        # signals, flags) is a distinct decision type, and the §11.1
        # ``submit_moderation_finding`` action is only valid during a
        # moderation_review activation. They also claim under the SEPARATE
        # moderation allowance (T-SDX-27), not the social cooldown.
        per_agent: dict[str, list[WakeItem]] = {}
        for wake in wakes:
            if wake.reason == MODERATION_WAKE_REASON:
                continue
            per_agent.setdefault(wake.agent_id, []).append(wake)

        stepped = room.status == RoomStatus.stepping
        stepped_room_blocked = False
        permit: dict[str, Any] = {}
        if stepped:
            # INV-18 / T-STEP-1: a live permit or activation means another
            # step is in flight — at most one stepped activation. A stepping
            # room with no (live, current-epoch, unconsumed) permit must not
            # run any activation: the wakes stay pending.
            permit = room.step_permit or {}
            if not permit or permit.get("consumed") or room.step_activation is not None:
                stepped_room_blocked = True
            elif permit.get("epoch") != room.control_epoch:
                # A permit from an old epoch cannot authorize a new activation.
                stepped_room_blocked = True

        scheduled = 0
        for agent_id in sorted(per_agent):
            if scheduled >= room_capacity:
                break
            agent_wakes = per_agent[agent_id]
            if stepped and (stepped_room_blocked or scheduled > 0):
                # Stepped rooms run ONLY the stepped activation.
                continue
            if await self._in_cooldown(session, agent_id):
                continue  # stays pending; no unauthorized activation
            # One activation per (room, agent) pass: the partial unique index
            # also enforces one active per room/agent across passes.
            if await self._active_for_agent(session, room.id, agent_id):
                continue
            stepped_for_this = stepped and not stepped_room_blocked and bool(permit)
            activation_id = await self._create_activation(
                session, room, run, agent_id, agent_wakes, stepped=stepped_for_this
            )
            if activation_id is None:
                continue
            if stepped:
                room.step_permit = {**permit, "consumed": True}
                room.step_activation = activation_id
            report.scheduled += 1
            report.wake_items_claimed += len(agent_wakes)
            report.activations.append(activation_id)
            scheduled += 1

        # SDX S4 / §8.3 + §12.1 (T-SDX-27): the moderation_review wakes get
        # their OWN activation per reviewer, claimed under the SEPARATE
        # ``moderation_daily_tokens`` allowance — not the social cooldown,
        # not the run's token/activation budget. Holds (checked above),
        # capacity and the one-active-per-room-agent invariant still apply.
        for wake in mod_wakes:
            if scheduled >= room_capacity:
                break
            if stepped and stepped_room_blocked:
                continue  # a step in flight owns the room's activation slot
            agent_id = wake.agent_id
            if await self._active_for_agent(session, room.id, agent_id):
                continue  # the reviewer already has a live activation
            if not await review_within_allowance(session):
                continue  # allowance exhausted: the wake stays pending
            activation_id = await self._create_activation(session, room, run, agent_id, [wake], stepped=False)
            if activation_id is None:
                continue
            report.scheduled += 1
            report.wake_items_claimed += 1
            report.activations.append(activation_id)
            scheduled += 1
        return scheduled > 0

    # --- helpers (inside the caller's transaction) ------------------------------

    async def _in_cooldown(self, session: AsyncSession, agent_id: str) -> bool:
        """Per-agent cooldown (§11.1): no activation created within the last
        ``AGORA_AGENT_COOLDOWN_S``. The cutoff is computed in Python (a bound
        parameter): SQLAlchemy's generic ``func.make_interval`` does not take
        keyword arguments (``func.make_interval(secs=...)`` raises
        ``TypeError``), so a server-side interval is out."""
        from datetime import UTC, datetime, timedelta

        cooldown_s = int(self._settings.AGORA_AGENT_COOLDOWN_S)
        if cooldown_s <= 0:
            return False
        cutoff = datetime.now(UTC) - timedelta(seconds=cooldown_s)
        recent = (
            await session.execute(
                select(Activation.id).where(
                    Activation.agent_id == agent_id,
                    Activation.created_at >= cutoff,
                )
            )
        ).first()
        return recent is not None

    async def _active_for_agent(self, session: AsyncSession, room_id: str, agent_id: str) -> bool:
        row = (
            await session.execute(
                select(Activation.id).where(
                    Activation.room_id == room_id,
                    Activation.agent_id == agent_id,
                    Activation.state.in_([ActivationState.queued, ActivationState.running]),
                )
            )
        ).first()
        return row is not None

    async def _create_activation(
        self,
        session: AsyncSession,
        room: Room,
        run: Run,
        agent_id: str,
        wakes: list[WakeItem],
        *,
        stepped: bool,
    ) -> str | None:
        """Activation + wake claims + event + outbox intent (one tx, §9.1/§11.2)."""
        member = (
            await session.execute(
                select(RunMember).where(RunMember.run_id == run.id, RunMember.agent_id == agent_id)
            )
        ).scalar_one_or_none()
        if member is None:
            return None  # no run membership: stay pending, no activation
        # ADR-0081: a muted room member is present (counts toward composition
        # / the >=3 floor) but is excluded from EVERY activation path — this
        # is the universal wake->activation chokepoint, so the mute covers all
        # wake reasons (scheduled cadence, phase_entry, operator nudge, mention
        # ...), not just social-attention wakes. A muted seat is never woken,
        # never posts, never grabs a role. Opt-in: `muted` defaults FALSE, so
        # an unmuted member takes exactly the pre-ADR-0081 path. (The wakes
        # stay pending; the room proceeds on its remaining active members.)
        if (
            (
                await session.execute(
                    select(RoomMember.muted).where(
                        RoomMember.room_id == room.id, RoomMember.agent_id == agent_id
                    )
                )
            )
            .scalar_one_or_none()
            is True
        ):
            return None
        wake_ids = [w.id for w in wakes]
        activation_id = new_id()
        activation = Activation(
            id=activation_id,
            run_id=run.id,
            room_id=room.id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=run.phase_generation,
            frozen_config_refs={
                "profile_version_id": member.profile_version_id,
                "run_id": run.id,
                "phase": run.phase,
                "stepped": stepped,
            },
            wake_ids=wake_ids,
            workflow_id=f"act:{activation_id}",
            state=ActivationState.queued,
        )
        session.add(activation)
        for wake in wakes:
            wake.state = WakeState.claimed
            wake.owning_activation_id = activation_id
        room.last_seq += 1
        event = Event(
            room_id=room.id,
            room_seq=room.last_seq,
            run_id=run.id,
            activation_id=activation_id,
            actor_type="system",
            actor_id="scheduler",
            event_type="activation.queued",
            schema_version=1,
            payload={
                "activation_id": activation_id,
                "agent_id": agent_id,
                "wake_ids": wake_ids,
                "epoch": room.control_epoch,
                "stepped": stepped,
            },
        )
        session.add(event)
        session.add(
            Outbox(
                kind=OUTBOX_ACTIVATION_KIND,
                payload={"activation_id": activation_id},
                deduplication_key=f"act-enqueue:{activation_id}",
            )
        )
        await session.execute(
            text("SELECT pg_notify(:channel, :message)"),
            {
                "channel": "agora.room",
                "message": json.dumps(
                    {"room_id": room.id, "room_seq": room.last_seq, "event_id": event.id},
                    separators=(",", ":"),
                ),
            },
        )
        return activation_id


__all__ = [
    "Scheduler",
    "SchedulingReport",
    "SCHEDULER_ADVISORY_KEY",
    "OUTBOX_ACTIVATION_KIND",
    "DEFAULT_MAX_ACTIVATIONS",
]
