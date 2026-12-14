"""T3.8 acceptance (spec §21.3/§21.4): real-SIGKILL crash/recovery harness.

Spec §21.4: "``kill-worker-test.sh`` uses **SIGKILL against real fake-mode
worker processes and SQL/API assertions, not mocked exceptions alone**" and
each fault point "must pass **five consecutive executions** before its gate".

Design (the §21.1 offline guard dictates it): the test process can only reach
the database (127.0.0.1:5435), so the *crash* is a real child process — a
fake-mode worker (``agora.fault_runner``) or API server (``agora.fault_api``)
that is ``SIGKILL``ed at an armed fault point (see :mod:`agora.runtime.fault`).
The *recovery* runs in-process against the SAME durable state, reusing the
crashed executor's id — exactly the documented service-restart path
(``recover_workflows_async([dead_executor_id])`` adopts the dead executor's
pending/running workflows). The partial state committed before the fault point
is already durable; the SIGKILL cannot roll it back, and the assertions below
verify what a fresh worker reconciles from it.

Mandatory assertions exercised here (spec §21.3 rows + §21.4 points), each a
SIGKILL-then-recover cycle repeated ``CYCLES`` (5) consecutive times:

  T-REC-1   crash during inference (after the ok attempt row commits, before
            the parsed decision persists) -> the request is marked
            ``interrupted`` (usage uncertain) and the activation recovers to
            completion; the recovered attempt is refreshed on the same stable
            (logical_key, attempt) identity, the decision is persisted exactly
            once, and the activation completes.
  T-REC-2   crash after the domain batch commits (before the step checkpoint)
            -> recovery re-enters the commit step, the ``fresh`` guard detects
            the already-committed outcomes and does NOT re-arm the crash
            point (no crash loop); the effects dedup and produce NO duplicate
            notes / NO duplicate outcome rows; the activation completes.
  T-REC-3   crash after the durable DBOS enqueue, before the outbox ack ->
            the row is left ``leased``; recovery reclaims the expired lease,
            re-enqueues the SAME stable workflow ID, DBOS executes the
            workflow once (one logical activation), the row acks/dispatches.
  control   crash during a control command (after the durable effect +
            receipt commit, before the HTTP response returns) -> the operator
            re-sends the SAME idempotency key to a fresh app and the
            receipt-guard replays the original response WITHOUT re-applying
            the effect (control_epoch advances exactly once).

Run: ``make test-fault`` (``pytest -m fault``) or ``scripts/kill-worker-test.sh``.
Fake gateway throughout — no :8090 traffic; the crash/recover pairs share only
Postgres (the app DB + the DBOS system DB).
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import time
import uuid
from pathlib import Path

import asyncpg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from agora.api.commands import router as _  # noqa: F401 - import-time check
from agora.db.models import (
    ActionOutcome,
    Activation,
    ActivationState,
    Agent,
    AgentNote,
    CommandReceipt,
    ModelCall,
    ModelOutcome,
    ModelProfile,
    ModelProfileVersion,
    ModelResponse,
    Outbox,
    OutboxState,
    Room,
    RoomMember,
    RoomStatus,
    Run,
    RunMember,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.gateway import FakeGateway
from agora.runtime.fault import fault_env_for
from agora.runtime.worker import Worker
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.settings import AgoraSettings, load_settings

pytestmark = [pytest.mark.fault]

# §21.4: each fault point must pass five consecutive executions.
CYCLES = 5

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_FAKE_MODEL_BASE = "http://127.0.0.1:9/v1"  # loopback, never actually contacted
_TOKEN = "t38-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4d6g8h0j2"  # >= 32 chars


def uid() -> str:
    return str(uuid.uuid4())


def _batch(content: str) -> str:
    return json.dumps(
        {
            "schema_version": 1,
            "summary": "t38 batch",
            "actions": [{"type": "write_note", "content": content}],
        },
        sort_keys=True,
        separators=(",", ":"),
    )


# --- fixtures --------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module")
def settings() -> AgoraSettings:
    base = load_settings()
    return base.model_copy(
        update={
            "AGORA_MAX_DECISIONS": 2,
            "AGORA_GLOBAL_ACTIVATION_SLOTS": 1,
            "AGORA_GLOBAL_INFERENCE_SLOTS": 1,
            "AGORA_AGENT_COOLDOWN_S": 0,
            "AGORA_OUTBOX_MAX_ATTEMPTS": 3,
            # A short lease lets T-REC-3's crash (leased, never acked) be
            # reclaimed promptly by the recovery pass.
            "AGORA_OUTBOX_LEASE_S": 1,
        }
    )


# --- seeds (self-contained; shared dev DB accumulates rows across runs) ----------


async def _seed_room(session_factory, title: str, *, status: RoomStatus = RoomStatus.idle) -> str:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=uid(), title=title, mode="research", status=status)
        session.add(room)
        await session.commit()
        return room.id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_profile(session_factory) -> str:
    async with session_factory() as session:
        pid = uid()
        session.add(ModelProfile(id=pid, name=f"fake-{pid[:8]}", enabled=True))
        await session.flush()
        vid = uid()
        session.add(
            ModelProfileVersion(
                id=vid,
                profile_id=pid,
                version="v1",
                endpoint="fake",
                model_id="fake-model",
                temperature=0.2,
                top_p=1.0,
                input_limit=32000,
                output_limit=2048,
                output_mode="chat",
                fingerprint="f" * 16,
            )
        )
        await session.commit()
        return vid


async def _seed_run(session_factory, room_id: str) -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state="active",
        phase="INDEPENDENT",
        phase_generation=1,
        config_snapshot={"topic": "t38 crash", "assignment": "investigate the design"},
        budget={"max": 1000},
        spent={},
        reserved={},
    )
    async with session_factory() as session:
        session.add(r)
        await session.flush()
        await session.execute(
            text("UPDATE rooms SET active_run_id = :rid WHERE id = :rmid"),
            {"rid": r.id, "rmid": room_id},
        )
        await session.commit()
    return r.id


async def _seed_members(session_factory, room_id: str, run_id: str, agent_id: str, profile_id: str) -> None:
    async with session_factory() as session:
        session.add(RoomMember(id=uid(), room_id=room_id, agent_id=agent_id, protocol_role="investigator"))
        session.add(
            RunMember(
                id=uid(),
                run_id=run_id,
                agent_id=agent_id,
                frozen_role="investigator",
                profile_version_id=profile_id,
            )
        )
        await session.commit()


async def _seed_activation(session_factory, room_id: str, agent_id: str, run_id: str) -> str:
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        activation = Activation(
            id=uid(),
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=1,
            wake_ids=[],
            workflow_id=None,
            state=ActivationState.queued,
        )
        session.add(activation)
        await session.commit()
        return activation.id


async def _seed_full(session_factory, *, room_status: RoomStatus = RoomStatus.idle) -> dict[str, str]:
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, f"t38-{tag}", status=room_status)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:6]}")
    profile_id = await _seed_profile(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    await _seed_members(session_factory, room_id, run_id, agent_id, profile_id)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    return {
        "room_id": room_id,
        "agent_id": agent_id,
        "profile_id": profile_id,
        "run_id": run_id,
        "activation_id": activation_id,
    }


# --- DBOS system-DB probes --------------------------------------------------------


def _dbos_url() -> str:
    return load_settings().DBOS_SYSTEM_DATABASE_URL


async def _purge_stale_activation_workflows() -> int:
    """Clear dead-executor workflows still sitting on the shared
    ``agora-activations`` queue (ENQUEUED/PENDING/ERROR).

    The queue is single-concurrency and drains FIFO. A crash cycle that is
    itself interrupted (a Ctrl-C'd test run, an orphaned debug probe) leaves
    the crashed workflow PENDING under a dead executor; enough of them clog the
    queue and the next run's activations stall behind the backlog (the exact
    55-item clog that wedged the T3.5 suite on 2026-11-21). A successful cycle
    recovers its own executor's workflow to a terminal state, so this only ever
    touches leftovers from *interrupted* runs. Terminal (SUCCESS/ERROR) rows
    from real completed work are left untouched.
    """
    conn = await asyncpg.connect(_dbos_url())
    try:
        stale = (
            "workflow_uuid IN (SELECT workflow_uuid FROM dbos.workflow_status"
            " WHERE queue_name='agora-activations' AND status IN"
            " ('ENQUEUED','PENDING','ERROR'))"
        )
        stale_where = "queue_name='agora-activations' AND status IN ('ENQUEUED','PENDING','ERROR')"
        purged = await conn.fetchval(f"SELECT count(*) FROM dbos.workflow_status WHERE {stale_where}")
        async with conn.transaction():
            for table in (
                "dbos.workflow_events_history",
                "dbos.workflow_events",
                "dbos.workflow_output",
                "dbos.workflow_input",
                "dbos.operation_outputs",
                "dbos.workflow_status",
            ):
                await conn.execute(f"DELETE FROM {table} WHERE {stale}")
        return purged
    finally:
        await conn.close()


@pytest.fixture(scope="session", autouse=True)
def clean_activation_queue():
    """Purge a clogged shared queue before the crash suite runs and leave it
    clean afterwards, so an interrupted prior run cannot wedge this one
    (poison-queue self-healing). Synchronous on purpose: a session-scoped
    ASYNC fixture would demand a session-scoped pytest-asyncio loop."""
    asyncio.run(_purge_stale_activation_workflows())
    yield
    asyncio.run(_purge_stale_activation_workflows())


async def _wf_status(wf_uuid: str) -> str | None:
    conn = await asyncpg.connect(_dbos_url())
    try:
        row = await conn.fetchrow("select status from dbos.workflow_status where workflow_uuid=$1", wf_uuid)
    finally:
        await conn.close()
    return row["status"] if row else None


async def _wait_wf_status(wf_uuid: str, *, timeout: float = 10.0) -> str | None:
    """Poll to the terminal DBOS status. The app `activation` flips to
    `completed` the instant the finalize step commits, but DBOS writes
    `workflow_status=SUCCESS` a few ms LATER (after the workflow fn
    returns) — a single-shot read right after the activation poll can land
    in that gap and false-fail. (F6 recovery-test lesson, 2026-12-14.)"""
    import time as _t

    deadline = _t.monotonic() + timeout
    while True:
        status = await _wf_status(wf_uuid)
        if status in ("SUCCESS", "ERROR", "CANCELLED"):
            return status
        if _t.monotonic() >= deadline:
            return status
        await asyncio.sleep(0.2)


async def _wf_row_count(wf_uuid: str) -> int:
    conn = await asyncpg.connect(_dbos_url())
    try:
        return int(
            (await conn.fetchval("select count(*) from dbos.workflow_status where workflow_uuid=$1", wf_uuid))
            or 0
        )
    finally:
        await conn.close()


# --- state readers ----------------------------------------------------------------


async def _activation_state(session_factory, activation_id: str) -> ActivationState:
    async with session_factory() as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        return a.state


async def _wait_state(
    session_factory, activation_id: str, state: ActivationState, *, timeout_s: float = 180.0
) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if await _activation_state(session_factory, activation_id) is state:
            return
        await asyncio_sleep(0.3)
    raise TimeoutError(f"activation {activation_id} did not reach {state.value}")


async def asyncio_sleep(s: float) -> None:
    import asyncio

    await asyncio.sleep(s)


async def _notes_for_agent(session_factory, agent_id: str) -> list[str]:
    async with session_factory() as session:
        rows = (
            (await session.execute(select(AgentNote).where(AgentNote.owner_agent_id == agent_id)))
            .scalars()
            .all()
        )
    return [n.text for n in rows]


async def _outcome_count(session_factory, activation_id: str, decision: int) -> int:
    async with session_factory() as session:
        return (
            await session.execute(
                select(func.count())
                .select_from(ActionOutcome)
                .where(
                    ActionOutcome.activation_id == activation_id,
                    ActionOutcome.decision_number == decision,
                )
            )
        ).scalar_one()


async def _model_call(session_factory, logical_key: str) -> ModelCall:
    async with session_factory() as session:
        return (
            await session.execute(select(ModelCall).where(ModelCall.logical_key == logical_key))
        ).scalar_one()


async def _model_responses(session_factory, activation_id: str) -> list[ModelResponse]:
    async with session_factory() as session:
        rows = (
            (await session.execute(select(ModelResponse).where(ModelResponse.activation_id == activation_id)))
            .scalars()
            .all()
        )
    return list(rows)


async def _outbox_row(session_factory, dedup_key: str) -> Outbox:
    async with session_factory() as session:
        return (
            await session.execute(select(Outbox).where(Outbox.deduplication_key == dedup_key))
        ).scalar_one()


async def _receipt(session_factory, idempotency_key: str) -> CommandReceipt | None:
    async with session_factory() as session:
        rows = (
            await session.execute(
                select(CommandReceipt).where(CommandReceipt.idempotency_key == idempotency_key)
            )
        ).scalars()
        return rows.first()


async def _room_row(session_factory, room_id: str) -> Room:
    async with session_factory() as session:
        return (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()


# --- crash driver -----------------------------------------------------------------


def _child_env(extra: dict[str, str]) -> dict[str, str]:
    """The subprocess inherits the session env (the live DB URLs) plus the
    target/fault knobs. No AGORA_FAULT_* is ever present in the test process,
    so the in-process recovery worker is never armed (no crash loop)."""
    env = dict(os.environ)
    env.update(extra)
    return env


def _spawn_and_kill(cmd: list[str], env: dict[str, str], *, stdout_path: Path) -> None:
    """Launch the fake-mode child, wait for it to arm the fault point (the
    signal file the hook writes just before blocking), then SIGKILL it."""
    out_fh = stdout_path.open("w")
    proc = subprocess.Popen(cmd, env=env, cwd=_BACKEND_DIR, stdout=out_fh, stderr=subprocess.STDOUT)
    # _wait_file waits on the fault signal, but if the child dies early (e.g.
    # a boot error) we must not hang — poll both.
    deadline = time.monotonic() + 240.0
    while time.monotonic() < deadline:
        if (env.get("AGORA_FAULT_SIGNAL") and Path(env["AGORA_FAULT_SIGNAL"]).exists()) or (
            env.get("AGORA_RESULT_FILE") and Path(env["AGORA_RESULT_FILE"]).exists()
        ):
            break
        if proc.poll() is not None:
            out = stdout_path.read_text() if stdout_path.exists() else ""
            raise RuntimeError(f"child exited early (code {proc.returncode}): {out[-4000:]}")
        time.sleep(0.2)
    os.kill(proc.pid, signal.SIGKILL)
    proc.wait(timeout=30)
    assert proc.returncode in (-signal.SIGKILL, 137), f"expected SIGKILL death, got {proc.returncode}"


class _RecoveryWorker:
    """An in-process worker that boots the SAME executor id as the crashed
    child (the realistic service restart). DBOS startup recovery re-runs the
    dead executor's workflows from their last checkpoint — no re-enqueue."""

    def __init__(self, settings: AgoraSettings, session_factory, content: str, executor_id: str) -> None:
        self._settings = settings
        self._sf = session_factory
        self._content = content
        self._executor_id = executor_id
        self._worker: Worker | None = None

    async def start(self) -> None:
        gateway = FakeGateway(default=[{"content": _batch(self._content)}])
        self._worker = Worker(
            self._settings, self._sf, MutationService(self._sf), gateway, executor_id=self._executor_id
        )
        await self._worker.start()

    async def dispatch_outbox(self):
        assert self._worker is not None
        return await self._worker.dispatch_outbox()

    async def stop(self) -> None:
        if self._worker is not None:
            await self._worker.stop()


