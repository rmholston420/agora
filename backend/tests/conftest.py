"""Offline guard pytest wiring (spec §21.1, T0.6).

Ordinary tests (unit/integration/api) run with network DENIED: any TCP
connection to a destination other than the designated database is blocked,
even when environment variables point at real services (e.g. :8090).
Explicit live invocations (`-m live_model` / `-m live_net`) are excluded from
ordinary runs by addopts AND gated here: they skip unless the operator has
authorized via AGORA_LIVE=1 + AGORA_LIVE_AUTH (see agora.live_preflight).
Policy lives in `agora.offline_guard` so it is importable without pytest.
"""

from __future__ import annotations

import asyncio
import os
import socket

import pytest

from agora.live_preflight import LiveNotAuthorized, require_live
from agora.offline_guard import guarding_socket_create_connection


def _scrub_ambient_agora_env() -> None:
    """Pop ambient AGORA_* product config, keeping only harness plumbing.

    Must run at pytest_sessionstart (before scratch-DB setup validates
    settings) as well as via the session fixture below — fixtures run too
    late: _scratch_db.setup_scratch_databases() calls load_settings() and
    SEC-4-fails on a leaked AGORA_SEARXNG_URL, silently falling back to
    the shared dev DB (schema drift then fails SDX tests)."""
    keep = {
        "AGORA_DATABASE_URL",
        "DBOS_SYSTEM_DATABASE_URL",
        "AGORA_TEST_SCRATCH",
        "AGORA_TEST_CLEANUP",
        "AGORA_LIVE",
        "AGORA_LIVE_AUTH",
        "AGORA_LIVE_DISPATCH",
    }
    for key in list(os.environ):
        if key.startswith("AGORA_") and key not in keep:
            os.environ.pop(key, None)


@pytest.fixture(scope="session", autouse=True)
def scrub_ambient_agora_env():
    """Hermeticity: ambient AGORA_* shell exports must not leak into tests.

    Observed 2026-12-23: shell exports AGORA_SEARCH_PROVIDER +
    AGORA_SEARXNG_URL=http://searxng:8080 made all 35 tests in
    tests/integration/test_api.py error at setup (UnsafeSettingsError
    SEC-4: SearXNG host not trusted); with a scrubbed env they pass
    35/35 in 11s. Same failure class as AGORA_LIVE leaks. Allowlist
    only vars that are test-harness plumbing, not product config;
    tests that need a product var set it explicitly via monkeypatch.
    """
    _scrub_ambient_agora_env()


@pytest.fixture(autouse=True)
def offline_guard(request, monkeypatch):
    markers = {m.name for m in request.node.iter_markers()}
    if markers & {"live_model", "live_net"}:
        # Explicit live invocation path: proceed only with operator authorization.
        try:
            require_live("model" if "live_model" in markers else "net")
        except LiveNotAuthorized as e:
            pytest.skip(f"live invocation not authorized: {e}")
        yield
        return

    monkeypatch.setattr(
        socket,
        "create_connection",
        guarding_socket_create_connection(socket.create_connection),
        raising=False,
    )
    yield


# ---------------------------------------------------------------------------
# Session-scoped test-room cleanup (shared dev DB hygiene).
#
# The integration suite shares the LIVE dev DB; a full run historically
# left ~600 fixture rooms visible in the GUI (the list UI hides archived
# rooms, so they had to be hand-archived afterwards). This hook snapshots
# the visible room IDs at session start and, at session end, archives
# exactly the rooms the run created — ID-based, so a room the operator
# creates mid-run is never touched. Uses the session's AGORA_DATABASE_URL
# in-process (no psql transport). Non-fatal: any failure just prints a
# warning. Disable with AGORA_TEST_CLEANUP=0.
# ---------------------------------------------------------------------------
_pre_run_room_ids: set[str] | None = None
_pre_run_agent_ids: set[str] = set()


def _cleanup_url() -> str | None:
    if os.environ.get("AGORA_TEST_CLEANUP", "1") == "0":
        return None
    return os.environ.get("AGORA_DATABASE_URL")


def _drain_url() -> str | None:
    url = os.environ.get("AGORA_DATABASE_URL")
    return url


