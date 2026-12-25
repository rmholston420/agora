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

import asyncio
import os
import socket
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from dbos import DBOS, Queue, SetWorkflowID
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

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
from agora.llm.gateway import (
    FakeGateway,
    GatewayResult,
    LiveGateway,
    ModelGateway,
    ModelRequest,
)
from agora.runtime.consequential_dispatcher import (
    ConsequentialDispatcher,
    ConsequentialDispatchReport,
)
from agora.runtime.dispatcher import ActivationDispatcher, DispatchReport
from agora.runtime.experiment_workflow import (
    EXPERIMENT_GPU_QUEUE_NAME,
    EXPERIMENT_QUEUE_NAME,
    run_experiment,  # noqa: F401  (DBOS registration)
)
from agora.runtime.gate import InferenceGate
from agora.runtime.gather_workflow import GATHER_QUEUE_NAME, run_gather  # noqa: F401  (DBOS registration)
from agora.runtime.phase_exit import PhaseExitDriver
from agora.runtime.reconcile_code_version import reconcile_on_recovery
from agora.runtime.reconcile_dangling_budgets import reconcile_dangling_budgets
from agora.runtime.reconcile_dead import make_live_status_reader, reconcile_dead_activations
from agora.runtime.reconcile_detached import (
    make_orphan_status_reader,
    reconcile_detached_states,
)
from agora.runtime.reconcile_missing_closures import reconcile_missing_closures
from agora.runtime.scheduler import Scheduler
from agora.runtime.statistics_workflow import (  # noqa: F401  (DBOS registration)
    STATISTICS_QUEUE_NAME,
    run_model,
)
from agora.runtime.tools import tool_gate_for
from agora.runtime.workflow import WORKFLOW_VERSION, run_activation
from agora.services.budgets import BudgetLedger
from agora.services.capability_test import CapabilityTestProcessor
from agora.services.evidence_injection import EvidenceInjectionProcessor
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.settings import AgoraSettings, load_settings
from agora.tools.browser_fetch import build_web_fetcher
from agora.tools.dev_fixture import DevEvidenceFixtureServer
from agora.tools.transport import HardenedFetcher, web_extract_content_types

QUEUE_NAME = "agora-activations"


def _utcnow_iso() -> str:
    from datetime import UTC, datetime

    return datetime.now(UTC).isoformat()


def _default_executor_id(settings: AgoraSettings) -> str:
    """Stable DBOS executor id for the default (non-explicit) path.

    Motion 03-F6 / ADR-0015 (operator-authorized A1): the old random
    per-launch id (``agora-worker-<uuid>``) meant a restarted worker could
    not recover its OWN interrupted PENDING workflows — ``recover_workflows``
    is executor-scoped, so a mid-run upgrade (a restart that leaves a PENDING
    workflow) replayed nothing, and the F6 recovery reconcile had nothing to
    repair. An explicit ``AGORA_EXECUTOR_ID`` wins; otherwise the id is
    derived from the hostname, which a ``docker restart`` of the same
    container preserves (so a restart sees the prior process's PENDINGs).
    Random is a last resort only if the hostname is unavailable.
    """
    explicit = settings.AGORA_EXECUTOR_ID.strip()
    if explicit:
        return explicit
    host = socket.gethostname().strip()
    if host:
        return f"agora-worker-{host}"
    return f"agora-worker-{uuid.uuid4().hex[:12]}"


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
        session_factory: async_sessionmaker[AsyncSession],
        mutation_service: MutationService,
        gateway: ModelGateway,
        *,
        executor_id: str | None = None,
        gpu_snapshot: Callable[[], Any] | None = None,
        live_capability_ok: bool = False,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._mutation = mutation_service
        self._gateway = gateway
        # A1 (Motion 03-F6 / ADR-0015, operator-authorized): stable DBOS
        # executor id. Explicit arg (tests/fault-runner) > settings (which
        # pydantic-settings populates from the AGORA_EXECUTOR_ID env) > a
        # hostname-stable default (see _default_executor_id).
        self._executor_id = executor_id or _default_executor_id(settings)
        # P9.6/ADR-0041: the deployment live-authorization tripwire — shared
        # by the boot-time gateway (P7) and every EXTERNAL endpoint gateway
        # resolved at dispatch (external dispatch is live dispatch).
        self._live_capability_ok = live_capability_ok
        self._queue: Queue | None = None
        self._dispatcher: ActivationDispatcher | None = None
        self._consequential_dispatcher: ConsequentialDispatcher | None = None
        self._gate = InferenceGate(settings)
        self._tool_gate = tool_gate_for(settings)
        #: §19.2: per-attempt GPU snapshot reader (the T7.2 sampler), or None
        #: when GPU telemetry is disabled/unavailable.
        self._gpu_snapshot = gpu_snapshot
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
            tool_gate=self._tool_gate,
            budget_ledger=BudgetLedger(),
            gpu_snapshot=self._gpu_snapshot,
            live_capability_ok=self._live_capability_ok,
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
        # ADR-0091: uncapped gathers — one at a time (fetch-heavy, shared
        # transport/evidence store); the sync API stays 300s-capped.
        await DBOS.register_queue_async(GATHER_QUEUE_NAME, concurrency=1)
        # ADR-0090 GPU scheduling: general experiments may run in
        # parallel; GPU-exclusive ones serialize on one queue.
        await DBOS.register_queue_async(EXPERIMENT_QUEUE_NAME, concurrency=2)
        await DBOS.register_queue_async(EXPERIMENT_GPU_QUEUE_NAME, concurrency=1)
        # ADR-0093: statistics runs — allowlisted plugins, one at a time.
        await DBOS.register_queue_async(STATISTICS_QUEUE_NAME, concurrency=1)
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

    def _require_consequential_dispatcher(self) -> ConsequentialDispatcher:
        if self._consequential_dispatcher is None:
            self._consequential_dispatcher = ConsequentialDispatcher(
                self._settings,
                self._session_factory,
                self._mutation,
                owner=f"{self._executor_id}-conseq",
            )
        return self._consequential_dispatcher

    async def dispatch_consequential(self, *, limit: int | None = None) -> ConsequentialDispatchReport:
        """P9.7 / ADR-0042: one consequential outbox pass — re-issue the
        trust-domain external HTTP calls for consumed consequential actions.
        No-op (claimed=0) when nothing is due; honors a global hold like the
        activation dispatcher."""
        return await self._require_consequential_dispatcher().run_pass(limit=limit)

    async def stop(self) -> None:
        """Tear down the DBOS instance and the gate connection (crash
        simulation in tests)."""
        if self._started:
            DBOS.destroy()
            self._started = False
        await self._gate.close()
        await self._tool_gate.close()


