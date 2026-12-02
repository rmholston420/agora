"""Integration test: the conftest in-flight drain resets budget-scope residue.

The session-start drain (``tests.conftest._drain_in_flight``) cancels stale
activations/wakes and truncates DBOS, but budget-scope residue was NOT covered:
``resource_budget_scopes`` rows accumulate ``spent``/``reserved`` across runs
(global_social ~333k vs a 200k ceiling on 2026-11-30; the 2026-12-01 t50 e2e
work re-had it twice — a stale room_social/session scope caused
``budget.scope_exhausted`` denials and a mid-suite room re-pause). A fresh
session start must therefore see a clean ledger.

Drain scope (the manual drain recipe, made durable):
  * UTC-day scopes (global/room/agent ``*_social``) whose day has CLOSED —
    a live day's rows belong to the running dev stack and are never touched;
  * session scopes whose run no longer exists (abandoned by a crashed run).

Active-run session scopes and open-day rows are never drained (asserted here).

Runs against the shared dev DB (``@pytest.mark.integration``): every shared
row the test touches is snapshotted first and restored byte-for-byte in
teardown; the probe rows use unique keys.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from agora.settings import load_settings

CEILINGS = json.dumps({"tokens": 200000, "activations": 24})


def _db_url() -> str:
    """The DB the session runs on — the hermetic scratch DB when conftest
    enabled it (2026-12-02), else the dev DB. MUST be resolved at call time:
    the module-level ``DB_URL`` literal pointed at the LIVE dev DB, and
    running the drain against it would TRUNCATE the running dev worker's
    ``dbos.*`` tables and cancel its in-flight activations. The drain is pure
    hygiene logic, so exercising it on the scratch DB (the DB the suite
    actually runs on) is the correct, non-destructive target."""
    return load_settings().AGORA_DATABASE_URL


def _where() -> str:
    return (
        "scope_type = :t AND scope_key = :k"
        " AND COALESCE(window_start, '1970-01-01'::timestamptz)"
        " = COALESCE(:ws, '1970-01-01'::timestamptz)"
    )


async def _set_scope(
    conn,
    *,
    scope_type: str,
    scope_key: str,
    ws: dt.datetime | None,
    ceilings: str,
    spent: dict,
    reserved: dict,
) -> None:
    """Delete-then-insert a scope row to a known state (the residue shape)."""
    await conn.execute(
        text(f"DELETE FROM resource_budget_scopes WHERE {_where()}"),
        {"t": scope_type, "k": scope_key, "ws": ws},
    )
    await conn.execute(
        text(
            """
            INSERT INTO resource_budget_scopes
                (id, scope_type, scope_key, window_start, window_end,
                 ceilings, spent, reserved, version)
            VALUES
                (gen_random_uuid(), :t, :k, :ws, :we, :ce, :sp, :rs, 1)
            """
        ),
        {
            "t": scope_type,
            "k": scope_key,
            "ws": ws,
            "we": ws + dt.timedelta(days=1) if ws else None,
            "ce": json.dumps(ceilings) if isinstance(ceilings, (dict, list)) else ceilings,
            "sp": json.dumps(spent),
            "rs": json.dumps(reserved),
        },
    )


async def _get_scope(conn, scope_type: str, scope_key: str, ws: dt.datetime | None):
    """Return (spent, reserved, ceilings) or None for the scope row."""
    row = (
        await conn.execute(
            text(f"SELECT spent, reserved, ceilings FROM resource_budget_scopes WHERE {_where()}"),
            {"t": scope_type, "k": scope_key, "ws": ws},
        )
    ).first()
    return row


@pytest.mark.integration
async def test_drain_resets_closed_day_and_orphan_session_scopes():
    now = dt.datetime.now(dt.UTC)
    open_day = dt.datetime.combine(now.date(), dt.time(0, 0), tzinfo=dt.UTC)
    closed_day = open_day - dt.timedelta(days=1)
    orphan_run = uuid.uuid4().hex
    active_run = uuid.uuid4().hex

    # Shared rows this test touches — snapshot for byte-for-byte restore.
    saved: dict[str, tuple | None] = {}

    db_url = _db_url()
    engine = create_async_engine(db_url)
    try:
        async with engine.begin() as conn:
            # The scratch DB (hermetic, 2026-12-02) starts empty; the probe
            # room the test's `active run` FK points at must exist. The dev
            # DB already has ~36k such rooms, so this is a no-op there.
            room_id = uuid.uuid4()
            await conn.execute(
                text(
                    "INSERT INTO agora.rooms (id, title, mode, status, "
                    "control_epoch, last_seq) "
                    "VALUES (:id, 'drain-scope-probe', 'research', 'idle', 0, 0) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": room_id},
            )
            probe_room = (
                await conn.execute(
                    text(
                        """
                        SELECT r.id FROM agora.rooms r
                        WHERE NOT EXISTS (
                            SELECT 1 FROM agora.runs rn
                            WHERE rn.room_id = r.id AND rn.state = 'active'
                        )
                        LIMIT 1
                        """
                    )
                )
            ).scalar_one_or_none()
            assert probe_room is not None
            for label, ws in (("closed", closed_day), ("open", open_day)):
                saved[label] = await _get_scope(conn, "global_social", "global", ws)

            # --- seed the residue shape --------------------------------------
            await _set_scope(
                conn,
                scope_type="global_social",
                scope_key="global",
                ws=closed_day,
                ceilings=CEILINGS,
                spent={"tokens": 199_000.0},
                reserved={"tokens": 10.0},
            )
            await _set_scope(
                conn,
                scope_type="global_social",
                scope_key="global",
                ws=open_day,
                ceilings=CEILINGS,
                spent={"tokens": 150_000.0},
                reserved={"tokens": 10.0},
            )
            await _set_scope(
                conn,
                scope_type="session",
                scope_key=orphan_run,
                ws=None,
                ceilings=CEILINGS,
                spent={"tokens": 55_000.0},
                reserved={"tokens": 10.0},
            )
            # an ACTIVE run's session scope must survive the drain; the probe
            # run points at a real room (FK) and is deleted in teardown.
            # uncertain / paused_seconds_total / wall_elapsed_seconds are
            # supplied explicitly: all are NOT NULL and, on a fresh head-schema
            # DB (hermetic scratch, 2026-12-02) the initial create_all leaves
            # them WITHOUT server defaults, so omitting them only ever worked
            # against the pre-existing dev DB.
            await conn.execute(
                text(
                    """
                    INSERT INTO agora.runs
                        (id, room_id, state, phase, kind, phase_generation,
                         round, config_snapshot, budget, spent, reserved,
                         uncertain, paused_seconds_total,
                         wall_elapsed_seconds)
                    VALUES (:id, :room, 'active', 'FORUM', 'forum_session', 0,
                            1, '{}', '{}', '{}', '{}', '{}', 0.0, 0.0)
                    ON CONFLICT (id) DO NOTHING
                    """
                ),
                {"id": active_run, "room": probe_room},
            )
            await _set_scope(
                conn,
                scope_type="session",
                scope_key=active_run,
                ws=None,
                ceilings=CEILINGS,
                spent={"tokens": 44_000.0},
                reserved={"tokens": 10.0},
            )

        # --- the drain under test --------------------------------------------
        # Load the session-level conftest by path: the tests tree is not a
        # package (no __init__.py), so a bare `import tests.conftest` does not
        # resolve under pytest's per-directory sys.path insertion.
        import importlib.util
        from pathlib import Path

        spec = importlib.util.spec_from_file_location(
            "agora_test_conftest", Path(__file__).resolve().parents[1] / "conftest.py"
        )
        assert spec is not None and spec.loader is not None
        cft = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cft)
        # The drain resolves its URL from the same env the whole suite runs on.
        # Pin it to THIS session's DB (hermetic scratch DB when conftest enabled
        # it, 2026-12-02; the dev DB on fallback) so the test stays deterministic
        # and never points the drain — which TRUNCATEs dbos.* — at the LIVE dev
        # DB (it would destroy the running dev worker's workflow state).
        os.environ["AGORA_DATABASE_URL"] = db_url
        acts, wakes, scopes, orphans, _ = await cft._drain_in_flight()

        # --- assertions ------------------------------------------------------
        async with engine.connect() as conn:
            closed = await _get_scope(conn, "global_social", "global", closed_day)
            assert closed is not None
            assert dict(closed[0]) == {}, "closed-day scope spent must be drained"
            assert dict(closed[1]) == {}, "closed-day reserved must be drained"

            open_row = await _get_scope(conn, "global_social", "global", open_day)
            assert open_row is not None
            assert dict(open_row[0]) == {"tokens": 150_000.0}, (
                "open-day scope is live data — must be untouched"
            )

            orphan = await _get_scope(conn, "session", orphan_run, None)
            assert orphan is not None
            assert dict(orphan[0]) == {}, "orphan session scope must be drained"

            active = await _get_scope(conn, "session", active_run, None)
            assert active is not None
            assert dict(active[0]) == {"tokens": 44_000.0}, (
                "active-run session scope is live data — must be untouched"
            )

        # --- teardown: delete probe rows, restore shared rows ----------------
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM agora.runs WHERE id = :id"), {"id": active_run})
            for key in (orphan_run, active_run):
                await conn.execute(
                    text(f"DELETE FROM resource_budget_scopes WHERE {_where()}"),
                    {"t": "session", "k": key, "ws": None},
                )
            for label, ws in (("closed", closed_day), ("open", open_day)):
                row = saved[label]
                if row is None:
                    await conn.execute(
                        text(f"DELETE FROM resource_budget_scopes WHERE {_where()}"),
                        {"t": "global_social", "k": "global", "ws": ws},
                    )
                else:
                    await _set_scope(
                        conn,
                        scope_type="global_social",
                        scope_key="global",
                        ws=ws,
                        ceilings=row[2],
                        spent=dict(row[0]),
                        reserved=dict(row[1]),
                    )
    finally:
        await engine.dispose()
