"""Maintenance backup & restore (spec §19.5, T8.2).

Back up BOTH the application database and the DBOS system database under a
coordinated maintenance pause with no in-flight effects, and record the
code revision, DBOS workflow versions, Alembic migration head, and nonsecret
configuration in a manifest. Restore reproduces both databases from a backup
set; the restore *test* (§19.5: "Restore tests verify domain state and
workflow compatibility") restores into scratch databases and verifies counts
and version compatibility against the live source.

Destructive cleanup (restoring OVER a live database) requires an explicit
operator flag (`require_explicit=True` / `--i-understand-this-is-destructive`);
§19.5: "Destructive cleanup requires explicit operator action."

CLI (operator, host-side — needs psql/pg_dump and the DB credentials):

    uv run python -m agora.ops.backup --out <dir>
        [--app-url ...] [--dbos-url ...] [--require-pause]
    uv run python -m agora.ops.restore --backup <dir>
        --to-app-url ... --to-dbos-url ... --i-understand-this-is-destructive
    uv run python -m agora.ops.restore --backup <dir> --test-into-scratch
        --app-url ... --dbos-url ...

URLs default to the AGORA_DATABASE_URL / DBOS_SYSTEM_DATABASE_URL session env.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import cast
from urllib.parse import urlparse

# --- §19.5 "no in-flight effects" -------------------------------------------
# "In-flight" means work MID-EFFECT — a concurrent writer that could commit
# between the two separate pg_dump passes (app DB vs dbos DB) and desync them.
# That is the concurrent-writer set: an activation running a model call/effect,
# an outbox lease mid-dispatch, a wake mid-processing, a DBOS workflow mid-step.
# These FAIL CLOSED (a backup taken over them would be inconsistent).
#
# The DURABLE BACKLOG is a different class and is NOT in-flight: queued
# activations, pending outbox, pending wakes, active runs and running rooms are
# pending *intent* that the dump captures and DBOS/the outbox redeliver after
# restore. A healthy system always carries a backlog, so it must still be
# backable up — we REPORT it in the manifest (operator awareness) but do not
# block on it. Every entry is (label, sql), run read-only against its database.
APP_IN_FLIGHT_SQL: tuple[tuple[str, str], ...] = (
    ("activations_running", "SELECT count(*) FROM agora.activations WHERE state = 'running'"),
    ("outbox_leased", "SELECT count(*) FROM agora.outbox WHERE state = 'leased'"),
    ("wakes_claimed", "SELECT count(*) FROM agora.wake_items WHERE state = 'claimed'"),
)
DBOS_IN_FLIGHT_SQL: tuple[tuple[str, str], ...] = (
    (
        "dbos_workflows_running",
        "SELECT count(*) FROM dbos.workflow_status WHERE status = 'RUNNING'",
    ),
)

# Durable backlog — reported in the manifest, never blocks the backup.
APP_BACKLOG_SQL: tuple[tuple[str, str], ...] = (
    ("rooms_running", "SELECT count(*) FROM agora.rooms WHERE status IN ('running', 'stepping')"),
    (
        "runs_active",
        "SELECT count(*) FROM agora.runs WHERE state IN ('active', 'awaiting_operator')",
    ),
    ("activations_queued", "SELECT count(*) FROM agora.activations WHERE state = 'queued'"),
    ("outbox_pending", "SELECT count(*) FROM agora.outbox WHERE state = 'pending'"),
    ("wakes_pending", "SELECT count(*) FROM agora.wake_items WHERE state = 'pending'"),
)
DBOS_BACKLOG_SQL: tuple[tuple[str, str], ...] = (
    (
        "dbos_workflows_queued",
        "SELECT count(*) FROM dbos.workflow_status WHERE status IN ('PENDING', 'ENQUEUED')",
    ),
)

#: Settings whose names may carry secrets — never written to the manifest.
_SECRET_MARKERS = ("TOKEN", "KEY", "PASSWORD", "SECRET")


class BackupError(RuntimeError):
    """A backup/restore precondition or step failed (fail-closed)."""


@dataclass
class BackupResult:
    out_dir: str
    manifest_path: str
    in_flight: dict[str, int]
    backlog: dict[str, int]
    code_revision: str
    alembic_head: str
    dbos_workflow_versions: list[dict[str, object]]
    table_counts: dict[str, int]
    app_dump: str
    dbos_dump: str


@dataclass
class RestoreResult:
    backup_dir: str
    target_app_url: str
    target_dbos_url: str
    verification: dict[str, object]
    scratch_app_db: str = ""
    scratch_dbos_db: str = ""


def _plain_url(url: str) -> str:
    """Strip the SQLAlchemy driver suffix for psql/pg_dump."""
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _db_of(url: str) -> str:
    return (urlparse(url).path or "/agora").lstrip("/") or "agora"


def _is_secret_name(name: str) -> bool:
    upper = name.upper()
    return any(marker in upper for marker in _SECRET_MARKERS)


async def _counts_sync(url: str, queries: tuple[tuple[str, str], ...]) -> dict[str, int]:
    import asyncpg

    dsn = _plain_url(url)
    conn = await asyncpg.connect(dsn, timeout=10)
    try:
        out: dict[str, int] = {}
        for label, sql in queries:
            out[label] = int(await conn.fetchval(sql))
        return out
    finally:
        await conn.close()


async def _in_flight(app_url: str, dbos_url: str) -> dict[str, int]:
    """The concurrent-writer (mid-effect) set — must be ZERO to back up."""
    return {
        **await _counts_sync(app_url, APP_IN_FLIGHT_SQL),
        **await _counts_sync(dbos_url, DBOS_IN_FLIGHT_SQL),
    }


async def _backlog(app_url: str, dbos_url: str) -> dict[str, int]:
    """The durable pending-intent set — reported, never blocks."""
    return {
        **await _counts_sync(app_url, APP_BACKLOG_SQL),
        **await _counts_sync(dbos_url, DBOS_BACKLOG_SQL),
    }


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if proc.returncode != 0:
        raise BackupError(f"{' '.join(cmd[:3])}... failed: {proc.stderr.strip()[:500]}")


#: Restore is cross-version (host pg_restore may be newer than the server). A
#: newer pg_restore emits a prelude SET for params the older server lacks
#: (PG18 `transaction_timeout` onto a PG16 server) — that ERROR is harmless and
#: does not affect data. Any OTHER error is real and must fail the restore.
_PRELUDE_PARAM_RE = re.compile(r"unrecognized configuration parameter")


def _restore_dump(dump: Path, target_url: str) -> None:
    proc = subprocess.run(
        [
            "pg_restore",
            "--dbname",
            _plain_url(target_url),
            "--clean",
            "--if-exists",
            "--no-owner",
            "--no-privileges",
            str(dump),
        ],
        capture_output=True,
        text=True,
        timeout=3600,
    )
    if proc.returncode == 0:
        return
    # No --exit-on-error: classify the failure. Tolerate ONLY the known
    # forward-incompatible prelude param; surface everything else. Real
    # correctness is re-asserted by _verify_restore (table counts + alembic
    # head + workflow versions), not the pg_restore exit code.
    stderr = proc.stderr.strip()
    error_lines = [line for line in stderr.splitlines() if "ERROR" in line or "FATAL" in line]
    if error_lines and all(_PRELUDE_PARAM_RE.search(line) for line in error_lines):
        return
    raise BackupError(f"pg_restore {dump.name} failed: {stderr[:500]}")


def _dump_database(url: str, dest: Path) -> None:
    _run(["pg_dump", "--format=custom", "--no-owner", "--no-privileges", _plain_url(url), "-f", str(dest)])


#: §6.2 global state singleton id (system_state.id).
SYSTEM_STATE_ID = "00000000-0000-7000-8000-000000000000"


async def _set_hold(app_url: str, hold: bool) -> bool:
    """Set/clear the global scheduling hold. Returns True if applied.

    A freshly-CREATED target database (scratch restore) has no app schema yet,
    so the hold table is absent — there is no concurrent work to hold anyway.
    """
    import asyncpg

    conn = await asyncpg.connect(_plain_url(app_url), timeout=10)
    try:
        try:
            await conn.execute(
                "UPDATE agora.system_state SET scheduling_hold = $1 WHERE id = $2",
                hold,
                SYSTEM_STATE_ID,
            )
        except asyncpg.exceptions.UndefinedTableError:
            return False
        return True
    finally:
        await conn.close()


def _git_rev(repo_root: Path) -> str:
    for root in (repo_root, *repo_root.parents):
        if (root / ".git").exists():
            try:
                out = subprocess.run(
                    ["git", "-C", str(root), "rev-parse", "HEAD"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if out.returncode == 0:
                    return out.stdout.strip()
            except OSError:
                return "unknown"
    return "unknown"


async def _alembic_head(app_url: str) -> str:
    """Source migration head (script dir) + live DB cross-check (asyncpg)."""
    from alembic import config as alembic_config
    from alembic import script as alembic_script

    import agora

    # Locate the backend root (where alembic.ini + migrations/ live) by
    # walking up from the package: src/agora -> src -> backend.
    backend_root = None
    for candidate in (Path(agora.__file__).resolve().parent, *Path(agora.__file__).resolve().parents):
        if (candidate / "alembic.ini").is_file():
            backend_root = candidate
            break
    if backend_root is None or not (backend_root / "migrations").is_dir():
        raise BackupError("cannot locate alembic script directory (migrations/)")
    cfg = alembic_config.Config()
    cfg.set_main_option("script_location", str(backend_root / "migrations"))
    head = await asyncio.to_thread(alembic_script.ScriptDirectory.from_config(cfg).get_current_head)
    live = await _live_alembic_version(app_url)
    if live and head and live != [head]:
        raise BackupError(f"alembic head mismatch: source={head} live={live}")
    return head or "unknown"


async def _live_alembic_version(app_url: str) -> list[str]:
    import asyncpg

    conn = await asyncpg.connect(_plain_url(app_url), timeout=10)
    try:
        rows = await conn.fetch("SELECT version_num FROM alembic_version")
        return sorted(str(r["version_num"]) for r in rows)
    finally:
        await conn.close()


async def _dbos_versions(dbos_url: str) -> list[dict[str, object]]:
    import asyncpg

    conn = await asyncpg.connect(_plain_url(dbos_url), timeout=10)
    try:
        rows = await conn.fetch(
            "SELECT version_id, version_name FROM dbos.application_versions ORDER BY version_timestamp"
        )
        return [{"version_id": r["version_id"], "version_name": r["version_name"]} for r in rows]
    finally:
        await conn.close()


def _nonsecret_config() -> dict[str, str]:
    """Nonsecret AGORA_/DBOS_ configuration from the environment (§19.5)."""
    out: dict[str, str] = {}
    for name, value in os.environ.items():
        if not name.startswith(("AGORA_", "DBOS_")):
            continue
        if _is_secret_name(name):
            continue
        out[name] = value
    return dict(sorted(out.items()))


async def _app_table_counts(app_url: str) -> dict[str, int]:
    import asyncpg

    conn = await asyncpg.connect(_plain_url(app_url), timeout=10)
    try:
        rows = await conn.fetch(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname='agora' AND c.relkind='r' ORDER BY 1"
        )
        out: dict[str, int] = {}
        for r in rows:
            out[r["relname"]] = int(await conn.fetchval(f'SELECT count(*) FROM agora."{r["relname"]}"'))
        return out
    finally:
        await conn.close()


async def _dbos_table_counts(dbos_url: str) -> dict[str, int]:
    import asyncpg

    conn = await asyncpg.connect(_plain_url(dbos_url), timeout=10)
    try:
        rows = await conn.fetch(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.nspname='dbos' "
            "AND n.oid=c.relnamespace WHERE c.relkind='r' ORDER BY 1"
        )
        out: dict[str, int] = {}
        for r in rows:
            out[r["relname"]] = int(await conn.fetchval(f'SELECT count(*) FROM dbos."{r["relname"]}"'))
        return out
    finally:
        await conn.close()


async def perform_backup(
    app_url: str,
    dbos_url: str,
    out_dir: str | Path,
    *,
    repo_root: str | Path | None = None,
) -> BackupResult:
    """§19.5: coordinated maintenance pause -> in-flight check -> dumps -> manifest."""
    out = Path(out_dir).expanduser().resolve()
    if out.exists() and any(out.iterdir()):
        raise BackupError(f"backup out dir is not empty (refusing to mix sets): {out}")
    out.mkdir(parents=True, exist_ok=True)

    # 1) Coordinated maintenance pause: global scheduling hold.
    await _set_hold(app_url, True)
    try:
        # 2) No concurrent-writer (mid-effect) work in flight — FAIL CLOSED (§19.5).
        in_flight = await _in_flight(app_url, dbos_url)
        if any(v > 0 for v in in_flight.values()):
            raise BackupError(f"backup refused: in-flight effects present: {in_flight}")
        # 3) Durable backlog — captured in the dump, reported for awareness.
        backlog = await _backlog(app_url, dbos_url)
        # 4) Dumps (custom format: schema-qualified, restore into existing DBs).
        app_dump = out / "agora_app.dump"
        dbos_dump = out / "agora_dbos.dump"
        await asyncio.to_thread(_dump_database, app_url, app_dump)
        await asyncio.to_thread(_dump_database, dbos_url, dbos_dump)
        # 5) Manifest: code revision, workflow versions, migrations, nonsecret config.
        revision = _git_rev(Path(repo_root or Path.cwd()).resolve())
        alembic_head = await _alembic_head(app_url)
        versions = await _dbos_versions(dbos_url)
        app_tables = await _app_table_counts(app_url)
        dbos_tables = await _dbos_table_counts(dbos_url)
        manifest: dict[str, object] = {
            "format": "agora-backup/1",
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "code_revision": revision,
            "alembic_head": alembic_head,
            "dbos_workflow_versions": versions,
            "nonsecret_config": _nonsecret_config(),
            "in_flight_at_backup": in_flight,
            "durable_backlog_at_backup": backlog,
            "app_tables": app_tables,
            "dbos_tables": dbos_tables,
            "databases": {"app": _db_of(app_url), "dbos": _db_of(dbos_url)},
        }
        manifest_path = out / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True))
    finally:
        # Release the hold whether or not the dump succeeded.
        await _set_hold(app_url, False)

    return BackupResult(
        out_dir=str(out),
        manifest_path=str(manifest_path),
        in_flight=in_flight,
        backlog=backlog,
        code_revision=revision,
        alembic_head=alembic_head,
        dbos_workflow_versions=versions,
        table_counts={
            **{f"app.{k}": v for k, v in app_tables.items()},
            **{f"dbos.{k}": v for k, v in dbos_tables.items()},
        },
        app_dump=str(app_dump),
        dbos_dump=str(dbos_dump),
    )


async def _ensure_database(target_url: str) -> str:
    """CREATE DATABASE if absent; returns the target DB name."""
    import asyncpg

    target = _db_of(target_url)
    maint_url = _plain_url(target_url).rsplit("/", 1)[0] + "/postgres"
    conn = await asyncpg.connect(maint_url, timeout=10)
    try:
        exists = await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", target)
        if not exists:
            await conn.execute(f'CREATE DATABASE "{target}"')
    finally:
        await conn.close()
    return target


async def _verify_restore(
    target_app: str,
    target_dbos: str,
    manifest: dict[str, object],
) -> dict[str, object]:
    """§19.5: verify domain state (table counts) and workflow compatibility."""
    problems: list[str] = []
    app_counts = await _app_table_counts(target_app)
    app_tables = cast(dict[str, int], manifest["app_tables"])
    for table, expected in app_tables.items():
        if app_counts.get(table) != expected:
            problems.append(f"app table {table}: expected {expected}, got {app_counts.get(table)}")
    dbos_counts = await _dbos_table_counts(target_dbos)
    dbos_tables = cast(dict[str, int], manifest["dbos_tables"])
    for table, expected in dbos_tables.items():
        if dbos_counts.get(table) != expected:
            problems.append(f"dbos table {table}: expected {expected}, got {dbos_counts.get(table)}")
    # Workflow compatibility: the restored DBOS set must contain every workflow
    # version the backup recorded (recovery needs its executor versions).
    restored_versions = await _dbos_versions(target_dbos)
    backup_versions = {
        v["version_id"] for v in cast(list[dict[str, object]], manifest["dbos_workflow_versions"])
    }
    restored_ids = {v["version_id"] for v in restored_versions}
    missing = backup_versions - restored_ids
    if missing:
        problems.append(f"missing DBOS workflow versions: {sorted(cast(set[str], missing))}")
    # Migration compatibility: restored alembic version equals the backup head.
    live = await _live_alembic_version(target_app)
    if live != [manifest["alembic_head"]]:
        problems.append(
            f"alembic version mismatch after restore: expected {manifest['alembic_head']!r}, got {live}"
        )
    if problems:
        raise BackupError("restore verification failed: " + "; ".join(problems))
    return {
        "app_tables_verified": len(app_counts),
        "dbos_tables_verified": len(dbos_counts),
        "workflow_versions_restored": len(restored_versions),
        "alembic_version": live[0] if live else None,
    }


async def perform_restore(
    backup_dir: str | Path,
    target_app_url: str,
    target_dbos_url: str,
    *,
    require_explicit: bool = True,
) -> RestoreResult:
    """Restore both databases from a backup set into the target URLs.

    `require_explicit=True` (default) makes this destructive-over-live an
    operator-acknowledged action (§19.5); pass False only for the scratch
    restore *test*, which targets purpose-built scratch databases.
    """
    backup = Path(backup_dir).expanduser().resolve()
    manifest_path = backup / "manifest.json"
    if not manifest_path.is_file():
        raise BackupError(f"not a backup set (no manifest.json): {backup}")
    manifest = json.loads(manifest_path.read_text())
    app_dump = backup / "agora_app.dump"
    dbos_dump = backup / "agora_dbos.dump"
    for f in (app_dump, dbos_dump):
        if not f.is_file():
            raise BackupError(f"backup set incomplete (missing {f.name}): {backup}")
    # Destructive over a live DB requires explicit operator action (§19.5). The
    # scratch restore *test* targets purpose-built scratch DBs and passes
    # require_explicit=False, so this gate applies only to the operator CLI path.
    if require_explicit and os.environ.get("AGORA_RESTORE_EXPLICIT") != "1":
        raise BackupError(
            "destructive restore refused: set AGORA_RESTORE_EXPLICIT=1 (explicit operator action, §19.5)"
        )
    await _ensure_database(target_app_url)
    await _ensure_database(target_dbos_url)
    await _set_hold(target_app_url, True)
    try:
        await asyncio.to_thread(_restore_dump, app_dump, target_app_url)
        await asyncio.to_thread(_restore_dump, dbos_dump, target_dbos_url)
        verification = await _verify_restore(target_app_url, target_dbos_url, manifest)
    finally:
        await _set_hold(target_app_url, False)
    return RestoreResult(
        backup_dir=str(backup),
        target_app_url=_db_of(target_app_url),
        target_dbos_url=_db_of(target_dbos_url),
        verification=verification,
    )


async def restore_test(
    app_url: str,
    dbos_url: str,
    backup_dir: str | Path,
    *,
    keep_scratch: bool = False,
) -> RestoreResult:
    """§19.5 restore test: backup set -> scratch databases -> verify.

    Non-destructive to the live databases: it creates `agora_restore_test_*`
    scratch databases, restores into them, verifies domain state + workflow
    compatibility, then drops them (unless keep_scratch).
    """
    scratch = uuid.uuid4().hex[:10]
    app_target = app_url.rsplit("/", 1)[0] + f"/agora_restore_test_{scratch}"
    dbos_target = dbos_url.rsplit("/", 1)[0] + f"/agora_dbos_restore_test_{scratch}"
    result = await perform_restore(backup_dir, app_target, dbos_target, require_explicit=False)
    result.scratch_app_db = _db_of(app_target)
    result.scratch_dbos_db = _db_of(dbos_target)
    try:
        return result
    finally:
        if not keep_scratch:
            import asyncpg

            for url in (app_target, dbos_target):
                maint = _plain_url(url).rsplit("/", 1)[0] + "/postgres"
                name = _db_of(url)
                conn = await asyncpg.connect(maint, timeout=10)
                try:
                    await conn.execute(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = $1 AND pid <> pg_backend_pid()",
                        name,
                    )
                    await conn.execute(f'DROP DATABASE IF EXISTS "{name}"')
                finally:
                    await conn.close()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _cli() -> None:
    parser = argparse.ArgumentParser(prog="agora.ops.backup", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("backup", help="back up both databases under a maintenance pause")
    pb.add_argument("--out", required=True, help="output directory for the backup set")
    pb.add_argument("--app-url", default=os.environ.get("AGORA_DATABASE_URL"))
    pb.add_argument("--dbos-url", default=os.environ.get("DBOS_SYSTEM_DATABASE_URL"))
    pb.add_argument("--repo-root", default=None)

    pr = sub.add_parser(
        "restore", help="restore a backup set (destructive over live) or test-restore into scratch"
    )
    pr.add_argument("--backup", required=True, help="backup set directory")
    pr.add_argument("--to-app-url", default=None)
    pr.add_argument("--to-dbos-url", default=None)
    pr.add_argument("--app-url", default=os.environ.get("AGORA_DATABASE_URL"))
    pr.add_argument("--dbos-url", default=os.environ.get("DBOS_SYSTEM_DATABASE_URL"))
    pr.add_argument(
        "--i-understand-this-is-destructive",
        action="store_true",
        help="acknowledge the destructive-over-live restore (§19.5)",
    )
    pr.add_argument("--test-into-scratch", action="store_true", help="non-destructive restore test")
    pr.add_argument("--keep-scratch", action="store_true")

    def _print_result(obj: BackupResult | RestoreResult) -> None:
        print(json.dumps(asdict(obj), indent=2, sort_keys=True, default=str))

    args = parser.parse_args()
    if args.cmd == "backup":
        if not args.app_url or not args.dbos_url:
            parser.error(
                "AGORA_DATABASE_URL / DBOS_SYSTEM_DATABASE_URL must be set (or --app-url/--dbos-url)"
            )
        _print_result(
            asyncio.run(perform_backup(args.app_url, args.dbos_url, args.out, repo_root=args.repo_root))
        )
        return

    if args.test_into_scratch:
        if not args.app_url or not args.dbos_url:
            parser.error("restore test needs --app-url / --dbos-url (the LIVE sources)")
        _print_result(
            asyncio.run(
                restore_test(args.app_url, args.dbos_url, args.backup, keep_scratch=args.keep_scratch)
            )
        )
        return
    target_app = args.to_app_url or args.app_url
    target_dbos = args.to_dbos_url or args.dbos_url
    if not target_app or not target_dbos:
        parser.error("restore needs --to-app-url / --to-dbos-url (or --app-url / --dbos-url)")
    if not args.i_understand_this_is_destructive:
        parser.error(
            "refused: a non-test restore overwrites the target databases; pass "
            "--i-understand-this-is-destructive (explicit operator action, §19.5)"
        )
    os.environ["AGORA_RESTORE_EXPLICIT"] = "1"
    _print_result(asyncio.run(perform_restore(args.backup, target_app, target_dbos, require_explicit=True)))


if __name__ == "__main__":
    _cli()
