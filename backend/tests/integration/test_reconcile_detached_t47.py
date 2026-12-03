"""Detached-state reconciliation — orphaned queued activations + detached runs.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
No LLM traffic and no live DBOS dependency: orphan liveness uses a FAKE
workflow-status reader (the production reader hits ``dbos.workflow_status``
directly, same contract as reconcile_dead).

The scan is GLOBAL (every queued activation / detached run in the database),
so assertions target THIS test's seeded rows only, never global counts. The
isolation fixture cancels the whole candidate set at setup — the same
discipline as test_reconcile_dead_t46 — so a concurrent full-suite run cannot
shift the set mid-test.

Mandatory assertions:
  ORPHAN           queued, room idle, active_run_id NULL, no outbox intent,
                   no workflow row, past grace -> cancelled as `failed` +
                   the detached run closed as `failed` (stop_reason
                   `detached_room`) + a `run.closure` event.
  LIVE-OUTBOX      queued with an outbox intent row -> untouched.
  LIVE-WORKFLOW    queued with a DBOS workflow row -> untouched.
  GRACE            queued, past nothing yet (within grace) -> untouched.
  LIVE-ROOM        queued in a `running` room -> untouched.
  WAKE-CONSUME     the orphan's claimed wake item is consumed.
  DETACHED-RUN     idle room, active_run_id NULL, nonterminal run, no queued
                   activations -> run closed as `failed` + `run.closure`.
  REATTACHED       room active_run_id == run.id -> untouched.
  IDEMPOTENT       a second pass changes nothing.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

import _test_isolation as _tis
import pytest
from sqlalchemy import select, text

from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    Event,
    Room,
    RoomStatus,
    Run,
    RunState,
    WakeItem,
    WakeState,
)
from agora.db.session import make_engine, make_session_factory
from agora.runtime.reconcile_detached import (
    reconcile_detached_states,
    reconcile_orphaned_queued,
)
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


class _FakeStatusReader:
    def __init__(self, table: dict[str, tuple[str, str | None]]) -> None:
        self._table = table

    async def __call__(self, workflow_ids: list[str]) -> dict[str, tuple[str, str | None]]:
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
    """Hermetic against the shared dev DB (global scan, same as reconcile_dead).

    Setup neutralizes the whole candidate set: queued activations in
    non-running rooms are cancelled, detached runs are failed. Teardown is a
    no-op (the pass under test already moved every row it could see, and this
    test only ever creates rows in its own unique-titled rooms).
    """
    async with session_factory() as session:
        await session.execute(
            text(
                "UPDATE activations SET state = 'cancelled', ended_at = now() "
                "WHERE state = 'queued' AND room_id IN ("
                "  SELECT id FROM rooms WHERE created_at >= :t0"
                "  AND (status NOT IN ('running','stepping') OR archived_at IS NOT NULL))"
            ),
            _tis.t0_param(),
        )
        await session.execute(
            text(
                "UPDATE runs SET state = 'failed', stop_reason = 'test_isolation', ended_at = now() "
                "WHERE state IN ('active','awaiting_operator') AND id IN ("
                "  SELECT r.id FROM runs r JOIN rooms rm ON rm.id = r.room_id "
                "  WHERE rm.id IN (SELECT id FROM rooms WHERE created_at >= :t0)"
                "  AND rm.status IN ('idle','paused') "
                "AND (rm.active_run_id IS NULL OR rm.active_run_id <> r.id))"
            ),
            _tis.t0_param(),
        )
        # Archived rooms with an attached nonterminal run (the archive bypassed
        # the run-closure path) are also in the candidate set now.
        await session.execute(
            text(
                "UPDATE runs SET state = 'failed', stop_reason = 'test_isolation', ended_at = now() "
                "WHERE state IN ('active','awaiting_operator') AND id IN ("
                "  SELECT r.id FROM runs r JOIN rooms rm ON rm.id = r.room_id "
                "  WHERE rm.id IN (SELECT id FROM rooms WHERE created_at >= :t0)"
                "  AND rm.archived_at IS NOT NULL)"
            ),
            _tis.t0_param(),
        )
        await session.commit()
    yield


@pytest.fixture
def settings():
    s = load_settings()
    s.AGORA_ACTIVATION_RECONCILE_GRACE_S = 1.0  # tiny window: backdating elapses it
    return s


# --- seeds --------------------------------------------------------------------


async def _seed_room(session_factory, *, status: str = "idle", archived: bool = False) -> str:
    room = Room(
        id=uid(), title=f"t47detached-{uuid.uuid4().hex[:8]}", mode="research", status=RoomStatus(status)
    )
    if archived:
        room.archived_at = datetime.now(UTC)
    async with session_factory() as session:
        session.add(room)
        await session.commit()
        return room.id


async def _seed_run(session_factory, room_id: str, *, reattach: bool = False) -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state=RunState.active,
        phase="INDEPENDENT",
        phase_generation=1,
        config_snapshot={"mode": "research"},
        budget={"max_tokens": 1_000},
        spent={},
        reserved={},
    )
    async with session_factory() as session:
        session.add(r)
        await session.flush()
        if reattach:
            await session.execute(
                text("UPDATE rooms SET active_run_id = :rid WHERE id = :rmid"),
                {"rid": r.id, "rmid": room_id},
            )
        await session.commit()
    return r.id


async def _seed_agent(session_factory, handle: str) -> str:
    agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
    async with session_factory() as session:
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_queued_activation(
    session_factory,
    room_id: str,
    run_id: str | None,
    agent_id: str,
    *,
    created_ago_s: float = 5.0,
    wake_ids: list[str] | None = None,
) -> str:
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
                phase_generation=1,
                wake_ids=wake_ids or [],
                workflow_id=f"act:{activation_id}",
                state=ActivationState.queued,
            )
        )
        await session.commit()
        if created_ago_s:
            back = datetime.now(UTC) - timedelta(seconds=created_ago_s)
            await session.execute(
                text("UPDATE activations SET created_at = :t WHERE id = :id"),
                {"t": back, "id": activation_id},
            )
            await session.commit()
    return activation_id


async def _seed_outbox_intent(session_factory, activation_id: str, *, state: str = "pending") -> None:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO outbox (id, kind, payload, deduplication_key, state, attempts, created_at) "
                "VALUES (:id, 'activation.enqueue', CAST(:payload AS jsonb), :key, :state, 0, now())"
            ),
            {
                "id": uid(),
                "payload": json.dumps({"activation_id": activation_id}),
                "key": f"act-enqueue:{activation_id}",
                "state": state,
            },
        )
        await session.commit()


async def _seed_claimed_wake(session_factory, room_id: str, run_id: str | None, agent_id: str) -> str:
    wake_id = uid()
    async with session_factory() as session:
        session.add(
            WakeItem(
                id=wake_id,
                room_id=room_id,
                run_id=run_id,
                agent_id=agent_id,
                reason="test",
                state=WakeState.claimed,
                owning_activation_id=None,
            )
        )
        await session.commit()
    return wake_id


# --- state readers ------------------------------------------------------------


async def _activation_state(session_factory, activation_id: str) -> str:
    async with session_factory() as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        return a.state.value


async def _run_row(session_factory, run_id: str) -> tuple[str, str | None]:
    async with session_factory() as session:
        r = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        return (r.state.value, r.stop_reason)


async def _closure_events(session_factory, run_id: str) -> list[dict]:
    async with session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(Event).where(Event.run_id == run_id, Event.event_type == "run.closure")
                )
            )
            .scalars()
            .all()
        )
        return [e.payload for e in rows]


async def _run_pass(session_factory, settings, table: dict[str, tuple[str, str | None]]):
    return await reconcile_detached_states(
        session_factory,
        settings=settings,
        status_reader=_FakeStatusReader(table),
    )


# --- ORPHAN: the deadlock case --------------------------------------------------


async def test_orphan_queued_cancelled_and_run_closed(session_factory, settings) -> None:
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)  # detached: active_run_id stays NULL
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_queued_activation(session_factory, room_id, run_id, agent_id)

    await _run_pass(session_factory, settings, table={})

    assert await _activation_state(session_factory, act) == "failed"
    state, stop_reason = await _run_row(session_factory, run_id)
    assert state == "failed"
    assert stop_reason == "detached_room"
    closures = await _closure_events(session_factory, run_id)
    assert len(closures) == 1
    assert closures[0]["stop_reason"] == "detached_room"
    # End state, not rep counts: a concurrent live worker's own reconcile pass
    # may have won the race and moved the row before _run_pass did.


async def test_orphan_consumes_claimed_wake(session_factory, settings) -> None:
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    wake_id = await _seed_claimed_wake(session_factory, room_id, run_id, agent_id)
    await _seed_queued_activation(session_factory, room_id, run_id, agent_id, wake_ids=[wake_id])

    await _run_pass(session_factory, settings, table={})

    async with session_factory() as session:
        w = (await session.execute(select(WakeItem).where(WakeItem.id == wake_id))).scalar_one()
        assert w.state is WakeState.consumed


# --- LIVE: never touched --------------------------------------------------------


async def test_queued_with_outbox_intent_is_live(session_factory, settings) -> None:
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_queued_activation(session_factory, room_id, run_id, agent_id)
    await _seed_outbox_intent(session_factory, act)

    await _run_pass(session_factory, settings, table={})

    assert await _activation_state(session_factory, act) == "queued"


async def test_queued_with_dispatched_outbox_and_no_workflow_is_orphan_sdx017(
    session_factory, settings
) -> None:
    """ADR-SDX-017: the DBOS TRUNCATE wedge.

    A ``dbos.*`` TRUNCATE deletes the workflow row but leaves the outbox
    intent in its terminal ``dispatched`` state. The dispatcher never re-claims
    a dispatched row, so the activation's only real owner (its DBOS workflow)
    is gone — it is an ORPHAN. The old code treated any outbox row as liveness
    and left it queued forever, pinning a global activation slot.
    """
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_queued_activation(session_factory, room_id, run_id, agent_id)
    # Terminal outbox row + NO workflow row (table={}).
    await _seed_outbox_intent(session_factory, act, state="dispatched")

    await _run_pass(session_factory, settings, table={})

    assert await _activation_state(session_factory, act) == "failed"


async def test_queued_with_failed_outbox_and_no_workflow_is_orphan_sdx017(session_factory, settings) -> None:
    """ADR-SDX-017: a terminal ``failed`` outbox row is also not liveness.

    ``fail`` drives a row to ``failed`` (out of attempts) and the dispatcher
    never re-claims it — same wedge as ``dispatched`` if the workflow is gone.
    """
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_queued_activation(session_factory, room_id, run_id, agent_id)
    await _seed_outbox_intent(session_factory, act, state="failed")

    await _run_pass(session_factory, settings, table={})

    assert await _activation_state(session_factory, act) == "failed"


async def test_queued_with_dispatched_outbox_but_live_workflow_is_live_sdx017(
    session_factory, settings
) -> None:
    """ADR-SDX-017 control: a terminal outbox row is fine when the DBOS
    workflow still owns the activation — the reconciliation must NOT cancel a
    live activation just because its outbox intent was ack'd."""
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_queued_activation(session_factory, room_id, run_id, agent_id)
    await _seed_outbox_intent(session_factory, act, state="dispatched")

    # A live DBOS workflow row (the dispatcher ack'd the outbox and the
    # workflow is in-flight): this activation is live.
    await _run_pass(session_factory, settings, table={f"act:{act}": ("PENDING", None)})

    assert await _activation_state(session_factory, act) == "queued"