async def _drain_in_flight() -> tuple[int, int, int, int, bool]:
    """Drain prior-run in-flight residue (queued/running activations, claimed
    wakes, budget-scope projections, DBOS rows) so the §19.5 backup tests see
    a quiesced DB.

    The canonical run stops the dev worker, so ANY non-terminal in-flight
    state at session start is residue from an earlier run — not a live
    operator run. Cancelling/claiming residue here reproduces the standard
    manual drain recipe as durable test hygiene; the production backup
    fail-closed behavior (agora.ops.backup) is untouched. DBOS truncate is
    best-effort (skipped when the system DB URL is unset).

    Budget-scope residue (2026-12-01): ``resource_budget_scopes`` rows
    accumulate spent/reserved across runs (global_social hit ~333k vs its
    200k ceiling; stale room_social/session scopes caused
    budget.scope_exhausted denials + a mid-suite room re-pause). The drain
    resets ONLY residue: UTC-day social scopes whose window has CLOSED
    (today's rows belong to the live dev stack) and session scopes whose
    run no longer exists (abandoned by a crashed run). Active-run session
    scopes and open-day rows are never touched.

    Returns (activations, wakes, scopes, orphan_sessions, dbos_ok).
    """
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    dbos_ok = False
    url = _drain_url()
    if not url:
        return 0, 0, 0, 0, False
    engine = create_async_engine(url)
    try:
        async with engine.connect() as conn:
            acts = await conn.execute(
                text("UPDATE agora.activations SET state='cancelled' WHERE state IN ('queued','running')")
            )
            wakes = await conn.execute(
                text("UPDATE agora.wake_items SET state='pending' WHERE state='claimed'")
            )
            # UTC-day social scopes whose window has CLOSED are pure residue.
            scopes = await conn.execute(
                text(
                    """
                    UPDATE resource_budget_scopes
                    SET spent = '{}', reserved = '{}'
                    WHERE scope_type IN ('global_social', 'room_social', 'agent_social')
                      AND window_end IS NOT NULL
                      AND window_end <= (date_trunc('day', now()))
                    """
                )
            )
            # Session scopes whose run no longer exists (a crashed run
            # abandoned the projection; a live run's scope is never touched).
            # scope_key holds the run id (uuid, dashed or hex) — normalize
            # both sides so either form matches.
            orphans = await conn.execute(
                text(
                    """
                    UPDATE resource_budget_scopes
                    SET spent = '{}', reserved = '{}'
                    WHERE scope_type = 'session'
                      AND scope_key IS NOT NULL
                      AND replace(scope_key, '-', '') NOT IN (
                          SELECT replace(rn.id::text, '-', '')
                          FROM agora.runs rn
                      )
                    """
                )
            )
            await conn.commit()
        # The DBOS system DB is separate; truncate its workflow tables (the
        # standard dev-test-state recipe — the app DB is untouched).
        dbos_url = os.environ.get("DBOS_SYSTEM_DATABASE_URL")
        if dbos_url:
            import asyncpg

            plain = dbos_url.replace("postgresql+asyncpg://", "postgresql://")
            dconn = await asyncpg.connect(plain, timeout=10)
            try:
                await dconn.execute(
                    "TRUNCATE dbos.workflow_status, dbos.workflow_input, "
                    "dbos.workflow_output, dbos.operation_outputs, "
                    "dbos.workflow_events, dbos.workflow_events_history CASCADE"
                )
                dbos_ok = True
            finally:
                await dconn.close()
        return acts.rowcount, wakes.rowcount, scopes.rowcount, orphans.rowcount, dbos_ok
    finally:
        await engine.dispose()


