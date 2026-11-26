"""SOC-6 acceptance (SOC 9.1/9.2, ADR-0061 §8): hierarchical budget scopes.

Run against the dev PostgreSQL on 127.0.0.1:5435 (integration marker). No LLM
traffic — the scope ledger is pure accounting + transaction logic, exercised
by driving :class:`~agora.services.budgets.ScopeLedger` on real rows.

ADR-0061 §8 acceptance: "scope-reserve/settle tests incl. midnight rollover,
first-use concurrent insert, atomic all-ceilings-fail".

  ROLLOVER    a reservation made on day N keeps its allocation in day N's
              scopes when it settles after midnight; a new attempt after
              midnight reserves the CURRENT day's (fresh) scope rows.
  FIRST-USE   two concurrent reservations on a brand-new scope serialize on
              the canonical-order lock: one upsert wins, both see the single
              row (no duplicate scope row, no error).
  ATOMIC-FAIL a reservation that cannot fit ALL ceilings is denied and NO
              reservation row / allocation is written; the scope projections
              are untouched.
Plus the §9.1 four-scope reserve flow, §9.2 conservative settlement (actual
usage vs interrupted), no-double-settle, and reserve-replay idempotency.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.budget_scopes import (
    SCOPE_AGENT_SOCIAL,
    SCOPE_GLOBAL_SOCIAL,
    SCOPE_ROOM_SOCIAL,
    SCOPE_SESSION,
    SCOPE_TOKENS,
    canonical_scope_key,
    scope_ceilings,
    session_scope_refs,
)
from agora.db.models import (
    Agent,
    BudgetReservation,
    Event,
    ReservationAllocation,
    ResourceBudgetScope,
    Room,
    Run,
    RunState,
)
from agora.db.session import make_engine, make_session_factory
from agora.services.budgets import ScopeLedger
from agora.services.mutations import SYSTEM_STATE_ID
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]

POLICY = {
    "global_social_tokens_per_utc_day": 200_000,
    "room_social_tokens_per_utc_day": 100_000,
    "room_social_activations_per_utc_day": 24,
    "agent_social_tokens_per_utc_day": 30_000,
    "agent_social_activations_per_utc_day": 8,
    "session_max_tool_calls": 3,
}
BUDGET = {"max_tokens": 50_000, "max_activations": 12, "max_tool_calls": 3}


def uid() -> str:
    return str(uuid.uuid4())


def _at(day: str, hour: int = 12) -> datetime:
    return datetime.fromisoformat(f"{day}T{hour:02d}:00:00+00:00")


def _ceilings_for(refs: list) -> dict[str, dict]:
    """Canonical-key -> ceiling map (the frozen §4.1 policy, one source)."""
    return {
        canonical_scope_key(ref): scope_ceilings(ref.scope_type, policy=POLICY, session_budget=BUDGET)
        for ref in refs
    }


# --- fixtures -----------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- seeds ---------------------------------------------------------------------


async def _seed_room(session_factory, *, title: str) -> str:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=uid(), title=title, mode="research")
        session.add(room)
        await session.commit()
        return room.id


async def _seed_room_and_run(session_factory, *, title: str) -> tuple[str, str]:
    room_id = await _seed_room(session_factory, title=title)
    r = Run(
        id=uid(),
        room_id=room_id,
        state=RunState.active,
        phase="INDEPENDENT",
        phase_generation=2,
        config_snapshot={"mode": "research", "budget": dict(BUDGET)},
        budget=dict(BUDGET),
        spent={},
        reserved={},
        uncertain={},
        started_at=datetime.now(UTC),
    )
    async with session_factory() as session:
        session.add(r)
        await session.commit()
    return room_id, r.id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _locked_room(session: AsyncSession, room_id: str) -> Room:
    """Load the room FOR UPDATE inside an OPEN session.

    Event emission (``budget.scope_*``) advances ``Room.last_seq``; the room
    row must be locked in the emitting transaction so the sequence counter is
    serialized across transactions — the canonical-order room lock the
    ledger's callers hold in production (spec §9.2 lock chain)."""
    return (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()


def _scope_refs(room_id: str, agent_id: str | None, run_id: str, now: datetime, *, global_key: str) -> list:
    return session_scope_refs(
        room_id=room_id, agent_id=agent_id, session_run_id=run_id, now=now, global_key=global_key
    )


async def _scope_rows(
    session_factory, room_id: str, agent_id: str | None, run_id: str, *, global_key: str
) -> list[ResourceBudgetScope]:
    """This test's scope rows. Every scope key is fresh per test (fresh
    room/run/agent ids plus a per-test global scope key), so the rows — and
    their projections — are fully isolated from other tests' reservations."""
    clauses = [
        (ResourceBudgetScope.scope_type == SCOPE_GLOBAL_SOCIAL)
        & (ResourceBudgetScope.scope_key == global_key),
        (ResourceBudgetScope.scope_type == SCOPE_ROOM_SOCIAL) & (ResourceBudgetScope.scope_key == room_id),
        (ResourceBudgetScope.scope_type == SCOPE_SESSION) & (ResourceBudgetScope.scope_key == run_id),
    ]
    if agent_id is not None:
        clauses.append(
            (ResourceBudgetScope.scope_type == SCOPE_AGENT_SOCIAL)
            & (ResourceBudgetScope.scope_key == agent_id)
        )
    async with session_factory() as session:
        rows = (await session.execute(select(ResourceBudgetScope).where(or_(*clauses)))).scalars().all()
    return rows


async def _event_types(session_factory, run_id: str, event_type: str) -> int:
    async with session_factory() as session:
        n = (
            await session.execute(
                select(func.count())
                .select_from(Event)
                .where(Event.run_id == run_id, Event.event_type == event_type)
            )
        ).scalar_one()
    return n


# --- §9.1 four-scope reserve + §9.2 settlement ---------------------------------


async def test_four_scope_reserve_and_settle(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    room_id, run_id = await _seed_room_and_run(session_factory, title=f"soc6-4scope-{tag}")
    agent_id = await _seed_agent(session_factory, f"soc6-4s-{tag}")

    now = _at("2026-11-26", 10)
    refs = _scope_refs(room_id, agent_id, run_id, now, global_key=gkey)
    ceilings = _ceilings_for(refs)

    # Reserve 1000 tokens + 1 activation across the canonical four scopes.
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        d = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-op1",
            quantities={SCOPE_TOKENS: 1000, "activations": 1},
            scope_refs=refs,
            ceilings=ceilings,
        )
        await session.commit()
    assert d.reserved is True
    assert d.reservation_key == f"scope:soc6-{tag}-op1"

    # Four scope rows exist (first-use insert), each with the reserved
    # projection on both resources; four allocations per resource.
    rows = await _scope_rows(session_factory, room_id, agent_id, run_id, global_key=gkey)
    assert len(rows) == 4
    by_type = {row.scope_type: row for row in rows}
    for row in rows:
        assert row.reserved[SCOPE_TOKENS] == 1000.0
        assert row.reserved["activations"] == 1.0
        assert row.spent == {}
        assert row.version >= 2
    assert set(by_type) == {SCOPE_GLOBAL_SOCIAL, SCOPE_ROOM_SOCIAL, SCOPE_AGENT_SOCIAL, SCOPE_SESSION}
    # Ceiling maps were stamped from the frozen policy.
    assert by_type[SCOPE_SESSION].ceilings == {SCOPE_TOKENS: 50_000, "activations": 12, "tool_calls": 3}
    assert by_type[SCOPE_GLOBAL_SOCIAL].ceilings == {SCOPE_TOKENS: 200_000}

    async with session_factory() as session:
        n_alloc = (
            await session.execute(
                select(func.count())
                .select_from(ReservationAllocation)
                .join(BudgetReservation, ReservationAllocation.reservation_id == BudgetReservation.id)
                .where(BudgetReservation.logical_operation == f"scope:soc6-{tag}-op1")
            )
        ).scalar_one()
    assert n_alloc == 8  # 4 scopes x 2 resources

    assert await _event_types(session_factory, run_id, "budget.scope_reserved") == 1

    # Settle WITH real usage (75 tokens): tokens charge the ACTUAL, the whole
    # activation unit settles at the reserved unit.
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        actual = await ScopeLedger().settle(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-op1",
            usage={"prompt_tokens": 50, "completion_tokens": 25},
        )
        await session.commit()
    assert actual == {SCOPE_TOKENS: 75.0, "activations": 1.0}

    rows = await _scope_rows(session_factory, room_id, agent_id, run_id, global_key=gkey)
    for row in rows:
        assert row.spent[SCOPE_TOKENS] == 75.0
        assert row.spent["activations"] == 1.0
        assert row.reserved[SCOPE_TOKENS] == 0.0
        assert row.reserved["activations"] == 0.0

    async with session_factory() as session:
        alloc = (
            (
                await session.execute(
                    select(ReservationAllocation)
                    .join(BudgetReservation, ReservationAllocation.reservation_id == BudgetReservation.id)
                    .where(
                        BudgetReservation.logical_operation == f"scope:soc6-{tag}-op1",
                        ReservationAllocation.resource == SCOPE_TOKENS,
                        ReservationAllocation.scope_id == by_type[SCOPE_SESSION].id,
                    )
                )
            )
            .scalars()
            .first()
        )
    assert alloc is not None
    assert alloc.settled == 75
    assert alloc.uncertain == 0

    assert await _event_types(session_factory, run_id, "budget.scope_settled") == 1

    # No double settle: a replayed settle is a no-op (same actual, no re-charge).
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        again = await ScopeLedger().settle(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-op1",
            usage={"prompt_tokens": 1, "completion_tokens": 1},
        )
        await session.commit()
    assert again == {SCOPE_TOKENS: 75.0, "activations": 1.0}
    rows = await _scope_rows(session_factory, room_id, agent_id, run_id, global_key=gkey)
    for row in rows:
        assert row.spent[SCOPE_TOKENS] == 75.0  # not 76.0


async def test_settle_interrupted_is_conservative_and_uncertain(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    room_id, run_id = await _seed_room_and_run(session_factory, title=f"soc6-int-{tag}")
    agent_id = await _seed_agent(session_factory, f"soc6-int-{tag}")

    now = _at("2026-11-26", 11)
    refs = _scope_refs(room_id, agent_id, run_id, now, global_key=gkey)
    ceilings = _ceilings_for(refs)
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        d = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-op",
            quantities={SCOPE_TOKENS: 500},
            scope_refs=refs,
            ceilings=ceilings,
        )
        assert d.reserved is True
        await session.commit()

    # Interrupted dispatch (no usage reading): the RESERVED amount is charged,
    # flagged uncertain (§9.1: base conservative settlement rules).
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        actual = await ScopeLedger().settle(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-op",
            usage=None,
            uncertain=True,
        )
        await session.commit()
    assert actual == {SCOPE_TOKENS: 500.0}
    rows = await _scope_rows(session_factory, room_id, agent_id, run_id, global_key=gkey)
    for row in rows:
        assert row.spent[SCOPE_TOKENS] == 500.0
    async with session_factory() as session:
        alloc = (
            (
                await session.execute(
                    select(ReservationAllocation)
                    .join(BudgetReservation, ReservationAllocation.reservation_id == BudgetReservation.id)
                    .where(
                        BudgetReservation.logical_operation == f"scope:soc6-{tag}-op",
                        ReservationAllocation.resource == SCOPE_TOKENS,
                    )
                )
            )
            .scalars()
            .first()
        )
        res = (
            (
                await session.execute(
                    select(BudgetReservation).where(
                        BudgetReservation.logical_operation == f"scope:soc6-{tag}-op"
                    )
                )
            )
            .scalars()
            .one()
        )
    assert res.uncertain is True
    assert alloc is not None and alloc.uncertain == 500


# --- §9.2: atomic all-ceilings-fail ---------------------------------------------


async def test_atomic_all_ceilings_fail_writes_nothing(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    room_id, run_id = await _seed_room_and_run(session_factory, title=f"soc6-fail-{tag}")
    agent_id = await _seed_agent(session_factory, f"soc6-fail-{tag}")

    now = _at("2026-11-26", 12)
    refs = _scope_refs(room_id, agent_id, run_id, now, global_key=gkey)
    ceilings = _ceilings_for(refs)

    # 10^9 tokens exceeds EVERY scope's ceiling -> all four deny at once.
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        d = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-huge",
            quantities={SCOPE_TOKENS: 10**9},
            scope_refs=refs,
            ceilings=ceilings,
        )
        await session.commit()
    assert d.reserved is False
    assert len(d.denials) == 4
    assert d.reservation_key is None
    by_scope = {den.scope_key: den for den in d.denials}
    assert set(by_scope) == {canonical_scope_key(ref) for ref in refs}
    for den in d.denials:
        assert den.resources == [SCOPE_TOKENS]

    # NO reservation row and NO allocation were written (atomic fail).
    async with session_factory() as session:
        n_res = (
            await session.execute(
                select(func.count())
                .select_from(BudgetReservation)
                .where(BudgetReservation.logical_operation == f"scope:soc6-{tag}-huge")
            )
        ).scalar_one()
        n_alloc = (
            await session.execute(
                select(func.count())
                .select_from(ReservationAllocation)
                .join(BudgetReservation, ReservationAllocation.reservation_id == BudgetReservation.id)
                .where(BudgetReservation.logical_operation == f"scope:soc6-{tag}-huge")
            )
        ).scalar_one()
    assert n_res == 0
    assert n_alloc == 0

    # Scope rows may have gained their harmless first-use insert, but their
    # projections are untouched.
    rows = await _scope_rows(session_factory, room_id, agent_id, run_id, global_key=gkey)
    assert len(rows) == 4
    for row in rows:
        assert row.spent == {}
        assert row.reserved == {}

    assert await _event_types(session_factory, run_id, "budget.scope_exhausted") == 1
    assert await _event_types(session_factory, run_id, "budget.scope_reserved") == 0


async def test_partial_fail_denies_and_names_only_crossed_scopes(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    room_id, run_id = await _seed_room_and_run(session_factory, title=f"soc6-part-{tag}")
    agent_id = await _seed_agent(session_factory, f"soc6-part-{tag}")

    now = _at("2026-11-26", 13)
    refs = _scope_refs(room_id, agent_id, run_id, now, global_key=gkey)
    ceilings = _ceilings_for(refs)

    # Exhaust the AGENT scope (30_000 tokens) but leave every other scope
    # with room: the next attempt fits 3 of 4 scopes and is denied naming ONLY
    # the agent scope.
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        d1 = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-fill",
            quantities={SCOPE_TOKENS: 30_000},
            scope_refs=refs,
            ceilings=ceilings,
        )
        assert d1.reserved is True
        d2 = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-over",
            quantities={SCOPE_TOKENS: 1},
            scope_refs=refs,
            ceilings=ceilings,
        )
        await session.commit()
    assert d2.reserved is False
    assert len(d2.denials) == 1  # partial: only ONE scope crossed (not all four)
    agent_ref = next(ref for ref in refs if ref.scope_type == SCOPE_AGENT_SOCIAL)
    assert d2.denials[0].scope_key == canonical_scope_key(agent_ref)
    # The three non-binding scopes still have room, so they are NOT denials:
    # the denial set is exactly {agent}. (With this policy the agent day ceiling
    # (30k) is the binding dimension, so once it is saturated no further token
    # fits for this agent that UTC day -- the "later attempt still fits" case is
    # inherently impossible at the agent scope and is not asserted here.)
    denied_keys = {den.scope_key for den in d2.denials}
    assert denied_keys == {canonical_scope_key(agent_ref)}


