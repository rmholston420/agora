"""SOC-11 (11f) — T-KILL-1: crash during a GLOBAL KILL on a forum run.

Spec §21.3/§21.4: ``kill-worker-test.sh`` uses **SIGKILL against real
fake-mode processes and SQL/API assertions, not mocked exceptions alone**, and
each fault point "must pass **five consecutive executions** before its gate"
(``make test-fault``).

This is the crash half of SOC-11 11f (the hold/fence + release/resume half is
``test_forum_ops_soc11f``). It reuses the proven T3.8 real-SIGKILL machinery
(``integration/test_crash_t38``) verbatim against the **new** ``global_kill``
fault point (``api/commands.py:827``) added for this slice:

  * the global kill is ONE atomic transaction (hold + kill generation + every
    running/stepping room paused with its epoch bump + the command receipt,
    all committed);
  * the hook fires AFTER that commit, BEFORE the HTTP response returns;
  * the operator re-sends the SAME idempotency key to a fresh app and the
    receipt-guard replays the original response WITHOUT re-applying — the kill
    generation is never re-bumped and the hold persists (T-KILL-1).

Seeded against a **``forum_session``** run (``open_forum`` room) so the kill is
exercised on a forum room: the hold is GLOBAL + kind-agnostic (it reads
``system_state``, never ``run.kind``), so the same mechanism fences research,
debate, and forum runs alike. 0 model calls (fake mode).
"""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core import social as _soc
from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    ModelProfile,
    ModelProfileVersion,
    Room,
    RoomMember,
    RoomStatus,
    Run,
    RunMember,
    SystemState,
)
from agora.db.session import make_engine, make_session_factory
from agora.services.mutations import SYSTEM_STATE_ID
from agora.settings import AgoraSettings, load_settings

# Reuse the proven T3.8 real-SIGKILL machinery verbatim (kind-agnostic).
from integration.test_crash_t38 import (  # noqa: E402
    _TOKEN,
    _api_settings,
    _child_cmd,
    _child_env,
    _purge_stale_activation_workflows,
    _receipt,
    _room_row,
    _spawn_and_kill,
    fault_env_for,
)

pytestmark = [pytest.mark.fault]

# §21.4: each fault point must pass five consecutive executions.
CYCLES = 5


@pytest.fixture(scope="session", autouse=True)
def clean_activation_queue():
    """Poison-queue self-healing (mirrors T3.8 / 11b): purge a clogged shared
    ``agora-activations`` queue before + after so an interrupted prior run
    cannot wedge this one."""
    asyncio.run(_purge_stale_activation_workflows())
    yield
    asyncio.run(_purge_stale_activation_workflows())


def _uid() -> str:
    return str(uuid.uuid4())


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module")
def settings() -> AgoraSettings:
    return load_settings()


@pytest.fixture(autouse=True)
async def _release_hold_after(session_factory):
    """Shared dev DB: the global kill sets a GLOBAL hold that would leak into
    every other module — release it after each crash/recovery cycle."""
    yield
    async with session_factory() as s:
        await s.execute(
            text("UPDATE system_state SET scheduling_hold = false WHERE id = :id"),
            {"id": SYSTEM_STATE_ID},
        )
        await s.commit()


async def _gen(session_factory) -> int:
    async with session_factory() as session:
        return (
            await session.execute(
                select(SystemState.kill_generation).where(SystemState.id == SYSTEM_STATE_ID)
            )
        ).scalar_one()


async def _hold(session_factory) -> bool:
    async with session_factory() as session:
        return (
            await session.execute(
                select(SystemState.scheduling_hold).where(SystemState.id == SYSTEM_STATE_ID)
            )
        ).scalar_one()


