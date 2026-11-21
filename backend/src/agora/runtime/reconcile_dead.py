"""T4.6 / §9.5 — runtime activation↔workflow reconciliation.

Startup reconciliation (``reconcile_on_startup``) recovers only the CURRENT
executor's interrupted workflows. It does not cover the one case that leaves
a ``running`` activation permanently pinned to a global activation slot: a
workflow whose step RAISED an exception (e.g. ``build_context_step`` →
``ValueError``) is terminally ``ERROR`` in DBOS — never auto-recovered (the
default ``max_recovery_attempts`` governs *interrupted* replay, not a raised
step) — and if the process that owned it died, no other worker will ever
touch it. The activation stays ``running``, the scheduler's capacity gate
(``queued`` + ``running``) counts it, and with enough of them the pool
saturates and every new room stalls.

This module closes that gap with a per-tick pass: for each ``running``
activation, consult its ``act:<id>`` workflow status and, if the workflow is
terminally dead, finalize the activation as ``failed`` (idempotent,
event-bearing, and it consumes the activation's claimed wakes).

Liveness rule (conservative — never kill live work):

* no workflow row yet → not dead until the grace window elapses (a just
  dispatched activation's row may not be committed yet);
* ``SUCCESS`` → never dead (the workflow's own ``completed`` finalizer
  follows; racing it here would double-finalize);
* ``CANCELLED`` / ``MAX_RECOVERY_ATTEMPTS_EXCEEDED`` → dead immediately
  (DBOS will never act on these);
* ``ERROR`` owned by ANOTHER executor → dead immediately (a dead or
  different worker can never recover it);
* ``ERROR`` owned by THIS executor → dead only after the grace window (DBOS
  recovery may still be mid-act);
* ``PENDING`` / ``ENQUEUED`` / ``DELAYED`` / ``SUSPENDED`` → never dead
  (the workflow may still be picked up).
"""

from __future__ import annotations

import datetime as _dt
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import asyncpg
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import Activation, ActivationState
from agora.db.session import asyncpg_system_dsn
from agora.services.mutations import MutationService
from agora.settings import AgoraSettings


class WorkflowDeadness:
    """Workflow liveness verdicts (spec §9.5 step 2)."""

    LIVE = "live"
    DEAD = "dead"
    DEAD_AFTER_GRACE = "dead_after_grace"


#: The workflow statuses DBOS will never act on again (a cancel /
#: max-recovery is operator-decided; a raised step is already terminal ERROR).
_TERMINAL_DEAD = ("CANCELLED", "MAX_RECOVERY_ATTEMPTS_EXCEEDED")


@dataclass(frozen=True)
class DeadReconcileReport:
    """One reconciliation pass summary — assertable in tests."""

    running: int
    finalized: int


#: Workflow status reader: workflow_ids -> {workflow_id: (status, executor_id | None)}.
#: The production reader queries ``dbos.workflow_status`` directly; tests inject
#: a fake to stay hermetic against the DBOS system database.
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


def make_live_status_reader(settings: AgoraSettings) -> StatusReader:
    """A status reader over ``dbos.workflow_status``.

    Opens a short-lived dedicated asyncpg connection per pass (the same
    no-pool discipline as the inference gate) and returns one batched
    lookup, closed on return.
    """
    dsn = asyncpg_system_dsn(settings)

    async def reader(workflow_ids: list[str]) -> dict[str, tuple[str, str | None]]:
        if not workflow_ids:
            return {}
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


async def reconcile_dead_activations(
    session_factory: Callable[[], AsyncSession],
    mutation_service: MutationService,
    *,
    settings: AgoraSettings,
    executor_id: str,
    status_reader: StatusReader,
) -> DeadReconcileReport:
    """Finalize ``running`` activations whose workflow is terminally dead.

    Pure transaction + status-read logic: the workflow status is supplied by
    ``status_reader`` so the decision logic is testable without a live DBOS
    instance. ``finalize_activation`` is idempotent (it raises for an
    already-terminal activation, which is suppressed), so a reconciliation
    racing the workflow's own finalizer is a no-op.
    """
    grace_s = float(settings.AGORA_ACTIVATION_RECONCILE_GRACE_S)
    now_ts = _dt.datetime.now(_dt.UTC).timestamp()
    async with session_factory() as session:
        running = (
            (await session.execute(select(Activation).where(Activation.state == ActivationState.running)))
            .scalars()
            .all()
        )
        rows = [
            (
                a.id,
                a.room_id,
                a.workflow_id or f"act:{a.id}",
                a.decision_counter or 0,
                _to_ts(a.started_at),
                _to_ts(a.created_at),
            )
            for a in running
        ]
    if not rows:
        return DeadReconcileReport(running=0, finalized=0)

    status_by_wf = await status_reader([r[2] for r in rows])
    to_finalize: list[tuple[str, str, int, str]] = []  # (activation, room, decisions, error)
    for activation_id, room_id, workflow_id, decisions, started_ts, created_ts in rows:
        # Anchor the grace window on the activation's own start (creation if it
        # never started) so a long-running worker does not accumulate a growing
        # grace per activation.
        anchor_ts = started_ts or created_ts or now_ts
        verdict = _deadness(
            status_by_wf.get(workflow_id),
            executor_id=executor_id,
            grace_deadline=anchor_ts + grace_s,
            now_ts=now_ts,
        )
        if verdict in (WorkflowDeadness.DEAD, WorkflowDeadness.DEAD_AFTER_GRACE):
            to_finalize.append((activation_id, room_id, decisions, f"workflow dead: {workflow_id}"))

    finalized = 0
    for activation_id, room_id, decisions, error in to_finalize:
        try:
            await mutation_service.finalize_activation(
                room_id=room_id,
                activation_id=activation_id,
                state=ActivationState.failed,
                error=error[:2000],
                decision_counter=decisions,
            )
            finalized += 1
        except ValueError:
            # Already finalized (raced the workflow's own finalizer) — the
            # activation is terminal, which is all this pass requires.
            pass
    return DeadReconcileReport(running=len(rows), finalized=finalized)


def _deadness(
    status: tuple[str, str | None] | None,
    *,
    executor_id: str,
    grace_deadline: float,
    now_ts: float,
) -> str:
    """The liveness verdict for one workflow status (or its absence)."""
    if status is None:
        # No row yet: a just-dispatched activation may not be committed.
        return WorkflowDeadness.DEAD_AFTER_GRACE if now_ts >= grace_deadline else WorkflowDeadness.LIVE
    wf_status, wf_executor = status
    if wf_status in _TERMINAL_DEAD:
        return WorkflowDeadness.DEAD
    if wf_status == "ERROR":
        if wf_executor is not None and wf_executor != executor_id:
            return WorkflowDeadness.DEAD
        # Owned by this live worker: DBOS recovery may still be acting.
        return WorkflowDeadness.DEAD_AFTER_GRACE if now_ts >= grace_deadline else WorkflowDeadness.LIVE
    # SUCCESS / PENDING / ENQUEUED / DELAYED / SUSPENDED: never dead.
    return WorkflowDeadness.LIVE


__all__ = [
    "WorkflowDeadness",
    "DeadReconcileReport",
    "StatusReader",
    "reconcile_dead_activations",
    "make_live_status_reader",
]