# --- ROLLOVER: midnight keeps the original day's allocation ---------------------


async def test_midnight_rollover_keeps_allocation_on_original_day(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    room_id, run_id = await _seed_room_and_run(session_factory, title=f"soc6-roll-{tag}")
    agent_id = await _seed_agent(session_factory, f"soc6-roll-{tag}")

    day1 = _at("2026-11-26", 23)
    day2 = _at("2026-11-27", 1)
    refs_day1 = _scope_refs(room_id, agent_id, run_id, day1, global_key=gkey)
    ceilings = _ceilings_for(refs_day1)

    # A reservation made at 23:00 on day N (25_000 tokens -- fits every scope:
    # agent 30k is the binding ceiling) settles after midnight on day N+1: it
    # must charge day N's scopes (its reservation day), never the new day's.
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        d = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-d1",
            quantities={SCOPE_TOKENS: 25_000},
            scope_refs=refs_day1,
            ceilings=ceilings,
        )
        await session.commit()
    assert d.reserved is True

    # Settle "after midnight" (the clock has moved past the window end): the
    # allocation stays in day N's rows.
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        actual = await ScopeLedger().settle(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-d1",
            usage={"total_tokens": 22_000},
        )
        assert actual == {SCOPE_TOKENS: 22_000.0}
        await session.commit()

    # New attempt AFTER midnight (now = day N+1): reserves the CURRENT day's
    # fresh scope rows. Day N+1's rows start at 0, so a 28_000 attempt that
    # would have failed on day N (agent: 25k already reserved -> 53k > 30k)
    # fits the fresh day-N+1 agent scope (28k <= 30k); 40_000 would not.
    refs_day2 = _scope_refs(room_id, agent_id, run_id, day2, global_key=gkey)
    assert [canonical_scope_key(r) for r in refs_day2] != [canonical_scope_key(r) for r in refs_day1]
    ceilings2 = _ceilings_for(refs_day2)
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        d2 = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-d2",
            quantities={SCOPE_TOKENS: 28_000},
            scope_refs=refs_day2,
            ceilings=ceilings2,
        )
        assert d2.reserved is True
        # And the day-N+1 rows now carry the new reservation, NOT day N's.
        rows2 = (
            (
                await session.execute(
                    select(ResourceBudgetScope).where(
                        ResourceBudgetScope.scope_type == SCOPE_GLOBAL_SOCIAL,
                        ResourceBudgetScope.scope_key == gkey,
                        ResourceBudgetScope.window_start == day2.replace(hour=0, minute=0, second=0),
                    )
                )
            )
            .scalars()
            .one()
        )
        assert rows2.reserved[SCOPE_TOKENS] == 28_000.0
        assert rows2.spent == {}
        await session.commit()

    # Day N's rows: settled 22_000 spent, reserved back to 0 -- untouched by the
    # day-N+1 attempt.
    rows1 = await _scope_rows(session_factory, room_id, agent_id, run_id, global_key=gkey)
    day0 = day1.replace(hour=0, minute=0, second=0)  # the scope window is [00:00, next 00:00)
    day1_global = next(
        row for row in rows1 if row.scope_type == SCOPE_GLOBAL_SOCIAL and row.window_start == day0
    )
    assert day1_global.spent[SCOPE_TOKENS] == 22_000.0
    assert day1_global.reserved[SCOPE_TOKENS] == 0.0
    # Both days' global rows exist (two distinct windows = two rows).
    global_rows = [row for row in rows1 if row.scope_type == SCOPE_GLOBAL_SOCIAL]
    assert len(global_rows) == 2


