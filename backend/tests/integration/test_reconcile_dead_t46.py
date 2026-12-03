"""T4.6 / §9.5 step 2 — runtime activation↔workflow reconciliation.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
No LLM traffic and no live DBOS instance: the liveness decision logic is
exercised by driving ``reconcile_dead_activations`` with a FAKE status
reader that returns canned ``dbos.workflow_status`` rows, so the rules are
testable in isolation (the production reader hits ``dbos.workflow_status``
directly — verified live against a real terminal-ERROR zombie).

Mandatory assertions:
  DEAD-OTHER     a `running` activation whose workflow is terminal-ERROR
                 owned by a DIFFERENT (dead) executor is finalized as failed
                 immediately — this is the zombie case (a crashed worker's
                 dead workflow leaves the activation pinned to a global
                 activation slot forever).
  DEAD-TERMINAL  CANCELLED / MAX_RECOVERY_ATTEMPTS_EXCEEDED finalize
                 immediately regardless of owner.
  LIVE-ERROR     an ERROR owned by THIS live worker is left alone within the
                 grace window (DBOS recovery may still be acting).
  LIVE-GRACE     after the grace window elapses, the same this-executor ERROR
                 (and a missing workflow row) finalizes as failed.
  LIVE-NEVER     SUCCESS / PENDING / ENQUEUED / DELAYED / SUSPENDED are never
                 touched (the workflow's own finalizer owns SUCCESS).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import _test_isolation as _tis
import pytest
from sqlalchemy import select, text

from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    Room,
    RoomStatus,
    Run,
    RunState,
)
from agora.db.session import make_engine, make_session_factory
from agora.runtime.reconcile_dead import DeadReconcileReport, reconcile_dead_activations
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


class _FakeStatusReader:
    """Returns canned workflow statuses for the given workflow IDs."""

    def __init__(self, table: dict[str, tuple[str, str | None]]) -> None:
        self._table = table
        self.calls: list[list[str]] = []

    async def __call__(self, workflow_ids: list[str]) -> dict[str, tuple[str, str | None]]:
        self.calls.append(list(workflow_ids))
        return {wfid: self._table[wfid] for wfid in workflow_ids if wfid in self._table}


# --- fixtures -----------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(autouse=True)
async def _isolate(session_factory):
    """Hermetic against the shared dev DB (same discipline as the driver test).

    The reconcile scan is GLOBAL — it considers every `running` activation in
    the database, not just this test's. In the full suite, an earlier crash
    harness (test_crash_t38) leaves stale `running` activations whose old
    timestamps would push them past a short grace window and get finalized,
    breaking a `finalized == 1` assertion. So setup cancels ALL `running`
    activations (only just-before-this-test, so other test files are
    unaffected), leaving a clean running set for the scan. Teardown cancels
    this test's room activations so they never pin the global activation pool.
    """
    async with session_factory() as session:
        await session.execute(
            text(
                "UPDATE runs SET state = 'failed', stop_reason = 'test_isolation' WHERE id IN ("
                "  SELECT r.id FROM runs r JOIN rooms rm ON rm.id = r.room_id"
                "  WHERE rm.id IN (" + _tis.TEST_ROOM_IDS_SUBQUERY + ")"
                "  AND rm.status IN ('running','stepping') AND r.state = 'active')"
            ),
            _tis.t0_param(),
        )
        await session.execute(
            text(
                "UPDATE rooms SET status = 'idle' WHERE id IN ("
                + _tis.TEST_ROOM_IDS_SUBQUERY
                + ") AND status IN ('running','stepping')"
            ),
            _tis.t0_param(),
        )
        await session.execute(
            text(
                "UPDATE activations SET state = 'cancelled' WHERE state = 'running' "
                "AND room_id IN (" + _tis.TEST_ROOM_IDS_SUBQUERY + ")"
            ),
            _tis.t0_param(),
        )
        await session.commit()
    yield
    # Teardown: cancel this test's room activations (test-room titles are
    # unique per test, so this is scoped to just-created rows).
    async with session_factory() as session:
        await session.execute(
            text(
                "UPDATE activations SET state = 'cancelled' WHERE room_id IN ("
                "  SELECT id FROM rooms WHERE title LIKE 't46recon-%') AND state IN ('queued','running')"
            )
        )
        await session.commit()


@pytest.fixture
def mutation_service(session_factory):
    return MutationService(session_factory)


@pytest.fixture
def settings():
    return load_settings()


# --- seeds --------------------------------------------------------------------


async def _seed_room(session_factory, *, status: str = "running") -> str:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(
            id=uid(), title=f"t46recon-{uuid.uuid4().hex[:8]}", mode="research", status=RoomStatus(status)
        )
        session.add(room)
        await session.commit()
        return room.id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_run(session_factory, room_id: str) -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state=RunState.active,
        phase="INDEPENDENT",
        phase_generation=2,
        config_snapshot={"mode": "research", "auto_phase_exit": True},
        budget={"max_tokens": 100_000},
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


async def _seed_running_activation(
    session_factory, room_id: str, run_id: str, agent_id: str, *, started_ago_s: float = 0.0
) -> str:
    """A `running` activation with workflow_id ``act:<id>``, optionally with a
    backdated ``started_at`` (to elapse the grace window)."""
    activation_id = uid()
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        session.add(
            Activation(
                id=activation_id,
                run_id=run_id,
                room_id=room_id,
                agent_id=agent_id,
                epoch=room.control_epoch,
                phase_generation=2,
                wake_ids=[],
                workflow_id=f"act:{activation_id}",
                state=ActivationState.running,
            )
        )
        await session.commit()
        if started_ago_s:
            back = datetime.now(UTC) - timedelta(seconds=started_ago_s)
            await session.execute(
                text("UPDATE activations SET started_at = :t WHERE id = :id"),
                {"t": back, "id": activation_id},
            )
            await session.commit()
    return activation_id


async def _activation_state(session_factory, activation_id: str) -> str:
    async with session_factory() as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        return a.state.value


LIVE_EXECUTOR = "agora-worker-live-1"
DEAD_EXECUTOR = "agora-worker-dead-1"


async def _run(session_factory, table, settings, mutation_service, *, executor=LIVE_EXECUTOR):
    return await reconcile_dead_activations(
        session_factory,
        mutation_service,
        settings=settings,
        executor_id=executor,
        status_reader=_FakeStatusReader(table),
    )


# --- DEAD-OTHER: the zombie case ----------------------------------------------


async def test_dead_error_other_executor_finalizes(session_factory, mutation_service, settings) -> None:
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_running_activation(session_factory, room_id, run_id, agent_id)
    table = {f"act:{act}": ("ERROR", DEAD_EXECUTOR)}  # a DEAD executor owns it

    rep = await _run(session_factory, table, settings, mutation_service)

    assert rep.finalized == 1
    assert await _activation_state(session_factory, act) == "failed"


# --- DEAD-TERMINAL: cancel / max-recovery, regardless of owner ----------------


async def test_cancelled_finalizes_regardless_of_owner(session_factory, mutation_service, settings) -> None:
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_running_activation(session_factory, room_id, run_id, agent_id)
    # Even owned by THIS executor, CANCELLED is dead (the operator decided).
    table = {f"act:{act}": ("CANCELLED", LIVE_EXECUTOR)}

    rep = await _run(session_factory, table, settings, mutation_service)

    assert rep.finalized == 1
    assert await _activation_state(session_factory, act) == "failed"


# --- LIVE-ERROR: this-executor ERROR within grace is untouched ----------------


async def test_this_executor_error_within_grace_is_left(session_factory, mutation_service, settings) -> None:
    # A large grace window so the just-started activation is well inside it.
    settings.AGORA_ACTIVATION_RECONCILE_GRACE_S = 3600.0
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_running_activation(session_factory, room_id, run_id, agent_id)
    table = {f"act:{act}": ("ERROR", "agora-worker-live-1")}  # THIS executor

    rep = await _run(session_factory, table, settings, mutation_service)

    assert rep.finalized == 0
    assert await _activation_state(session_factory, act) == "running"


# --- LIVE-GRACE: after the window, this-executor ERROR + missing row finalize -


async def test_this_executor_error_after_grace_finalizes(session_factory, mutation_service, settings) -> None:
    settings.AGORA_ACTIVATION_RECONCILE_GRACE_S = 1.0  # tiny window
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    # Backdate started_at so the (1s) grace window has elapsed.
    act = await _seed_running_activation(session_factory, room_id, run_id, agent_id, started_ago_s=5.0)
    table = {f"act:{act}": ("ERROR", "agora-worker-live-1")}  # THIS executor, past grace

    rep = await _run(session_factory, table, settings, mutation_service)

    assert rep.finalized == 1
    assert await _activation_state(session_factory, act) == "failed"


async def test_missing_workflow_row_after_grace_is_dead(session_factory, mutation_service, settings) -> None:
    settings.AGORA_ACTIVATION_RECONCILE_GRACE_S = 1.0
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_running_activation(session_factory, room_id, run_id, agent_id, started_ago_s=5.0)
    table: dict[str, tuple[str, str | None]] = {}  # no row at all

    rep = await _run(session_factory, table, settings, mutation_service)

    assert rep.finalized == 1
    assert await _activation_state(session_factory, act) == "failed"


# --- LIVE-NEVER: never-touched statuses ----------------------------------------


async def test_never_dead_statuses_left_alone(session_factory, mutation_service, settings) -> None:
    settings.AGORA_ACTIVATION_RECONCILE_GRACE_S = 1.0  # even past grace
    never_dead = ["SUCCESS", "PENDING", "ENQUEUED", "DELAYED", "SUSPENDED"]
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    # One activation per status, each with its OWN agent (the partial unique
    # index allows one active activation per room/agent), all backdated past
    # the grace window.
    acts: dict[str, str] = {}
    for st in never_dead:
        agent_id = await _seed_agent(session_factory, f"{st.lower()}-{uuid.uuid4().hex[:8]}")
        act = await _seed_running_activation(session_factory, room_id, run_id, agent_id, started_ago_s=5.0)
        acts[st] = act
    table = {f"act:{act}": (st, "agora-worker-live-1") for st, act in acts.items()}

    rep = await _run(session_factory, table, settings, mutation_service)

    assert rep.finalized == 0
    for act in acts.values():
        assert await _activation_state(session_factory, act) == "running"


# --- no-op: no running activations --------------------------------------------


async def test_empty_status_table_noop(session_factory, mutation_service, settings) -> None:
    # A large grace window: any running activation with no workflow row (the
    # empty fake table) is still LIVE, so nothing is finalized. This is the
    # safe default — the reconcile only ever acts on an UNAMBIGUOUS dead state.
    settings.AGORA_ACTIVATION_RECONCILE_GRACE_S = 3600.0
    table: dict[str, tuple[str, str | None]] = {}
    rep = await _run(session_factory, table, settings, mutation_service)
    assert isinstance(rep, DeadReconcileReport)
    assert rep.finalized == 0
