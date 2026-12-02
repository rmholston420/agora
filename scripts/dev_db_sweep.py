#!/usr/bin/env python3
"""Standing dev-DB residue sweep for the shared Agora dev database.

The integration/e2e suites share the LIVE dev DB (127.0.0.1:5435). Per-run
pytest hygiene (``tests/conftest.py``) already snapshots visible rooms at
session start and archives *that run's* new rooms at session end — but it
only ever sees rooms a live pytest session created. Residue that actually
wedges the DB is what accumulates *between* runs and is never seen by any
single session:

* rooms a force-killed Playwright/e2e run left behind (teardown never ran) —
  the 464-room dynamics wedge (2026-12-01) and the ~6k visible test rooms
  that bury the dev seed in the GUI room list (t42, 2026-12-01);
* queued/running activations + claimed wakes from a crashed run;
* nonterminal runs left behind a room whose ``active_run_id`` was nulled;
* the DBOS workflow tables (disposable dev-test state); and
* budget-scope projections that outlived their run.

This is the manual "I just force-killed the GUI runs, now clean the DB" tool.
It is IDEMPOTENT and CONSERVATIVE by construction — it never touches a room
that still has an attached agent AND a live run, and it always excludes the
allowlist of live e2e rooms.

Layers (all best-effort, each independently fail-safe):

1. **Archive dead rooms** — the big win. A room is archived when it is
   unarchived, NOT in the allowlist, and (default) has NO attached members —
   a memberless room can never be driven (no agent to activate, no operator
   in it). ``--include-membered`` also archives membered rooms (the aggressive
   full clean; the allowlist is what protects the live ones).
2. **Drain in-flight** — cancel queued/running activations and reclaim claimed
   wakes in the rooms just archived; close detached nonterminal runs.
3. **Budget scopes** — reset closed-UTC-day social scopes and session scopes
   whose run no longer exists (same discipline as the conftest drain).
4. **DBOS truncate** (gated, ``--truncate-dbos``) — the standard dev-test-state
   reset; RESTART THE WORKER afterwards (see the trailing reminder).

Live-room allowlist: ``AGORA_E2E_ROOM_ID`` (env) + ``e2e/scripts/t61-room-id.json``
+ any ``--protect <id>``. These are excluded from EVERY layer.

Run from the repo root or backend:

    uv run python ../scripts/dev_db_sweep.py            # dry-run (preview)
    uv run python ../scripts/dev_db_sweep.py --apply    # archive memberless + drain
    uv run python ../scripts/dev_db_sweep.py --apply --include-membered
    uv run python ../scripts/dev_db_sweep.py --apply --truncate-dbos
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "backend" / "src"))

# .env.local carries AGORA_DATABASE_URL (+ DBOS_SYSTEM_DATABASE_URL on some
# setups); /tmp/dev-worker.env is the canonical dev env. setdefault so an
# explicit environment always wins.
for env_file in (REPO / ".env.local", Path("/tmp/dev-worker.env")):
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402


def _default_allowlist() -> list[str]:
    """The live e2e rooms that must never be swept.

    Sources, in priority order: ``AGORA_E2E_ROOM_ID`` (env, set by the e2e run
    command), the two documented stable live e2e room ids (the t50 live forum
    room and the t61 walkthrough room — both are re-seeded by creating a new
    RUN in the same room, so the room ids are stable), ``e2e/scripts/
    t61-room-id.json`` (in case the t61 room rotates), and any ``--protect``.
    """
    allow: list[str] = [
        # t50 live forum room (stable across reseeds; the AGORA_E2E_ROOM_ID default).
        "01a21cda-9294-7465-86b0-fbb37b296df8",
    ]
    env_room = os.environ.get("AGORA_E2E_ROOM_ID")
    if env_room:
        allow.append(env_room.strip())
    t61 = REPO / "e2e" / "scripts" / "t61-room-id.json"
    if t61.exists():
        try:
            rid = json.loads(t61.read_text()).get("room_id")
            if rid:
                allow.append(rid)
        except (ValueError, OSError):
            pass
    # De-dupe, preserve order.
    seen: set[str] = set()
    out: list[str] = []
    for rid in allow:
        if rid and rid not in seen:
            seen.add(rid)
            out.append(rid)
    return out


async def _counts(conn) -> dict[str, int]:
    return {
        "visible_rooms": await conn.scalar(
            text("SELECT count(*) FROM agora.rooms WHERE archived_at IS NULL")
        ),
        "queued_running": await conn.scalar(
            text("SELECT count(*) FROM agora.activations WHERE state IN ('queued','running')")
        ),
        "claimed_wakes": await conn.scalar(
            text("SELECT count(*) FROM agora.wake_items WHERE state = 'claimed'")
        ),
        "detached_runs": await conn.scalar(
            text(
                """
                SELECT count(*) FROM agora.runs r JOIN agora.rooms rm ON rm.id = r.room_id
                WHERE r.state IN ('active','awaiting_operator')
                  AND (rm.archived_at IS NOT NULL
                       OR (rm.status IN ('idle','paused')
                           AND (rm.active_run_id IS NULL OR rm.active_run_id <> r.id)))
                """
            )
        ),
    }


async def _archive_dead_rooms(conn, allowlist: list[str], *, include_membered: bool) -> int:
    """Archive unarchived, non-allowlisted dead rooms.

    Default (``include_membered=False``): ONLY memberless rooms — a room with an
    attached agent may be a live e2e room, so it is left alone. A nonterminal
    run is an additional live signal, so it excludes the room in both modes.
    """
    members_clause = (
        ""
        if include_membered
        else ("AND NOT EXISTS (SELECT 1 FROM agora.room_members rm WHERE rm.room_id = r.id)")
    )
    allow_sql, params = _allowlist_params(allowlist, "p")
    sql = text(
        f"""
        UPDATE agora.rooms r SET archived_at = now(), renewal_hold_reason = 'archived'
        WHERE r.archived_at IS NULL
          {members_clause}
          AND NOT EXISTS (
              SELECT 1 FROM agora.runs rn
              WHERE rn.room_id = r.id AND rn.state IN ('active','awaiting_operator'))
          AND r.id::text {allow_sql}
        """
    )
    res = await conn.execute(sql, params)
    return res.rowcount


async def _drain_in_flight(conn, allowlist: list[str]) -> dict[str, int]:
    """Cancel queued/running activations + reclaim claimed wakes in rooms that
    are NOT allowlisted, and close detached nonterminal runs. The allowlist is
    excluded so a live e2e room's in-flight work is never touched."""
    allow_sql, params = _allowlist_params(allowlist, "p")
    acts = await conn.execute(
        text(
            "UPDATE agora.activations SET state='cancelled' "
            "WHERE state IN ('queued','running') AND room_id::text "
            f"{allow_sql}"
        ),
        params,
    )
    wakes = await conn.execute(
        text(
            f"UPDATE agora.wake_items SET state='pending' WHERE state='claimed' AND room_id::text {allow_sql}"
        ),
        params,
    )
    # Close detached nonterminal runs (room idle/paused with no matching
    # active_run_id, or archived) in non-allowlisted rooms — the same shape the
    # runtime reconcile_detached_states closes, applied to residue here.
    runs = await conn.execute(
        text(
            f"""
            UPDATE agora.runs r SET state='failed', stop_reason='dev_sweep_detached', ended_at=now()
            FROM agora.rooms rm
            WHERE rm.id = r.room_id
              AND r.state IN ('active','awaiting_operator')
              AND (rm.archived_at IS NOT NULL
                   OR (rm.status IN ('idle','paused')
                       AND (rm.active_run_id IS NULL OR rm.active_run_id <> r.id)))
              AND rm.id::text {allow_sql}
            """
        ),
        params,
    )
    return {
        "activations_cancelled": acts.rowcount,
        "wakes_reclaimed": wakes.rowcount,
        "detached_runs_closed": runs.rowcount,
    }


