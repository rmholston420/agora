"""Missing run-closure reconciliation (the §15.4 graceful-stop closure gap).

A graceful stop (§15.4) must "preserve partial work" and, when inference is
exhausted, "create deterministic partial output" — that output is the
persisted ``RunClosure`` (the §18.1 gap report), whose read surface is
``GET /api/runs/{id}/synthesis`` (rooms.py ``run_synthesis``: 200 once a
closure row exists, 503 ``resource_unavailable`` while none has).

The closure is normally written by the phase-exit driver (``phase_exit._close``
→ ``ProtocolCoordinator.persist_closure``), but that driver ONLY scans
``state == active`` runs — a room an operator has just stopped is
``completed`` + detached, so it is never seen again. The base-mode stop path
(``commands.apply_stop``) marks the run ``completed`` (``stop_reason =
"operator_stop"``) but writes no ``RunClosure`` row of its own. Net effect: an
operator-stopped research run's ``GET /api/runs/{id}/synthesis`` 503s
**forever** — no deterministic partial output, the ADR-0043 "green state, no
work" class.

This pass is the safety net (the ADR-0067/0068 house pattern): every tick,
``completed`` runs whose ``stop_reason`` is ``operator_stop`` and which have
NO ``run_closures`` row get one persisted.

Why a separate worker-tick pass rather than an inline write in
``apply_stop``: ``persist_closure`` routes through ``MutationService.execute``
which takes ``SELECT … FOR UPDATE`` on the room, and ``apply_stop`` ALREADY
runs inside the command's own ``execute`` holding that same room lock — an
inline call would self-deadlock. A separate pass runs in its own session with
no held lock.

Scope is deliberately ``operator_stop`` ONLY — the §15.4 graceful stop. The
other terminal runs missing a closure are hard failures / kills (§15.5:
"request cancellation… record per-room results" — NOT "create deterministic
partial output") or test-teardown rows (``test_isolation``) that were never
real runs; backfilling them would be an SSE flood of meaningless closures.
``operator_stop`` runs are real operator graceful-stops that §15.4 requires a
closure for, and they are the exact G2 defect.

Safety / idempotency:
* ``run_closures.run_id`` carries a UNIQUE constraint (``uq_run_closure_one``)
  AND ``persist_closure`` uses the idempotent ``effect_key =
  run:{run_id}:closure`` — a closure is written exactly once, ever.
* ``persist_closure``'s gap report is a PURE function of authoritative state
  (``gap_report_input``): question from the frame, findings from the claim
  ledger with evidence/objection status, open questions, missing reviews. It
  never fabricates "supported" findings.
* Each run is contained individually: one bad run (a vanished room, a torn
  frame) logs and is skipped; it does not stop the pass.
* A tiny grace window (``AGORA_ACTIVATION_RECONCILE_GRACE_S``, anchored on
  ``COALESCE(ended_at, created_at)``) is kept as a belt — a just-stopped run
  is not raced — though for a ``completed`` run no other path will ever write
  the closure.
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import and_, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import DomainError
from agora.db.models import Room, Run, RunClosure, RunState
from agora.services.protocol import ProtocolCoordinator
from agora.settings import AgoraSettings

log = logging.getLogger(__name__)

#: The stop reason the base-mode graceful stop stamps (``commands.apply_stop``).
_OPERATOR_STOP = "operator_stop"


@dataclass(frozen=True)
class MissingClosureReport:
    """One reconciliation pass summary — assertable in tests."""

    considered: int
    persisted: int


def _anchor_ts(ended_at: _dt.datetime | str | None, created_at: _dt.datetime | str | None) -> float | None:
    """Grace anchor: prefer ``ended_at``, fall back to ``created_at``.

    ``apply_stop`` does not always set ``ended_at`` (it is normally the
    phase-exit close that does), so a stopped run may have it NULL.
    """
    for value in (ended_at, created_at):
        if value is None:
            continue
        if isinstance(value, _dt.datetime):
            if value.tzinfo is None:
                value = value.replace(tzinfo=_dt.UTC)
            return value.timestamp()
        try:
            parsed = _dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=_dt.UTC)
        return parsed.timestamp()
    return None


async def reconcile_missing_closures(
    session_factory: Callable[[], AsyncSession], *, settings: AgoraSettings
) -> MissingClosureReport:
    """Persist a ``RunClosure`` for every ``operator_stop`` run that lacks one.

    Returns ``(considered, persisted)``: ``considered`` is the number of
    ``operator_stop`` ``completed`` runs with no closure (after the grace
    filter) seen this pass, ``persisted`` the number of closures actually
    written (a run whose closure a concurrent writer raced in is skipped).
    """
    grace_s = float(settings.AGORA_ACTIVATION_RECONCILE_GRACE_S)
    now_ts = _dt.datetime.now(_dt.UTC).timestamp()

    # A run is a candidate iff: completed + operator_stop + no run_closures row.
    async with session_factory() as session:
        orphans = (
            await session.execute(
                select(Run.id, Run.room_id, Run.ended_at, Run.created_at).where(
                    and_(
                        Run.state == RunState.completed,
                        Run.stop_reason == _OPERATOR_STOP,
                        ~exists(select(RunClosure.id).where(RunClosure.run_id == Run.id)),
                    )
                )
            )
        ).all()

    candidates: list[tuple[str, str]] = []  # (run_id, room_id)
    for run_id, room_id, ended_at, created_at in orphans:
        anchor = _anchor_ts(ended_at, created_at)
        if anchor is not None and now_ts < anchor + grace_s:
            continue  # just stopped — let the moment settle (belt, not load-bearing)
        candidates.append((str(run_id), str(room_id)))

    coord = ProtocolCoordinator(session_factory)
    persisted = 0
    for run_id, room_id in candidates:
        try:
            # Re-verify under the room lock: a concurrent closer may have
            # already written the closure (e.g. a phase-exit race), or the run
            # may no longer be a candidate. persist_closure itself is idempotent
            # (unique run_id + effect_key) — the re-read is just to skip cleanly.
            async with session_factory() as session:
                room = (
                    await session.execute(select(Room).where(Room.id == room_id).with_for_update())
                ).scalar_one()
                run = (
                    (await session.execute(select(Run).where(Run.id == run_id).where(Run.room_id == room.id)))
                    .scalars()
                    .first()
                )
                if run is None or run.state is not RunState.completed:
                    await session.rollback()
                    continue
                existing = (
                    (await session.execute(select(RunClosure).where(RunClosure.run_id == run_id)))
                    .scalars()
                    .first()
                )
                if existing is not None:
                    await session.rollback()
                    continue  # raced a writer: the no-op we want
            inp = await coord.gap_report_input(room_id=room_id, run_id=run_id)
            if isinstance(inp, DomainError):
                log.warning(
                    "missing-closure: gap input unavailable for run %s (%s); skipping",
                    run_id,
                    inp.code,
                )
                continue
            report = await coord.persist_closure(room_id=room_id, run_id=run_id, report_input=inp)
            if isinstance(report, DomainError):
                log.warning("missing-closure: persist failed for run %s (%s); skipping", run_id, report.code)
                continue
            persisted += 1
        except Exception:  # noqa: BLE001 - per-run containment: one bad run must not stop the pass
            log.exception("missing-closure: persist crashed for run %s; skipping", run_id)

    return MissingClosureReport(len(candidates), persisted)


__all__ = [
    "MissingClosureReport",
    "reconcile_missing_closures",
]
