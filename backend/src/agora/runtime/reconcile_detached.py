"""Detached-state reconciliation — orphaned ``queued`` activations + detached runs.

``reconcile_dead`` (T4.6) covers ``running`` activations whose DBOS workflow
is terminally dead. Two further classes leave the scheduler's capacity gate
(``queued`` + ``running``, §9.1) permanently pinned, with NO existing owner:

1. **Orphaned ``queued`` activations** — a ``queued`` activation whose durable
   outbox intent (``activation.enqueue``) was lost or never written AND whose
   ``act:<id>`` DBOS workflow row does not exist. ``dispatch_outbox`` can never
   claim it (no outbox row) and ``reconcile_dead`` never scans ``queued``
   rows, so it counts against ``AGORA_GLOBAL_ACTIVATION_SLOTS`` forever. The
   known mechanism: a stop/eval-churn path nulls ``room.active_run_id`` and
   drops the room to ``idle`` without cancelling the room's ``queued``
   activations.

2. **Detached nonterminal runs** — a room whose ``active_run_id`` is NULL (or
   points elsewhere) while a run in that room is still ``active`` /
   ``awaiting_operator``. The phase-exit driver skips it (``active_run_id !=
   run.id``), the scheduler will not schedule for it, and every operator
   control requires a non-idle room — so the run parks forever, and the
   ``uq_runs_one_nonterminal_per_room`` partial index blocks a fresh run from
   clearing the room too (the ``awaiting_operator`` + idle dead-end).

Liveness rule (conservative — never touches live work):

* orphan: a NON-TERMINAL outbox intent row (``pending`` / ``leased``) → live
  (the dispatcher still owns it — it re-drives those states); a terminal row
  (``dispatched`` / ``failed``) is NOT liveness, because the dispatcher never
  re-claims it (ADR-SDX-017); workflow row present → live (DBOS owns it);
  neither live, and the activation's own grace window
  (``AGORA_ACTIVATION_RECONCILE_GRACE_S``, anchored on ``created_at``) has
  elapsed → orphan → cancel as ``failed``. Rooms that are ``running`` /
  ``stepping`` AND not archived are never considered (their queued activations
  may simply be waiting for a free slot); an ARCHIVED room can never schedule
  regardless of its ``status`` column (test archives via raw SQL can leave
  ``status='running'`` behind), so its queued activations are eligible orphans.
* detached run: room must be ``idle`` / ``paused`` with
  ``active_run_id != run.id``, OR the room must be archived (a real archive
  closes the session run; one that bypassed it leaves the run stuck behind a
  renewal hold that can never resume); closed deterministically as ``failed``
  with ``stop_reason='detached_room'`` / ``'archived_room'`` + a
  ``run.closure`` event. Rooms that are ``running`` / ``stepping`` /
  ``completed`` / ``failed`` and not archived are never touched.

Both passes are idempotent: a concurrent finalizer/closer that wins the room
lock first finds the row already terminal and is a no-op.
"""

from __future__ import annotations

import datetime as _dt
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import (
    Activation,
    ActivationState,
    Event,
    Outbox,
    OutboxState,
    Room,
    RoomStatus,
    Run,
    RunState,
    WakeItem,
    WakeState,
)
from agora.db.session import asyncpg_system_dsn
from agora.settings import AgoraSettings


@dataclass(frozen=True)
class DetachedReconcileReport:
    """One reconciliation pass summary — assertable in tests."""

    orphan_queued: int
    orphan_cancelled: int
    detached_runs: int
    detached_closed: int


#: Same workflow-status reader contract as ``reconcile_dead`` (injected so the
#: decision logic is testable without a live DBOS system database).
StatusReader = Callable[[list[str]], Awaitable[dict[str, tuple[str, str | None]]]]


def _to_ts(value: _dt.datetime | str | None) -> float | None:
    """Normalize a timestamp column (``datetime`` or ISO ``str``) to epoch seconds."""
    if value is None:
        return None
    if isinstance(value, _dt.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=_dt.UTC)
        return value.timestamp()
    try:
        parsed = _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_dt.UTC)
    return parsed.timestamp()


def make_orphan_status_reader(settings: AgoraSettings) -> StatusReader:
    """A workflow-status reader over ``dbos.workflow_status`` (see reconcile_dead)."""
    dsn = asyncpg_system_dsn(settings)

    async def reader(workflow_ids: list[str]) -> dict[str, tuple[str, str | None]]:
        if not workflow_ids:
            return {}
        import asyncpg

        conn = await asyncpg.connect(dsn)
        try:
            records = await conn.fetch(
                "SELECT workflow_uuid, status, executor_id FROM dbos.workflow_status "
                "WHERE workflow_uuid = ANY($1)",
                workflow_ids,
            )
            return {r["workflow_uuid"]: (r["status"], r["executor_id"]) for r in records}
        finally:
            await conn.close()

    return reader