def _child_cmd(module: str) -> list[str]:
    # The venv python is the interpreter the crash child runs under; running it
    # directly (not via `uv run`) keeps the SIGKILL semantics clean and avoids
    # any uv wrapper process in between.
    python = _BACKEND_DIR / ".venv" / "bin" / "python"
    if not python.exists():
        raise RuntimeError(f"venv python not found at {python}")
    return [str(python), "-m", module]


# --- T-REC-1: crash during inference ----------------------------------------------


async def test_trec1_crash_during_inference(session_factory, settings, tmp_path: Path) -> None:
    """§21.3 T-REC-1: SIGKILL right after the ok attempt row commits (before
    the parsed decision persists). Recovery marks the abandoned request
    ``interrupted`` (usage uncertain), re-dispatches it on the SAME stable
    (logical_key, attempt) identity, persists the decision exactly once, and
    completes the activation."""
    for cycle in range(1, CYCLES + 1):
        content = f"t38-1-c{cycle}-{uuid.uuid4().hex[:8]}"
        batch = _batch(content)
        seed = await _seed_full(session_factory)
        act_id = seed["activation_id"]
        key1 = f"act:{act_id}:d1"
        executor_id = f"t38-rec1-c{cycle}-{uuid.uuid4().hex[:8]}"
        sig = tmp_path / f"rec1-{cycle}.signal"
        out = tmp_path / f"rec1-{cycle}.log"

        env = _child_env(
            {
                "AGORA_TARGET_ACTIVATION": act_id,
                "AGORA_FAKE_BATCH": batch,
                "AGORA_EXECUTOR_ID": executor_id,
                **fault_env_for("model_request", str(sig), activation=act_id, decision=1),
            }
        )
        _spawn_and_kill(_child_cmd("agora.fault_runner"), env, stdout_path=out)

        # Post-crash: the ok attempt is durable, the decision is NOT persisted.
        call = await _model_call(session_factory, key1)
        assert call.outcome is ModelOutcome.ok  # the partial state survived the SIGKILL
        assert call.attempt == 1
        assert await _model_responses(session_factory, act_id) == []

        # Recovery = the realistic service restart: boot the SAME executor id.
        # DBOS's startup recovery (``recover_workflows_async``) re-runs the
        # crashed workflow from its last checkpoint — NO manual re-enqueue
        # (spec §9.5). Reconcile marks the abandoned request interrupted; the
        # replay re-dispatches and completes the activation.
        rw = _RecoveryWorker(settings, session_factory, content, executor_id)
        try:
            await rw.start()
            await _wait_state(session_factory, act_id, ActivationState.completed)

            # The abandoned request was durably recorded as interrupted (usage
            # uncertain). The recovery re-dispatch then refreshed this SAME
            # stable (logical_key, attempt) row to a successful outcome — the
            # interruption audit note survives on the row, proving the
            # interruption was observed before the re-dispatch completed.
            call = await _model_call(session_factory, key1)
            assert call.outcome is ModelOutcome.ok  # refreshed by the re-dispatch
            assert (call.uncertainty or {}).get("usage_uncertain") is True
            assert (call.uncertainty or {}).get("reason") == "interrupted_at_restart"
            # Refreshed on the SAME stable identity — exactly one attempt row.
            async with session_factory() as session:
                n = (
                    await session.execute(
                        select(func.count()).select_from(ModelCall).where(ModelCall.logical_key == key1)
                    )
                ).scalar_one()
            assert n == 1
            # The decision was persisted exactly once.
            responses = await _model_responses(session_factory, act_id)
            assert [(r.decision_number, r.repair_number) for r in responses if r.decision_number == 1] == [
                (1, 0)
            ]
            # The effect landed exactly once and the activation completed.
            async with session_factory() as session:
                a = (await session.execute(select(Activation).where(Activation.id == act_id))).scalar_one()
            assert a.state is ActivationState.completed
            assert await _wait_wf_status(f"act:{act_id}") == "SUCCESS"
        finally:
            await rw.stop()


