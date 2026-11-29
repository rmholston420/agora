"""ADR-0075 / G1 acceptance (spec §15.1, §15.5, §16.2): post-commit DBOS
workflow cancellation + cancellation progress.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
The app under test builds a REAL cross-process ``DBOSClient`` against the dev
``agora_dbos`` system database (lazy — no live DBOS context in the API
process), so the cross-process cancel path is genuinely exercised end to end.

Deterministic shape (no :8090 dependency, no race with the dev worker): a
running room with a seeded in-flight ``running`` activation whose ``act:<id>``
workflow is DELAYED (delayed one hour out) in the DBOS system database. A
DELAYED row is not claimable by any DBOS executor until its delay elapses, so
no process can touch it between the seed and the cancel — and the guarded
cancel UPDATE (``status NOT IN (SUCCESS, ERROR)``) still matches it (verified
T0.5b: DELAYED -> CANCELLED, SUCCESS untouched).

Flow under test:
  stop (running room + active run)
    -> the response's cancellation_progress is the IN-TRANSACTION snapshot
       (mode dbos_cancelled, requested/in_flight/queued counts), reported
       SEPARATELY from the committed control state (§15.1) and stored in the
       durable receipt (T2.2);
    -> POST-COMMIT, the side effect issues the cross-process DBOS cancel:
       the DELAYED row flips to CANCELLED (§15.1 "After commit, request
       workflow and HTTP cancellation");
    -> the house convergence pass ``reconcile_dead_activations`` (run
       in-process here, exactly as the worker's 0.5s tick runs it) finalizes
       the running activation as failed — CANCELLED is dead-immediately;
    -> an idempotent replay of the SAME stop key returns the EXACT original
       response (the snapshot lives in the receipt; the side effect is never
       re-run on replay).

GET /api/global/state reports live cancellation progress (§16.2).
"""

from __future__ import annotations

import asyncio
import time
import uuid

import asyncpg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from agora.db.models import Activation, ActivationState, Room
from agora.db.session import asyncpg_system_dsn, session_scope
from agora.main import create_app
from agora.runtime.reconcile_dead import make_live_status_reader, reconcile_dead_activations
from agora.settings import AgoraSettings

from .test_commands import _agents, _cmd, _frame, _profile, _room, _start_run, runid

pytestmark = [pytest.mark.integration]


def _settings() -> AgoraSettings:
    from .test_commands import _settings as _t24_settings

    return _t24_settings()


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(
        app, headers={"Host": "127.0.0.1:8400", "Authorization": f"Bearer {_settings().AGORA_OPERATOR_TOKEN}"}
    ) as c:
        yield c


def _dbos_dsn() -> str:
    """``asyncpg_system_dsn`` already returns the plain ``postgresql://`` scheme."""
    return asyncpg_system_dsn(_settings())


async def _dbos_status(workflow_id: str) -> str:
    conn = await asyncpg.connect(_dbos_dsn())
    try:
        row = await conn.fetchrow(
            "SELECT status FROM dbos.workflow_status WHERE workflow_uuid = $1", workflow_id
        )
        assert row is not None, f"no workflow_status row for {workflow_id}"
        return row["status"]
    finally:
        await conn.close()


async def _seed_in_flight(session_factory, room_id: str, run_id: str, agent_id: str) -> str:
    """Seed a RUNNING activation whose ``act:<id>`` workflow is DELAYED an hour
    out — claimable by no DBOS executor until the delay elapses, so the row is
    provably untouched between seed and cancel (deterministic against the
    running dev worker)."""
    activation_id = str(uuid.uuid4())
    wf_id = f"act:{activation_id}"
    async with session_scope(session_factory) as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        session.add(
            Activation(
                id=activation_id,
                run_id=run_id,
                room_id=room_id,
                agent_id=agent_id,
                epoch=room.control_epoch,
                phase_generation=1,
                frozen_config_refs=[],
                wake_ids=[],
                workflow_id=wf_id,
                state=ActivationState.running,
                decision_counter=0,
            )
        )
        await session.commit()
    conn = await asyncpg.connect(_dbos_dsn())
    try:
        now_ms = int(time.time() * 1000)
        await conn.execute(
            "INSERT INTO dbos.workflow_status (workflow_uuid, status, delay_until_epoch_ms) "
            "VALUES ($1, 'DELAYED', $2)",
            wf_id,
            now_ms + 3_600_000,
        )
    finally:
        await conn.close()
    return activation_id


