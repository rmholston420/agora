"""T1.1 acceptance (spec §6/§7.2): schema, constraints, indexes, migrations.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
The operator's real database is NEVER downgraded; downgrade/upgrade is
exercised on a disposable database that is created and dropped here.
"""

from __future__ import annotations

import subprocess
import uuid

import pytest
from sqlalchemy import text

from agora.db.models import Base
from agora.db.session import make_engine, make_session_factory
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]

BACKEND = "/home/rmholston/dev/agora/backend"
SCHEMA = "agora"


def _psql(sql: str, db: str = "agora") -> str:
    r = subprocess.run(
        ["podman", "exec", "-i", "agora-postgres", "psql", "-U", "agora", "-d", db, "-tA", "-c", sql],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if r.returncode != 0:
        raise AssertionError(f"psql failed: {r.stderr}")
    return r.stdout.strip()


def _alembic(*args: str, env: dict | None = None) -> str:
    import os

    full = {**os.environ, **(env or {})}
    r = subprocess.run(
        ["uv", "run", "alembic", *args],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=300,
        env=full,
    )
    if r.returncode != 0:
        raise AssertionError(f"alembic {args} failed:\n{r.stdout}\n{r.stderr}")
    return r.stdout


@pytest.fixture(scope="module", autouse=True)
def at_head():
    """Ensure the compose database is at migration head (idempotent)."""
    _alembic("upgrade", "head")
    yield


async def _index_names() -> set[str]:
    engine = make_engine(load_settings())
    try:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT indexname FROM pg_indexes WHERE schemaname = :s"),
                {"s": SCHEMA},
            )
            return {r[0] for r in rows}
    finally:
        await engine.dispose()


async def _tables() -> set[str]:
    engine = make_engine(load_settings())
    try:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = :s"), {"s": SCHEMA}
            )
            return {r[0] for r in rows}
    finally:
        await engine.dispose()


async def test_all_42_tables_present() -> None:
    expected = {t for t in Base.metadata.tables if t != "agora_persist_probe"}
    actual = await _tables()
    missing = expected - actual
    assert not missing, f"missing tables: {sorted(missing)}"
    # 45 (P9.7: +consequential_actions/approvals/invocations, ADR-0042).
    # 70 (SOC-2: +24 social tables, ADR-0061 / migration soc1; SOC-8:
    # +1 research_challenges, migration soc8a).
    # 78 (SDX S1+S2: +8 sdx_ tables, ADR-SDX-001/005/006 — lineages/roles
    # + stances/revisions/sealed-phases, migrations sdx_0001..sdx_0003).
    # 84 (SDX S3: +6 sdx_ tables, ADR-SDX-007 — dynamics metrics/alerts/
    # policies + interaction edges + intervention applications + effects,
    # migrations sdx_0005..sdx_0008).
    # 94 (SDX S5: +3 sdx_ tables, ADR-SDX-011 — standing snapshots /
    # calibration mappings / operator ratings, migration sdx_0011).
    # 95 (ADR-0079: +1 model_control_verifications — the evidence-write
    # surface that opens the ADR-0078 fail-closed gate, migration sdx_0013).
    # 96 (ADR-0015 F6-config-c: +1 code_checkpoints — the widened
    # code-version checkpoint store, migration f6cons).
    # 105 ORM tables at ev0093 head (prior head + 4 GAL tables).
    assert len(expected) == 105


@pytest.mark.parametrize(
    "index_name",
    [
        "uq_runs_one_nonterminal_per_room",  # partial unique (room)
        "uq_activations_one_active_per_room_agent",  # partial unique (room, agent)
        "ix_passages_tsv",  # GIN tsvector
        "uq_event_room_seq",  # unique (room_id, room_seq)
        "ix_events_room_seq",
        "ix_events_activation",
        "ix_outbox_eligible",  # state/next-attempt/lease-expiry
        "ix_wakes_eligible",  # state, priority, created
        "ix_grants_lookup",
    ],
)
async def test_required_indexes_exist(index_name: str) -> None:
    assert index_name in await _index_names(), f"missing index {index_name}"