async def _seed_forum_running(session_factory) -> str:
    """Seed the §21.4 forum boundary: an ``open_forum`` room in status
    ``running`` with an active ``forum_session`` run. The global kill pauses
    every running/stepping room, so this room is the fenced one we assert on."""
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
        room = Room(id=_uid(), title=f"11f-{tag}", mode="open_forum", status=RoomStatus.running)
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
                "topic": "11f forum kill",
                "budget": {"max_activations": 12, "session_max_tokens": 100000},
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
    return room_id


async def test_11f_tkill1_crash_during_global_kill(session_factory, settings, tmp_path: Path) -> None:
    """T-KILL-1 (``global_kill`` point, forum run): SIGKILL right after the
    global kill's durable effect (hold + kill generation + the forum room
    paused with its epoch bump + the receipt, all one transaction) has
    committed, before the HTTP response returns. The operator re-sends the
    SAME idempotency key to a fresh app; the receipt-guard replays the
    original WITHOUT re-applying (kill generation advances exactly once, the
    hold persists, the room stays paused). 5 consecutive executions."""
    for cycle in range(1, CYCLES + 1):
        port = 8471 + cycle
        room_id = await _seed_forum_running(session_factory)
        idem_key = f"11f-kill-c{cycle}-{uuid.uuid4().hex[:8]}"
        sig = tmp_path / f"11f-kill-{cycle}.signal"
        result_file = tmp_path / f"11f-kill-{cycle}.result.json"
        out = tmp_path / f"11f-kill-{cycle}.log"

        gen0 = await _gen(session_factory)
        epoch0 = (await _room_row(session_factory, room_id)).control_epoch

        # Crash run: the child drives its own global kill (the test process
        # cannot reach the API port under §21.1). The effect commits, the hook
        # signals, the response never returns -> SIGKILL.
        env = _child_env(
            {
                "AGORA_OPERATOR_TOKEN": _TOKEN,
                "AGORA_API_PORT": str(port),
                "AGORA_GLOBAL_COMMAND": "kill",
                "AGORA_IDEMPOTENCY_KEY": idem_key,
                "AGORA_RESULT_FILE": str(result_file),
                **fault_env_for("global_kill", str(sig)),
            }
        )
        _spawn_and_kill(_child_cmd("agora.fault_api"), env, stdout_path=out)

        # Post-crash: the durable effect is in place (hold + generation + room
        # paused + epoch + receipt) but the HTTP response was never returned
        # (no result file) — the response was lost, not the effect.
        assert not result_file.exists(), "the response should not have returned before the kill"
        assert await _hold(session_factory) is True, "the scheduling hold must persist across the crash"
        assert await _gen(session_factory) == gen0 + 1, "the kill generation must advance exactly once"
        row = await _room_row(session_factory, room_id)
        assert row.status is RoomStatus.paused
        assert row.control_epoch == epoch0 + 1
        assert await _receipt(session_factory, idem_key) is not None

        # Recovery: a FRESH app re-sends the SAME idempotency key; the
        # receipt-guard replays the original response and does NOT re-apply
        # the effect (generation stays at +1, room stays paused at epoch+1).
        app_settings = _api_settings(port)
        from agora.main import create_app

        app = create_app(app_settings)
        headers = {"Host": f"127.0.0.1:{port}", "Authorization": f"Bearer {_TOKEN}"}
        with TestClient(app, headers=headers) as client:
            r = client.post("/api/global/kill", headers={"Idempotency-Key": idem_key})
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["kill_generation"] == gen0 + 1  # NOT +2 (replay)
            assert body["hold"] is True

        assert await _gen(session_factory) == gen0 + 1, "replay must not re-bump the generation"
        assert await _hold(session_factory) is True, "the hold must persist (never cleared on restart)"
        row = await _room_row(session_factory, room_id)
        assert row.status is RoomStatus.paused
        assert row.control_epoch == epoch0 + 1  # NOT re-applied (epoch stays +1)
        receipt = await _receipt(session_factory, idem_key)
        assert receipt is not None
        assert receipt.original_response is not None
        assert receipt.original_response["body"]["kill_generation"] == gen0 + 1