async def reconcile_on_startup(
    session_factory: async_sessionmaker[AsyncSession],
    mutation_service: MutationService,  # noqa: ARG001 - reserved for step-permit finalize
    settings: AgoraSettings,
    *,
    executor_id: str,
) -> ReconcileReport:
    """Run the §9.5 startup reconciliation. Caller must have launched DBOS
    (``recover_workflows`` runs first, inside this function)."""
    del mutation_service
    # Motion 03-F6 / ADR-0015 option (c): the code-version recovery reconcile
    # MUST run BEFORE recover_workflows re-enqueues the PENDING workflows — a
    # flagged step's DBOS checkpoint is invalidated here so the recovery
    # replay re-executes ONLY it (non-flagged steps' store authority stands).
    # No-op unless AGORA_FEATURE_F6_CODE_RECONCILE is open (feature-gated
    # inside); best-effort containment so a reconcile failure can never block
    # startup recovery.
    if settings.AGORA_FEATURE_F6_CODE_RECONCILE:
        try:
            f6_report = await reconcile_on_recovery(session_factory, settings)
            if f6_report.activations:
                import logging

                logging.getLogger(__name__).info(
                    "F6 code-version recovery reconcile: %s activation(s), "
                    "%s flagged, %s invalidated, %s trust decision(s)",
                    f6_report.activations,
                    f6_report.flagged,
                    f6_report.invalidated,
                    f6_report.trust,
                )
        except Exception as exc:  # noqa: BLE001 - must not block startup
            import logging

            logging.getLogger(__name__).error("F6 recovery reconcile failed: %s", exc)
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
    """Dev fake gateway (T4.5/T4.6): a VALID batch by default, phase-aware.

    The bare `FakeGateway()` default (`{"content":"ok"}`) is a structural
    rejection (the controller parses batch JSON), so a dev run with it
    completes zero decisions and produces no forum posts — which makes the
    T4.5 acceptance (pause blocks posts, resume continues) unobservable.
    The dev worker therefore returns a valid batch in every agent phase.

    T4.6: in INDEPENDENT/FOLLOWUP the batch ALSO proposes a claim with NO
    evidence — the canonical §18.1 evidence gap, so a closed run's synthesis
    is explicitly partial ("do not falsely claim supported evidence"). A
    per-call delay (AGORA_FAKE_DELAY_S) stretches activations so the operator
    can pause mid-run (T4.5).
    """
    return _DevPhaseGateway(delay=float(settings.AGORA_FAKE_DELAY_S or 0.0), phase_of=_dev_batch)