def pytest_sessionstart(session: pytest.Session) -> None:
    global _pre_run_room_ids, _pre_run_agent_ids

    # Hermetic isolation (2026-12-02): before ANY test hook touches the DB,
    # redirect this session onto its OWN scratch DB pair so the live dev
    # worker (which only ever sees the dev DB) cannot claim test outbox
    # intents or touch test workflow rows. Must run before the snapshot/drain
    # hooks below so they observe the scratch DB. Falls back to the shared dev
    # DB (previous behavior) on any failure or AGORA_TEST_SCRATCH=0.
    import sys as _sys
    from pathlib import Path as _Path

    # Scrub ambient AGORA_* BEFORE _db_target_guard / scratch setup call
    # load_settings() — see _scrub_ambient_agora_env.
    _scrub_ambient_agora_env()

    _tests_dir = str(_Path(__file__).resolve().parent)
    if _tests_dir not in _sys.path:
        _sys.path.insert(0, _tests_dir)

    # Fail-closed DB-target guard (INCIDENT 2026-12-02): the session's DB URLs
    # must name a loopback instance BEFORE anything connects anywhere. A
    # leaked .env.local (packaged/benchmark DB) must abort the session with a
    # hard error — never silently fall through to the target, never let the
    # global test_isolation sweep reach a live stack.
    import _db_target_guard

    try:
        _db_target_guard.enforce_db_targets()
    except ValueError as exc:
        print(f"\n[test db-guard] SESSION ABORTED (fail-closed): {exc}")
        raise

    import _scratch_db

    _scratch_active = _scratch_db.setup_scratch_databases()

    url = _cleanup_url()
    if not url:
        return

    async def _snapshot() -> tuple[set[str], set[str]]:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine

        engine = create_async_engine(url)
        try:
            async with engine.connect() as conn:
                rows = (
                    await conn.execute(text("SELECT id::text FROM agora.rooms WHERE archived_at IS NULL"))
                ).fetchall()
                agents = (await conn.execute(text("SELECT id::text FROM agora.agents"))).fetchall()
        finally:
            await engine.dispose()
        return {row[0] for row in rows}, {row[0] for row in agents}

    try:
        ids, agent_ids = asyncio.run(_snapshot())
        _pre_run_room_ids = ids
        _pre_run_agent_ids = agent_ids
        print(f"\n[test cleanup] pre-run visible rooms snapshotted: {len(ids)}; agents: {len(agent_ids)}")
        # The in-flight drain is dev-DB hygiene: it cancels queued/running
        # activations, reclaims claimed wakes, and TRUNCATEs the DBOS workflow
        # tables (the standard "unblock the scheduler after a wedged run"
        # recipe). A FRESH scratch DB has none of that residue, and running the
        # drain against the LIVE dev DB would destroy the running dev worker's
        # in-flight state — so it is skipped whenever the scratch pair is
        # active (the whole point: the test session is hermetic and the dev
        # worker keeps running undisturbed).
        if _scratch_active:
            print("[test cleanup] in-flight drain SKIPPED (hermetic scratch DB — dev worker untouched)")
        else:
            acts, wakes, scopes, orphans, dbos_ok = asyncio.run(_drain_in_flight())
            print(
                f"[test cleanup] in-flight drained: activations_cancelled={acts} "
                f"wakes_reclaimed={wakes} scope_days_reset={scopes} "
                f"orphan_sessions_reset={orphans} dbos_truncated={dbos_ok}"
            )
    except Exception as exc:  # pragma: no cover - best-effort hook
        _pre_run_room_ids = None
        print(f"\n[test cleanup] snapshot failed (cleanup disabled): {exc}")


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    pre_run = _pre_run_room_ids
    if not isinstance(pre_run, set):
        return
    url = _cleanup_url()
    if not url:
        return

    async def _archive() -> tuple[int, int]:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine

        engine = create_async_engine(url)
        try:
            async with engine.connect() as conn:
                rows = (
                    await conn.execute(text("SELECT id::text FROM agora.rooms WHERE archived_at IS NULL"))
                ).fetchall()
                visible = {row[0] for row in rows}
                created = visible - pre_run
                if created:
                    placeholders = ",".join(f":id{i}" for i in range(len(created)))
                    params = {f"id{i}": room_id for i, room_id in enumerate(created)}
                    await conn.execute(
                        text(
                            "UPDATE agora.rooms SET archived_at = now(), "
                            "renewal_hold_reason = 'archived' "
                            f"WHERE id::text IN ({placeholders})"
                        ),
                        params,
                    )
                    await conn.commit()
                remaining = (
                    await conn.execute(text("SELECT count(*) FROM agora.rooms WHERE archived_at IS NULL"))
                ).scalar_one()
            return len(created), remaining
        finally:
            await engine.dispose()

    try:
        archived, remaining = asyncio.run(_archive())
        if archived:
            print(f"\n[test cleanup] archived {archived} test room(s); visible: {remaining}")
        else:
            print(f"\n[test cleanup] no test rooms to archive; visible: {remaining}")
        _cleanup_agents()
    except Exception as exc:  # pragma: no cover - best-effort hook
        print(f"\n[test cleanup] archive failed (continuing): {exc}")

    # Hermetic isolation: drop the session's scratch DB pair (after all DB
    # hygiene so teardown's DROP sees no live connections from this session).
    import _scratch_db

    _scratch_db.teardown_scratch_databases()