async def test_queued_with_workflow_row_is_live(session_factory, settings) -> None:
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_queued_activation(session_factory, room_id, run_id, agent_id)

    await _run_pass(session_factory, settings, table={f"act:{act}": ("PENDING", None)})

    assert await _activation_state(session_factory, act) == "queued"


async def test_queued_within_grace_is_live(session_factory, settings) -> None:
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    # Fresh row (no backdating) + a wide grace window: never an orphan yet.
    settings.AGORA_ACTIVATION_RECONCILE_GRACE_S = 3600.0
    act = await _seed_queued_activation(session_factory, room_id, run_id, agent_id, created_ago_s=0.0)

    await _run_pass(session_factory, settings, table={})

    assert await _activation_state(session_factory, act) == "queued"


async def test_queued_in_running_room_is_live(session_factory, settings) -> None:
    room_id = await _seed_room(session_factory, status="running")
    run_id = await _seed_run(session_factory, room_id, reattach=True)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_queued_activation(session_factory, room_id, run_id, agent_id)

    await _run_pass(session_factory, settings, table={})

    assert await _activation_state(session_factory, act) == "queued"


async def test_queued_in_archived_running_room_is_orphan(session_factory, settings) -> None:
    # Raw-SQL test archives can leave status='running' behind the archived_at
    # flag. An archived room can never schedule regardless of status, so its
    # queued activation is an orphan (the 7-row gate residue class).
    room_id = await _seed_room(session_factory, status="running", archived=True)
    run_id = await _seed_run(session_factory, room_id, reattach=True)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_queued_activation(session_factory, room_id, run_id, agent_id)

    await _run_pass(session_factory, settings, table={})

    assert await _activation_state(session_factory, act) == "failed"


