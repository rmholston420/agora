"""Missing run-closure reconciliation — §15.4 graceful-stop closure gap.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
No LLM traffic and no live DBOS dependency. The scan targets ``completed``
runs with ``stop_reason = "operator_stop"`` and no ``run_closures`` row — the
base-mode graceful stops whose closure the phase-exit driver never writes (it
only scans ``active`` runs), so ``GET /api/runs/{id}/synthesis`` 503s forever.

Assertions target THIS test's seeded runs only (by run_id), never global
counts — the dev DB carries pre-existing operator_stop orphans that a pass
would (correctly, idempotently) persist as a side effect, and a concurrent
full-suite run must not be able to shift per-run assertions. The closure is
persisted through the real ``ProtocolCoordinator`` path (``gap_report_input``
+ ``persist_closure``), so the stored report is the genuine §18.1 gap report,
not a fixture.

Mandatory assertions:
  PERSIST        a ``completed`` + ``operator_stop`` run, past grace -> a
                 ``run_closures`` row appears (``partial=True``) and a
                 ``run.closure`` room event is emitted.
  NOT-STOP       a ``completed`` run with a non-``operator_stop`` reason
                 (e.g. ``synthesis``) -> untouched (the reconciler is scoped
                 to §15.4 graceful stops, not §15.5 kills / hard failures).
  NONTERMINAL    a non-``completed`` run (``awaiting_operator``) even with the
                 stop reason -> untouched (a live run is never closed here).
  GRACE          a FRESH ``operator_stop`` completed run (within the grace
                 window) -> untouched.
  IDEMPOTENT     a second pass changes nothing (unique ``run_id`` + effect_key
                 -> the closure is written exactly once, ever).
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select, text

from agora.db.models import Event, Room, Run, RunClosure, RunState
from agora.db.session import make_engine, make_session_factory
from agora.runtime.reconcile_missing_closures import reconcile_missing_closures
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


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


# --- seeds --------------------------------------------------------------------


async def _seed_room_and_run(session_factory, *, run_state: str, stop_reason: str | None) -> tuple[str, str]:
    room = Room(id=uid(), title=f"t49closure-{uuid.uuid4().hex[:8]}", mode="research", status="idle")
    run = Run(
        id=uid(),
        room_id=room.id,
        state=RunState(run_state),
        phase="INDEPENDENT",
        phase_generation=1,
        config_snapshot={"mode": "research"},
        budget={"max_tokens": 50_000, "max_activations": 12, "max_tool_calls": 3},
        spent={},
        reserved={},
        uncertain={},
        stop_reason=stop_reason,
    )
    async with session_factory() as session:
        session.add(room)
        session.add(run)
        await session.commit()
        return room.id, run.id


async def _backdate_run(session_factory, run_id: str) -> None:
    """Push the grace anchor (``COALESCE(ended_at, created_at)``) 60s into the
    past so the 1s-grace settings fixture treats the run as settled.``ended_at``
    is what ``apply_stop``'s normal close path would set; raw SQL keeps this
    independent of the ORM's ``created_at`` typing."""
    async with session_factory() as session:
        await session.execute(
            text(
                "UPDATE runs SET ended_at = now() - interval '60 seconds', "
                "created_at = now() - interval '60 seconds' WHERE id = :r"
            ),
            {"r": run_id},
        )
        await session.commit()


async def _closure_for(session_factory, run_id: str) -> dict | None:
    async with session_factory() as session:
        row = (
            await session.execute(select(RunClosure).where(RunClosure.run_id == run_id))
        ).scalar_one_or_none()
        if row is None:
            return None
        return {"partial": bool(row.partial), "report": dict(row.report or {})}


async def _closure_events(session_factory, run_id: str) -> int:
    async with session_factory() as session:
        return (
            await session.execute(
                select(func.count())
                .select_from(Event)
                .where(Event.run_id == run_id, Event.event_type == "run.closure")
            )
        ).scalar_one()


# --- tests --------------------------------------------------------------------


async def test_operator_stop_closure_persisted(session_factory, settings) -> None:
    room_id, run_id = await _seed_room_and_run(
        session_factory, run_state="completed", stop_reason="operator_stop"
    )
    await _backdate_run(session_factory, run_id)

    rep = await reconcile_missing_closures(session_factory, settings=settings)
    assert rep.persisted >= 1

    closure = await _closure_for(session_factory, run_id)
    assert closure is not None, "operator_stop completed run must gain a closure"
    assert closure["partial"] is True  # stopped before synthesis -> partial output
    assert await _closure_events(session_factory, run_id) == 1


async def test_non_operator_stop_untouched(session_factory, settings) -> None:
    # A §15.5 hard-failure / kill (non-operator_stop) is NOT a graceful stop;
    # §15.5 mandates no deterministic partial output, so no closure here.
    room_id, run_id = await _seed_room_and_run(
        session_factory, run_state="completed", stop_reason="synthesis"
    )
    await _backdate_run(session_factory, run_id)

    await reconcile_missing_closures(session_factory, settings=settings)
    assert await _closure_for(session_factory, run_id) is None
    assert await _closure_events(session_factory, run_id) == 0


async def test_nonterminal_run_untouched(session_factory, settings) -> None:
    # A live run (awaiting_operator) is never closed by this pass, even if it
    # carried the stop reason in a (contrived) torn state.
    room_id, run_id = await _seed_room_and_run(
        session_factory, run_state="awaiting_operator", stop_reason="operator_stop"
    )
    await _backdate_run(session_factory, run_id)

    await reconcile_missing_closures(session_factory, settings=settings)
    assert await _closure_for(session_factory, run_id) is None
    assert await _closure_events(session_factory, run_id) == 0


async def test_grace_window_untouched(session_factory, settings) -> None:
    # A FRESH operator_stop completed run (created now, within the 1s grace)
    # is not raced — the moment is allowed to settle first.
    room_id, run_id = await _seed_room_and_run(
        session_factory, run_state="completed", stop_reason="operator_stop"
    )

    await reconcile_missing_closures(session_factory, settings=settings)
    assert await _closure_for(session_factory, run_id) is None


async def test_idempotent_no_double_write(session_factory, settings) -> None:
    room_id, run_id = await _seed_room_and_run(
        session_factory, run_state="completed", stop_reason="operator_stop"
    )
    await _backdate_run(session_factory, run_id)

    await reconcile_missing_closures(session_factory, settings=settings)
    assert (await _closure_for(session_factory, run_id)) is not None

    # Second pass: the closure already exists (unique run_id + effect_key), so
    # nothing is written again for this run.
    second = await reconcile_missing_closures(session_factory, settings=settings)
    assert second.persisted >= 0
    assert await _closure_for(session_factory, run_id) is not None
    assert await _closure_events(session_factory, run_id) == 1  # exactly one, ever
