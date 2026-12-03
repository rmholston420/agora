"""The test_isolation sweeps must be a no-op for rooms created before the session.

ADR-SDX-025 follow-up (INCIDENT 2026-12-02, attempt-6 invalidation): the
autouse sweeps neutralize production global scans for a disposable hermetic
scratch DB. When a session fell onto the shared dev DB, the global sweep swept
a LIVE benchmark. The sweeps are now bounded to ``rooms.created_at >= _T0``
(session start, ``backend/tests/_test_isolation.py``).

This test proves the bound end-to-end on the hermetic DB:

1. a room whose ``created_at`` is backdated (i.e. it predates the session —
   the live dev/benchmark shape) with an active run in a running room is
   NEVER touched by the phase-exit sweep (run stays ``active``, room stays
   ``running``);
2. a room created during the session IS neutralized (run failed
   ``test_isolation``, room idled) — so the ``considered == 0`` isolation the
   sweeps exist for is preserved.
"""

from __future__ import annotations

import uuid

import _test_isolation as _tis
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agora.db.models import (
    Room,
    RoomStatus,
    Run,
    RunState,
)
from agora.db.session import make_engine

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


def make_session_factory(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


async def _seed_room(session: AsyncSession, *, title: str, status: str = "running") -> str:
    room = Room(id=uid(), title=title, mode="research", status=RoomStatus(status))
    session.add(room)
    await session.commit()
    return room.id


async def _seed_active_run(session: AsyncSession, room_id: str) -> str:
    run_id = uid()
    session.add(
        Run(
            id=run_id,
            room_id=room_id,
            state=RunState.active,
            phase="INDEPENDENT",
            phase_generation=1,
            round=1,
            config_snapshot={"mode": "research", "auto_phase_exit": True},
            budget={"max_tokens": 100_000},
        )
    )
    await session.commit()
    return run_id


@pytest.fixture
async def engine():
    from agora.settings import load_settings

    eng = make_engine(load_settings())
    yield eng
    await eng.dispose()


@pytest.fixture
def session_factory(engine):
    return make_session_factory(engine)


async def _run_sweep(session_factory) -> None:
    """The phase-exit isolation sweep exactly as wired in test_phase_exit_t46."""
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
        await session.commit()


async def test_sweep_spares_pre_session_room_and_cleans_session_room(session_factory) -> None:
    # 1) "live" room: created before the session (backdated), active run.
    async with session_factory() as session:
        live_room = await _seed_room(session, title="tis-live-pre-session")
        live_run = await _seed_active_run(session, live_room)
        await session.execute(
            text("UPDATE rooms SET created_at = now() - interval '2 hours' WHERE id = :id"),
            {"id": live_room},
        )
        await session.commit()

    # 2) session room: created during the session, active run.
    async with session_factory() as session:
        own_room = await _seed_room(session, title="tis-own-session-room")
        own_run = await _seed_active_run(session, own_room)

    # Sanity: both active before the sweep.
    async with session_factory() as session:
        before = await session.execute(
            text("SELECT id, state FROM runs WHERE id IN (:a, :b)"),
            {"a": live_run, "b": own_run},
        )
        rows = before.all()
        assert {str(r[0]) for r in rows} == {live_run, own_run}
        assert all(r[1] == "active" for r in rows)

    await _run_sweep(session_factory)

    async with session_factory() as session:
        live_run_state = (
            await session.execute(
                text("SELECT state, stop_reason FROM runs WHERE id = :id"), {"id": live_run}
            )
        ).one()
        own_run_state = (
            await session.execute(text("SELECT state, stop_reason FROM runs WHERE id = :id"), {"id": own_run})
        ).one()
        live_room_status = (
            await session.execute(text("SELECT status FROM rooms WHERE id = :id"), {"id": live_room})
        ).one()
        own_room_status = (
            await session.execute(text("SELECT status FROM rooms WHERE id = :id"), {"id": own_room})
        ).one()

    # Pre-session "live" room: untouched — the attempt-6 landmine is closed.
    assert live_run_state[0] == "active", "pre-session run must NOT be swept"
    assert live_run_state[1] is None
    assert live_room_status[0] == "running", "pre-session room must NOT be idled"

    # Session room: neutralized — the sweep's original purpose still works.
    assert own_run_state[0] == "failed"
    assert own_run_state[1] == "test_isolation"
    assert own_room_status[0] == "idle"