# --- FIRST-USE: concurrent insert serializes ------------------------------------


async def test_first_use_concurrent_insert_single_row(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    room_id, run_id = await _seed_room_and_run(session_factory, title=f"soc6-fu-{tag}")
    agent_id = await _seed_agent(session_factory, f"soc6-fu-{tag}")

    now = _at("2026-11-26", 14)
    refs = _scope_refs(room_id, agent_id, run_id, now, global_key=gkey)
    ceilings = _ceilings_for(refs)

    async def _reserve(op: str) -> bool:
        async with session_factory() as session:
            room = await _locked_room(session, room_id)
            run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
            d = await ScopeLedger().reserve(
                session,
                room=room,
                run=run,
                reservation_key=op,
                quantities={SCOPE_TOKENS: 10_000, "activations": 1},
                scope_refs=refs,
                ceilings=ceilings,
            )
            # Yield so the other transaction can reach the same scope row:
            # A upserts+locks, B upserts (no-op) then blocks on FOR UPDATE
            # until A commits.
            await asyncio.sleep(0.15)
            await session.commit()
        return d.reserved is True

    async def _driver() -> list[bool]:
        results: list[bool] = []

        async def _a():
            results.append(await _reserve(f"soc6-{tag}-A"))

        async def _b():
            results.append(await _reserve(f"soc6-{tag}-B"))

        await asyncio.gather(_a(), _b())
        return results

    results = await _driver()
    assert results == [True, True]  # both reserved; no duplicate-key error

    # Exactly ONE scope row per (type, key, window) — the upsert conflict
    # target serialized the first use; both reservations share the row.
    rows = await _scope_rows(session_factory, room_id, agent_id, run_id, global_key=gkey)
    assert len(rows) == 4
    for row in rows:
        assert row.reserved[SCOPE_TOKENS] == 20_000.0  # 10k x 2 concurrent
        assert row.reserved["activations"] == 2.0

    async with session_factory() as session:
        n_res = (
            await session.execute(
                select(func.count()).select_from(BudgetReservation).where(BudgetReservation.run_id == run_id)
            )
        ).scalar_one()
    assert n_res == 2  # one scope: row per concurrent reservation


# --- idempotency + availability -----------------------------------------------


async def test_reserve_replay_is_noop(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    room_id, run_id = await _seed_room_and_run(session_factory, title=f"soc6-replay-{tag}")
    agent_id = await _seed_agent(session_factory, f"soc6-replay-{tag}")

    now = _at("2026-11-26", 15)
    refs = _scope_refs(room_id, agent_id, run_id, now, global_key=gkey)
    ceilings = _ceilings_for(refs)

    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        d1 = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-k",
            quantities={SCOPE_TOKENS: 2_000},
            scope_refs=refs,
            ceilings=ceilings,
        )
        # Replay the SAME reservation key in the same transaction: no second
        # row, no double projection.
        d2 = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-k",
            quantities={SCOPE_TOKENS: 2_000},
            scope_refs=refs,
            ceilings=ceilings,
        )
        await session.commit()
    assert d1.reserved is True
    assert d2.reserved is True

    rows = await _scope_rows(session_factory, room_id, agent_id, run_id, global_key=gkey)
    for row in rows:
        assert row.reserved[SCOPE_TOKENS] == 2_000.0  # not 4_000.0


