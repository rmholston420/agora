"""Regression pins: the fail-closed DB-target guard (INCIDENT 2026-12-02).

The 2026-12-02 attempt-6 invalidation: a leaked ``.env.local`` (packaged
benchmark DB URLs) in the agent shell let the full integration suite run
against the packaged DB; its global ``test_isolation`` sweep stopped the
live benchmark arms. The guard must abort any session whose DB targets name
a non-loopback instance, BEFORE anything connects.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

_tests_dir = Path(__file__).resolve().parents[1]
if str(_tests_dir) not in sys.path:
    sys.path.insert(0, str(_tests_dir))

_db_target_guard = importlib.import_module("_db_target_guard")


def _check(env: dict[str, str]) -> tuple[bool, list[str]]:
    return _db_target_guard.check_db_targets(env)


def test_empty_env_is_ok() -> None:
    ok, reasons = _check({})
    assert ok
    assert reasons == []


def test_unset_urls_default_to_loopback_ok() -> None:
    # Unset var -> the settings default (127.0.0.1:5435) applies: ok.
    ok, reasons = _check({"OTHER_VAR": "x"})
    assert ok and reasons == []


def test_loopback_targets_ok() -> None:
    env = {
        "AGORA_DATABASE_URL": "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora",
        "DBOS_SYSTEM_DATABASE_URL": "postgresql://agora:***@127.0.0.1:5435/agora_dbos",
    }
    ok, reasons = _check(env)
    assert ok and reasons == []


def test_localhost_and_ipv6_loopback_ok() -> None:
    env = {
        "AGORA_DATABASE_URL": "postgresql+asyncpg://agora:agora@localhost:5435/agora",
        "DBOS_SYSTEM_DATABASE_URL": "postgresql://agora:***@[::1]:5435/agora_dbos",
    }
    ok, reasons = _check(env)
    assert ok and reasons == []


def test_unix_socket_hostless_ok() -> None:
    env = {"AGORA_DATABASE_URL": "postgresql+asyncpg://agora:agora@/var/run/postgresql/agora"}
    ok, reasons = _check(env)
    assert ok and reasons == []


def test_non_postgres_scheme_ok() -> None:
    # sqlite (or any local-file scheme) cannot reach a remote stack.
    env = {"AGORA_DATABASE_URL": "sqlite+aiosqlite:///./test.db"}
    ok, reasons = _check(env)
    assert ok and reasons == []


def test_packaged_benchmark_db_denied() -> None:
    # The exact 2026-12-02 leak: the packaged benchmark instance.
    env = {
        "AGORA_DATABASE_URL": "postgresql+asyncpg://agora:IUi@172.25.0.3:5432/agora",
        "DBOS_SYSTEM_DATABASE_URL": "postgresql://agora:***@172.25.0.3:5432/agora_dbos",
    }
    ok, reasons = _check(env)
    assert not ok
    assert len(reasons) == 2
    assert all("172.25.0.3" in r for r in reasons)


def test_any_non_loopback_denied() -> None:
    for host in ("postgres", "db.internal", "host.docker.internal", "0.0.0.0", "10.0.0.5"):
        env = {"AGORA_DATABASE_URL": f"postgresql+asyncpg://u:p@{host}:5432/agora"}
        ok, reasons = _check(env)
        assert not ok, f"{host} must be denied"
        assert host in reasons[0]


def test_dbos_var_alone_denied() -> None:
    env = {"DBOS_SYSTEM_DATABASE_URL": "postgresql://agora:***@postgres:5432/agora_dbos"}
    ok, reasons = _check(env)
    assert not ok
    assert "DBOS_SYSTEM_DATABASE_URL" in reasons[0]


def test_explicit_opt_in_allows_the_named_host() -> None:
    env = {
        "AGORA_DATABASE_URL": "postgresql+asyncpg://agora:x@ci-db:5432/agora",
        "AGORA_TEST_ALLOW_DB_HOST": "ci-db",
    }
    ok, reasons = _check(env)
    assert ok and reasons == []


def test_opt_in_is_exact_per_host() -> None:
    # Allowing ci-db must not allow another host.
    env = {
        "AGORA_DATABASE_URL": "postgresql+asyncpg://agora:x@other-db:5432/agora",
        "AGORA_TEST_ALLOW_DB_HOST": "ci-db",
    }
    ok, _ = _check(env)
    assert not ok


def test_enforce_raises_with_all_violations() -> None:
    env = {
        "AGORA_DATABASE_URL": "postgresql+asyncpg://agora:x@172.25.0.3:5432/agora",
        "DBOS_SYSTEM_DATABASE_URL": "postgresql://agora:***@172.25.0.3:5432/agora_dbos",
    }
    with pytest.raises(ValueError) as exc:
        _db_target_guard.enforce_db_targets(env)
    msg = str(exc.value)
    assert "AGORA_DATABASE_URL" in msg
    assert "DBOS_SYSTEM_DATABASE_URL" in msg


def test_enforce_noop_on_clean_env() -> None:
    _db_target_guard.enforce_db_targets(
        {"AGORA_DATABASE_URL": "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora"}
    )  # must not raise
