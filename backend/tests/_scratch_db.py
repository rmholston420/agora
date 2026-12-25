"""Per-pytest-session SCRATCH database pair for hermetic integration tests.

The integration suite historically shared the LIVE dev DB (``agora`` /
``agora_dbos`` on 127.0.0.1:5435). When the dev worker runs concurrently it
claims the tests' outbox intents and its DBOS executor touches synthetic
workflow rows, wedging the in-process test workers (a 60s ``_wait_state ...
did not reach completed`` timeout) and leaving stuck ``ENQUEUED``/``PENDING``
DBOS workflows behind that block the scheduler for the next run. The manual
"kill worker + TRUNCATE dbos.* + rerun" ritual exists purely to break that
shared-DB coupling.

This module gives each pytest session its OWN scratch ``agora_test_*``
database pair (same Postgres instance, so the offline guard's
127.0.0.1:5435 designation still applies). The app scratch DB is migrated to
head (alembic) and the DBOS scratch DB is auto-created/migrated by the first
``DBOS.launch()`` (``run_migrations=True``). Because the dev worker only ever
sees the dev DB URLs, the scratch pair is fully isolated: no outbox claims,
no workflow-row interference, no stuck-residue coupling. The dev DB is
untouched (never downgraded, never drained by the test hygiene hooks), so the
live dev stack keeps running.

Teardown drops both scratch DBs. Disable with ``AGORA_TEST_SCRATCH=0`` to fall
back to the shared dev DB (the old behavior).
"""

from __future__ import annotations

import asyncio
import os
import uuid

import asyncpg

#: Fixed loopback credential the dev stack uses for the test Postgres.
_PG_USER = "agora"
_PG_PASS = "agora"
_PG_HOST = "127.0.0.1"
_PG_PORT = 5435

#: Session-scoped state (set by setup, cleared by teardown).
_scratch_app_db: str | None = None
_scratch_dbos_db: str | None = None


def _maint_dsn() -> str:
    return f"postgresql://{_PG_USER}:{_PG_PASS}@{_PG_HOST}:{_PG_PORT}/postgres"


def _scratch_urls() -> tuple[str, str, str, str]:
    """Return (app_url, dbos_url, app_db, dbos_db) scratch targets.

    The app scratch DB URL is the source of truth for the host/port/credential
    (so a non-default Postgres host still works); the DBOS scratch URL is
    derived from the session's DBOS url when present, else alongside the app.
    """
    from agora.settings import load_settings

    base = load_settings()
    app_url = base.AGORA_DATABASE_URL
    suffix = "t" + uuid.uuid4().hex[:10]
    app_db = f"agora_test_app_{suffix}"
    # Derive the dbos scratch DB name from the configured dbos URL (strip its
    # path) so both scratch DBs land on the same instance the dev stack uses.
    dbos_url = base.DBOS_SYSTEM_DATABASE_URL or app_url
    dbos_base = dbos_url.rsplit("/", 1)[0]
    dbos_db = f"agora_test_dbos_{suffix}"
    app_scratch = app_url.rsplit("/", 1)[0] + "/" + app_db
    dbos_scratch = dbos_base + "/" + dbos_db
    return app_scratch, dbos_scratch, app_db, dbos_db


def _alembic_upgrade_head(app_url: str) -> str:
    """Run `alembic upgrade head` against app_url in a FRESH thread.

    Runs in a separate thread (no running event loop there) so the alembic
    async env.py can use ``asyncio.run`` internally. The URL is passed via
    ``sqlalchemy.url`` on the alembic config (env.py honors it over settings).
    """
    from pathlib import Path

    from alembic import command as alembic_command
    from alembic import config as alembic_config

    backend = Path(__file__).resolve().parents[1]
    cfg = alembic_config.Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "migrations"))
    cfg.set_main_option("sqlalchemy.url", app_url)
    alembic_command.upgrade(cfg, "head")
    return "ok"


