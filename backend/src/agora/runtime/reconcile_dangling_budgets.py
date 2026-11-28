"""Dangling budget-reservation reconciliation.

A model step reserves budget BEFORE inference (``run_model_step``): a flat
``BudgetLedger`` row for research_protocol runs, a ``ScopeLedger`` row for
forum_session runs — and settles it ONLY on the normal return path of that
step. When the step raises (invalid_output exhaustion, §21.5) or its process
dies, DBOS never replays a raised step, so the reservation is never settled
and no release/expire path exists: a ``reserved`` row that can never settle,
accruing forever.

Liveness rule (conservative — never touches live work): a ``reserved`` row
whose RUN is terminal (``completed`` / ``failed``) can never settle — a
terminal run has no in-flight inference and its normal settle path is gone.
Once the row's own grace window (``AGORA_ACTIVATION_RECONCILE_GRACE_S``,
anchored on the reservation's ``created_at``) has elapsed, settle it
``uncertain`` through the SAME ledger that reserved it:

* ``logical_operation`` prefixed ``scope:`` → ``ScopeLedger().settle`` with
  the prefix stripped (the ledger re-adds it, mirroring the reserve path),
* otherwise → ``BudgetLedger().settle`` with the key as-is.

Reusing the ledger primitive (rather than hand-rolling accounting) is what
makes this safe: both ``settle`` methods are idempotent (an already-settled
row is a no-op), recompute the run / scope projections, and emit the
``budget.settled`` / ``budget.scope_settled`` event. Runs still ``active`` /
``awaiting_operator`` are NEVER considered — their ``reserved`` rows are
legitimate in-flight work. Rows whose run is missing (historical) or
nonterminal are skipped. Each row is contained individually: one bad row
(a missing scope row, a vanished run) logs and moves on, it does not stop
the pass. Idempotent end-to-end: a concurrent closer that wins the room lock
first finds the row already settled and skips it.
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import BudgetReservation, BudgetReservationState, Room, Run, RunState
from agora.services.budgets import BudgetLedger, ScopeLedger
from agora.settings import AgoraSettings

log = logging.getLogger(__name__)

#: The ``scope:`` prefix ``ScopeLedger.reserve`` stamps onto the ledger
#: ``logical_operation`` (see ``ScopeLedger.reserve``: ``f"scope:{key}"``).
_SCOPE_PREFIX = "scope:"


@dataclass(frozen=True)
class DanglingBudgetReport:
    """One reconciliation pass summary — assertable in tests."""

    considered: int
    settled: int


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


async def reconcile_dangling_budgets(
    session_factory: Callable[[], AsyncSession],
    *,
    settings: AgoraSettings,
) -> DanglingBudgetReport:
    """Settle ``reserved`` budget rows that can never settle.

    A ``reserved`` row whose run is terminal (``completed`` / ``failed``) and
    whose grace window has elapsed is settled ``uncertain`` through the ledger
    that reserved it. Returns ``(considered, settled)`` where ``considered``
    is the number of ``reserved`` rows seen (before the terminal/grace filter)
    and ``settled`` the number actually settled this pass.
    """
    grace_s = float(settings.AGORA_ACTIVATION_RECONCILE_GRACE_S)
    now_ts = _dt.datetime.now(_dt.UTC).timestamp()

    async with session_factory() as session:
        reserved = (
            (
                await session.execute(
                    select(BudgetReservation).where(
                        BudgetReservation.state == BudgetReservationState.reserved
                    )
                )
            )
            .scalars()
            .all()
        )
    if not reserved:
        return DanglingBudgetReport(0, 0)

    # One batched read of the owning runs' states (no per-row N+1). Only a
    # terminal run makes its reservation dangling; a missing run (historical)
    # or a nonterminal run (live in-flight) is skipped.
    run_ids = {r.run_id for r in reserved}
    async with session_factory() as session:
        runs = (await session.execute(select(Run).where(Run.id.in_(run_ids)))).scalars().all()
    terminal = {r.id: r for r in runs if r.state in (RunState.completed, RunState.failed)}

    candidates: list[tuple[str, str, str, str]] = []  # (res_id, run_id, room_id, op)
    for r in reserved:
        run = terminal.get(r.run_id)
        if run is None:
            continue  # missing (historical) or nonterminal (live) — not dangling
        created_ts = _to_ts(r.created_at)
        if created_ts is not None and now_ts < created_ts + grace_s:
            continue  # within grace: the normal settle path may still be in flight
        candidates.append((str(r.id), r.run_id, run.room_id, r.logical_operation))

    settled = 0
    flat = BudgetLedger()
    scope = ScopeLedger()
    for res_id, run_id, room_id, logical_op in candidates:
        try:
            async with session_factory() as session:
                room = (
                    await session.execute(select(Room).where(Room.id == room_id).with_for_update())
                ).scalar_one()
                run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
                # Re-verify under the lock: the run may have advanced since the
                # read batch (it can only become MORE terminal, but a re-attach
                # to a live run would make this row live again — skip it).
                if run.state not in (RunState.completed, RunState.failed):
                    await session.rollback()
                    continue
                row = (
                    await session.execute(select(BudgetReservation).where(BudgetReservation.id == res_id))
                ).scalar_one()
                if row.state is not BudgetReservationState.reserved:
                    await session.rollback()
                    continue  # raced a settle: already terminal, the no-op we want
                if logical_op.startswith(_SCOPE_PREFIX):
                    await scope.settle(
                        session,
                        room=room,
                        run=run,
                        reservation_key=logical_op[len(_SCOPE_PREFIX) :],
                        usage=None,
                        uncertain=True,
                    )
                else:
                    await flat.settle(
                        session,
                        room=room,
                        run=run,
                        reservation_key=logical_op,
                        usage=None,
                        uncertain=True,
                    )
                await session.commit()
            settled += 1
        except Exception:  # noqa: BLE001 - per-row containment: one bad row must not stop the pass
            log.exception("dangling-budget settle failed for reservation %s; skipping", res_id)

    return DanglingBudgetReport(len(reserved), settled)


__all__ = [
    "DanglingBudgetReport",
    "reconcile_dangling_budgets",
]