def _dev_batch(req: ModelRequest) -> str:
    """The dev fake's batch for one decision — phase-aware (see above).

    The phase rides in the model-visible run frame, rendered as a single
    ``# Run frame`` JSON line (``{"mode":...,"phase":"INDEPENDENT",...}``,
    ``sort_keys=True``). Parse that frame object rather than assuming a field
    order — the run frame is the sole model-visible source of the ``phase`` key.

    P6 / §21.2: in INDEPENDENT/FOLLOWUP the batch ALSO publishes a post that
    CITES a passage — the passage id and the quote are parsed from THIS
    request's own evidence section (authorized context), never from global
    state. A dev run whose context contains no granted passage behaves as
    before (note + claim, no citation).
    """
    import json

    ph = ""
    for m in req.messages:
        content = m.get("content")
        if not isinstance(content, str):
            continue
        lines = content.splitlines()
        for i, line in enumerate(lines):
            if line.strip() == "# Run frame" and i + 1 < len(lines):
                try:
                    ph = str(json.loads(lines[i + 1]).get("phase", ""))
                except ValueError:
                    ph = ""
                break
        if ph:
            break
    actions: list[dict[str, Any]] = [{"type": "write_note", "content": f"dev run note ({ph})"}]
    if ph in ("INDEPENDENT", "FOLLOWUP"):
        actions.append(
            {
                "type": "propose_claim",
                "statement": "The dev run's leading hypothesis holds under the accepted frame.",
                "confidence": "low",
            }
        )
        cite = _evidence_citation(req)
        if cite is not None:
            passage_id, quote = cite
            actions.append(
                {
                    "type": "publish_post",
                    "new_thread_title": "Dev evidence finding",
                    "kind": "finding",
                    "body": (
                        "The injected fixture document states this directly; the "
                        "quoted passage below is cited from my authorized context."
                    ),
                    "citations": [
                        {
                            "passage_id": passage_id,
                            "quote": quote,
                            "relation": "supports",
                        }
                    ],
                }
            )
    return json.dumps(
        {"schema_version": 1, "summary": f"dev fake ({ph})", "actions": actions},
        sort_keys=True,
        separators=(",", ":"),
    )


def _evidence_citation(req: ModelRequest) -> tuple[str, str] | None:
    """Pick one citable (passage_id, quote) from THIS request's evidence
    section — §21.2 "resolve fixture references only from authorized
    context". Returns None when the context carries no passage (the run
    then stays citation-free, exactly as a live model would).

    Decoding is the exact inverse of the §10.1 wrapper: ``\\`` -> a literal
    backslash, ``\\⟩`` -> a literal closer, and the first BARE closer ends
    the item. (The renderer's escape is lossy only for adjacent closers —
    presentation, never enforcement; the controller's stored text is
    authoritative.) The quote is a verbatim substring of the rendered
    passage text, which is a prefix/focus-window slice of the stored passage
    — so it always verifies as ``exact_match`` against the full stored text
    (§13.1)."""
    import re

    uuid36 = re.compile(r"^[0-9a-f-]{36}$")
    for m in req.messages:
        content = m.get("content")
        if not isinstance(content, str) or "## evidence" not in content:
            continue
        start = content.find("## evidence")
        end = content.find("\n## ", start + 1)
        section = content[start : end if end >= 0 else len(content)]
        idx = 0
        while (p := section.find("⟨passage:", idx)) >= 0:
            gt = section.find(">", p + len("⟨passage:"))
            if gt < 0:
                break
            ident = section[p + len("⟨passage:") : gt]
            idx = gt + 1
            if not uuid36.match(ident):
                continue  # not a passage row id (legacy rendering)
            item = _decode_wrapped(section, gt + 1)
            quote = _plain_run(item)
            if quote is not None:
                return ident, quote
    return None


def _decode_wrapped(text: str, start: int) -> str:
    """Decode one wrapped item's escaped content from `start` up to the
    first BARE closer (the ``⟩`` that terminates the wrapper)."""
    out: list[str] = []
    i = start
    n = len(text)
    while i < n:
        c = text[i]
        if c == "\\":
            if i + 1 < n and text[i + 1] == "\\":
                out.append("\\")
                i += 2
            else:
                out.append("⟩")  # escaped closer
                i += 1
        elif c == "⟩":
            return "".join(out)  # bare closer: item terminator
        else:
            out.append(c)
            i += 1
    return "".join(out)  # unterminated (shouldn't happen for built items)


def _plain_run(text: str) -> str | None:
    """A deterministic verbatim quote: the first run of printable ASCII
    (word chars + single spaces) of at least 10 chars, taken up to its first
    60 chars. The run is contiguous in the (possibly focus-windowed) rendered
    passage, so the quote is always an exact substring of the stored passage."""
    best: str | None = None
    cur = ""
    for ch in text:
        if ch.isascii() and (ch.isalnum() or ch == " "):
            cur += ch
        else:
            if best is None and len(cur) >= 10:
                best = cur[:60]
            cur = ""
    if best is None and len(cur) >= 10:
        best = cur[:60]
    if best is None:
        return None
    return best.strip()


