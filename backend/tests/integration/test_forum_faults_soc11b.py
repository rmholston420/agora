"""SOC-11 (11b) — §21.4 fault tests on the FORUM session boundary.

Spec §21.4: ``kill-worker-test.sh`` uses **SIGKILL against real fake-mode
worker processes and SQL/API assertions, not mocked exceptions alone**, and
each fault point "must pass **five consecutive executions** before its gate"
(``make test-fault``). This module arms the §21.4 fault points against a
**``forum_session``** run (``Run.kind=forum_session`` on an ``open_forum``
room) — the social session boundary — and reuses the proven T3.8 real-SIGKILL
machinery (:mod:`integration.test_crash_t38`) verbatim (the crash points are
kind-agnostic shared runtime; no new instrumentation is needed).

**Which points reach a ``forum_session`` run (established by live probe,
2026-11-26):**

* ``control`` — a control command is ROOM-scoped and kind-agnostic (the API
  server does not read ``run.kind``). Reachable + full recovery for a forum
  room: SIGKILL after the durable effect + receipt commit, before the HTTP
  response; a fresh app re-sends the SAME idempotency key and the
  receipt-guard replays the original WITHOUT re-applying (epoch advances
  exactly once). 5 consecutive executions (F-CTRL).
* ``enqueued`` — the durable DBOS enqueue / outbox ack is kind-agnostic
  (the dispatcher does not read ``run.kind``; it only enqueues the workflow
  ID). Reachable + full recovery for a forum activation: SIGKILL after the
  enqueue, before the ack; the row is left ``leased``; recovery reclaims the
  expired lease and re-enqueues the SAME stable workflow ID, acking/dispatch
  ing exactly once (one logical activation). 5 consecutive executions
  (F-ENQ).

**Model-step points — deferred to the forum agent-execution slice (F-BOUND
documents + guards this boundary, it does not fake it):** the
``model_request`` / ``domain_committed`` / ``tool_completed`` points live on
the model/commit step inside the shared ``run_activation`` workflow. That
workflow parses the research ``ActionBatch`` (v1) via
``ActionController`` (``core/actions.py``), which calls ``Phase(run.phase)``
— and a forum session's phase is ``FORUM`` (a ``ForumPhase``), NOT a
``Phase`` enum member, so a ``forum_session`` run cannot currently drive a
research model step. The forum's own action union
(``core/forum_actions.py``: ``ForumActionBatch`` / ``parse_forum_batch``,
wire schema v2) is **not yet wired into the runtime** (the forum
agent-execution appliers are a separate slice — SOC-10 D5 / ADR-0061 row 13).
So those three points are exercised here only to assert the CURRENT boundary
(a forum run is rejected at the model-step phase lookup, no partial forum
model state is left behind), not to fake a recovery that does not exist yet.
When the forum appliers land, F-BOUND flips: the forum ``ForumActionBatch``
commit path becomes reachable and the three model-step points get full
5-cycle crash/recovery coverage against ``forum_session``.

Run: ``make test-fault`` (``pytest -m fault``). Fake gateway throughout — no
:8090 traffic; the crash/recover pairs share only Postgres (app DB + DBOS
system DB). Dev-DB-testable.
"""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core import social as _soc
from agora.core.policy import Phase
from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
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
from agora.runtime.worker import Worker
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.settings import AgoraSettings, load_settings

# Reuse the proven T3.8 real-SIGKILL machinery verbatim (kind-agnostic).
from integration.test_crash_t38 import (  # noqa: E402
    _TOKEN,
    _api_settings,
    _batch,
    _child_cmd,
    _child_env,
    _outbox_row,
    _purge_stale_activation_workflows,
    _receipt,
    _RecoveryWorker,
    _room_row,
    _spawn_and_kill,
    _wf_row_count,
    fault_env_for,
)

pytestmark = [pytest.mark.fault]

# §21.4: each fault point must pass five consecutive executions.
CYCLES = 5


@pytest.fixture(scope="session", autouse=True)
def clean_activation_queue():
    """Poison-queue self-healing (mirrors T3.8): purge a clogged shared
    ``agora-activations`` queue before the forum-fault suite runs and leave it
    clean afterwards, so an interrupted prior run cannot wedge this one."""
    asyncio.run(_purge_stale_activation_workflows())
    yield
    asyncio.run(_purge_stale_activation_workflows())


def _uid() -> str:
    return str(uuid.uuid4())


# --- fixtures (mirror T3.8's module-scoped settings) --------------------------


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
            # A short lease lets F-ENQ's crash (leased, never acked) be
            # reclaimed promptly by the recovery pass.
            "AGORA_OUTBOX_LEASE_S": 1,
        }
    )


# --- forum seed (a real forum_session run on an open_forum room) --------------