async def test_passages_tsv_is_gin() -> None:
    idxdef = _psql(
        "SELECT indexdef FROM pg_indexes WHERE schemaname = 'agora' AND indexname = 'ix_passages_tsv'"
    )
    assert "gin" in idxdef


async def test_partial_indexes_are_partial() -> None:
    for name in ("uq_runs_one_nonterminal_per_room", "uq_activations_one_active_per_room_agent"):
        idxdef = _psql(f"SELECT indexdef FROM pg_indexes WHERE schemaname = 'agora' AND indexname = '{name}'")
        low = idxdef.lower()
        assert "unique" in low
        assert "where" in low, f"{name} is not partial"


def test_evidence_links_composite_fk_to_claim_version() -> None:
    fk = _psql(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = 'fk_evidence_link_claim_version'"
    )
    assert "FOREIGN KEY (claim_id, claim_version)" in fk, f"composite FK wrong: {fk}"
    assert "REFERENCES claim_versions(claim_id, version)" in fk, f"composite FK target wrong: {fk}"


@pytest.mark.parametrize(
    "constraint",
    [
        "uq_profile_version",
        "uq_agent_instruction_version",
        "uq_claim_version",
        "uq_source_version",
        "uq_passage_ordinal",
        "uq_model_call_attempt",
        "uq_model_call_request",
        "uq_tool_call_attempt",
        "uq_context_identity",
        "uq_action_outcome",
        "uq_command_scope_key",
        "uq_outbox_dedup",
        "uq_gpu_sample",
        "uq_event_room_seq",
        "uq_room_member",
        "uq_run_member",
    ],
)
def test_required_unique_constraints(constraint: str) -> None:
    got = _psql(
        f"SELECT count(*) FROM pg_constraint WHERE conname = '{constraint}' AND contype IN ('u', 'p')"
    )
    assert got == "1", f"missing unique constraint {constraint}"


def test_every_table_has_created_at() -> None:
    missing = _psql(
        "SELECT t.tablename FROM pg_tables t "
        "JOIN pg_class c ON c.relname = t.tablename "
        "WHERE t.schemaname = 'agora' AND t.tablename NOT IN ('gpu_samples', 'alembic_version') "
        "AND NOT EXISTS (SELECT 1 FROM pg_attribute a "
        "  WHERE a.attrelid = c.oid AND a.attname = 'created_at' AND a.attnum > 0)"
    )
    assert missing == "", f"tables missing created_at: {missing}"