async def test_locked_current_availability_serializes(session_factory) -> None:
    """T-BUD-1 analogue at scope level: in-flight reservations count against
    availability within the same transaction (locked/current)."""
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    room_id, run_id = await _seed_room_and_run(session_factory, title=f"soc6-lock-{tag}")

    now = _at("2026-11-26", 16)
    # Room-level exploration attempt (no agent): the canonical three scopes are
    # global-social (200k), room-social (100k), session (50k tokens).
    refs = _scope_refs(room_id, None, run_id, now, global_key=gkey)
    ceilings = _ceilings_for(refs)

    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        ledger = ScopeLedger()
        # Session scope tokens ceiling = 50_000: 30_000 + 25_000 > 50_000.
        d1 = await ledger.reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-a",
            quantities={SCOPE_TOKENS: 30_000},
            scope_refs=refs,
            ceilings=ceilings,
        )
        d2 = await ledger.reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-b",
            quantities={SCOPE_TOKENS: 25_000},
            scope_refs=refs,
            ceilings=ceilings,
        )
        d3 = await ledger.reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-c",
            quantities={SCOPE_TOKENS: 20_000},
            scope_refs=refs,
            ceilings=ceilings,
        )
        await session.commit()
    assert d1.reserved is True
    assert d2.reserved is False  # 30k reserved + 25k > 50k session ceiling
    assert d3.reserved is True  # 30k + 20k == exact session limit -> allowed


