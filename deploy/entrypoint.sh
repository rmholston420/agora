#!/usr/bin/env bash
# Agora packaged container entrypoint (spec §20.3: "Healthchecks and startup
# scripts wait for actual readiness, not arbitrary sleeps").
#
# Steps:
#   1. Wait for PostgreSQL (both agora + agora_dbos) to actually accept SQL.
#   2. Apply migrations to head (Alembic). DBOS creates its own system tables
#      on first worker launch; migrations manage only the application schema.
#   3. exec the given command (API or worker) so signals reach it directly.
set -euo pipefail

# Readiness: probe both databases with a real query, bounded retries.
wait_for_db() {
  local attempts=60
  for i in $(seq 1 "$attempts"); do
    if python - <<'PY'
import asyncio, os
import asyncpg

async def main() -> bool:
    base = os.environ.get("AGORA_DATABASE_URL", "").replace("postgresql+asyncpg://", "postgresql://")
    dbos = os.environ.get("DBOS_SYSTEM_DATABASE_URL", "")
    if not base or not dbos:
        return False
    try:
        # Probe the app DSN with a real query...
        conn = await asyncpg.connect(base, timeout=5)
        try:
            await conn.fetchval("SELECT 1")
        finally:
            await conn.close()
        # ...and the DBOS DSN itself (existence in pg_database is not
        # connectivity — wrong credentials must fail readiness, not hide).
        conn = await asyncpg.connect(dbos, timeout=5)
        try:
            await conn.fetchval("SELECT 1")
        finally:
            await conn.close()
        return True
    except Exception:
        return False

raise SystemExit(0 if asyncio.run(main()) else 1)
PY
    then
      echo "entrypoint: postgres ready (agora + agora_dbos reachable)"
      return 0
    fi
    sleep 1
  done
  echo "entrypoint: postgres not ready after ${attempts}s" >&2
  return 1
}

# Migrations: BOTH containers are idempotent Alembic upgrades (converge to
# head), but a FRESH database would race — two concurrent DDL transactions
# corrupt each other. Serialize with a Postgres advisory lock held for the
# whole upgrade: the first container migrates, the second blocks, re-reads
# the (now-head) stamp as a no-op, and proceeds.
if [[ "${AGORA_SKIP_MIGRATE:-0}" != "1" ]]; then
  wait_for_db
  echo "entrypoint: applying migrations to head (advisory-locked)"
  python - <<'PY'
import asyncio
import os
import subprocess
import sys

import asyncpg

LOCK_KEY = 8400084  # migrate advisory lock (stable across containers)

async def main() -> int:
    url = os.environ["AGORA_DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(url, timeout=10)
    try:
        await conn.fetchval("SELECT pg_advisory_lock($1)", LOCK_KEY)
        try:
            proc = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd="/app")
            return proc.returncode
        finally:
            await conn.fetchval("SELECT pg_advisory_unlock($1)", LOCK_KEY)
    finally:
        await conn.close()

raise SystemExit(asyncio.run(main()))
PY
fi

echo "entrypoint: exec $*"
exec "$@"