# --- DETACHED-RUN: run parks forever, no operator escape ------------------------


async def test_detached_run_closed(session_factory, settings) -> None:
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)  # detached: active_run_id NULL

    await _run_pass(session_factory, settings, table={})

    state, stop_reason = await _run_row(session_factory, run_id)
    assert state == "failed"
    assert stop_reason == "detached_room"
    closures = await _closure_events(session_factory, run_id)
    assert len(closures) == 1
    # NOTE: we assert the END STATE, not rep.detached_closed — in the full
    # suite a concurrent live worker may run its own reconcile pass between
    # seed and _run_pass and win the race. The end state is identical either
    # way (failed / detached_room / exactly one closure event).


async def test_reattached_run_is_untouched(session_factory, settings) -> None:
    room_id = await _seed_room(session_factory, status="paused")
    run_id = await _seed_run(session_factory, room_id, reattach=True)

    await _run_pass(session_factory, settings, table={})

    state, _ = await _run_row(session_factory, run_id)
    assert state == "active"


async def test_archived_attached_run_closed(session_factory, settings) -> None:
    # The archive bypassed the run-closure path (raw-SQL archive): the room is
    # archived while its ATTACHED run is still nonterminal. Structurally stuck
    # forever (renewal hold can never resume) — the pass must close it.
    room_id = await _seed_room(session_factory, status="paused", archived=True)
    run_id = await _seed_run(session_factory, room_id, reattach=True)

    await _run_pass(session_factory, settings, table={})

    state, stop_reason = await _run_row(session_factory, run_id)
    assert state == "failed"
    assert stop_reason == "archived_room"
    closures = await _closure_events(session_factory, run_id)
    assert len(closures) == 1
    # End state, not rep counts (concurrent live worker may win the race).


