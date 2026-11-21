"""T3.5 — activation worker + startup recovery (spec §9.1/§9.5).

The worker boots a DBOS instance, recovers interrupted workflows through
the pinned integration's supported procedure (``recover_workflows``), runs
the §9.5 startup reconciliation, then dispatches queued activations onto
the durable activation queue. ``run_workflow`` coordinates from step
snapshots only — the workflow body never busy-loops over database state
(§9.1).

Reconciliation (spec §9.5, in order):
  1. Recover compatible DBOS workflows.
  2. Reconcile queued/running activations with workflow states.
  3. Mark abandoned physical requests ``interrupted`` (usage uncertain).
  4. Reuse completed stored outcomes and effect receipts (step bodies do
     this by construction — verified, nothing to do here).
  5. Restore claimed wake items for cancelled/unrecoverable activations.
  6. Reclaim expired outbox leases safely.
  7. Finalize orphaned step permits to paused.
  8. Honor persistent global/thermal holds; NEVER clear one because the
     process restarted.
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from dbos import DBOS, Queue, SetWorkflowID
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import (
    Activation,
    ActivationState,
    ModelCall,
    ModelOutcome,
    ModelResponse,
    Room,
    RoomStatus,
    SystemState,
    WakeItem,
    WakeState,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.gateway import FakeGateway, LiveGateway, ModelGateway
from agora.runtime.dispatcher import ActivationDispatcher, DispatchReport
from agora.runtime.gate import InferenceGate
from agora.runtime.scheduler import Scheduler
from agora.runtime.workflow import WORKFLOW_VERSION, run_activation
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.settings import AgoraSettings, load_settings

QUEUE_NAME = "agora-activations"


def _utcnow_iso() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).isoformat()


@dataclass
class ReconcileReport:
    """Summary of one startup reconciliation (§9.5) — assertable in tests."""

    recovered_workflows: int
    interrupted_requests: int
    restored_wake_items: int
    reclaimed_outbox: int
    finalized_step_permits: int
    holds_active: bool


class Worker:
    """Process-level durable worker: DBOS instance + activation queue."""

    def __init__(
        self,
        settings: AgoraSettings,
        session_factory: Callable[[], AsyncSession],
        mutation_service: MutationService,
        gateway: ModelGateway,
        *,
        executor_id: str | None = None,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._mutation = mutation_service
        self._gateway = gateway
        self._executor_id = executor_id or f"agora-worker-{uuid.uuid4().hex[:12]}"
        self._queue: Queue | None = None
        self._dispatcher: ActivationDispatcher | None = None
        self._gate = InferenceGate(settings)
        self._started = False

    @property
    def executor_id(self) -> str:
        return self._executor_id

    async def start(self, *, reconcile: bool = True) -> ReconcileReport:
        """Boot DBOS, recover, reconcile, and register the queue.

        Reconciling before dispatch guarantees a restarted worker never
        schedules work over a hold and never leaves the previous process's
        interrupted state dangling (§9.5).
        """
        from agora.runtime import workflow as _wf

        _wf.configure(
            session_factory=self._session_factory,
            mutation_service=self._mutation,
            gateway=self._gateway,
            settings=self._settings,
            gate=self._gate,
        )
        DBOS(
            config={
                "name": "agora",
                "system_database_url": self._settings.DBOS_SYSTEM_DATABASE_URL,
                "application_version": f"agora-{WORKFLOW_VERSION}",
                "executor_id": self._executor_id,
                "log_level": os.environ.get("AGORA_FAULT_LOG") or "ERROR",
            }
        )
        DBOS.launch()
        report = await reconcile_on_startup(
            self._session_factory,
            self._mutation,
            self._settings,
            executor_id=self._executor_id,
        )
        self._queue = await DBOS.register_queue_async(
            QUEUE_NAME, concurrency=int(self._settings.AGORA_GLOBAL_ACTIVATION_SLOTS)
        )
        self._started = True
        return report

    def _require_queue(self) -> Queue:
        if self._queue is None:
            raise RuntimeError("worker not started")
        return self._queue

    async def enqueue_activation(self, activation_id: str) -> None:
        """Enqueue one activation as workflow ``act:<activation_id>`` (§9.1)."""
        queue = self._require_queue()
        with SetWorkflowID(f"act:{activation_id}"):
            await queue.enqueue_async(run_activation, activation_id)

    async def dispatch_pending(self, *, limit: int = 50) -> int:
        """Enqueue all queued activations, unless a global scheduling hold is
        set (§9.5: never dispatch over a hold). Used at startup/recovery for
        activations already in the queue; the normal path is
        :meth:`dispatch_outbox` (§11.4, the durable outbox intent)."""
        self._require_queue()
        async with self._session_factory() as session:
            held_row = (
                await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
            ).scalar_one()
            if held_row.scheduling_hold:
                return 0
            rows = (
                (
                    await session.execute(
                        select(Activation)
                        .where(Activation.state == ActivationState.queued)
                        .order_by(Activation.id)
                    )
                )
                .scalars()
                .all()
            )
            ids = [a.id for a in rows][:limit]
        for activation_id in ids:
            await self.enqueue_activation(activation_id)
        return len(ids)

    async def dispatch_outbox(self, *, limit: int | None = None) -> DispatchReport:
        """One §11.4 outbox dispatch pass (reclaim → claim → enqueue → ack).

        Enqueue deduplication: DBOS accepts a duplicate stable workflow ID
        but executes the workflow once (verified, T-REC-3), so a crash
        between enqueue and acknowledge cannot double-run an activation.
        """
        self._require_queue()
        dispatcher = self._require_dispatcher()
        return await dispatcher.run_pass(limit=limit)

    def _require_dispatcher(self) -> ActivationDispatcher:
        if self._dispatcher is None:
            self._dispatcher = ActivationDispatcher(
                self._settings,
                self._session_factory,
                self._mutation,
                self.enqueue_activation,
                owner=self._executor_id,
            )
        return self._dispatcher

    async def stop(self) -> None:
        """Tear down the DBOS instance and the gate connection (crash
        simulation in tests)."""
        if self._started:
            DBOS.destroy()
            self._started = False
        await self._gate.close()


async def reconcile_on_startup(
    session_factory: Callable[[], AsyncSession],
    mutation_service: MutationService,  # noqa: ARG001 - reserved for step-permit finalize
    settings: AgoraSettings,
    *,
    executor_id: str,
) -> ReconcileReport:
    """Run the §9.5 startup reconciliation. Caller must have launched DBOS
    (``recover_workflows`` runs first, inside this function)."""
    del mutation_service, settings
    # 1. Recover compatible workflows (pinned integration procedure):
    # re-enqueue this executor's PENDING workflows.
    handles = await DBOS.recover_workflows_async([executor_id])

    # 2/3. Reconcile activations; mark abandoned physical requests.
    # ModelCall rows carry no activation_id — they are scoped through the
    # logical_key prefix (act:<id>:decision:<d>:repair:<r>). A request is
    # ABANDONED when its attempt did not produce a persisted ModelResponse
    # (crash between the attempt record and the response commit — including
    # an ``ok`` attempt whose response never persisted): usage is uncertain,
    # so mark `interrupted` with an uncertainty note (§9.5). The recovery
    # re-dispatch reuses the recorder's upsert and refreshes the row, so the
    # retry attempt lands on the same stable (logical_key, attempt) identity.
    interrupted = 0
    async with session_factory() as session:
        running = (
            (await session.execute(select(Activation).where(Activation.state == ActivationState.running)))
            .scalars()
            .all()
        )
        for activation in running:
            completed = {
                (mr.decision_number, mr.repair_number)
                for mr in (
                    await session.execute(
                        select(ModelResponse.decision_number, ModelResponse.repair_number).where(
                            ModelResponse.activation_id == activation.id
                        )
                    )
                ).all()
            }
            prefix = f"act:{activation.id}:"
            calls = (
                (await session.execute(select(ModelCall).where(ModelCall.logical_key.startswith(prefix))))
                .scalars()
                .all()
            )
            abandoned: list[str] = []
            for call in calls:
                # Key format (llm.attempts.logical_key_for):
                #   act:<activation>:d<decision>           (repair 0)
                #   act:<activation>:d<decision>:r<repair>
                suffix = call.logical_key.removeprefix(prefix)
                parts = suffix.split(":")
                try:
                    decision_n = int(parts[0].removeprefix("d"))
                    repair_n = int(parts[1].removeprefix("r")) if len(parts) > 1 else 0
                except ValueError:
                    continue
                # Abandoned = an attempt with no persisted response. Covers
                # BOTH a non-ok attempt and the T-REC-1 case: an ``ok`` attempt
                # whose parsed response never committed before the crash. Only
                # RUNNING activations are scanned, so an in-flight ok-attempt
                # with a pending response can only appear post-crash.
                if (decision_n, repair_n) not in completed:
                    abandoned.append(call.id)
            if abandoned:
                await session.execute(
                    update(ModelCall)
                    .where(ModelCall.id.in_(abandoned))
                    .values(
                        outcome=ModelOutcome.interrupted,
                        uncertainty={
                            "reason": "interrupted_at_restart",
                            "usage_uncertain": True,
                            "marked_at": _utcnow_iso(),
                        },
                    )
                )
                interrupted += len(abandoned)
        await session.commit()

        # 5. Restore claimed wake items owned by cancelled activations.
        cancelled_ids = [
            a.id
            for a in (
                await session.execute(select(Activation).where(Activation.state == ActivationState.cancelled))
            )
            .scalars()
            .all()
        ]
        restored = 0
        for activation in (
            await session.execute(select(Activation).where(Activation.id.in_(cancelled_ids)))
        ).scalars():
            wake_ids = list(activation.wake_ids or [])
            if wake_ids:
                res = await session.execute(
                    update(WakeItem)
                    .where(
                        WakeItem.id.in_(wake_ids),
                        WakeItem.owning_activation_id == activation.id,
                        WakeItem.state == WakeState.claimed,
                    )
                    .values(state=WakeState.pending, owning_activation_id=None)
                )
                restored += res.rowcount or 0  # type: ignore[attr-defined]
        await session.commit()

    # 6. Reclaim expired outbox leases safely.
    from agora.services.outbox import OutboxService

    dispatcher = OutboxService(session_factory)
    reclaimed = await dispatcher.reclaim_expired(owner="recovery")

    # 7. Finalize orphaned step permits (rooms left in `stepping` with no
    #    running activation) to paused.
    async with session_factory() as session:
        stepping = (
            (await session.execute(select(Room).where(Room.status == RoomStatus.stepping))).scalars().all()
        )
        finalized = 0
        for room in stepping:
            running_count = (
                await session.execute(
                    select(Activation.id).where(
                        Activation.room_id == room.id, Activation.state == ActivationState.running
                    )
                )
            ).first()
            if running_count is None:
                room.status = RoomStatus.paused
                # Also clear the permit: a stale permit/activation would make
                # apply_step 409 (a step "in flight") after every restart.
                room.step_permit = None
                room.step_activation = None
                finalized += 1
        await session.commit()

    # 8. Honor persistent holds; never clear on restart.
    async with session_factory() as session:
        held = (
            await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
        ).scalar_one()
        holds_active = bool(held.scheduling_hold)

    return ReconcileReport(
        recovered_workflows=len(handles),
        interrupted_requests=interrupted,
        restored_wake_items=restored,
        reclaimed_outbox=reclaimed,
        finalized_step_permits=finalized,
        holds_active=holds_active,
    )


# --- process main (T4.5): `python -m agora.runtime.worker` -------------------


def _dev_fake_gateway(settings: AgoraSettings) -> FakeGateway:
    """Dev fake gateway: a VALID write_note batch by default.

    The bare `FakeGateway()` default (`{"content":"ok"}`) is a structural
    rejection (the controller parses batch JSON), so a dev run with it
    completes zero decisions and produces no forum posts — which makes the
    T4.5 acceptance (pause blocks posts, resume continues) unobservable.
    The dev worker therefore returns a valid one-note batch; an optional
    per-call delay (AGORA_FAKE_DELAY_S) stretches activations so the
    operator can pause mid-run.
    """
    import json

    batch = json.dumps(
        {
            "schema_version": 1,
            "summary": "dev fake note",
            "actions": [{"type": "write_note", "content": "dev run note"}],
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    delay = float(settings.AGORA_FAKE_DELAY_S or 0.0)
    entry: dict[str, Any] = {"content": batch}
    if delay > 0:
        entry = {"delay": delay, "content": batch}
    return FakeGateway(default=[entry])


def _make_gateway(settings: AgoraSettings) -> ModelGateway:
    """Fake by default; live is opt-in AND capability-gated.

    Capability reports are pending T7.x, so the live gate is honestly
    closed until then (a refusing gate dispatches zero live calls).
    """
    if settings.model_is_fake:
        return _dev_fake_gateway(settings)
    return LiveGateway(
        settings.AGORA_MODEL_BASE_URL,
        settings.AGORA_MODEL_API_KEY,
        capability_ok=lambda: False,  # no passing capability report (T7.x)
    )


async def _worker_main() -> None:
    """Boot the durable worker and run the scheduler + outbox passes.

    Loop (every ``AGORA_WORKER_TICK_S``): one ``Scheduler.run_once`` pass
    (wakes -> activations, honors holds) + one ``dispatch_outbox`` pass
    (outbox -> DBOS workflows). Both passes are idempotent and no-op over
    a global scheduling hold (§9.5/§11.4), so pause/kill fencing is honored
    within one tick. Startup recovery + reconciliation happen in
    ``Worker.start`` before the first pass.
    """
    import asyncio
    import contextlib
    import logging
    import signal

    settings = load_settings()
    engine = make_engine(settings)
    session_factory = make_session_factory(engine)
    mutation_service = MutationService(session_factory)
    scheduler = Scheduler(settings, session_factory)
    worker = Worker(
        settings,
        session_factory,
        mutation_service,
        _make_gateway(settings),
    )
    log = logging.getLogger("agora.worker")
    report = await worker.start(reconcile=True)
    log.info(
        "worker started: executor=%s recovered=%d interrupted=%d holds_active=%s",
        worker.executor_id,
        report.recovered_workflows,
        report.interrupted_requests,
        report.holds_active,
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):  # non-Unix
            loop.add_signal_handler(sig, stop.set)
    tick = settings.AGORA_WORKER_TICK_S
    while not stop.is_set():
        started = time.monotonic()
        sched = await scheduler.run_once()
        dispatch = await worker.dispatch_outbox()
        if sched.scheduled or dispatch.enqueued:
            log.info(
                "pass: scheduler scheduled=%d dispatch enqueued=%d acked=%d",
                sched.scheduled,
                dispatch.enqueued,
                dispatch.acked,
            )
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=max(0.05, tick - (time.monotonic() - started)))
    await worker.stop()
    await engine.dispose()
    log.info("worker stopped cleanly")


def main() -> None:
    import asyncio
    import logging

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    asyncio.run(_worker_main())


if __name__ == "__main__":
    main()