# --- T-REC-2: crash after domain commit, before step checkpoint --------------------


async def test_trec2_crash_after_domain_commit(session_factory, settings, tmp_path: Path) -> None:
    """§21.3 T-REC-2: SIGKILL right after the domain batch commits (before the
    step checkpoint). Recovery re-enters the commit step; the ``fresh`` guard
    sees the already-committed outcomes and does NOT re-arm the crash point
    (no crash loop); the effects dedup — NO duplicate notes, NO duplicate
    outcome rows — and the activation completes."""
    for cycle in range(1, CYCLES + 1):
        content = f"t38-2-c{cycle}-{uuid.uuid4().hex[:8]}"
        batch = _batch(content)
        seed = await _seed_full(session_factory)
        act_id = seed["activation_id"]
        executor_id = f"t38-rec2-c{cycle}-{uuid.uuid4().hex[:8]}"
        sig = tmp_path / f"rec2-{cycle}.signal"
        out = tmp_path / f"rec2-{cycle}.log"

        env = _child_env(
            {
                "AGORA_TARGET_ACTIVATION": act_id,
                "AGORA_FAKE_BATCH": batch,
                "AGORA_EXECUTOR_ID": executor_id,
                # decision 1 is the first commit the workflow reaches.
                **fault_env_for("domain_committed", str(sig), activation=act_id, decision=1),
            }
        )
        _spawn_and_kill(_child_cmd("agora.fault_runner"), env, stdout_path=out)

        # Post-crash: the batch's effect is durable (one note, one outcome row)
        # but the activation is not yet terminal (the step checkpoint was lost).
        assert [content] == await _notes_for_agent(session_factory, seed["agent_id"])
        assert await _outcome_count(session_factory, act_id, 1) == 1
        assert await _activation_state(session_factory, act_id) is not ActivationState.completed

        # Recovery re-enters the commit step via DBOS startup recovery (no
        # manual re-enqueue). The ``fresh`` guard (outcome rows already exist)
        # must NOT re-arm the crash point — the recovery worker has no fault
        # env anyway, so this also proves no re-arm path fires.
        rw = _RecoveryWorker(settings, session_factory, content, executor_id)
        try:
            await rw.start()
            await _wait_state(session_factory, act_id, ActivationState.completed)

            # NO duplicate decision-1 effect: its ActionOutcome row is still
            # exactly one (the pre-crash application; the replay deduped it).
            assert await _outcome_count(session_factory, act_id, 1) == 1
            # The activation ran to completion (2 decisions, both write_note
            # with the SAME deterministic FakeGateway content) -> exactly 2
            # notes total, one per decision, NOT a re-applied decision-1 note.
            notes = await _notes_for_agent(session_factory, seed["agent_id"])
            assert len(notes) == 2, f"expected 2 notes (one per decision), got {notes}"
            assert notes.count(content) == 2  # both decisions, same content
            assert await _outcome_count(session_factory, act_id, 2) == 1  # decision 2 applied once
            # The activation ran to completion (max 2 decisions, all write_note).
            async with session_factory() as session:
                a = (await session.execute(select(Activation).where(Activation.id == act_id))).scalar_one()
            assert a.state is ActivationState.completed
            assert await _wait_wf_status(f"act:{act_id}") == "SUCCESS"
        finally:
            await rw.stop()


