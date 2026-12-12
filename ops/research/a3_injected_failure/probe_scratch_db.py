#!/usr/bin/env python3
"""A-3 Phase A risk-reduction probe: prove the hermetic scratch-DB pair works
STANDALONE (no pytest) so the A-3 driver can reuse the exact create->migrate->
verify->drop path. HERMETIC: uses its own agora_test_* pair on :5435, drops it
at the end, leaves the dev DB untouched. ZERO :8090.

Run from backend/:  uv run python ops_probe_scratch_db.py   (or run this file)
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import os
import sys
import time
import uuid

os.environ.setdefault("AGORA_TEST_SCRATCH", "1")

import asyncpg  # noqa: E402

PG = "postgresql://agora:agora@127.0.0.1:5435/postgres"


def _dev_urls() -> tuple[str, str]:
    from agora.settings import load_settings

    s = load_settings()
    return s.AGORA_DATABASE_URL, (s.DBOS_SYSTEM_DATABASE_URL or s.AGORA_DATABASE_URL)


async def _create(app_url: str, dbos_url: str, app_db: str, dbos_db: str) -> None:
    conn = await asyncpg.connect(PG, timeout=15)
    try:
        for name in (app_db, dbos_db):
            await conn.execute(f'DROP DATABASE IF EXISTS "{name}"')
            await conn.execute(f'CREATE DATABASE "{name}"')
    finally:
        await conn.close()
    app_conn = await asyncpg.connect(app_url.replace("postgresql+asyncpg://", "postgresql://"), timeout=15)
    try:
        await app_conn.execute("CREATE SCHEMA IF NOT EXISTS agora")
        await app_conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    finally:
        await app_conn.close()


def _alembic_upgrade_head(app_url: str) -> str:
    from pathlib import Path

    from alembic import command as alembic_command
    from alembic import config as alembic_config

    backend = Path(__file__).resolve().parents[2] / "backend"
    if not (backend / "alembic.ini").exists():
        backend = Path.cwd()  # running from backend/
    cfg = alembic_config.Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "migrations"))
    cfg.set_main_option("sqlalchemy.url", app_url)
    alembic_command.upgrade(cfg, "head")
    return "ok"


async def _verify(app_url: str, dbos_url: str, app_db: str, dbos_db: str) -> dict:
    out: dict[str, object] = {}
    app = await asyncpg.connect(app_url.replace("postgresql+asyncpg://", "postgresql://"), timeout=15)
    try:
        out["alembic_head"] = (await app.fetchval("select version_num from alembic_version")) or None
        out["app_tables"] = await app.fetchval(
            "select count(*) from information_schema.tables where table_schema='agora'"
        )
    finally:
        await app.close()
    dbos = await asyncpg.connect(dbos_url.replace("postgresql+asyncpg://", "postgresql://"), timeout=15)
    try:
        out["dbos_tables"] = await dbos.fetchval(
            "select count(*) from information_schema.tables where table_schema='dbos'"
        )
        out["workflow_status_exists"] = bool(
            await dbos.fetchval(
                "select 1 from information_schema.tables "
                "where table_schema='dbos' and table_name='workflow_status'"
            )
        )
    finally:
        await dbos.close()
    return out


async def _drop(app_db: str, dbos_db: str) -> None:
    conn = await asyncpg.connect(PG, timeout=15)
    try:
        for name in (app_db, dbos_db):
            await conn.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname=$1 AND pid<>pg_backend_pid()",
                name,
            )
        await asyncio.sleep(0.2)
        for name in (app_db, dbos_db):
            await conn.execute(f'DROP DATABASE IF EXISTS "{name}"')
    finally:
        await conn.close()


def main() -> int:
    from dbos import DBOS

    t0 = time.time()
    app_url, dbos_url = _dev_urls()
    suffix = "t" + uuid.uuid4().hex[:10]
    app_db, dbos_db = f"agora_test_app_{suffix}", f"agora_test_dbos_{suffix}"
    app_url = app_url.rsplit("/", 1)[0] + "/" + app_db
    dbos_url = dbos_url.rsplit("/", 1)[0] + "/" + dbos_db

    print(f"scratch pair: app={app_db} dbos={dbos_db}")
    rc = 0
    try:
        asyncio.run(_create(app_url, dbos_url, app_db, dbos_db))
        print(f"  [ok] created + agora schema + vector ext ({time.time() - t0:.1f}s)")

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            f_dbos = ex.submit(DBOS.migrate, dbos_url)
            f_app = ex.submit(_alembic_upgrade_head, app_url)
            f_dbos.result(timeout=120)
            f_app.result(timeout=300)
        print(f"  [ok] migrated dbos + alembic to head ({time.time() - t0:.1f}s)")

        v = asyncio.run(_verify(app_url, dbos_url, app_db, dbos_db))
        print(f"  [ok] verify: {v}")
        ok = (
            v.get("workflow_status_exists") is True
            and v.get("app_tables", 0) > 20
            and v.get("dbos_tables", 0) >= 1
            and v.get("alembic_head") is not None
        )
        rc = 0 if ok else 2
        print(
            f"  [{'OK' if ok else 'CHECK'}] standalone scratch-DB mechanism "
            f"{'WORKS' if ok else 'needs attention'}"
        )
        print(f"  total setup time: {time.time() - t0:.1f}s")
    finally:
        asyncio.run(_drop(app_db, dbos_db))
        left = asyncio.run(_leftover())
        print(f"  [ok] teardown: dropped both; leftover scratch DBs = {left}")
        if left:
            rc = 3
    return rc


async def _leftover() -> int:
    conn = await asyncpg.connect(PG, timeout=15)
    try:
        return await conn.fetchval("select count(*) from pg_database where datname like 'agora_test_%'")
    finally:
        await conn.close()


if __name__ == "__main__":
    sys.exit(main())