async def test_unarchived_reattached_run_is_untouched(session_factory, settings) -> None:
    # Control: a live (non-archived) paused room with an attached run is a
    # legitimate paused-mid-session state — the pass must not touch it.
    room_id = await _seed_room(session_factory, status="paused")
    run_id = await _seed_run(session_factory, room_id, reattach=True)

    await _run_pass(session_factory, settings, table={})

    state, _ = await _run_row(session_factory, run_id)
    assert state == "active"


# --- IDEMPOTENT ------------------------------------------------------------------


async def test_second_pass_is_noop(session_factory, settings) -> None:
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    act = await _seed_queued_activation(session_factory, room_id, run_id, agent_id)

    await _run_pass(session_factory, settings, table={})
    second = await _run_pass(session_factory, settings, table={})

    assert await _activation_state(session_factory, act) == "failed"
    # End state (not first-pass counts): a concurrent live worker may have
    # already cancelled the orphan between seed and first pass.
    # Everything terminal now: the second pass finds nothing to do.
    assert second.detached_closed == 0
    # The closure event must not be duplicated by the second pass.
    closures = await _closure_events(session_factory, run_id)
    assert len(closures) == 1


# --- direct call: reconcile_orphaned_queued returns the report triple -----------


async def test_orphan_direct_call_returns_counts(session_factory, settings) -> None:
    room_id = await _seed_room(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    await _seed_queued_activation(session_factory, room_id, run_id, agent_id)

    considered, cancelled, runs_closed = await reconcile_orphaned_queued(
        session_factory, settings=settings, status_reader=_FakeStatusReader({})
    )

    assert considered >= 1
    assert cancelled >= 1
    assert runs_closed >= 1
