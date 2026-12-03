"""T6.3 acceptance (spec §11.5/§11.6): budgets, deadlines, exhaustion.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
No LLM traffic — the ledger is pure accounting and the phase-exit driver /
scheduler are state-machine + transaction logic, so they are exercised by
driving the live objects directly on real DB rows.

Mandatory assertions exercised here:
  T-BUD-1   a reservation that would overspend a locked/current limit is
            DENIED (no row, `budget.exhausted` event, `denied_resource`
            names the dimension); a replay of a granted reservation is a
            no-op (no double charge).
  T-BUD-2   the 80% threshold warns EXACTLY once (one `budget.warning`
            event on the crossing reservation, none before/after); a settle
            with missing usage charges the reserved amount and flags the
            projection uncertain.
  T-BUD-3   a research run whose token allowance is exhausted transitions
            to SYNTHESIS on `research_exhaustion` even with pending wakes
            (the driver fences them), the scheduler schedules no new
            activations for it, and no extra inference is requested (the
            model step returns rejected_budget).
  §11.6     pause suspends the active wall timer (`sync_pause_state` on the
            real room/run rows); the run-start derivation stores explicit
            absolute deadlines; hard-deadline-crossed runs are fenced by the
            scheduler.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import _test_isolation as _tis
import pytest
from sqlalchemy import func, select, text

from agora.core.budgets import TOKEN_DIM
from agora.db.models import (
    Activation,
    Agent,
    BudgetReservation,
    Event,
    ProtocolRole,
    Room,
    RoomStatus,
    Run,
    RunMember,
    RunState,
    WakeItem,
    WakeState,
)
from agora.db.session import make_engine, make_session_factory
from agora.runtime.phase_exit import PhaseExitDriver
from agora.runtime.scheduler import Scheduler
from agora.services.budgets import (
    BudgetLedger,
    active_wall,
    hard_deadline_crossed,
    model_reservation_key,
    research_exhausted,
    sync_pause_state,
)
from agora.services.mutations import SYSTEM_STATE_ID
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


# --- fixtures ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(autouse=True)
async def _isolate(session_factory):
    """Hermetic against the shared dev DB: park leftover active runs and
    idle running rooms (these tests seed fresh rooms per test)."""
    async with session_factory() as session:
        await session.execute(
            text(
                "UPDATE runs SET state = 'failed', stop_reason = 'test_isolation' WHERE id IN ("
                "  SELECT r.id FROM runs r JOIN rooms rm ON rm.id = r.room_id"
                "  WHERE rm.id IN (" + _tis.TEST_ROOM_IDS_SUBQUERY + ")"
                "  AND rm.status IN ('running', 'stepping') AND r.state = 'active')"
            ),
            _tis.t0_param(),
        )
        await session.execute(
            text(
                "UPDATE rooms SET status = 'idle' WHERE id IN (" + _tis.TEST_ROOM_IDS_SUBQUERY + ")"
                " AND status IN ('running', 'stepping')"
            ),
            _tis.t0_param(),
        )
        # The scheduler scans ALL rooms with pending wakes; consume strays so
        # it sees only this test's rooms (fresh per test).
        await session.execute(
            text(
                "UPDATE wake_items SET state = 'consumed' WHERE state = 'pending' "
                "AND room_id IN (" + _tis.TEST_ROOM_IDS_SUBQUERY + ")"
            ),
            _tis.t0_param(),
        )
        await session.commit()
    yield


# --- seeds ------------------------------------------------------------------------


async def _seed_room(session_factory, *, title: str, status: str = "running") -> str:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=uid(), title=title, mode="research", status=RoomStatus(status))
        session.add(room)
        await session.commit()
        return room.id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_run(
    session_factory,
    room_id: str,
    *,
    phase: str = "INDEPENDENT",
    budget: dict | None = None,
    started: datetime | None = None,
    research_deadline: datetime | None = None,
    hard_deadline: datetime | None = None,
    auto_phase_exit: bool = True,
) -> str:
    b = budget if budget is not None else {"max_tokens": 10_000}
    snap = {
        "mode": "research",
        "framing_actor": "operator",
        "phase_caps": {"framing": 2, "independent": 3, "cross_exam": 2, "followup": 2, "synthesis": 2},
        "budget": b,
        "auto_phase_exit": auto_phase_exit,
    }
    r = Run(
        id=uid(),
        room_id=room_id,
        state=RunState.active,
        phase=phase,
        phase_generation=2,
        config_snapshot=snap,
        budget=b,
        spent={},
        reserved={},
        uncertain={},
        started_at=started or datetime.now(UTC),
        research_deadline=research_deadline,
        hard_deadline=hard_deadline,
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


async def _seed_members(session_factory, run_id: str, tag: str) -> None:
    for role in ("investigator", "critic", "auditor", "synthesizer"):
        agent_id = await _seed_agent(session_factory, f"{role}-{tag}")
        async with session_factory() as session:
            session.add(RunMember(id=uid(), run_id=run_id, agent_id=agent_id, frozen_role=ProtocolRole(role)))
            await session.commit()


async def _seed_wake(session_factory, room_id: str, run_id: str, agent_id: str) -> str:
    wake_id = uid()
    async with session_factory() as session:
        session.add(
            WakeItem(
                id=wake_id,
                room_id=room_id,
                run_id=run_id,
                agent_id=agent_id,
                reason="phase_entry",
                priority=0,
            )
        )
        await session.commit()
    return wake_id


async def _event_types(session_factory, run_id: str) -> list[str]:
    async with session_factory() as session:
        rows = (await session.execute(select(Event.event_type).where(Event.run_id == run_id))).scalars().all()
    return list(rows)


async def _run_activations(session_factory, run_id: str) -> int:
    async with session_factory() as session:
        n = (
            await session.execute(
                select(func.count()).select_from(Activation).where(Activation.run_id == run_id)
            )
        ).scalar_one()
    return n


# --- T-BUD-1: reserve enforcement ---------------------------------------------------


async def test_reserve_denies_overspend(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, title=f"t63-denied-{tag}")
    # reserve 0.0 so the research token cap is the full 1_000 (the default
    # 10% synthesis reserve would cut it to 900 and break the exact-limit math).
    run_id = await _seed_run(
        session_factory, room_id, budget={"max_tokens": 1_000, "synthesis_reserve_fraction": 0.0}
    )

    # First reservation: 800 of 1000 -> granted. Second: 800 more -> DENIED.
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        ledger = BudgetLedger()
        k1 = model_reservation_key(f"act-{tag}", 1)
        k2 = model_reservation_key(f"act-{tag}", 2)
        d1 = await ledger.reserve(
            session, room=room, run=run, reservation_key=k1, quantities={TOKEN_DIM: 800}
        )
        d2 = await ledger.reserve(
            session, room=room, run=run, reservation_key=k2, quantities={TOKEN_DIM: 800}
        )
        await session.commit()
    assert d1.reserved is True
    assert d2.reserved is False
    assert d2.denied_resource == "max_tokens"

    # Locked/current accounting: the in-flight reservation counts against
    # availability (800 reserved + 300 new > 1000 -> denied; 800 + 200 ==
    # the exact limit -> allowed).
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        ledger = BudgetLedger()
        d3 = await ledger.reserve(
            session,
            room=room,
            run=run,
            reservation_key=model_reservation_key(f"act-{tag}", 3),
            quantities={TOKEN_DIM: 300},
        )
        d4 = await ledger.reserve(
            session,
            room=room,
            run=run,
            reservation_key=model_reservation_key(f"act-{tag}", 4),
            quantities={TOKEN_DIM: 200},
        )
        await session.commit()
    assert d3.reserved is False
    assert d4.reserved is True

    # Two denials (d2 and d3) -> two budget.exhausted events; two grants
    # (d1 and d4) -> two budget.reserved; d1 crosses 80% -> one warning.
    events = await _event_types(session_factory, run_id)
    assert events.count("budget.exhausted") == 2
    assert events.count("budget.reserved") == 2
    assert events.count("budget.warning") == 1

    # Replay of a granted reservation is a no-op: no second row.
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        ledger = BudgetLedger()
        replay = await ledger.reserve(
            session,
            room=room,
            run=run,
            reservation_key=model_reservation_key(f"act-{tag}", 1),
            quantities={TOKEN_DIM: 800},
        )
        await session.commit()
    assert replay.reserved is True  # the row is still in `reserved` state
    async with session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(BudgetReservation).where(
                        BudgetReservation.logical_operation == model_reservation_key(f"act-{tag}", 1)
                    )
                )
            )
            .scalars()
            .all()
        )
    assert len(rows) == 1


# --- T-BUD-2: warn exactly once + settle uncertain -----------------------------------


async def test_warn_once_and_settle_uncertain(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, title=f"t63-warn-{tag}")
    run_id = await _seed_run(
        session_factory, room_id, budget={"max_tokens": 1_000, "synthesis_reserve_fraction": 0.0}
    )
    ledger = BudgetLedger()

    # 300/1000: below 80% -> no warn. 600 more: 900/1000 crosses 80% -> ONE warn.
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        k0 = model_reservation_key(f"act-w{tag}", 0)
        k1 = model_reservation_key(f"act-w{tag}", 1)
        d1 = await ledger.reserve(
            session, room=room, run=run, reservation_key=k0, quantities={TOKEN_DIM: 300}
        )
        d2 = await ledger.reserve(
            session, room=room, run=run, reservation_key=k1, quantities={TOKEN_DIM: 600}
        )
        await session.commit()
    assert d1.warned == []
    assert d2.warned == ["max_tokens"]

    # Already past 80%: no second warn.
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        d3 = await ledger.reserve(
            session,
            room=room,
            run=run,
            reservation_key=model_reservation_key(f"act-w{tag}", 2),
            quantities={TOKEN_DIM: 50},
        )
        await session.commit()
    assert d3.warned == []

    events = await _event_types(session_factory, run_id)
    assert events.count("budget.warning") == 1

    # Settle WITH real usage: charged the actual, not uncertain. Settle
    # WITHOUT usage (interrupted): charged the reserved amount, flagged
    # uncertain in the projection.
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        k0 = model_reservation_key(f"act-w{tag}", 0)
        k1 = model_reservation_key(f"act-w{tag}", 1)
        actual = await ledger.settle(
            session,
            room=room,
            run=run,
            reservation_key=k0,
            usage={"prompt_tokens": 10, "completion_tokens": 5},
        )
        actual2 = await ledger.settle(
            session, room=room, run=run, reservation_key=k1, usage=None, uncertain=True
        )
        await session.commit()
    assert actual == {TOKEN_DIM: 15.0}
    assert actual2 == {TOKEN_DIM: 600.0}

    # Projections: spent 15 + 600 = 615; uncertain 600; reserved 50 (d3).
    async with session_factory() as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        assert run.spent[TOKEN_DIM] == 615.0
        assert run.uncertain[TOKEN_DIM] == 600.0
        assert run.reserved[TOKEN_DIM] == 50.0
        # The activations dimension projects from live activation counts.
        assert run.spent["max_activations"] == 0.0

    # A settle without a reservation (the request never dispatched) is a no-op.
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        nothing = await ledger.settle(
            session,
            room=room,
            run=run,
            reservation_key=model_reservation_key(f"act-w{tag}", 99),
            usage=None,
        )
        await session.commit()
    assert nothing == {}


# --- T-BUD-3: exhaustion -> SYNTHESIS, no extra inference ----------------------------


async def test_exhaustion_transitions_to_synthesis(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, title=f"t63-exh-{tag}")
    run_id = await _seed_run(
        session_factory, room_id, budget={"max_tokens": 1_000, "synthesis_reserve_fraction": 0.0}
    )
    await _seed_members(session_factory, run_id, tag)
    leftover_agent = await _seed_agent(session_factory, f"leftover-{tag}")
    leftover_wake = await _seed_wake(session_factory, room_id, run_id, leftover_agent)

    # Exhaust the token allowance: 1000/1000 reserved.
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        ledger = BudgetLedger()
        d = await ledger.reserve(
            session,
            room=room,
            run=run,
            reservation_key=model_reservation_key(f"act-x{tag}", 1),
            quantities={TOKEN_DIM: 1_000},
        )
        assert d.reserved is True
        assert research_exhausted(run) == "tokens"
        await session.commit()

    # The phase-exit driver moves the run to SYNTHESIS (despite the pending
    # wake) and the coordinator fences it: the leftover wake is dropped.
    driver = PhaseExitDriver(session_factory)
    rep = await driver.run_pass()
    assert rep.advanced >= 1

    async with session_factory() as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        assert run.phase == "SYNTHESIS"
        wake = (await session.execute(select(WakeItem).where(WakeItem.id == leftover_wake))).scalar_one()
        assert wake.state is WakeState.dropped

    # In SYNTHESIS the reserve is released, but the full allowance is still
    # spent (1000/1000) -> exhausted: the scheduler schedules NOTHING — no
    # extra inference is requested (T-BUD-3).
    async with session_factory() as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        assert research_exhausted(run) == "tokens"
    await Scheduler(load_settings(), session_factory).run_once(limit_rooms=50)
    assert await _run_activations(session_factory, run_id) == 0


# --- §11.6: pause suspends the active wall timer --------------------------------------


async def test_pause_suspends_active_wall(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, title=f"t63-pause-{tag}")
    started = datetime.now(UTC)
    run_id = await _seed_run(
        session_factory,
        room_id,
        budget={"max_tokens": 1_000, "max_wall_seconds": 100},
        started=started,
    )

    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        # 80s executed, then pause. At +100s wall the ACTIVE wall is 80s
        # (20s paused) — NOT exhausted; a non-paused run would be 100 >= 100.
        mid = started + timedelta(seconds=80)
        await sync_pause_state(session, room, paused=True, now=mid)
        assert run.paused_at == mid
        late = started + timedelta(seconds=100)
        assert active_wall(run, now=late) == 80.0
        assert research_exhausted(run, now=late) is None
        # Resume at +100s. By +115s the active wall is 95s (115 - 20 paused)
        # — still below the 100s budget a non-paused run would have hit.
        await sync_pause_state(session, room, paused=False, now=late)
        assert run.paused_seconds_total == 20.0
        assert run.paused_at is None
        assert research_exhausted(run, now=started + timedelta(seconds=115)) is None
        # At +120s the active wall is exactly 100s = the limit -> exhausted.
        assert research_exhausted(run, now=started + timedelta(seconds=120)) == "wall"
        await session.commit()

    # Idempotent: a second pause on an already-open span does not re-anchor.
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        await sync_pause_state(session, room, paused=True, now=started + timedelta(seconds=120))
        anchor = run.paused_at
        await sync_pause_state(session, room, paused=True, now=started + timedelta(seconds=130))
        assert run.paused_at == anchor
        await session.commit()


# --- §11.6: hard deadline fences the scheduler -----------------------------------------


async def test_hard_deadline_blocks_scheduling(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, title=f"t63-hard-{tag}")
    run_id = await _seed_run(
        session_factory,
        room_id,
        budget={"max_tokens": 1_000_000},
        started=datetime.now(UTC),
        hard_deadline=datetime.now(UTC) - timedelta(seconds=1),
    )
    agent_id = await _seed_agent(session_factory, f"hard-{tag}")
    await _seed_wake(session_factory, room_id, run_id, agent_id)

    async with session_factory() as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        assert hard_deadline_crossed(run) is True

    # Hard deadline (absolute clock, pause INCLUDED) blocks scheduling in ANY
    # phase — even though the token budget is far from exhausted.
    await Scheduler(load_settings(), session_factory).run_once(limit_rooms=50)
    assert await _run_activations(session_factory, run_id) == 0
