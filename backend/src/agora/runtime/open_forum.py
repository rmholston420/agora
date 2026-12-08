"""ADR-0061 (SOC-3, Option A): RETIRED cadence producer (ADR-0039).

RETIRED from the worker in SOC-3: nothing calls `OpenForumScheduler` any
more — bounded FORUM sessions are demand-driven (operator / SOC-5), not
cadence-driven. The class stays in-tree so SOC-5 can repurpose it
demand-driven without a scheduler change, and the `scheduled` wake
reason stays defined (§11.2: only open-forum rooms create them).

The open-forum scheduler is the producer half of "open-forum
scheduling": it turns a *running* open-forum room into ``scheduled``
wake items on a cadence. The T3.6 §11.2 scheduler transaction remains
the single authority that turns wakes into activations — this pass
only creates wakes, never activations, and never bypasses a hold,
capacity, or budget check.

Cadence rule (ADR-0039 §4): for each member of an active open-forum
run, when ``AGORA_OPEN_FORUM_WAKE_INTERVAL_S`` has elapsed since the
member's last open-forum activity (most recent activation start in the
run, else the run start) AND no ``scheduled`` wake is already
pending/claimed for the same bucket AND the run's ``max_activations``
allowance is not exhausted, create exactly one ``scheduled`` wake.

Idempotency: the wake's stable assignment ref is
``of:<run>:<agent>:<bucket>`` where ``bucket = floor(elapsed /
interval)``. Re-ticks within the same bucket find the existing wake
(the uniqueness check below) and no-op; the next bucket is the next
turn. Two worker processes are serialized by the same advisory key the
scheduler uses (the pass is short and holds no row locks beyond the
wake uniqueness check).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agora.db.models import (
    Activation,
    Room,
    RoomMember,
    RoomMode,
    RoomStatus,
    Run,
    RunMember,
    RunState,
    WakeItem,
    WakeState,
)
from agora.runtime.scheduler import DEFAULT_MAX_ACTIVATIONS, SCHEDULER_ADVISORY_KEY
from agora.services.budgets import hard_deadline_crossed, research_exhausted
from agora.settings import AgoraSettings


def cadence_bucket(elapsed_s: float, interval_s: int) -> int:
    """ADR-0039 §4 (pure): the turn bucket = ``floor(elapsed / interval)``.
    Re-ticks inside the same bucket map to the same stable wake ref
    (idempotent); the next bucket is the member's next turn. Pure so the
    cadence math is unit-testable without a DB."""
    return int(elapsed_s // interval_s)


@dataclass
class OpenForumReport:
    """One pass: rooms considered + wakes created."""

    rooms: int = 0
    scheduled: int = 0


class OpenForumScheduler:
    """One worker-tick cadence pass for open-forum rooms."""

    def __init__(self, settings: AgoraSettings, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._settings = settings
        self._session_factory = session_factory

    async def run_pass(self, *, limit_rooms: int = 16, now: datetime | None = None) -> OpenForumReport:
        """Idempotent + no-op when nothing is due (safe every tick)."""
        report = OpenForumReport()
        async with self._session_factory() as session:
            try:
                # Same pass-level serialization key as the T3.6 scheduler:
                # two worker processes cannot create duplicate wakes in the
                # same bucket race window.
                await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": SCHEDULER_ADVISORY_KEY})
                rooms = (
                    (
                        await session.execute(
                            select(Room)
                            .where(Room.mode == RoomMode.open_forum, Room.status == RoomStatus.running)
                            .order_by(Room.id)
                        )
                    )
                    .scalars()
                    .all()
                )
                for room in rooms[:limit_rooms]:
                    if room.active_run_id is None:
                        continue
                    report.rooms += 1
                    run = (
                        await session.execute(select(Run).where(Run.id == room.active_run_id))
                    ).scalar_one_or_none()
                    if run is None or run.state is not RunState.active or run.phase != "OPEN_FORUM":
                        continue
                    if not await self._budget_left(session, run):
                        continue  # exhausted forum goes quiet (ADR-0039 §5)
                    members = (
                        (await session.execute(select(RunMember).where(RunMember.run_id == run.id)))
                        .scalars()
                        .all()
                    )
                    # ADR-0081: skip muted members at the CREATE side so they
                    # do not accumulate orphan pending cadence wakes. The
                    # scheduler's universal gate (scheduler._create_activation)
                    # is the authoritative enforcement; this is hygiene — a
                    # muted seat never even gets a cadence wake to begin with.
                    muted_ids = (
                        (
                            await session.execute(
                                select(RoomMember.agent_id).where(
                                    RoomMember.room_id == room.id, RoomMember.muted.is_(True)
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                    for m in members:
                        if m.agent_id in muted_ids:
                            continue
                        if await self._maybe_wake(session, run, m.agent_id, now=now):
                            report.scheduled += 1
                await session.commit()
            except BaseException:
                await session.rollback()
                raise
        return report

    # --- per-member decision ----------------------------------------------------

    async def _budget_left(self, session: AsyncSession, run: Run) -> bool:
        """Mirror of the T3.6 scheduler's run-budget gates on the
        create-side: a hard cap that forbids another request means no new
        cadence wakes either. The scheduler re-checks every gate at claim
        time; this only avoids creating wakes it would never consume. The
        activation count is the ROW count (any state) — the same
        authoritative gate the scheduler uses (not the lagging spent
        ledger)."""
        if research_exhausted(run) is not None or hard_deadline_crossed(run):
            return False
        budget = dict(run.budget or {})
        if not budget:
            budget = dict(run.config_snapshot.get("budget") or {})
        max_activations = int(budget.get("max_activations", DEFAULT_MAX_ACTIVATIONS))
        run_activations = (
            await session.execute(
                select(func.count()).select_from(Activation).where(Activation.run_id == run.id)
            )
        ).scalar_one()
        return run_activations < max_activations

    async def _last_activity(self, session: AsyncSession, run: Run, agent_id: str) -> datetime | None:
        """Most recent activation start for this member in this run."""
        return (
            await session.execute(
                select(func.max(Activation.started_at)).where(
                    Activation.run_id == run.id,
                    Activation.agent_id == agent_id,
                    Activation.started_at.is_not(None),
                )
            )
        ).scalar_one()

    async def _maybe_wake(
        self, session: AsyncSession, run: Run, agent_id: str, *, now: datetime | None
    ) -> bool:
        now = now or datetime.now(UTC)
        anchor = await self._last_activity(session, run, agent_id)
        if anchor is None:
            anchor = run.started_at
        if anchor is None:
            return False
        interval = int(self._settings.AGORA_OPEN_FORUM_WAKE_INTERVAL_S)
        elapsed = (now - anchor).total_seconds()
        if elapsed < interval:
            return False  # not due yet
        bucket = cadence_bucket(elapsed, interval)
        ref = f"of:{run.id}:{agent_id}:{bucket}"
        # One pending/claimed scheduled wake per (run, agent, bucket):
        # re-ticks in the same bucket no-op; the scheduler consuming the
        # wake (claimed -> activation) does not block the NEXT bucket.
        existing = (
            await session.execute(
                select(WakeItem.id).where(
                    WakeItem.run_id == run.id,
                    WakeItem.agent_id == agent_id,
                    WakeItem.reason == "scheduled",
                    WakeItem.ref_assignment == ref,
                    WakeItem.state.in_([WakeState.pending, WakeState.claimed]),
                )
            )
        ).first()
        if existing is not None:
            return False
        session.add(
            WakeItem(
                room_id=run.room_id,
                run_id=run.id,
                agent_id=agent_id,
                reason="scheduled",
                ref_assignment=ref,
                priority=0,
            )
        )
        return True
