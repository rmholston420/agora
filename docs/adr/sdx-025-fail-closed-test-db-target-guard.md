# ADR-SDX-025 — fail-closed DB-target guard for the test session

**Status:** Accepted
**Date:** 2026-12-02
**Applies to:** `tests/conftest.py` (session start), `tests/_db_target_guard.py` (policy)

## Context

INCIDENT 2026-12-02 invalidated the §23.1 attempt-6 r7 round (see STATUS
incident row): the agent shell had `AGORA_DATABASE_URL` /
`DBOS_SYSTEM_DATABASE_URL` pointing at the **packaged benchmark DB**
(172.25.0.3:5432, leaked from sourcing `.env.local` to launch the round),
and the full integration suite run in that shell silently used the packaged
DB. The suite's autouse `test_isolation` teardown (4 files: t46/t47/t63/
phase_exit) is a **global sweep** — `UPDATE runs SET state='failed',
stop_reason='test_isolation'` for every active run in a running/stepping
room — designed for the disposable dev DB; against the benchmark DB it
swept the live arms (solo 17:07, panel 17:34–41, full 17:45).

Three existing layers each failed to catch it:

1. **The offline guard** (`offline_guard`, T0.6) designates only
   127.0.0.1:5435 — but it patches `socket.create_connection`, which
   asyncpg does not use (it opens TCP via its own path), so the packaged
   connection was never intercepted.
2. **The hermetic scratch DB** (`_scratch_db`, 2026-12-02, `a192756`)
   creates a per-session scratch pair on the dev instance — but its
   maintenance DSN is hardcoded to `127.0.0.1:5435` while the scratch URL
   is *derived* from `AGORA_DATABASE_URL`. With a non-loopback session URL,
   scratch setup failed and the module **fell back silently** to the leaked
   target (the 12 orphaned `agora_test_*` pairs on the dev instance are the
   wreckage of those failed setups).
3. **The `test_isolation` sweep** itself is unscoped by construction
   (it must see every `running` activation for the reconcile scan to be
   hermetic) — safe only when the suite's DB is a throwaway.

## Decision

A fail-closed **DB-target guard** at `pytest_sessionstart`, before *any*
hook (scratch setup, snapshot, drain, or test body) can connect anywhere:

- Policy in `tests/_db_target_guard.py` (importable, unit-tested): inspect
  `AGORA_DATABASE_URL` + `DBOS_SYSTEM_DATABASE_URL`; **deny any
  non-loopback postgres host** (loopback set: 127.0.0.1 / ::1 /
  localhost). Unset vars pass (settings default is loopback); non-postgres
  schemes (sqlite) and host-less (unix-socket) URLs pass — they cannot
  reach a remote stack.
- Violation → `raise` at session start: the session **aborts** with a
  hard, actionable error (names the var, the host:port, the fix, and the
  opt-in). No silent fallback, no per-test skip — the leak is fatal before
  the first connection.
- Explicit opt-in `AGORA_TEST_ALLOW_DB_HOST=host,...` (exact, per-host,
  no wildcards) for a deliberate non-loopback target (e.g. CI's own
  throwaway Postgres). Never set in the dev/bench env; using it is a
  conscious per-run decision.
- 13 unit pins (`tests/unit/test_db_target_guard.py`), including the exact
  packaged-DB leak shape, plus an end-to-end proof: a session started with
  the leaked URLs aborts at sessionstart; a clean session proceeds.

## Consequences

- This class of accident (mis-pointed suite → global sweep on a live
  stack) is now structurally impossible from the standard suite entry
  point, regardless of what env the launching shell carries.
- The guard does NOT make the `test_isolation` sweep safe for live DBs —
  it makes the suite unable to *be* pointed at them. Scoping the sweep to
  test-owned rooms remains a queued structural follow-up (it changes
  hermeticity semantics of the reconcile scan; separate decision).
- `_scratch_db`'s silent fallback is now behind the guard (a non-loopback
  target can no longer reach the fallback path), but its own
  fail-loud-on-error behavior is a separate (smaller) improvement.
- Suite wall time: one URL parse at session start — negligible.

## Regression pins

`tests/unit/test_db_target_guard.py` (13): empty/unset ok; loopback
(127.0.0.1/localhost/::1) ok; unix-socket ok; sqlite ok; packaged
172.25.0.3 denied (both vars, both reasons); arbitrary non-loopback
denied (postgres/0.0.0.0/host.docker.internal/private IPs); DBOS-var-alone
denied; opt-in allows only the exact named host; `enforce` raises with all
violations and is a no-op on clean env. E2E (manual, recorded in GATE):
leaked-URL session aborts with the actionable message; clean session runs
13/13.