def _enqueue_dedup_key(activation_id: str) -> str:
    """The durable outbox dedup key the scheduler writes for this activation."""
    return f"act-enqueue:{activation_id}"


async def reconcile_orphaned_queued(
    session_factory: Callable[[], AsyncSession],
    *,
    settings: AgoraSettings,
    status_reader: StatusReader,
) -> tuple[int, int, int]:
    """Cancel ``queued`` activations that NO dispatch path can ever reach.

    Returns ``(considered, cancelled, runs_closed)``.
    """
    grace_s = float(settings.AGORA_ACTIVATION_RECONCILE_GRACE_S)
    now_ts = _dt.datetime.now(_dt.UTC).timestamp()

    async with session_factory() as session:
        candidates = (
            (
                await session.execute(
                    select(Activation)
                    .join(Room, Room.id == Activation.room_id)
                    .where(
                        Activation.state == ActivationState.queued,
                        or_(
                            Room.status.notin_([RoomStatus.running, RoomStatus.stepping]),
                            Room.archived_at.is_not(None),
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )
        rows = [
            (
                a.id,
                a.room_id,
                a.workflow_id or f"act:{a.id}",
                a.decision_counter or 0,
                _to_ts(a.created_at),
            )
            for a in candidates
        ]
    if not rows:
        return (0, 0, 0)

    # Batch the outbox-intent liveness check. Only NON-TERMINAL rows prove the
    # dispatcher owns this activation: ``pending`` is re-driven by
    # ``claim_eligible`` and ``leased`` is returned to ``pending`` by
    # ``reclaim_expired``. A TERMINAL row (``dispatched`` = ack, ``failed`` =
    # out of attempts) is never re-claimed — the dispatcher owns nothing. The
    # activation's real owner is its DBOS workflow; if that row is gone (e.g. a
    # ``dbos.*`` TRUNCATE that deletes workflow rows but leaves the outbox row),
    # a terminal outbox row must NOT keep the activation "live" or it pins the
    # global activation slot forever (ADR-SDX-017).
    dedup_keys = [_enqueue_dedup_key(r[0]) for r in rows]
    async with session_factory() as session:
        present = {
            row[0]
            for row in (
                await session.execute(
                    select(Outbox.deduplication_key).where(
                        Outbox.deduplication_key.in_(dedup_keys),
                        Outbox.state.in_([OutboxState.pending, OutboxState.leased]),
                    )
                )
            ).all()
        }
    wf_status = await status_reader([r[2] for r in rows])

    cancelled = 0
    runs_closed = 0
    for activation_id, room_id, workflow_id, decisions, created_ts in rows:
        if _enqueue_dedup_key(activation_id) in present or workflow_id in wf_status:
            continue  # live: the dispatcher or DBOS owns this activation
        anchor_ts = created_ts or now_ts
        if now_ts < anchor_ts + grace_s:
            continue  # within grace: a just-scheduled activation may not be committed
        async with session_factory() as session:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            # Re-verify under the lock: a concurrent stop may have advanced the
            # room. An archived room can never schedule regardless of status.
            if room.archived_at is None and room.status in (
                RoomStatus.running,
                RoomStatus.stepping,
            ):
                await session.rollback()
                continue
            activation = (
                await session.execute(select(Activation).where(Activation.id == activation_id))
            ).scalar_one()
            if activation.state not in (ActivationState.queued, ActivationState.running):
                await session.rollback()
                continue  # raced a finalizer; terminal is all this pass requires
            activation.state = ActivationState.failed
            activation.error = (
                "orphaned queued activation: no outbox intent and no DBOS workflow "
                f"({workflow_id}); reconciled to free the global activation slot"
            )[:2000]
            activation.decision_counter = max(activation.decision_counter, decisions)
            activation.ended_at = _dt.datetime.now(_dt.UTC)
            # Consume any claimed wake items (same discipline as finalize_activation).
            wake_ids = list(activation.wake_ids or [])
            if wake_ids:
                await session.execute(
                    update(WakeItem)
                    .where(WakeItem.id.in_(wake_ids), WakeItem.state == WakeState.claimed)
                    .values(state=WakeState.consumed)
                )
            # If the owning run is itself detached (active_run_id no longer points
            # at it), close it in the SAME transaction so no divergent pair is left.
            if activation.run_id is not None:
                run = (
                    await session.execute(select(Run).where(Run.id == activation.run_id))
                ).scalar_one_or_none()
                if (
                    run is not None
                    and run.state in (RunState.active, RunState.awaiting_operator)
                    and room.active_run_id != run.id
                ):
                    run.state = RunState.failed
                    run.stop_reason = "detached_room"
                    run.ended_at = activation.ended_at
                    room.last_seq += 1
                    seq = room.last_seq
                    session.add(
                        Event(
                            room_id=room_id,
                            room_seq=seq,
                            run_id=run.id,
                            activation_id=activation_id,
                            actor_type="system",
                            actor_id="worker",
                            event_type="run.closure",
                            schema_version=1,
                            payload={
                                "run_id": str(run.id),
                                "stop_reason": "detached_room",
                                "phase": run.phase,
                                "reason": "detached nonterminal run (no active_run_id); "
                                "closed by orphan reconciliation",
                            },
                        )
                    )
                    runs_closed += 1
            room.last_seq += 1
            seq = room.last_seq
            session.add(
                Event(
                    room_id=room_id,
                    room_seq=seq,
                    run_id=activation.run_id,
                    activation_id=activation_id,
                    actor_type="system",
                    actor_id="worker",
                    event_type="activation.failed",
                    schema_version=1,
                    payload={
                        "activation_id": str(activation_id),
                        "decision_counter": activation.decision_counter,
                        "error": "orphaned queued activation reconciled",
                    },
                )
            )
            await session.commit()
        cancelled += 1
    return (len(rows), cancelled, runs_closed)


async def reconcile_detached_runs(
    session_factory: Callable[[], AsyncSession],
) -> tuple[int, int]:
    """Close nonterminal runs whose room no longer points at them.

    A run in the room is still ``active`` / ``awaiting_operator`` while the
    room can structurally never drive it:

    * detached — room ``idle`` / ``paused`` with ``active_run_id`` NULL or
      pointing elsewhere (the phase-exit driver, the scheduler, and every
      operator control can't see it; ``uq_runs_one_nonterminal_per_room``
      also blocks a fresh run), or
    * archived — ``archived_at`` is set. A real archive (``apply_archive``)
      closes the session run; an archive that bypassed it (test cleanup via
      direct SQL) leaves the run nonterminal behind a renewal hold that can
      never resume — permanently stuck.

    Close such runs deterministically as ``failed`` so the room becomes
    schedulable again. Returns ``(considered, closed)``.
    """
    async with session_factory() as session:
        candidates = (
            (
                await session.execute(
                    select(Run)
                    .join(Room, Room.id == Run.room_id)
                    .where(
                        Run.state.in_([RunState.active, RunState.awaiting_operator]),
                        or_(
                            and_(
                                Room.status.in_([RoomStatus.idle, RoomStatus.paused]),
                                or_(Room.active_run_id.is_(None), and_(Room.active_run_id != Run.id)),
                            ),
                            Room.archived_at.is_not(None),
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )
        run_ids = [(r.id, r.room_id) for r in candidates]
    if not run_ids:
        return (0, 0)

    closed = 0
    for run_id, room_id in run_ids:
        async with session_factory() as session:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            detached = room.status in (RoomStatus.idle, RoomStatus.paused) and (
                room.active_run_id is None or room.active_run_id != run_id
            )
            archived = room.archived_at is not None
            if not (detached or archived):
                await session.rollback()
                continue  # re-attached or un-archived under the lock
            run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
            if run.state not in (RunState.active, RunState.awaiting_operator):
                await session.rollback()
                continue  # raced a closer
            stop_reason = "archived_room" if archived else "detached_room"
            run.state = RunState.failed
            run.stop_reason = stop_reason
            run.ended_at = _dt.datetime.now(_dt.UTC)
            room.last_seq += 1
            seq = room.last_seq
            session.add(
                Event(
                    room_id=room_id,
                    room_seq=seq,
                    run_id=run.id,
                    activation_id=None,
                    actor_type="system",
                    actor_id="worker",
                    event_type="run.closure",
                    schema_version=1,
                    payload={
                        "run_id": str(run.id),
                        "stop_reason": stop_reason,
                        "phase": run.phase,
                        "reason": (
                            "nonterminal run left behind a room archive; closed by "
                            "reconciliation so the room is schedulable again"
                            if archived
                            else "detached nonterminal run (no active_run_id); closed "
                            "by reconciliation so the room is schedulable again"
                        ),
                    },
                )
            )
            await session.commit()
        closed += 1
    return (len(run_ids), closed)


async def reconcile_detached_states(
    session_factory: Callable[[], AsyncSession],
    *,
    settings: AgoraSettings,
    status_reader: StatusReader,
) -> DetachedReconcileReport:
    """One full detached-state pass (orphaned queued activations + detached runs)."""
    considered_q, cancelled_q, runs_from_orphans = await reconcile_orphaned_queued(
        session_factory, settings=settings, status_reader=status_reader
    )
    considered_r, closed_r = await reconcile_detached_runs(session_factory)
    return DetachedReconcileReport(
        orphan_queued=considered_q,
        orphan_cancelled=cancelled_q,
        detached_runs=considered_r,
        detached_closed=closed_r + runs_from_orphans,
    )


__all__ = [
    "DetachedReconcileReport",
    "StatusReader",
    "make_orphan_status_reader",
    "reconcile_orphaned_queued",
    "reconcile_detached_runs",
    "reconcile_detached_states",
]