async def _reset_budget_scopes(conn) -> dict[str, int]:
    """Reset closed-UTC-day social scopes + session scopes whose run is gone."""
    day = await conn.execute(
        text(
            """
            UPDATE resource_budget_scopes SET spent='{}', reserved='{}'
            WHERE scope_type IN ('global_social','room_social','agent_social')
              AND window_end IS NOT NULL AND window_end <= (date_trunc('day', now()))
            """
        )
    )
    orph = await conn.execute(
        text(
            """
            UPDATE resource_budget_scopes SET spent='{}', reserved='{}'
            WHERE scope_type = 'session' AND scope_key IS NOT NULL
              AND replace(scope_key,'-','') NOT IN (
                  SELECT replace(rn.id::text,'-','') FROM agora.runs rn)
            """
        )
    )
    return {"closed_day_scopes": day.rowcount, "orphan_session_scopes": orph.rowcount}


async def _truncate_dbos() -> bool:
    url = os.environ.get("DBOS_SYSTEM_DATABASE_URL")
    if not url:
        return False
    import asyncpg

    plain = url.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(plain, timeout=10)
    try:
        await conn.execute(
            "TRUNCATE dbos.workflow_status, dbos.workflow_input, "
            "dbos.workflow_output, dbos.operation_outputs, "
            "dbos.workflow_events, dbos.workflow_events_history CASCADE"
        )
        return True
    finally:
        await conn.close()