def setup_scratch_databases() -> bool:
    """Create + migrate the session's scratch DB pair; redirect the env.

    Sets ``AGORA_DATABASE_URL`` and ``DBOS_SYSTEM_DATABASE_URL`` so that every
    ``load_settings()`` call (module import, fixture, in-process worker) in
    this session targets the scratch pair. Returns True when the scratch pair
    is active, False when it fell back to the shared dev DB.

    Any failure is fail-safe: the env is left pointing at the dev DB (the
    previous behavior) and a warning is printed.
    """
    global _scratch_app_db, _scratch_dbos_db
    if os.environ.get("AGORA_TEST_SCRATCH", "1") == "0":
        return False

    try:
        app_url, dbos_url, app_db, dbos_db = _scratch_urls()
        maint = _maint_dsn()

        async def _create() -> None:
            conn = await asyncpg.connect(maint, timeout=15)
            try:
                for name in (app_db, dbos_db):
                    await conn.execute(f'DROP DATABASE IF EXISTS "{name}"')
                    await conn.execute(f'CREATE DATABASE "{name}"')
            finally:
                await conn.close()
            # App scratch: agora schema + vector extension (migrations +
            # passages FTS assume both; mirrors the T0.2 / T1.1 bootstrap).
            app_conn = await asyncpg.connect(
                app_url.replace("postgresql+asyncpg://", "postgresql://"), timeout=15
            )
            try:
                await app_conn.execute("CREATE SCHEMA IF NOT EXISTS agora")
                await app_conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            finally:
                await app_conn.close()

        asyncio.run(_create())

        # DBOS system DB: pre-create the dbos.* tables. The dev agora_dbos
        # already has them (the dev worker launched DBOS there), but a fresh
        # scratch DBOS DB does not — tests that seed a dbos.workflow_status
        # row directly (e.g. test_cancel_g1) need the schema present before the
        # first in-process DBOS.launch(). DBOS.migrate is the same code path the
        # first DBOS.launch(run_migrations=True) runs; it is idempotent, so the
        # later launch is a no-op. Runs in a thread (no running loop needed; it
        # builds its own sync engine).
        # Migrate the app scratch DB to head (fast: ~1.5s observed). Both run
        # in a thread (their internal async env uses asyncio.run).
        import concurrent.futures

        from dbos import DBOS

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            dbos_future = ex.submit(DBOS.migrate, dbos_url)
            app_future = ex.submit(_alembic_upgrade_head, app_url)
            dbos_future.result(timeout=120)
            app_future.result(timeout=300)

        os.environ["AGORA_DATABASE_URL"] = app_url
        os.environ["DBOS_SYSTEM_DATABASE_URL"] = dbos_url
        _scratch_app_db, _scratch_dbos_db = app_db, dbos_db
        print(
            f"\n[test scratch] hermetic DB pair active: app={app_db} dbos={dbos_db} "
            f"(dev DB untouched; set AGORA_TEST_SCRATCH=0 to fall back to shared dev DB)"
        )
        return True
    except Exception as exc:  # pragma: no cover - fail-safe to shared dev DB
        _scratch_app_db = _scratch_dbos_db = None
        print(f"\n[test scratch] setup failed — falling back to shared dev DB: {exc}")
        return False


def teardown_scratch_databases() -> None:
    """Drop the session's scratch DB pair (best-effort, non-fatal).

    AGORA_TEST_KEEP_SCRATCH=1 preserves the pair for post-mortem
    inspection (e.g. debugging a fault-injection failure); the
    database names are printed so they can be dropped manually.
    """
    global _scratch_app_db, _scratch_dbos_db
    if not _scratch_app_db and not _scratch_dbos_db:
        return
    if os.environ.get("AGORA_TEST_KEEP_SCRATCH") == "1":
        print(f"\n[test cleanup] AGORA_TEST_KEEP_SCRATCH=1: keeping scratch "
              f"DBs {_scratch_app_db} / {_scratch_dbos_db} for inspection")
        return
    names = [n for n in (_scratch_app_db, _scratch_dbos_db) if n]
    _scratch_app_db = _scratch_dbos_db = None
    try:

        async def _drop() -> None:
            conn = await asyncpg.connect(_maint_dsn(), timeout=15)
            try:
                # Fault tests SIGKILL child workers mid-run; Postgres may not
                # have reaped their backends yet, which would block DROP.
                # Terminate any remaining scratch-DB backends first.
                for name in names:
                    await conn.execute(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = $1 AND pid <> pg_backend_pid()",
                        name,
                    )
                await asyncio.sleep(0.2)
                for name in names:
                    await conn.execute(f'DROP DATABASE IF EXISTS "{name}"')
            finally:
                await conn.close()

        asyncio.run(_drop())
        print(f"\n[test scratch] dropped scratch DB pair: {', '.join(names)}")
    except Exception as exc:  # pragma: no cover - best-effort
        print(f"\n[test scratch] drop failed (continuing): {exc}")
