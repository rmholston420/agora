"""Fail-closed guard: the test session's DB targets must be loopback.

INCIDENT 2026-12-02 (attempt-6 r7 invalidation): launching the benchmark
round sourced ``.env.local`` into the persistent agent shell, leaking
``AGORA_DATABASE_URL`` / ``DBOS_SYSTEM_DATABASE_URL`` pointing at the
**packaged** benchmark DB (172.25.0.3:5432). The full integration suite run
in that shell silently used the packaged DB — its autouse ``test_isolation``
teardown is a *global* sweep of every active run in a running/stepping room
(design for the disposable dev DB), so it swept the live benchmark arms.
The pre-existing hermetic scratch mechanism made it worse: its maint DSN is
hardcoded to 127.0.0.1:5435, so with a non-loopback session URL the scratch
setup failed and **fell back** to the leaked target instead of aborting.

This guard closes that class of failure at the earliest possible point —
before ANY test hook (scratch setup, snapshot, drain, or test body) can
connect anywhere: if ``AGORA_DATABASE_URL`` or ``DBOS_SYSTEM_DATABASE_URL``
is set in the session environment and names a **non-loopback** host, the
session is aborted with a hard, unambiguous error. Loopback (127.0.0.1 /
::1 / localhost), host-less (unix-socket) and non-postgres (e.g. sqlite)
targets are permitted — they cannot reach a remote stack.

Explicit opt-in for a deliberate non-loopback target (CI with its own
throwaway Postgres): ``AGORA_TEST_ALLOW_DB_HOST=host,host,...``. Setting it
is a conscious per-run decision; it is never set in the dev/bench env.

Policy lives here (importable, unit-testable without pytest); the
``pytest_sessionstart`` hook in ``tests/conftest.py`` enforces it.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from urllib.parse import urlparse

#: Loopback hosts the test session may ever target.
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})

#: Env vars that steer the session's database targets.
_DB_URL_VARS = ("AGORA_DATABASE_URL", "DBOS_SYSTEM_DATABASE_URL")

#: Explicit operator opt-in: comma-separated hosts allowed despite not being
#: loopback. Checked exactly (case-insensitive); no wildcards.
_ALLOW_HOST_VAR = "AGORA_TEST_ALLOW_DB_HOST"


def _allowed_hosts(env: Mapping[str, str] | None = None) -> frozenset[str]:
    env = os.environ if env is None else env
    raw = env.get(_ALLOW_HOST_VAR, "")
    return frozenset(h.strip().lower() for h in raw.split(",") if h.strip())


def check_db_targets(env: Mapping[str, str] | None = None) -> tuple[bool, list[str]]:
    """Validate the session's DB targets against the loopback policy.

    ``env`` defaults to ``os.environ`` (injected for unit tests). Returns
    ``(ok, reasons)`` — ``reasons`` is empty when ``ok``.

    Rules:
    - unset var -> ok (settings default is loopback);
    - non-postgres scheme (sqlite, etc.) -> ok (local file, no remote);
    - postgres without a host (unix socket) -> ok (local by construction);
    - postgres with a loopback host -> ok;
    - postgres with any other host -> DENIED unless explicitly allowed via
      ``AGORA_TEST_ALLOW_DB_HOST``.
    """
    env = os.environ if env is None else env
    allowed = _allowed_hosts(env)
    reasons: list[str] = []
    for var in _DB_URL_VARS:
        url = env.get(var)
        if not url:
            continue
        parsed = urlparse(url)
        scheme = (parsed.scheme or "").lower()
        if not scheme.startswith("postgres"):
            continue  # sqlite etc.: local file, cannot hit a remote stack
        host = parsed.hostname
        if host is None:
            continue  # unix-socket / host-less: local by construction
        host_l = host.lower()
        if host_l in _LOOPBACK_HOSTS:
            continue
        if host_l in allowed:
            continue
        port = parsed.port or 5432
        reasons.append(
            f"{var} targets {host}:{port} — the test session may only target a "
            "loopback database (127.0.0.1/::1/localhost). This is the "
            "2026-12-02 contamination guard: a mis-pointed suite must never "
            "sweep a live stack. Fix: unset the leaked env var (the dev DB is "
            f"127.0.0.1:5435), or deliberately set {_ALLOW_HOST_VAR}={host} "
            "if this session genuinely owns that instance."
        )
    return (not reasons), reasons


def enforce_db_targets(env: Mapping[str, str] | None = None) -> None:
    """Raise ``ValueError`` joining all violations (empty env = no raise)."""
    ok, reasons = check_db_targets(env)
    if not ok:
        raise ValueError(" | ".join(reasons))