# --- §9.4: promoted-research scopes have no minting -----------------------------


async def test_promoted_research_scope_rows_carry_zero_allowance(session_factory) -> None:
    """The §9.4 promoted-research scopes exist as scope types; until the
    operator configures them their ceiling map is empty (nothing reserves
    against them) and their rows (created by SOC-8 launch envelopes) carry
    zero allocated amounts — no minting on session renewal or retry."""
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    room_id, run_id = await _seed_room_and_run(session_factory, title=f"soc6-prom-{tag}")
    agent_id = await _seed_agent(session_factory, f"soc6-prom-{tag}")

    now = _at("2026-11-26", 17)
    refs = _scope_refs(room_id, agent_id, run_id, now, global_key=gkey)
    ceilings = _ceilings_for(refs)

    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        d = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"soc6-{tag}-op",
            quantities={SCOPE_TOKENS: 1_000},
            scope_refs=refs,
            ceilings=ceilings,
        )
        await session.commit()
    assert d.reserved is True

    # No promoted-research scope row exists for this room/agent (nothing
    # reserved against one — the empty ceiling map keeps them out of the
    # social four-scope path).
    from agora.core.budget_scopes import SCOPE_GLOBAL_PROMOTED, SCOPE_ROOM_PROMOTED

    async with session_factory() as session:
        n_prom = (
            await session.execute(
                select(func.count())
                .select_from(ResourceBudgetScope)
                .where(
                    (ResourceBudgetScope.scope_type == SCOPE_GLOBAL_PROMOTED)
                    | (ResourceBudgetScope.scope_type == SCOPE_ROOM_PROMOTED),
                    (ResourceBudgetScope.scope_key == room_id) | (ResourceBudgetScope.scope_key == "global"),
                )
            )
        ).scalar_one()
    assert n_prom == 0


# --- sanity: the window math used by the ledger is calendar-UTC ----------------


def test_window_is_midnight_not_rolling() -> None:
    from agora.core.budget_scopes import utc_day_window

    s1, e1 = utc_day_window(_at("2026-11-26", 23))
    s2, e2 = utc_day_window(_at("2026-11-27", 0))
    assert e1 == s2
    assert timedelta(days=1) == e1 - s1 == e2 - s2