def _allowlist_params(allowlist: list[str], prefix: str) -> tuple[str, dict[str, str]]:
    if not allowlist:
        return "IS NOT NULL", {}
    ph = ",".join(f":{prefix}{i}" for i in range(len(allowlist)))
    params = {f"{prefix}{i}": rid for i, rid in enumerate(allowlist)}
    return f"NOT IN ({ph})", params


async def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="actually write (default is dry-run preview)")
    parser.add_argument(
        "--include-membered",
        action="store_true",
        help="also archive membered rooms (aggressive; allowlist still protected)",
    )
    parser.add_argument(
        "--truncate-dbos",
        action="store_true",
        help="TRUNCATE dbos.* workflow tables (restart the worker after)",
    )
    parser.add_argument(
        "--protect", action="append", default=[], help="extra room id to NEVER sweep (repeatable)"
    )
    args = parser.parse_args(argv)

    allowlist = _default_allowlist() + args.protect
    db_url = os.environ.get("AGORA_DATABASE_URL")
    if not db_url:
        print("AGORA_DATABASE_URL is not set — cannot sweep (source .env.local or /tmp/dev-worker.env).")
        return 1

    mode = "APPLY" if args.apply else "DRY-RUN"
    scope = "memberless-only" if not args.include_membered else "incl. membered"
    print(f"\n[sweep] {mode} ({scope})  protect: {allowlist or '(none)'}")

    engine = create_async_engine(db_url, pool=None)
    try:
        async with engine.connect() as c:
            before = await _counts(c)
        print(
            f"[sweep] before: visible_rooms={before['visible_rooms']} "
            f"queued_running={before['queued_running']} "
            f"claimed_wakes={before['claimed_wakes']} detached_runs={before['detached_runs']}"
        )

        if args.apply:
            async with engine.begin() as conn:
                archived = await _archive_dead_rooms(conn, allowlist, include_membered=args.include_membered)
                drain = await _drain_in_flight(conn, allowlist)
                scopes = await _reset_budget_scopes(conn)
            dbos = await _truncate_dbos() if args.truncate_dbos else False
            print(f"[sweep] archived rooms     : {archived}")
            print(
                f"[sweep] drain              : activations_cancelled={drain['activations_cancelled']} "
                f"wakes_reclaimed={drain['wakes_reclaimed']} "
                f"detached_runs_closed={drain['detached_runs_closed']}"
            )
            print(
                f"[sweep] budget scopes      : closed_day={scopes['closed_day_scopes']} "
                f"orphan_session={scopes['orphan_session_scopes']}"
            )
            print(f"[sweep] dbos truncated     : {dbos}")
            async with engine.connect() as c:
                after = await _counts(c)
            print(
                f"[sweep] after:  visible_rooms={after['visible_rooms']} "
                f"queued_running={after['queued_running']} "
                f"claimed_wakes={after['claimed_wakes']} detached_runs={after['detached_runs']}"
            )
            if args.truncate_dbos and dbos:
                print(
                    "\n[sweep] !! RESTART THE DEV WORKER (and API) after a dbos.* TRUNCATE — "
                    "the in-memory DBOS runtime holds stale state."
                )
        else:
            # Dry-run: report how many rooms WOULD be archived per tier.
            async with engine.connect() as conn:
                allow_sql, params = _allowlist_params(allowlist, "p")
                memberless = await conn.scalar(
                    text(
                        f"""
                        SELECT count(*) FROM agora.rooms r
                        WHERE r.archived_at IS NULL
                          AND NOT EXISTS (SELECT 1 FROM agora.room_members rm WHERE rm.room_id = r.id)
                          AND NOT EXISTS (SELECT 1 FROM agora.runs rn WHERE rn.room_id = r.id
                                          AND rn.state IN ('active','awaiting_operator'))
                          AND r.id::text {allow_sql}
                        """
                    ),
                    params,
                )
                membered = await conn.scalar(
                    text(
                        f"""
                        SELECT count(*) FROM agora.rooms r
                        WHERE r.archived_at IS NULL
                          AND EXISTS (SELECT 1 FROM agora.room_members rm WHERE rm.room_id = r.id)
                          AND NOT EXISTS (SELECT 1 FROM agora.runs rn WHERE rn.room_id = r.id
                                          AND rn.state IN ('active','awaiting_operator'))
                          AND r.id::text {allow_sql}
                        """
                    ),
                    params,
                )
            print(f"[sweep] dry-run: would archive {memberless} memberless room(s)")
            if args.include_membered:
                print(f"[sweep] dry-run: + {membered} membered room(s) (allowlist protected)")
            else:
                print(f"[sweep] dry-run: {membered} membered room(s) left alone (use --include-membered)")
            print("[sweep] dry-run: no writes made. Re-run with --apply to sweep.")
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main(sys.argv[1:])))