def _cleanup_agents() -> None:
    """Delete agents created by THIS pytest session (residue prevention).

    Integration suites create agents per run (uuid/fixture handles) and never
    delete them — left alone, the agents table grew to ~52k rows and the
    unbounded GET /api/agents payload buried the dev seed past the virtual
    list's first viewport (t42 e2e failure, 2026-12-01). Deletion targets
    ONLY ids unseen at sessionstart and skips any ``dev-%`` handle (seed),
    and clears NO-ACTION children in the order validated by the one-time
    dev-DB purge (child rows outlive their parent's created_at, so
    created_at alone is not a safe predicate)."""
    url = _cleanup_url()
    if not url or not isinstance(_pre_run_room_ids, set):
        return  # no snapshot taken — sessionstart failed; leave cleanup off
    if not _pre_run_agent_ids:
        return

    async def _delete() -> tuple[int, int]:
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import create_async_engine

        engine = create_async_engine(url)
        try:
            async with engine.begin() as conn:
                # NEW ids = created since sessionstart (IN-list is exact).
                placeholders = ",".join(f":id{i}" for i in range(len(_pre_run_agent_ids)))
                params = {f"id{i}": aid for i, aid in enumerate(_pre_run_agent_ids)}
                new_ids: list[str] = []
                result = await conn.execute(
                    text(f"SELECT id::text FROM agora.agents WHERE id::text NOT IN ({placeholders})"),
                    params,
                )
                for row in result:
                    new_ids.append(row[0])
                # Dev seed is never deleted, even if it appears as "new".
                new_ids = [aid for aid in new_ids if not aid.startswith("dev-")]
                if not new_ids:
                    total = (await conn.execute(text("SELECT count(*) FROM agora.agents"))).scalar_one()
                    return 0, total
                vp = ",".join(f":v{i}" for i in range(len(new_ids)))
                vparams = {f"v{i}": aid for i, aid in enumerate(new_ids)}
                vq = f"SELECT id FROM agora.agents WHERE id IN ({vp})"
                aq = f"SELECT id FROM agora.activations WHERE agent_id IN ({vq})"
                pq = f"SELECT id FROM agora.posts WHERE activation_id IN ({aq})"
                # Passages of the victim activations' source versions.
                passages = (
                    "SELECT p.id FROM agora.passages p "
                    "JOIN agora.source_versions sv ON sv.id = p.source_version_id "
                    f"WHERE sv.fetching_activation_id IN ({aq})"
                )
                for stmt in (
                    f"UPDATE agora.rooms SET step_activation = NULL WHERE step_activation IN ({aq})",
                    f"UPDATE agora.posts SET reply_target = NULL WHERE id IN ({pq})",
                    f"UPDATE agora.agents SET current_instruction_version = NULL WHERE id IN ({vq})",
                    f"DELETE FROM agora.tool_calls WHERE activation_id IN ({aq})",
                    "DELETE FROM agora.agent_notes WHERE owner_agent_id IN "
                    f"({vq}) OR activation_id IN ({aq})",
                    f"DELETE FROM agora.evidence_links WHERE passage_id IN ({passages})",
                    f"DELETE FROM agora.post_citations WHERE post_id IN ({pq}) OR passage_id IN ({passages})",
                    f"DELETE FROM agora.source_versions WHERE fetching_activation_id IN ({aq})",
                    f"DELETE FROM agora.posts WHERE id IN ({pq})",
                    "DELETE FROM agora.wake_items WHERE agent_id IN "
                    f"({vq}) OR owning_activation_id IN ({aq})",
                    "DELETE FROM agora.model_calls WHERE context_bundle_id IN ("
                    f"SELECT cb.id FROM agora.context_bundles cb WHERE cb.activation_id IN ({aq}))",
                    f"DELETE FROM agora.activations WHERE id IN ({aq})",
                    f"DELETE FROM agora.run_members WHERE agent_id IN ({vq})",
                    f"DELETE FROM agora.ballot_electorate WHERE agent_id IN ({vq})",
                    f"DELETE FROM agora.agent_instruction_versions WHERE agent_id IN ({vq})",
                    f"DELETE FROM agora.room_members WHERE agent_id IN ({vq})",
                    f"DELETE FROM agora.phase_assignments WHERE agent_id IN ({vq})",
                    f"DELETE FROM agora.source_access_grants WHERE owner_agent_id IN ({vq})",
                    f"DELETE FROM agora.agents WHERE id IN ({vq})",
                ):
                    await conn.execute(text(stmt), vparams)
                total = (await conn.execute(text("SELECT count(*) FROM agora.agents"))).scalar_one()
                return len(new_ids), total
        finally:
            await engine.dispose()

    try:
        deleted, total = asyncio.run(_delete())
        print(f"\n[test cleanup] agents: run-created deleted={deleted}; total now {total}")
    except Exception as exc:  # pragma: no cover - best-effort
        print(f"\n[test cleanup] agent cleanup failed (continuing): {exc}")