def _objective_repair_probe(req: ModelRequest) -> bool:
    """True when this request's context carries the T4.4 e2e repair sentinel.

    The operator's framing objective is stored as a ``Post`` (kind=framing,
    §16.2 POST /rooms/{id}/frame) and rendered into the model-visible posts
    section, so the probe scans every message's content for the sentinel.
    The framing body wraps the objective's values joined with spaces, so the
    sentinel (ASCII word chars + underscores, no escape-sensitive glyphs)
    survives the data wrapper verbatim."""
    for m in req.messages:
        content = m.get("content")
        if isinstance(content, str) and REPAIR_PROBE_SENTINEL in content:
            return True
    return False


#: Sentinel the T4.4 activity e2e writes into the framing objective to
#: trigger the dev-fake repair probe (§16.6 "Seed controls fake behavior").
REPAIR_PROBE_SENTINEL = "AGORA_E2E_REPAIR_PROBE"


class _DevPhaseGateway(FakeGateway):
    """Dev fake that builds its batch from the REQUEST (phase-aware) instead
    of a static script. Only ever returns ``ok`` (optionally after a delay) —
    the hang/error primitives are unused in dev, so this overrides
    :meth:`complete` rather than composing the parent's script table."""

    def __init__(self, *, delay: float, phase_of: Callable[[ModelRequest], str]) -> None:
        super().__init__()
        self._delay = delay
        self._phase_of = phase_of

    async def complete(self, req: ModelRequest, *, cancel: asyncio.Event | None = None) -> GatewayResult:
        started = time.monotonic()
        self.dispatches.append(req.logical_key)
        content = self._phase_of(req)
        # §16.6 dev probe ("Seed controls fake behavior"): when a run's
        # objective carries the repair sentinel, the first two PHYSICAL
        # attempts for that logical key return malformed batch JSON (a
        # structural rejection -> invalid_output) and the third is the normal
        # valid batch. This drives the REAL AttemptRunner repair loop
        # (invalid_output, invalid_output, ok) into a FRESH activation, so the
        # T4.4 inspector e2e never depends on drifted shared-DB state.
        if _objective_repair_probe(req) and len([d for d in self.dispatches if d == req.logical_key]) <= 2:
            content = "dev repair probe: this is not a valid action batch"
        if self._delay > 0:
            if cancel is None:
                await asyncio.sleep(self._delay)
            else:
                deadline = time.monotonic() + self._delay
                while not cancel.is_set():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    await asyncio.sleep(min(0.02, remaining))
                if cancel.is_set():
                    return GatewayResult(
                        outcome=ModelOutcome.cancelled, elapsed_ms=int((time.monotonic() - started) * 1000)
                    )
        return GatewayResult(
            outcome=ModelOutcome.ok,
            content=content,
            usage={"prompt_tokens": 1, "completion_tokens": 1},
            finish_reason="stop",
            raw=content,
            elapsed_ms=int((time.monotonic() - started) * 1000),
        )


def _make_gateway(settings: AgoraSettings, *, live_capability_ok: bool) -> ModelGateway:
    """Fake by default; live is opt-in AND capability-gated.

    The live gateway's zero-arg tripwire is the deployment-level capability
    switch (P7 wiring, §21.5): open only when this deployment has a USABLE
    capability report for a profile version targeting the live endpoint
    (resolved at boot by ``_endpoint_capability_demonstrated``). The
    authoritative per-profile-version gate (``workflow._profile_capability_ok``,
    §21.5) still runs on every activation, so this tripwire is coarse
    defense-in-depth, not the precise gate.
    """
    if settings.model_is_fake:
        return _dev_fake_gateway(settings)
    return LiveGateway(
        settings.AGORA_MODEL_BASE_URL,
        settings.AGORA_MODEL_API_KEY,
        capability_ok=lambda: live_capability_ok,
    )