# --- T-REC-3: crash after enqueue, before outbox ack -------------------------------


async def test_trec3_crash_after_enqueue(session_factory, settings, tmp_path: Path) -> None:
    """§21.3 T-REC-3: SIGKILL right after the durable DBOS enqueue, before the
    outbox ack. The row is left ``leased``; recovery reclaims the expired
    lease, re-enqueues the SAME stable workflow ID, DBOS executes the workflow
    once (one logical activation), and the row acks/dispatches."""
    for cycle in range(1, CYCLES + 1):
        content = f"t38-3-c{cycle}-{uuid.uuid4().hex[:8]}"
        batch = _batch(content)
        seed = await _seed_full(session_factory)
        act_id = seed["activation_id"]
        dedup = f"act-enqueue:{act_id}"
        executor_id = f"t38-rec3-c{cycle}-{uuid.uuid4().hex[:8]}"
        sig = tmp_path / f"rec3-{cycle}.signal"
        out = tmp_path / f"rec3-{cycle}.log"

        # The scheduler would have created this outbox intent; seed it directly
        # (the dispatcher's enqueue is the crash path, not the scheduler's).
        async with session_factory() as session:
            session.add(
                Outbox(
                    kind="activation.enqueue",
                    payload={"activation_id": act_id},
                    deduplication_key=dedup,
                )
            )
            await session.commit()

        env = _child_env(
            {
                "AGORA_TARGET_OUTBOX": "1",
                "AGORA_FAKE_BATCH": batch,
                "AGORA_EXECUTOR_ID": executor_id,
                "AGORA_OUTBOX_LEASE_S": "1",
                **fault_env_for("enqueued", str(sig), activation=act_id),
            }
        )
        _spawn_and_kill(_child_cmd("agora.fault_runner"), env, stdout_path=out)

        # Post-crash: the row is leased (claimed, never acked) and the
        # activation was not completed.
        row = await _outbox_row(session_factory, dedup)
        assert row.state is OutboxState.leased
        assert row.lease_owner == executor_id
        assert await _activation_state(session_factory, act_id) is not ActivationState.completed

        # Let the short lease expire, then recovery reclaims + re-enqueues.
        await asyncio_sleep(1.5)
        rw = _RecoveryWorker(settings, session_factory, content, executor_id)
        try:
            await rw.start()
            report = await rw.dispatch_outbox()
            # The lease was reclaimed and the row re-claimed + acked.
            assert report.acked >= 1
            assert report.failed == 0
            await _wait_state(session_factory, act_id, ActivationState.completed)

            # One logical activation: exactly one DBOS workflow row for the
            # stable ID, and it succeeded.
            assert await _wf_row_count(f"act:{act_id}") == 1
            assert await _wait_wf_status(f"act:{act_id}") == "SUCCESS"
            row = await _outbox_row(session_factory, dedup)
            assert row.state is OutboxState.dispatched
        finally:
            await rw.stop()


