# ADR-SDX-032 — session-scoped `test_isolation` sweeps (defense-in-depth for ADR-SDX-025)

**Status:** PASSED (2026-12-03; targeted 37 green incl. new regression test, ruff clean, full suite 2998/3002 with the 4 `test_worker.py` env-flake failures proven isolated — see Evidence)
**Supersedes-extends:** ADR-SDX-025 (fail-closed DB-target guard) — this is its runtime defense-in-depth
**Code revision:** on `main`, backend tests only (no production code touched)

## Problem

The integration suite's autouse `test_isolation` sweeps are **global by design**: they neutralize production *global scans* (phase-exit driver, reconcile-dead, reconcile-detached, budget scheduler) so each test sees a clean scan surface. Four files carry them:

- `test_phase_exit_t46.py::_isolate_driver_scan`
- `test_reconcile_dead_t46.py::_isolate`
- `test_reconcile_detached_t47.py::_isolate`
- `test_budgets_t63.py::_isolate`

On the normal path they run against the **hermetic scratch DB** (`_scratch_db`, fresh per session, dropped on teardown) — where every room is already test-owned, so a global sweep is harmless.

INCIDENT 2026-12-02 (attempt-6 r7 invalidation) proved the failure mode: when a session fell onto the **shared dev DB** (scratch disabled, or a leaked non-loopback URL that fell back to dev), the same global sweeps swept a **live benchmark's** active runs and idled its rooms. The attempt-6 arms were stopped mid-round and the round was invalidated.

ADR-SDX-025 (`_db_target_guard.py`, a `pytest_sessionstart` loopback check) closed the *primary* path — it aborts the session before any test connects to a non-loopback DB. But the loopback **fallback** (scratch off / scratch-setup failure → shared dev DB, which is loopback and permitted by the guard) still let a global sweep reach a live dev/benchmark run. That is the residual this ADR closes.

## Decision

Bound every `test_isolation` sweep to **rooms created after this pytest session started** (`rooms.created_at >= :t0`), via a shared helper `backend/tests/_test_isolation.py`:

- `_T0` = wall-clock captured at module import (= pytest collection start, reliably before any fixture runs and before any room the session creates).
- `TEST_ROOM_IDS_SUBQUERY` = `"SELECT id FROM rooms WHERE created_at >= :t0"` — spliced into each sweep's room filter; `t0_param()` supplies `{"t0": _T0}`.
- All four fixtures now pass the bound on every statement (runs, rooms, activations, wake_items).

**Effect by path:**
- **hermetic scratch (normal):** the scratch DB is created fresh this session, so every room already has `created_at >= _T0` → the sweep is a **no-op** relative to before. The full suite's `considered == 0` / `finalized == 1` isolation is preserved.
- **shared dev-DB fallback:** rooms created *before* the session (a live dev run or benchmark arm) are **excluded**; rooms created *during* the session (this suite's own, fresh per test) are still cleaned. A mis-pointed loopback session can no longer stop a live stack.

**Why `created_at >= session_start` and not a title allowlist:** every room the suite creates is fresh-per-session (unique-titled), and the live risk is precisely *pre-existing* rooms. A time bound is self-maintaining (no per-seeder flag, no title list to drift, no migration) and is a strict no-op on the hermetic path.

**Why this is defense-in-depth, not the primary fix:** ADR-SDX-025's loopback abort already prevents the non-loopback case. This bounds the *loopback fallback*, which is the only remaining route by which a global sweep reaches a live (dev/benchmark) room.

## Scope

- `backend/tests/_test_isolation.py` — new: `_T0`, `TEST_ROOM_IDS_SUBQUERY`, `t0_param()`.
- The four fixtures above — every sweep statement bounded to session rooms.
- `backend/tests/integration/test_test_isolation_scope.py` — new regression test (see Evidence).

Not touched: production code, the `_db_target_guard.py` loopback guard, `_scratch_db`, or any other sweep.

## Evidence

1. **Targeted (the 4 affected files + the new regression test):** 37 passed on the hermetic scratch DB — the scoping is a no-op on the normal path (all `considered == 0` / `finalized == 1` assertions still hold).
2. **Regression test** `test_test_isolation_scope.py::test_sweep_spares_pre_session_room_and_cleans_session_room` proves the bound end-to-end:
   - a room whose `created_at` is backdated (the live dev/benchmark shape) with an active run in a running room is **never touched** (run stays `active`, room stays `running`) — the attempt-6 landmine, closed;
   - a room created during the session **is** neutralized (run → `failed`/`test_isolation`, room → `idle`) — the sweep's original purpose preserved.
3. **Full backend suite:** 2998 passed / 3002; the only 4 failures are all in `test_worker.py` — a file this change does **not** touch. They are the documented cross-test DBOS/scheduler env-flake wedge-class (test_worker.py is the first-named hot spot; baseline is ~17-19 env failures/run), **not** a regression:
   - my scoping is a **strict no-op on the hermetic scratch path** — conftest creates the scratch DB once at session start and every room in it has `created_at >= _T0`, so the bounded sweep selects the *identical* row set as the old global sweep;
   - the 4 failing tests **pass in isolation** (`-k` subset → 4/4) and the **full `test_worker.py` passes in isolation** on a fresh hermetic scratch DB (7/7), confirming the failures are cross-test/env state, not the scoping.
4. **Lint:** `ruff check` + `ruff format --check` clean on all six changed/new files.

## Residual / note

- The bound is a wall-clock `created_at` comparison. A test that creates a room and then backdates it (as the regression test does) is correctly treated as pre-session — the right semantics for a "live room" simulation, and it's the only way to exercise the spare path on a fresh hermetic DB.
- The `_db_target_guard.py` loopback check remains the primary gate; this ADR's bound is the second line for the loopback-fallback path.