async def _seed_forum(session_factory, *, room_status: RoomStatus = RoomStatus.idle) -> dict[str, str]:
    """Seed the §21.4 forum session boundary: an ``open_forum`` room with an
    active ``Run(kind=forum_session, phase=FORUM)`` + one member + one queued
    activation. Distinct from T3.8's research seed only in room.mode +
    run.kind + run.phase + the frozen forum policy snapshot (SOC-9 scope
    ledger routing keys off ``run.kind``)."""
    tag = uuid.uuid4().hex[:8]
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=_uid(), title=f"11b-{tag}", mode="open_forum", status=room_status)
        session.add(room)
        await session.commit()
        room_id = room.id
        agent = Agent(
            id=_uid(),
            handle=f"mem-{uuid.uuid4().hex[:6]}",
            display_name="member",
            default_role="investigator",
        )
        session.add(agent)
        await session.commit()
        agent_id = agent.id
        pid = _uid()
        session.add(ModelProfile(id=pid, name=f"fake-{pid[:8]}", enabled=True))
        await session.flush()
        vid = _uid()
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
        run = Run(
            id=_uid(),
            room_id=room_id,
            state="active",
            phase=_soc.ForumPhase.FORUM.value,
            phase_generation=1,
            kind=_soc.RunKind.FORUM_SESSION.value,
            forum_policy_snapshot={"policy": _soc.default_policy()},
            config_snapshot={
                "topic": "11b forum fault",
                "budget": {"session_max_activations": 12, "session_max_tokens": 100000},
            },
            budget={"max": 1000},
            spent={},
            reserved={},
        )
        session.add(run)
        await session.flush()
        await session.execute(
            text("UPDATE rooms SET active_run_id = :rid WHERE id = :rmid"),
            {"rid": run.id, "rmid": room_id},
        )
        await session.commit()
        run_id = run.id
        session.add(RoomMember(id=_uid(), room_id=room_id, agent_id=agent_id, protocol_role="investigator"))
        session.add(
            RunMember(
                id=_uid(),
                run_id=run_id,
                agent_id=agent_id,
                frozen_role="investigator",
                profile_version_id=vid,
            )
        )
        await session.commit()
        activation = Activation(
            id=_uid(),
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
    return {"room_id": room_id, "agent_id": agent_id, "run_id": run_id, "activation_id": activation.id}


# --- F-CTRL: crash during a control command on a forum room (5 cycles) --------


async def test_11b_ctrl_crash_during_command(session_factory, settings, tmp_path: Path) -> None:
    """§21.4 F-CTRL (control point, forum room): SIGKILL right after a control
    command's durable effect + receipt commit, before the HTTP response. The
    operator re-sends the SAME idempotency key to a fresh app; the
    receipt-guard replays the original WITHOUT re-applying the effect
    (``control_epoch`` advances exactly once). Control is room-scoped and
    kind-agnostic, so this is a full crash/recovery for a ``forum_session``
    boundary — 5 consecutive executions."""
    for cycle in range(1, CYCLES + 1):
        port = 8461 + cycle
        tag = uuid.uuid4().hex[:6]
        seed = await _seed_forum(session_factory, room_status=RoomStatus.running)
        room_id = seed["room_id"]
        idem_key = f"11b-ctl-c{cycle}-{tag}"
        sig = tmp_path / f"11b-ctl-{cycle}.signal"
        result_file = tmp_path / f"11b-ctl-{cycle}.result.json"
        out = tmp_path / f"11b-ctl-{cycle}.log"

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
            assert body["control_epoch"] == epoch_before + 1  # NOT +2 (replay)

        row = await _room_row(session_factory, room_id)
        assert row.status is RoomStatus.paused
        assert row.control_epoch == epoch_before + 1  # NOT re-applied
        receipt = await _receipt(session_factory, idem_key)
        assert receipt is not None
        assert receipt.original_response is not None
        assert receipt.original_response["body"]["control_epoch"] == epoch_before + 1


# --- F-ENQ: crash after enqueue, before outbox ack (forum activation, 5 cycles)


async def test_11b_enq_crash_after_enqueue(session_factory, settings, tmp_path: Path) -> None:
    """§21.4 F-ENQ (enqueued point, forum activation): SIGKILL right after the
    durable DBOS enqueue, before the outbox ack. The row is left ``leased``;
    recovery reclaims the expired lease, re-enqueues the SAME stable workflow
    ID, DBOS executes the workflow once (one logical activation), and the row
    acks/dispatches. The dispatch/ack mechanics are kind-agnostic (the
    dispatcher only enqueues the workflow ID), so this is a full
    crash/recovery for a ``forum_session`` activation — 5 consecutive
    executions."""
    for cycle in range(1, CYCLES + 1):
        content = f"11b-eq-c{cycle}-{uuid.uuid4().hex[:8]}"
        seed = await _seed_forum(session_factory)
        act_id = seed["activation_id"]
        dedup = f"act-enqueue:{act_id}"
        executor_id = f"11b-eq-c{cycle}-{uuid.uuid4().hex[:8]}"
        sig = tmp_path / f"11b-eq-{cycle}.signal"
        out = tmp_path / f"11b-eq-{cycle}.log"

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
                "AGORA_FAKE_BATCH": _batch(content),
                "AGORA_EXECUTOR_ID": executor_id,
                "AGORA_OUTBOX_LEASE_S": "1",
                **fault_env_for("enqueued", str(sig), activation=act_id),
            }
        )
        _spawn_and_kill(_child_cmd("agora.fault_runner"), env, stdout_path=out)

        # Post-crash: the row is leased (claimed, never acked).
        row = await _outbox_row(session_factory, dedup)
        assert row.state is OutboxState.leased
        assert row.lease_owner == executor_id

        # Let the short lease expire, then recovery reclaims + re-enqueues.
        await asyncio.sleep(1.5)
        rw = _RecoveryWorker(settings, session_factory, content, executor_id)
        try:
            await rw.start()
            report = await rw.dispatch_outbox()
            # The lease was reclaimed and the row re-claimed + acked.
            assert report.acked >= 1
            assert report.failed == 0
            # One logical activation: exactly one DBOS workflow row for the
            # stable ID.
            assert await _wf_row_count(f"act:{act_id}") == 1
            row = await _outbox_row(session_factory, dedup)
            assert row.state is OutboxState.dispatched
        finally:
            await rw.stop()