def test_disposable_downgrade_upgrade() -> None:
    """Downgrade base -> upgrade head on a DISPOSABLE database (T1.1 acceptance)."""
    name = "agora_migrate_test"
    dbid = uuid.uuid4().hex[:12]
    dbname = f"{name}_{dbid}"
    _psql(f"DROP DATABASE IF EXISTS {dbname}")
    r = subprocess.run(
        ["podman", "exec", "agora-postgres", "psql", "-U", "agora", "-c", f"CREATE DATABASE {dbname}"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    # Mirror the T0.2 bootstrap so search_path/extensions exist in the test db.
    _psql("CREATE SCHEMA IF NOT EXISTS agora", db=dbname)
    _psql("CREATE EXTENSION IF NOT EXISTS vector", db=dbname)
    env = {"AGORA_DATABASE_URL": f"postgresql+asyncpg://agora:agora@127.0.0.1:5435/{dbname}"}
    try:
        _alembic("upgrade", "head", env=env)
        tables = _psql(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'agora' "
            "AND table_name <> 'alembic_version'",
            db=dbname,
        )
        # 105 at ev0093 head (ORM tables; agora_persist_probe excluded).
        assert tables == "105", f"disposable db table count {tables}"
        _alembic("downgrade", "base", env=env)
        tables = _psql(
            "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'agora' "
            "AND table_name <> 'alembic_version'",
            db=dbname,
        )
        assert tables == "0", f"downgrade left {tables} tables"
        _alembic("upgrade", "head", env=env)
    finally:
        _psql(f"DROP DATABASE IF EXISTS {dbname}")


async def test_orm_roundtrip_room_run_event() -> None:
    """Live ORM smoke: room -> run -> event with room_seq sequencing (no commit leak)."""
    from agora.core.ids import new_id
    from agora.db.models import Event, Room, Run

    settings = load_settings()
    engine = make_engine(settings)
    factory = make_session_factory(engine)
    try:
        room_id = new_id()
        run_id = new_id()
        async with factory() as session:
            session.add(Room(id=room_id, title="T1.1 smoke", mode="research", status="idle"))
            await session.flush()
            session.add(
                Run(
                    id=run_id,
                    room_id=room_id,
                    state="active",
                    phase="independent",
                    config_snapshot={"v": 1},
                    budget={"tokens": 1000},
                )
            )
            await session.flush()
            session.add(
                Event(
                    id=new_id(),
                    room_id=room_id,
                    room_seq=1,
                    run_id=run_id,
                    actor_type="system",
                    actor_id="protocol-coordinator",
                    event_type="room.created",
                    payload={"title": "T1.1 smoke"},
                )
            )
            await session.commit()

        async with factory() as session:
            room = await session.get(Room, room_id)
            assert room is not None and room.title == "T1.1 smoke"
            from sqlalchemy import select

            ev = (await session.execute(select(Event).where(Event.room_id == room_id))).scalar_one()
            assert ev.room_seq == 1 and ev.event_type == "room.created"

        # cleanup (real database must stay pristine)
        async with factory() as session:
            await session.execute(text("DELETE FROM events WHERE room_id = :r"), {"r": room_id})
            await session.execute(text("DELETE FROM runs WHERE id = :r"), {"r": run_id})
            await session.execute(text("DELETE FROM rooms WHERE id = :r"), {"r": room_id})
            await session.commit()
    finally:
        await engine.dispose()


def test_make_migrate_idempotent() -> None:
    """`make migrate` (alembic upgrade head) succeeds when already at head.

    The head-pin must track the LATEST migration: every new head migration
    advances it (ADR-0079 -> sdx_0013, ADR-0081 -> a8f1c0081, ADR-0083 ->
    b9c7a2e4d1f0, ADR-0015 F6 -> f6cons). A stale pin here means a migration
    landed without updating this assertion — advance it to the new head in the
    same commit."""
    _alembic("upgrade", "head")
    cur = _alembic("current")
    assert "ev0094" in cur  # current head: ev0094 (evidence_watch_alerts.created_at)
    assert "head" in cur


def test_soc_partial_uniques_exist() -> None:
    """SOC 5.3: one open ballot per proposal; one nonterminal launch per auth."""
    for name in (
        "uq_ballots_one_open_per_proposal",
        "uq_research_launches_one_nonterminal_per_authorization",
    ):
        idxdef = _psql(f"SELECT indexdef FROM pg_indexes WHERE schemaname = 'agora' AND indexname = '{name}'")
        assert idxdef, f"missing SOC partial unique {name}"
        low = idxdef.lower()
        assert "unique" in low
        assert "where" in low, f"{name} is not partial"


def test_soc_fts_gin_indexes_exist() -> None:
    """SOC 5.3: FTS GIN on visible forum post/thread search vectors."""
    for name in ("ix_posts_tsv", "ix_threads_tsv"):
        idxdef = _psql(f"SELECT indexdef FROM pg_indexes WHERE schemaname = 'agora' AND indexname = '{name}'")
        assert "gin" in idxdef.lower(), f"{name} is not GIN"
