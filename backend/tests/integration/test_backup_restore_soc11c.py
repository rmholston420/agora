"""SOC-11 (11c) — backup/restore round-trip preserves the SOC social tables (§19.5).

The T8.2 backup/restore machinery already round-trips the WHOLE ``agora`` schema
into scratch databases with per-table row-count verification (``_verify_restore``
raises on ANY mismatch). This module adds the SOCIAL-specific guarantee the
SOC-11 packet requires: every SOC social table (SOC-1..SOC-10 — 24 from ``soc1``
+ ``research_challenges`` from ``soc8a``) is present in the backup manifest AND
survives the restore into the scratch database with its exact row count, plus a
seeded deterministic marker row survives the round trip.

Ordering matters: the marker row is seeded BEFORE the backup so the dump
contains it; the scratch restore then proves it re-materializes.

Dev-DB-testable, no model calls. Runs against the live dev DBs under the
registered ``restore`` marker (``make test-restore``), same gate as T8.2. The
backup precondition (zero in-flight activations) requires the dev worker down.
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

import asyncpg
import pytest

pytestmark = pytest.mark.restore

from agora.core.budget_scopes import SCOPE_ROOM_SOCIAL  # noqa: E402
from agora.ops import backup as backup_mod  # noqa: E402

# The complete SOC social table set (SOC-1..SOC-10): 24 created by `soc1` +
# `research_challenges` (SOC-8a). All 25 exist in the live `agora` schema.
SOCIAL_TABLES: frozenset[str] = frozenset(
    {
        "forum_charter_versions",
        "forum_policy_versions",
        "agent_interest_versions",
        "subscriptions",
        "social_notifications",
        "social_attention",
        "agent_read_cursors",
        "social_checkpoints",
        "post_reactions",
        "proposals",
        "proposal_versions",
        "ballots",
        "ballot_electorate",
        "ballot_votes",
        "ballot_vote_history",
        "research_authorizations",
        "research_launches",
        "research_launch_exposures",
        "research_publications",
        "research_challenges",
        "forum_session_summaries",
        "social_moderation_actions",
        "resource_budget_scopes",
        "reservation_allocations",
        "launch_budget_envelopes",
    }
)
assert len(SOCIAL_TABLES) == 25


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


def _plain(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _marker_key() -> str:
    return f"scope:unit:soc11c-marker-{uuid.uuid4().hex[:8]}"


async def _social_counts(url: str) -> dict[str, int]:
    conn = await asyncpg.connect(_plain(url), timeout=10)
    try:
        out: dict[str, int] = {}
        for t in sorted(SOCIAL_TABLES):
            out[t] = int(await conn.fetchval(f'SELECT count(*)::int FROM agora."{t}"'))
        return out
    finally:
        await conn.close()


async def _drop_scratch_pair(base_url: str, names: tuple[str, str]) -> None:
    for name in names:
        conn = await asyncpg.connect(base_url + "postgres", timeout=10)
        try:
            await conn.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = $1 AND pid <> pg_backend_pid()",
                name,
            )
            await conn.execute(f'DROP DATABASE IF EXISTS "{name}"')
        finally:
            await conn.close()


@pytest.fixture
async def _backup_with_marker(tmp_path):
    """Seed a deterministic marker row in a leaf social table, THEN take the
    backup (so the dump contains it). Cleans the marker in teardown."""
    url = _app_url()
    marker_id = str(uuid.uuid4())
    marker_key = _marker_key()

    conn = await asyncpg.connect(_plain(url), timeout=10)
    try:
        await conn.execute(
            "INSERT INTO agora.resource_budget_scopes "
            "(id, scope_type, scope_key, ceilings, spent, reserved, version, created_at) "
            "VALUES ($1, $2, $3, '{}', '{}', '{}', 1, now())",
            marker_id,
            SCOPE_ROOM_SOCIAL,
            marker_key,
        )
    finally:
        await conn.close()

    try:
        result = await backup_mod.perform_backup(
            app_url=url, dbos_url=_dbos_url(), out_dir=tmp_path, repo_root="."
        )
        yield result, marker_id, marker_key
    finally:
        conn = await asyncpg.connect(_plain(url), timeout=10)
        try:
            await conn.execute("DELETE FROM agora.resource_budget_scopes WHERE scope_key = $1", marker_key)
        finally:
            await conn.close()


@pytest.fixture
async def _roundtrip(_backup_with_marker):
    """Scratch restore of the marker-bearing backup; keeps scratch for checks."""
    result, marker_id, marker_key = _backup_with_marker
    url = _app_url()

    src_counts = await _social_counts(url)
    scratch = await backup_mod.restore_test(
        app_url=url, dbos_url=_dbos_url(), backup_dir=result.out_dir, keep_scratch=True
    )
    try:
        yield scratch, marker_id, marker_key, src_counts
    finally:
        base = _plain(url).rsplit("/", 1)[0] + "/"
        await _drop_scratch_pair(base, (scratch.scratch_app_db, scratch.scratch_dbos_db))


@pytest.mark.asyncio
async def test_manifest_covers_all_social_tables(_backup_with_marker) -> None:
    """The backup manifest lists every SOC social table with a non-negative count
    (the marker, seeded pre-backup, is in the dump's count)."""
    result, _marker_id, _marker_key = _backup_with_marker
    app_tables = json.loads(Path(result.manifest_path).read_text())["app_tables"]
    missing = SOCIAL_TABLES - set(app_tables)
    assert not missing, f"backup manifest missing SOC social tables: {sorted(missing)}"
    for t in sorted(SOCIAL_TABLES):
        assert isinstance(app_tables[t], int) and app_tables[t] >= 0, t
    # The result's flattened counts agree with the manifest file.
    assert result.table_counts["app.resource_budget_scopes"] == app_tables["resource_budget_scopes"]


@pytest.mark.asyncio
async def test_restore_preserves_social_tables_and_marker(_roundtrip) -> None:
    """Scratch restore: all 25 social tables present in the RESTORED database
    with exact source row counts, and the seeded marker row survives."""
    scratch, marker_id, marker_key, src_counts = _roundtrip

    # _verify_restore raises on any mismatch (restore_test would have failed);
    # assert the per-table equality for the social set explicitly on the scratch.
    base = _app_url()
    scratch_url = base.rsplit("/", 1)[0] + f"/{scratch.scratch_app_db}"
    restored = await _social_counts(scratch_url)
    for t in sorted(SOCIAL_TABLES):
        assert restored[t] == src_counts[t], (
            f"social table {t}: restored {restored[t]} != source {src_counts[t]}"
        )

    # The seeded marker row survived the round trip.
    conn = await asyncpg.connect(_plain(scratch_url), timeout=10)
    try:
        row = await conn.fetchrow(
            "SELECT id, scope_type, scope_key, version FROM agora.resource_budget_scopes WHERE id = $1",
            marker_id,
        )
        assert row is not None, "seeded marker row missing from restored DB"
        assert row["scope_type"] == SCOPE_ROOM_SOCIAL
        assert row["scope_key"] == marker_key
        assert row["version"] == 1
    finally:
        await conn.close()

    # T8.2 verification summary: every table verified, workflow versions intact.
    v = scratch.verification
    assert v["app_tables_verified"] >= len(SOCIAL_TABLES)
    assert v["workflow_versions_restored"] > 0
    assert v["alembic_version"] is not None