# --- F-BOUND: the model-step boundary (forum agent-execution slice) -----------


async def test_11b_model_step_boundary(session_factory, settings, tmp_path: Path) -> None:
    """§21.4 F-BOUND — the model-step points (``model_request`` /
    ``domain_committed`` / ``tool_completed``) are NOT yet reachable for a
    ``forum_session`` run: the shared ``run_activation`` workflow parses the
    research ``ActionBatch`` via ``ActionController`` → ``Phase(run.phase)``,
    and a forum session's phase is ``FORUM`` (a ``ForumPhase``, not a
    ``Phase`` enum member). This test asserts the CURRENT boundary honestly
    (no partial forum model state is left behind) rather than faking a
    recovery. When the forum agent-execution appliers wire
    ``core/forum_actions.py`` (``ForumActionBatch`` / ``parse_forum_batch``,
    schema v2) into the runtime, this test flips: the forum commit path
    becomes reachable and the three model-step points gain full 5-cycle
    crash/recovery coverage against ``forum_session``.

    It asserts two things without faking:
      1. ``Phase(FORUM)`` is not a valid research ``Phase`` (the guard that
         keeps a forum run from silently driving the research model step).
      2. A forum activation driven through the research workflow does not
         persist any partial model state (no ``ModelResponse`` rows) — the
         run is rejected at the model-step phase lookup, not left
         half-committed.
    """
    # 1. The boundary is structural: FORUM is not a research Phase.
    with pytest.raises(ValueError):
        Phase(_soc.ForumPhase.FORUM.value)

    # 2. Driving a forum activation through the research workflow leaves NO
    #    partial forum model state (the model step is rejected at the phase
    #    lookup, before any ModelResponse is persisted).
    seed = await _seed_forum(session_factory)
    act_id = seed["activation_id"]
    content = f"11b-bound-{uuid.uuid4().hex[:8]}"
    # A worker (no fault armed) that tries to run the activation to the end.
    # The model step is rejected at Phase(FORUM); the activation must not
    # commit any research model response.
    gateway = FakeGateway(default=[{"content": _batch(content)}])
    worker = Worker(
        settings,
        session_factory,
        MutationService(session_factory),
        gateway,
        executor_id=f"11b-bound-{uuid.uuid4().hex[:8]}",
    )
    try:
        await worker.start()
        # enqueue the activation and give the (single-concurrency) DBOS queue
        # a moment to drive it to the model-step boundary.
        await worker.enqueue_activation(act_id)
        # Poll a short window: regardless of terminal state, NO ModelResponse
        # may have been persisted for the forum activation (the research
        # commit path never ran).
        for _ in range(20):
            await asyncio.sleep(0.5)
            async with session_factory() as session:
                n = (
                    (
                        await session.execute(
                            select(ModelResponse).where(ModelResponse.activation_id == act_id)
                        )
                    )
                    .scalars()
                    .all()
                )
            assert len(n) == 0, "no partial forum model state may be persisted"
    finally:
        await worker.stop()