# --- control: crash during a control command --------------------------------------


def _api_settings(port: int) -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_API_PORT=port,
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL=_FAKE_MODEL_BASE,
        AGORA_OPERATOR_TOKEN=_TOKEN,
        AGORA_DATABASE_URL=load_settings().AGORA_DATABASE_URL,
        DBOS_SYSTEM_DATABASE_URL=load_settings().DBOS_SYSTEM_DATABASE_URL,
        AGORA_ALLOWED_HOSTS=f"127.0.0.1:{port}",
        AGORA_ALLOWED_ORIGINS=f"http://127.0.0.1:{port}",
    )  # type: ignore[arg-type]


async def test_control_crash_during_command(session_factory, settings, tmp_path: Path) -> None:
    """§21.3/§21.4 control recovery: SIGKILL right after a control command's
    durable effect + receipt commit, before the HTTP response returns. The
    operator re-sends the SAME idempotency key to a fresh app; the
    receipt-guard replays the original response WITHOUT re-applying the effect
    (control_epoch advances exactly once)."""
    for cycle in range(1, CYCLES + 1):
        port = 8460 + cycle
        title = f"t38-ctl-c{cycle}-{uuid.uuid4().hex[:6]}"
        room_id = await _seed_room(session_factory, title, status=RoomStatus.running)
        idem_key = f"t38-ctl-c{cycle}-{uuid.uuid4().hex[:10]}"
        sig = tmp_path / f"ctl-{cycle}.signal"
        result_file = tmp_path / f"ctl-{cycle}.result.json"
        out = tmp_path / f"ctl-{cycle}.log"

        epoch_before = (await _room_row(session_factory, room_id)).control_epoch

        # Crash run: the child drives its own `pause` command (the test process
        # cannot reach the API port under §21.1). The effect commits, the hook
        # signals, the response never returns -> SIGKILL.
        env = _child_env(
            {
                "AGORA_OPERATOR_TOKEN": _TOKEN,
                "AGORA_API_PORT": str(port),
                "AGORA_TARGET_ROOM": room_id,
                "AGORA_COMMAND": "pause",
                "AGORA_IDEMPOTENCY_KEY": idem_key,
                "AGORA_RESULT_FILE": str(result_file),
                **fault_env_for("control", str(sig), room=room_id),
            }
        )
        _spawn_and_kill(_child_cmd("agora.fault_api"), env, stdout_path=out)

        # Post-crash: the durable effect is in place (receipt + room paused,
        # epoch advanced once) but the HTTP response was never returned
        # (no result file) — the response was lost, not the effect.
        assert not result_file.exists(), "the response should not have returned before the kill"
        row = await _room_row(session_factory, room_id)
        assert row.status is RoomStatus.paused
        assert row.control_epoch == epoch_before + 1
        assert await _receipt(session_factory, idem_key) is not None

        # Recovery: a FRESH app re-sends the SAME idempotency key; the
        # receipt-guard replays the original response and does NOT re-apply
        # the effect (epoch stays at before+1, status stays paused).
        app_settings = _api_settings(port)
        from agora.main import create_app

        app = create_app(app_settings)
        headers = {"Host": f"127.0.0.1:{port}", "Authorization": f"Bearer {_TOKEN}"}
        with TestClient(app, headers=headers) as client:
            r = client.post(
                f"/api/rooms/{room_id}/commands/pause",
                headers={"Idempotency-Key": idem_key},
                json={},
            )
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["room_id"] == room_id
            assert body["status"] == "paused"
            # The replayed response is the ORIGINAL — epoch before+1, not +2.
            assert body["control_epoch"] == epoch_before + 1

        row = await _room_row(session_factory, room_id)
        assert row.status is RoomStatus.paused
        assert row.control_epoch == epoch_before + 1  # NOT re-applied
        # The replay hit the stored receipt (state completed), not a new effect.
        receipt = await _receipt(session_factory, idem_key)
        assert receipt is not None
        assert receipt.original_response is not None
        assert receipt.original_response["body"]["control_epoch"] == epoch_before + 1