async def _activation_state(session_factory, activation_id: str) -> ActivationState:
    async with session_scope(session_factory) as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        return a.state


def test_stop_cancels_workflow_cross_process_and_replays_identical(client: TestClient) -> None:
    pv = _profile(client)
    agents = _agents(client, pv)
    agent_id = agents[0]["id"]
    room = _room(client, agents)
    _frame(client, room)
    run_id = _start_run(client, room)
    assert client.get(f"/api/rooms/{room}").json()["status"] == "running"

    settings = _settings()
    session_factory = client.app.state.session_factory
    activation_id = asyncio.run(_seed_in_flight(session_factory, room, run_id, agent_id))
    wf_id = f"act:{activation_id}"
    assert asyncio.run(_dbos_status(wf_id)) == "DELAYED"

    try:
        key = f"g1-{runid()}"
        before = client.get(f"/api/rooms/{room}").json()
        r = _cmd(client, room, "stop", {}, key)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "completed"
        assert body["control_epoch"] == before["control_epoch"] + 1

        # §15.1: cancellation progress is reported SEPARATELY from the committed
        # control state — one in-flight (running) activation whose model call
        # drains to the next step boundary. It never claims generation is
        # already stopped.
        cp = body["cancellation_progress"]
        assert cp["mode"] == "dbos_cancelled", cp  # a real cross-process client is wired
        assert cp["requested"] == 1, cp
        assert cp["in_flight"] == 1, cp
        assert cp["queued"] == 0, cp
        assert cp["reason"] == "room stop", cp

        # POST-COMMIT, §15.1 "After commit, request workflow cancellation":
        # the guarded cross-process UPDATE flipped the DELAYED row to
        # CANCELLED (terminal rows untouched — T0.5b).
        assert asyncio.run(_dbos_status(wf_id)) == "CANCELLED"

        # House convergence: the reconcile pass (exactly what the worker's
        # 0.5s tick runs) finalizes the running activation — CANCELLED is
        # dead-immediately (no grace window).
        report = asyncio.run(
            reconcile_dead_activations(
                session_factory,
                client.app.state.mutation_service,
                settings=settings,
                executor_id="g1-test",
                status_reader=make_live_status_reader(settings),
            )
        )
        assert report.finalized >= 1, f"reconcile pass finalized {report.finalized}"
        assert asyncio.run(_activation_state(session_factory, activation_id)) is ActivationState.failed

        # Idempotent replay (T2.2): the SAME key returns the EXACT original
        # response — the snapshot lives in the durable receipt, so the side
        # effect is never re-run and the bytes are identical.
        r2 = _cmd(client, room, "stop", {}, key)
        assert r2.status_code == 200, r2.text
        assert r2.json() == body, "replay must return the original response (ADR-0075)"
        # And the epoch did not bump on replay.
        assert client.get(f"/api/rooms/{room}").json()["control_epoch"] == body["control_epoch"]
    finally:
        # Remove the synthetic workflow row (the activation row rides with the
        # room's test cleanup archive).
        async def _cleanup(wf_id: str) -> None:
            conn = await asyncpg.connect(_dbos_dsn())
            try:
                await conn.execute("DELETE FROM dbos.workflow_status WHERE workflow_uuid = $1", wf_id)
            finally:
                await conn.close()

        asyncio.run(_cleanup(wf_id))


def test_global_state_reports_cancellation_progress(client: TestClient) -> None:
    # §16.2 "Holds and cancellation progress": the live in-flight view per
    # room. mode "idle" (empty map) = nothing draining; "draining" = in-flight
    # model calls still running to their step boundary.
    st = client.get("/api/global/state").json()
    assert st["scheduling_hold"] in (True, False)
    cp = st["cancellation_progress"]
    assert cp["mode"] in ("idle", "draining", "error"), cp
    assert isinstance(cp["per_room"], dict)
    for counts in cp["per_room"].values():
        assert set(counts) == {"in_flight", "queued"}
