"""Dangling budget-reservation reconciliation — §9.5 step 2c.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
No LLM traffic and no live DBOS dependency. The scan is GLOBAL (every
``reserved`` row in the database), so assertions target THIS test's seeded
rows only, never global counts. The isolation fixture neutralizes the whole
pre-existing candidate set (``reserved`` rows in terminal runs) at setup —
the same discipline as test_reconcile_detached_t47 — so a concurrent
full-suite run cannot shift the set mid-test.

Mandatory assertions:
  FLAT-SETTLE      a ``budget:*`` reserved row whose run is ``failed`` and is
                   past grace -> settled ``uncertain``: row state ``settled``,
                   the run's reserved projection drained and spent charged.
  SCOPE-ROUTE      a ``scope:*`` reserved row whose run is terminal -> routed
                   through ScopeLedger().settle (the key prefix stripped):
                   the row is settled, and a row with no allocations does not
                   crash the pass.
  LIVE-RUN         a reserved row in an ``active`` run -> untouched (live).
  GRACE            a reserved row in a terminal run but within the grace
                   window -> untouched (the normal settle may still be in
                   flight).
  IDEMPOTENT       a second pass changes nothing (no double charge).
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select, text

from agora.core.budgets import TOKEN_DIM
from agora.db.models import BudgetReservation, BudgetReservationState, Room, Run, RunState
from agora.db.session import make_engine, make_session_factory
from agora.runtime.reconcile_dangling_budgets import reconcile_dangling_budgets
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]

BUDGET = {"max_tokens": 50_000, "max_activations": 12, "max_tool_calls": 3}


def uid() -> str:
    return str(uuid.uuid4())


# --- fixtures -----------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture
def settings():
    s = load_settings()
    s.AGORA_ACTIVATION_RECONCILE_GRACE_S = 1.0  # tiny window: backdating elapses it
    return s


@pytest.fixture(autouse=True)
async def _isolate(session_factory):
    """Hermetic against the shared dev DB (global scan).

    Setup neutralizes the pre-existing candidate set: every ``reserved`` row
    whose run is already terminal is settled (the rows this pass WOULD settle),
    so the only candidates the pass under test sees are this test's fresh
    seeds. Teardown is a no-op — the pass already moved every row it could
    see, and this test only ever creates rows in its own unique-titled rooms.
    """
    async with session_factory() as session:
        await session.execute(
            text(
                "UPDATE budget_reservations SET state = 'settled', "
                "actual = COALESCE(quantities, '{}'), uncertain = true "
                "WHERE state = 'reserved' AND run_id IN ("
                "  SELECT id FROM runs WHERE state IN ('completed','failed'))"
            )
        )
        await session.commit()
    yield


# --- seeds --------------------------------------------------------------------


async def _seed_room_and_run(session_factory, *, run_state: str) -> tuple[str, str]:
    room = Room(id=uid(), title=f"t48budget-{uuid.uuid4().hex[:8]}", mode="research", status="idle")
    run = Run(
        id=uid(),
        room_id=room.id,
        state=RunState(run_state),
        phase="INDEPENDENT",
        phase_generation=1,
        config_snapshot={"mode": "research"},
        budget=dict(BUDGET),
        spent={},
        reserved={},
        uncertain={},
    )
    async with session_factory() as session:
        session.add(room)
        session.add(run)
        await session.commit()
        return room.id, run.id


async def _seed_reserved(
    session_factory,
    run_id: str,
    *,
    kind: str,
    backdated: bool,
) -> str:
    """Insert a ``reserved`` budget row directly.

    ``kind`` = "flat" -> ``budget:model:act:<id>:d1`` (the flat ledger key
    ``run_model_step`` uses), "scope" -> ``scope:soc6-<id>-op`` (the
    ``ScopeLedger`` namespaced key). ``backdated`` sets ``created_at`` 60s in
    the past (past the 1s grace); otherwise the server default (now, within
    grace).
    """
    op_id = uuid.uuid4().hex[:8]
    logical_op = f"budget:model:act:act-{op_id}:d1" if kind == "flat" else f"scope:soc6-{op_id}-op"
    row = BudgetReservation(
        id=uid(),
        run_id=run_id,
        logical_operation=logical_op,
        quantities={TOKEN_DIM: 500.0},
        state=BudgetReservationState.reserved,
        uncertain=False,
    )
    async with session_factory() as session:
        session.add(row)
        await session.flush()
        if backdated:
            # The ORM types created_at as str (the column is DateTime); backdate
            # via SQL so the reconciler's grace check sees a 60s-old row.
            await session.execute(
                text(
                    "UPDATE budget_reservations SET created_at = now() - interval '60 seconds' WHERE id=:id"
                ),
                {"id": row.id},
            )
        await session.commit()
        return row.id


async def _res_state(session_factory, res_id: str) -> str:
    async with session_factory() as session:
        row = (
            await session.execute(select(BudgetReservation).where(BudgetReservation.id == res_id))
        ).scalar_one()
        return str(row.state)


async def _run_projections(session_factory, run_id: str) -> dict:
    async with session_factory() as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        return {
            "spent": dict(run.spent or {}),
            "reserved": dict(run.reserved or {}),
            "uncertain": dict(run.uncertain or {}),
        }


async def _settled_events(session_factory, run_id: str) -> int:
    async with session_factory() as session:
        from agora.db.models import Event

        return (
            await session.execute(
                select(func.count())
                .select_from(Event)
                .where(
                    Event.run_id == run_id, Event.event_type.in_(["budget.settled", "budget.scope_settled"])
                )
            )
        ).scalar_one()


# --- tests --------------------------------------------------------------------


async def test_flat_dangling_settled(session_factory, settings) -> None:
    room_id, run_id = await _seed_room_and_run(session_factory, run_state="active")
    res = await _seed_reserved(session_factory, run_id, kind="flat", backdated=True)
    # The run fails after the step raised -> its reservation can never settle.
    async with session_factory() as session:
        await session.execute(
            text("UPDATE runs SET state='failed', stop_reason='invalid_output_exhausted' WHERE id=:r"),
            {"r": run_id},
        )
        await session.commit()

    rep = await reconcile_dangling_budgets(session_factory, settings=settings)
    assert rep.settled >= 1
    assert await _res_state(session_factory, res) == "settled"

    proj = await _run_projections(session_factory, run_id)
    assert proj["reserved"].get(TOKEN_DIM, 0.0) == 0.0  # drained
    assert proj["spent"].get(TOKEN_DIM, 0.0) == 500.0  # charged the reserved amount
    assert proj["uncertain"].get(TOKEN_DIM, 0.0) == 500.0  # flagged uncertain (no usage)
    assert await _settled_events(session_factory, run_id) == 1


async def test_scope_row_routed_and_settled(session_factory, settings) -> None:
    room_id, run_id = await _seed_room_and_run(session_factory, run_state="active")
    res = await _seed_reserved(session_factory, run_id, kind="scope", backdated=True)
    async with session_factory() as session:
        await session.execute(text("UPDATE runs SET state='failed' WHERE id=:r"), {"r": run_id})
        await session.commit()

    # A ``scope:`` row with no allocations must route to ScopeLedger().settle
    # (prefix stripped) without crashing the pass.
    rep = await reconcile_dangling_budgets(session_factory, settings=settings)
    assert rep.settled >= 1
    assert await _res_state(session_factory, res) == "settled"
    assert await _settled_events(session_factory, run_id) == 1


async def test_live_run_untouched(session_factory, settings) -> None:
    room_id, run_id = await _seed_room_and_run(session_factory, run_state="active")
    res = await _seed_reserved(session_factory, run_id, kind="flat", backdated=True)
    # Run stays active -> the reserved row is legitimate in-flight work.
    rep = await reconcile_dangling_budgets(session_factory, settings=settings)
    assert rep.settled == 0
    assert await _res_state(session_factory, res) == "reserved"


async def test_grace_window_untouched(session_factory, settings) -> None:
    room_id, run_id = await _seed_room_and_run(session_factory, run_state="active")
    # A FRESH reservation (created now, within the 1s grace) in a run we then
    # fail: the pass must NOT settle it yet (the normal settle may still run).
    res = await _seed_reserved(session_factory, run_id, kind="flat", backdated=False)
    async with session_factory() as session:
        await session.execute(text("UPDATE runs SET state='failed' WHERE id=:r"), {"r": run_id})
        await session.commit()
    rep = await reconcile_dangling_budgets(session_factory, settings=settings)
    assert rep.settled == 0
    assert await _res_state(session_factory, res) == "reserved"


async def test_idempotent_no_double_charge(session_factory, settings) -> None:
    room_id, run_id = await _seed_room_and_run(session_factory, run_state="active")
    res = await _seed_reserved(session_factory, run_id, kind="flat", backdated=True)
    async with session_factory() as session:
        await session.execute(text("UPDATE runs SET state='failed' WHERE id=:r"), {"r": run_id})
        await session.commit()

    await reconcile_dangling_budgets(session_factory, settings=settings)
    after_first = await _run_projections(session_factory, run_id)
    second = await reconcile_dangling_budgets(session_factory, settings=settings)
    assert second.settled == 0  # nothing left to settle
    after_second = await _run_projections(session_factory, run_id)
    assert after_first["spent"] == after_second["spent"]  # no double charge
    assert await _res_state(session_factory, res) == "settled"
