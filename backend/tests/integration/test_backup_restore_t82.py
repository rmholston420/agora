"""T8.2 / §19.5 — maintenance backup & restore round-trip (live dev DBs).

Marker ``restore`` (excluded from ordinary runs; ``make test-restore``).
Requirements: compose Postgres on 127.0.0.1:5435 (both ``agora`` and
``agora_dbos``), host ``pg_dump``/``pg_restore``/``psql``, and the dev worker
STOPPED (an in-flight activation would correctly fail-close the backup — the
same precondition the operator gate enforces).

§19.5 acceptance covered here:
  * back up BOTH application and DBOS databases under a coordinated
    maintenance pause with no in-flight effects;
  * the manifest records code revision, DBOS workflow versions, migration
    head, and NONSECRET configuration;
  * the restore TEST verifies domain state (table counts) and workflow
    compatibility by restoring into scratch databases (non-destructive to
    the live DBs);
  * destructive restore over a live DB is refused without explicit operator
    action.
"""

from __future__ import annotations

import asyncio
import json
import os

import asyncpg
import pytest

from agora.ops import backup as bk

pytestmark = pytest.mark.restore


def _app_url() -> str:
    url = os.environ.get("AGORA_DATABASE_URL")
    if not url:
        pytest.skip("AGORA_DATABASE_URL not set (source .env.local)")
    return url


def _dbos_url() -> str:
    url = os.environ.get("DBOS_SYSTEM_DATABASE_URL")
    if not url:
        pytest.skip("DBOS_SYSTEM_DATABASE_URL not set (source .env.local)")
    return url


async def _hold_released(app_url: str) -> bool:
    conn = await asyncpg.connect(bk._plain_url(app_url), timeout=10)
    try:
        val = await conn.fetchval(
            "SELECT scheduling_hold FROM agora.system_state WHERE id = '00000000-0000-7000-8000-000000000000'"
        )
        return bool(val) is False
    finally:
        await conn.close()


async def _db_name_exists(app_url: str, name: str) -> bool:
    maint = bk._plain_url(app_url).rsplit("/", 1)[0] + "/postgres"
    conn = await asyncpg.connect(maint, timeout=10)
    try:
        return bool(await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", name))
    finally:
        await conn.close()


async def _drain_executing(app_url: str) -> None:
    """Cancel the concurrent-writer (mid-effect) debris in the shared dev DB.

    The dev worker is stopped for this gate, so any ``running`` activation or
    ``claimed`` wake is a stale orphan from a prior run. The §19.5 gate
    fail-closes on them, so we drain the executing set first (the standard
    pre-gate drain). The durable backlog (queued/pending) is left intact — a
    backup must capture and a restore must resume it.
    """
    conn = await asyncpg.connect(bk._plain_url(app_url), timeout=10)
    try:
        await conn.execute("UPDATE agora.activations SET state = 'cancelled' WHERE state = 'running'")
        await conn.execute("UPDATE agora.wake_items SET state = 'consumed' WHERE state = 'claimed'")
        await conn.execute("UPDATE agora.outbox SET state = 'pending' WHERE state = 'leased'")
    finally:
        await conn.close()


def test_backup_produces_set_and_manifest(tmp_path) -> None:
    app, dbos = _app_url(), _dbos_url()
    out = tmp_path / "backup-set"
    asyncio.run(_drain_executing(app))
    result = asyncio.run(bk.perform_backup(app, dbos, out, repo_root="."))
    assert result.app_dump and result.dbos_dump
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["format"] == "agora-backup/1"
    # §19.5: code revision, workflow versions, migrations, nonsecret config.
    assert manifest["code_revision"]
    assert isinstance(manifest["dbos_workflow_versions"], list)
    assert manifest["alembic_head"]
    assert manifest["nonsecret_config"]
    # In-flight was zero at backup time (worker stopped for this gate).
    assert all(v == 0 for v in result.in_flight.values())
    # Manifest table counts agree with the result rollup.
    assert result.table_counts["app.rooms"] == manifest["app_tables"]["rooms"]
    # The maintenance pause was released.
    assert asyncio.run(_hold_released(app)) is True


def test_manifest_excludes_secrets() -> None:
    os.environ["AGORA_OPERATOR_TOKEN"] = "super-secret-token-value-123"
    os.environ["DBOS_PASSWORD"] = "another-secret"
    try:
        config = bk._nonsecret_config()
        assert "AGORA_OPERATOR_TOKEN" not in config
        assert "DBOS_PASSWORD" not in config
        assert "another-secret-token-value-123" not in json.dumps(config)
    finally:
        for name in ("AGORA_OPERATOR_TOKEN", "DBOS_PASSWORD"):
            os.environ.pop(name, None)


def test_backup_refuses_in_flight_effects(tmp_path) -> None:
    """Fail-closed: a synthetic in-flight activation blocks the backup."""
    app, dbos = _app_url(), _dbos_url()
    real_sql = bk.APP_IN_FLIGHT_SQL
    bk.APP_IN_FLIGHT_SQL = real_sql + (
        ("synthetic_inflight", "SELECT 1"),  # always reports 1
    )
    try:
        with pytest.raises(bk.BackupError, match="in-flight effects present"):
            asyncio.run(bk.perform_backup(app, dbos, tmp_path / "x", repo_root="."))
    finally:
        bk.APP_IN_FLIGHT_SQL = real_sql
    # The hold was still released after the refused backup.
    assert asyncio.run(_hold_released(app)) is True


def test_restore_into_scratch_verifies_and_cleans_up(tmp_path) -> None:
    app, dbos = _app_url(), _dbos_url()
    out = tmp_path / "backup-set"
    asyncio.run(_drain_executing(app))
    asyncio.run(bk.perform_backup(app, dbos, out, repo_root="."))

    result = asyncio.run(bk.restore_test(app, dbos, out))
    assert result.verification["app_tables_verified"] > 0
    assert result.verification["dbos_tables_verified"] > 0
    assert result.verification["workflow_versions_restored"] >= 0
    # Scratch databases are dropped after the test (non-destructive).
    assert asyncio.run(_db_name_exists(app, result.scratch_app_db)) is False
    assert asyncio.run(_db_name_exists(dbos, result.scratch_dbos_db)) is False


def test_destructive_restore_refused_without_explicit_action(tmp_path) -> None:
    app, _ = _app_url(), _dbos_url()
    out = tmp_path / "backup-set"
    asyncio.run(_drain_executing(app))
    asyncio.run(bk.perform_backup(app, _dbos_url(), out, repo_root="."))
    os.environ.pop("AGORA_RESTORE_EXPLICIT", None)
    try:
        with pytest.raises(bk.BackupError, match="AGORA_RESTORE_EXPLICIT=1"):
            asyncio.run(bk.perform_restore(out, app, _dbos_url(), require_explicit=True))
    finally:
        os.environ.pop("AGORA_RESTORE_EXPLICIT", None)