async def _endpoint_capability_demonstrated(
    session_factory: async_sessionmaker[AsyncSession], settings: AgoraSettings
) -> bool:
    """§21.5 deployment-level capability tripwire.

    True iff some profile version whose endpoint matches the configured live
    endpoint has a USABLE capability report (existence check — "capability
    demonstrated on this endpoint"). A later failing probe on a *different*
    version must not close the deployment; the precise per-version gate
    (``workflow._profile_capability_ok``) re-checks each agent's own version
    on every activation, so a stale/failed report still blocks that version.
    """
    from sqlalchemy import func, select

    from agora.db.models import CapabilityReport, ModelProfileVersion
    from agora.db.session import session_scope

    endpoint = settings.AGORA_MODEL_BASE_URL.rstrip("/")
    async with session_scope(session_factory) as session:
        demonstrated = (
            (
                await session.execute(
                    select(CapabilityReport.id)
                    .where(
                        CapabilityReport.usable.is_(True),
                        CapabilityReport.profile_version_id.in_(
                            select(ModelProfileVersion.id).where(
                                func.rtrim(ModelProfileVersion.endpoint, "/") == endpoint
                            )
                        ),
                    )
                    .limit(1)
                )
            )
            .scalars()
            .first()
        )
    return demonstrated is not None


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
    phase_exit = PhaseExitDriver(session_factory)
    # SOC-5 (ADR-0061 §8, D8): the demand-driven attention producer + the
    # commit_failure worker caller. Bounded FORUM sessions are demand-driven,
    # not cadence-driven — this pass turns COMMITTED forum content into
    # attention groups + passive notifications + `scheduled` wakes (NO model),
    # and the T3.6 scheduler (below) consumes those wakes into activations.
    # Both are mode-gated (AGORA_SOC_FORUM_ENABLED, default off until SOC-G2)
    # so every pass is a no-op until the operator opens the mode.
    from agora.runtime.social_scheduler import ForumFailureReconciler, SocialAttentionScheduler

    social_scheduler = SocialAttentionScheduler(settings, session_factory)
    failure_reconciler = ForumFailureReconciler(settings, session_factory)
    # SDX S3 / ADR-SDX-007 (§7.2): the deterministic dynamics pass — edge
    # projection + metric snapshots + one snapshot event per changed room.
    # No model calls. Flag-gated (AGORA_FEATURE_SOCIAL_DYNAMICS, default off)
    # so the pass is a no-op until the operator opens SDX; the room-level
    # inputs_digest unique constraint makes a no-change tick a no-op, so a
    # per-tick cadence is safe (spec: after each session close + hourly).
    from agora.services.dynamics_recompute import DynamicsRecompute

    dynamics = DynamicsRecompute(settings, session_factory)
    # SDX S5 / ADR-SDX-011 (§5.3): the deterministic standing (contribution
    # record) pass — per-agent axis snapshots (7 axes, counts + bounded
    # rates, never a composite) + one snapshot event per changed room.
    # No model calls. Flag-gated (AGORA_FEATURE_SOCIAL_DYNAMICS, default
    # off) so the pass is a no-op until the operator opens SDX; the
    # (room, agent, formula_version, inputs_digest) unique constraint makes
    # a no-change tick a no-op (spec: after each session closure + nightly).
    from agora.services.standing_recompute import StandingRecompute

    standing = StandingRecompute(settings, session_factory)
    # SDX S3 T3.3–T3.5 / ADR-SDX-007: the deterministic alert + intervention
    # convergence pass. Runs AFTER the recompute pass each tick (it reads the
    # recompute's CURRENT metric snapshots); no model calls; flag-gated.
    from agora.services.dynamics_alerts import DynamicsAlertEngine

    dynamics_alerts = DynamicsAlertEngine(settings, session_factory)
    # SDX S4 / spec §8 (ADR-SDX-008): the deterministic moderation screen —
    # duplicate/reference/rate/injection/low-information signals + the §8.5
    # immediate quarantine for a HIGH injection pre-screen. No model calls;
    # flag-gated (AGORA_FEATURE_SOCIAL_DYNAMICS, default off) and no-op under
    # a hold; the per-signal unique key makes re-screening idempotent, so a
    # per-tick cadence is safe. Review wakes (semantic cases) are claimed by
    # the T3.6 scheduler under the separate moderation allowance (T-SDX-27).
    from agora.services.moderation import ModerationService

    moderation = ModerationService(session_factory=session_factory, settings=settings)
    # ADR-0061 (SOC-3, Option A): the ADR-0039 OpenForumScheduler cadence
    # producer is RETIRED — the `scheduled` wake reason stays defined. As of
    # SOC-5 the demand-driven attention pass (above) repurposes the cadence
    # producer slot: it creates `scheduled` wakes from COMMITTED forum content
    # (demand-driven, mode-gated), replacing the retired cadence. Bounded FORUM
    # sessions are demand-driven (operator + SOC-5 attention), not cadence-driven.
    status_reader = make_live_status_reader(settings)
    # §9.5 step 2b: the detached-state reader (same dbos.workflow_status
    # contract) decides orphan liveness for queued activations.
    orphan_status_reader = make_orphan_status_reader(settings)
    # §15.6: operator evidence injection is async bounded work on the worker.
    # Fake mode is NOT hermetic with respect to the operator's fixture: the
    # dev worker serves the §16.6 evidence document on loopback and the
    # fetcher carries the §12.3 loopback fixture exemption (dev-exempted),
    # so `inject-evidence` drives the REAL fetch -> extract -> grant pipeline
    # and a fake run has citable passages (§21.2). Outside dev the exemption
    # is rejected at startup (SEC-4), so a public fetch in non-dev is a typed
    # denial unless the operator configured the public policy.
    _fixture_server: DevEvidenceFixtureServer | None = None
    if settings.AGORA_MODEL_FAKE:
        _fixture_server = DevEvidenceFixtureServer(settings.AGORA_DEV_FIXTURE_PORT)
        _fixture_server.start()  # busy port -> OSError -> startup failure (visible)
    injection = EvidenceInjectionProcessor(
        session_factory,
        # P9.3 / ADR-0038 + P9.5 / ADR-0040: the operator's injection fetcher
        # is the SAME web-extraction policy as the tool path. In fake mode the
        # processor is NOT hermetic w.r.t. the fixture (§21.2: a fake run has
        # citable passages), so it always gets a real fetcher against the
        # loopback fixture — never a renderer. In live mode the operator's
        # transport choice (raw fetch vs isolated browser) applies, via the
        # single build_web_fetcher seam.
        fetcher=(
            HardenedFetcher.from_settings(
                settings,
                content_types=web_extract_content_types(
                    allow_pdf=settings.AGORA_FETCH_ALLOW_PDF,
                    allow_documents=settings.AGORA_FETCH_ALLOW_DOCUMENTS,
                ),
            )
            if settings.AGORA_MODEL_FAKE
            else build_web_fetcher(
                settings,
                content_types=web_extract_content_types(
                    allow_pdf=settings.AGORA_FETCH_ALLOW_PDF,
                    allow_documents=settings.AGORA_FETCH_ALLOW_DOCUMENTS,
                ),
            )
        ),
        pdf_max_pages=settings.AGORA_FETCH_PDF_MAX_PAGES,
        doc_max_chapters=settings.AGORA_FETCH_EPUB_MAX_CHAPTERS,
    )
    # T7.1 / §21.5: authorized asynchronous capability runs. The processor
    # terminal-denies unless the worker runs with AGORA_LIVE=1 +
    # AGORA_LIVE_AUTH (operator authorization) — fake mode is an impossible
    # target by definition, so those jobs are stable typed denials.
    capability = CapabilityTestProcessor(
        session_factory,
        settings=settings,
        api_key=settings.AGORA_MODEL_API_KEY,
    )
    # T7.2 / §19.2: GPU monitoring starts BEFORE inference — the sampler
    # loop (default 2s) records device samples and drives the §19.3 thermal
    # guard (persist + audit hold/resume on system_state). NVML unavailable
    # → reported once, sampling disabled, no crash (§19.2); live acceptance
    # must then state missing coverage.
    from agora.llm import gpu_sampler

    # T7.3 / §19.1: optional bounded OTLP/Phoenix export. Spans are an
    # OPTIONAL projection (never recovery state); a dead exporter drops
    # batches on a bounded background queue and cannot fail a run. Disabled
    # (AGORA_OTEL_ENABLED=false) => no provider => no-op tracers, behavior
    # unchanged.
    from agora.telemetry import otel

    otel_provider = otel.start_otel(settings)
    gpu_sam = None
    if settings.AGORA_GPU_SAMPLER:
        # Fake mode: no physical inference touches the GPU, so no sample rows
        # (telemetry stays honest — nothing to cover); the guard still steps.
        _persist = None
        if not settings.AGORA_MODEL_FAKE:
            _persist = lambda row, transitions: gpu_sampler.persist_sample(  # noqa: E731
                session_factory, settings, row, transitions
            )
        gpu_sam = gpu_sampler.GpuSampler(settings, persist=_persist)
        gpu_sam.start()
    # P7 / §21.5: the live gateway tripwire is opened at boot only when this
    # deployment has a USABLE capability report for the live endpoint. The
    # precise per-version gate (workflow._profile_capability_ok) re-checks on
    # every activation; this switch is the deployment-level capability check
    # the LiveGateway contract defers to P7.
    live_capability_ok = False
    if not settings.model_is_fake and settings.AGORA_LIVE_DISPATCH:
        live_capability_ok = await _endpoint_capability_demonstrated(session_factory, settings)
    log = logging.getLogger("agora.worker")
    if not settings.model_is_fake:
        log.info(
            "live capability tripwire: open=%s (endpoint=%s)",
            live_capability_ok,
            settings.AGORA_MODEL_BASE_URL,
        )
    worker = Worker(
        settings,
        session_factory,
        mutation_service,
        _make_gateway(settings, live_capability_ok=live_capability_ok),
        gpu_snapshot=gpu_sam.snapshot if gpu_sam is not None else None,
        live_capability_ok=live_capability_ok,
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
        # SOC-5: the demand-driven attention producer runs BEFORE the
        # scheduler pass so its freshly-created `scheduled` wakes are consumed
        # (wakes -> activations) within the SAME tick. Both passes are
        # no-ops (mode gate closed) until SOC-G2 opens AGORA_SOC_FORUM_ENABLED.
        attn = await social_scheduler.run_pass()
        if attn.wakes_created or attn.notifications or attn.checkpoints_advanced:
            log.info(
                "attention: considered=%d groups=%d notifications=%d wakes=%d deferred=%d ckpt=%d",
                attn.considered,
                attn.attention_groups,
                attn.notifications,
                attn.wakes_created,
                attn.deferred,
                attn.checkpoints_advanced,
            )
        fail = await failure_reconciler.run_pass()
        if fail.finalized:
            log.info(
                "forum-failure: considered=%d finalized=%d reasons=%s",
                fail.considered,
                fail.finalized,
                fail.reasons,
            )
        # SDX S3: deterministic dynamics pass (no model calls). No-op when the
        # flag is closed or nothing changed (inputs_digest dedup); a changed
        # room emits exactly one sdx.metrics.snapshot event per new state.
        dyn = await dynamics.run_pass()
        if not dyn.disabled and (dyn.rooms or dyn.metrics_written):
            log.info(
                "dynamics: rooms=%d edges=%d metrics=%d events=%d held=%s",
                dyn.rooms,
                dyn.edges_upserted,
                dyn.metrics_written,
                dyn.snapshot_events,
                dyn.held,
            )
        # SDX S3 T3.3–T3.5: alert + intervention convergence (reads the
        # recompute's current metric snapshots). Idempotent: alert state is a
        # function of current metrics, events are digest-scoped, the audit log
        # is unique-constrained. No-op when the flag is closed.
        dart = await dynamics_alerts.run_pass()
        if not dart.disabled and (dart.alerts_opened or dart.interventions_logged):
            log.info(
                "dynamics-alerts: rooms=%d opened=%d resolved=%d logged=%d applied=%d",
                dart.rooms,
                dart.alerts_opened,
                dart.alerts_resolved,
                dart.interventions_logged,
                dart.interventions_applied,
            )
        # SDX S5: deterministic standing pass (no model calls). No-op when
        # the flag is closed or nothing changed (inputs_digest dedup); a
        # changed room emits exactly one sdx.standing.snapshot event.
        stnd = await standing.run_pass()
        if not stnd.disabled and (stnd.rooms or stnd.snapshots_written):
            log.info(
                "standing: rooms=%d snapshots=%d events=%d held=%s",
                stnd.rooms,
                stnd.snapshots_written,
                stnd.snapshot_events,
                stnd.held,
            )
        # SDX S4: deterministic moderation screen (no model calls). No-op
        # when the flag is closed or nothing changed (the signal unique key
        # suppresses re-screening); a newly opened case emits exactly one
        # digest-scoped moderation.case_opened event per case, and a review
        # wake is created for semantic cases (claimed by the scheduler
        # below under the separate moderation allowance, T-SDX-27).
        mod = await moderation.run_pass()
        if not mod["disabled"] and (mod["posts_screened"] or mod["cases_opened"] or mod["quarantined"]):
            log.info(
                "moderation: posts=%d signals=%d cases=%d quarantined=%d held=%s",
                mod["posts_screened"],
                mod["signals_recorded"],
                mod["cases_opened"],
                mod["quarantined"],
                mod["held"],
            )
        sched = await scheduler.run_once()
        dispatch = await worker.dispatch_outbox()
        # P9.7 / ADR-0042: re-issue trust-domain external HTTP calls for
        # consumed consequential actions. Separate kind-scoped pass; no-op when
        # nothing is due. Runs after the activation dispatch so both outbox
        # kinds are drained within one tick.
        conseq = await worker.dispatch_consequential()
        if conseq.claimed:
            log.info(
                "consequential: claimed=%d dispatched=%d failed=%d",
                conseq.claimed,
                conseq.dispatched,
                conseq.failed,
            )
        # §15.6: process due operator evidence-injection jobs (fetch ->
        # version + grant + event). Idempotent, no-op when nothing is due.
        inj = await injection.run_pass()
        if inj.processed:
            log.info(
                "injection: processed=%d completed=%d failed=%d", inj.processed, inj.completed, inj.failed
            )
        # ADR-0092: weekly evidence watch — at most one due watch per tick
        # (oldest scan first); no-op when no watches are due. Alerts only;
        # never reopens a room or revises a verdict.
        if getattr(settings, "AGORA_EVIDENCE_WATCH_ENABLED", True):
            from agora.services import evidence_watch as _watch
            from agora.services.evidence_gathering import build_production_adapters

            try:
                _sfn, _ffn = build_production_adapters(settings)
                for _alert in await _watch.scan_due_watches(session_factory, search_fn=_sfn, fetch_fn=_ffn):
                    log.info(
                        "evidence-watch: alert watch=%s new_unique=%d total=%d stopped=%s",
                        _alert.watch_id,
                        _alert.new_unique,
                        _alert.total_unique,
                        _alert.stopped_reason,
                    )
            except Exception:  # noqa: BLE001 — watch pass must never kill the worker loop
                log.exception("evidence-watch pass failed")
        # T7.1 / §21.5: process due authorized capability-test jobs. The
        # suite saturates the single :8090 slot, so at most one runs per
        # tick; a no-op when nothing is due (like the other passes).
        cap = await capability.run_pass()
        if cap.processed:
            log.info(
                "capability: processed=%d completed=%d failed=%d", cap.processed, cap.completed, cap.failed
            )
        # T4.6 / §14.5: advance opt-in runs whose phase is exhausted. After
        # the dispatch pass, so a just-enqueued activation is already counted
        # in flight (the driver cannot advance past live work).
        exit_rep = await phase_exit.run_pass()
        if exit_rep.advanced or exit_rep.closed:
            log.info(
                "phase-exit: considered=%d advanced=%d closed=%d",
                exit_rep.considered,
                exit_rep.advanced,
                exit_rep.closed,
            )
        # T4.6 / §9.5 step 2: reconcile activations against their workflow
        # states. A workflow whose step raised is terminally ERROR in DBOS and
        # is never auto-recovered — if its owning process died, the activation
        # stays `running` forever and pins a global activation slot. Finalize
        # it as failed so the capacity gate frees up. Conservative: never
        # touches live/queued/this-executor-recoverable workflows.
        dead_rep = await reconcile_dead_activations(
            session_factory,
            mutation_service,
            settings=settings,
            executor_id=worker.executor_id,
            status_reader=status_reader,
        )
        if dead_rep.finalized:
            log.info(
                "reconcile: running=%d finalized_dead=%d",
                dead_rep.running,
                dead_rep.finalized,
            )
        # §9.5 step 2b: reconcile DETACHED states — orphaned `queued`
        # activations (no outbox intent AND no DBOS workflow, past grace) that
        # pin the global activation slot forever, and detached nonterminal runs
        # (room idle/paused, active_run_id no longer pointing at them) that no
        # operator control or scheduler pass can move. Conservative + idempotent;
        # wrapped in containment so a transient DB error skips this pass rather
        # than killing the worker (per-pass robustness, MAJOR-5 class).
        try:
            detached_rep = await reconcile_detached_states(
                session_factory,
                settings=settings,
                status_reader=orphan_status_reader,
            )
            if detached_rep.orphan_cancelled or detached_rep.detached_closed:
                log.info(
                    "reconcile-detached: queued_considered=%d orphan_cancelled=%d "
                    "detached_considered=%d detached_closed=%d",
                    detached_rep.orphan_queued,
                    detached_rep.orphan_cancelled,
                    detached_rep.detached_runs,
                    detached_rep.detached_closed,
                )
        except Exception:  # noqa: BLE001 - degrade to a skipped pass, never kill the loop
            log.exception("reconcile-detached pass failed; skipping this tick")
        # §9.5 step 2c: reconcile DANGLING budget reservations. A model step
        # reserves budget before inference and settles only on its normal
        # return path — when the step raises (invalid_output exhaustion) or its
        # process dies, the `reserved` row can never settle and no release
        # path exists. Settle rows whose run is terminal + past grace, through
        # the ledger that reserved them (idempotent, reuses recompute+events).
        # Conservative: never touches an active/awaiting_operator run. Wrapped
        # in containment so a transient DB error skips the pass, never the loop.
        try:
            budget_rep = await reconcile_dangling_budgets(session_factory, settings=settings)
            if budget_rep.settled:
                log.info(
                    "reconcile-budget: reserved_seen=%d settled_dangling=%d",
                    budget_rep.considered,
                    budget_rep.settled,
                )
        except Exception:  # noqa: BLE001 - degrade to a skipped pass, never kill the loop
            log.exception("reconcile-budget pass failed; skipping this tick")
        # §9.5 step 2d / §15.4: reconcile MISSING run closures. A graceful
        # operator stop marks the run completed (stop_reason="operator_stop")
        # but the phase-exit driver (which writes the closure) only scans
        # `active` runs — so a stopped run's closure is never written and
        # GET /api/runs/{id}/synthesis 503s forever (no deterministic partial
        # output). Persist a closure for every operator_stop completed run
        # that has none (idempotent: unique run_id + effect_key). A separate
        # pass, not inline in apply_stop: persist_closure takes FOR UPDATE on
        # the room, and apply_stop already holds that lock. Contained so a
        # transient error skips the pass, never the loop.
        try:
            closure_rep = await reconcile_missing_closures(session_factory, settings=settings)
            if closure_rep.persisted:
                log.info(
                    "reconcile-closure: operator_stop_seen=%d closure_persisted=%d",
                    closure_rep.considered,
                    closure_rep.persisted,
                )
        except Exception:  # noqa: BLE001 - degrade to a skipped pass, never kill the loop
            log.exception("reconcile-closure pass failed; skipping this tick")
        if sched.scheduled or dispatch.enqueued:
            log.info(
                "pass: scheduler scheduled=%d dispatch enqueued=%d acked=%d",
                sched.scheduled,
                dispatch.enqueued,
                dispatch.acked,
            )
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=max(0.05, tick - (time.monotonic() - started)))
    if _fixture_server is not None:
        _fixture_server.stop()
    # T7.3 / §19.1: flush + shut down the OTLP exporter (bounded, non-fatal).
    otel.stop_otel(otel_provider)
    if gpu_sam is not None:
        await gpu_sam.stop()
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
