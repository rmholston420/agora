# SOC-6 — hierarchical budget scopes (reserve/settle primitive)

**Status:** COMPLETE (gate recorded below; merged to main)
**Branch:** `task/SOC-6-budget-scopes`
**Depends on:** SOC-1 (`a907712`), SOC-2 (`20d3853`), SOC-3 (`dda965f`),
SOC-4 (`d946ef5`), SOC-5 (`551a98c`)
**Gate:** self-verify (dev-DB integration + unit; **no :8090**, **no
migration**)
**Spec:** SOC 1.0 §9.1 (hierarchical scopes), §9.2 (locking + non-additive
settlement), §9.4 (promoted-research scopes); ADR-0061 §8 row + D3

## Context

SOC-2 (`soc1` migration) created the durable scope tables
(`resource_budget_scopes`, `reservation_allocations`) but no code ever
reserved or settled against them — the flat `BudgetLedger` (T6.3) charges the
run-level `budget_reservations` ledger only. SOC-6 adds the **scope
accounting primitive** the SOC-9 consumer cutover will switch onto:
a social physical model attempt reserves across FOUR scopes at once (§9.1) —
global-social UTC-day, room-social UTC-day, agent-social UTC-day, and the
session — and settlement is idempotent and non-additive across the nested
scopes (§9.2: "do not count the same tokens four times").

Everything is pure accounting: **no model dispatch, no migration** (the
tables already exist in `soc1`), **no consumer cutover** (SOC-9 wires the
live reserve/settle callsites). The primitive is exercised end-to-end by the
integration tests against the live dev DB with 0 model calls.

## Scope (in)

1. **`core/budget_scopes.py` (NEW, ~306 lines, pure policy — no DB, no
   clock):**
   - `SCOPE_TOKENS` / `SCOPE_ACTIVATIONS` / `SCOPE_TOOL_CALLS` /
     `SCOPE_FETCH_BYTES` — the per-scope resource names (deliberately
     different from the flat run-budget dimension names so a ceiling map and
     a run budget can never be conflated by an accidental key match).
   - `utc_day_window(now)` — the half-open UTC calendar day
     `[00:00, next 00:00)` (§9.1 windowing).
   - `BudgetScopeRef` — one scope row's identity `(type, key, window)`; the
     natural key of `resource_budget_scopes`.
   - `scope_ref(...)` / `session_scope_refs(...)` — the canonical four
     scopes an attempt in a session reserves across (agent omitted when
     `agent_id` is None — room-level exploration). `global_key` parameter
     (default `"global"`) lets a test stand up an isolated global scope.
   - `canonical_scope_key(ref)` / `order_scopes(refs)` — the §9.2
     canonical lock order (sorted `(type, key, window_start)`).
   - `scope_ceilings(scope_type, *, policy, session_budget)` — the one
     source of the §4.1 frozen-policy ceiling maps; a missing key means
     "unbounded on that scope", a `0` ceiling is a hard block. The
     §9.4 promoted-research scopes return `{}` (zero allowance — no
     minting; SOC-8 wires their launch envelopes).
   - `fits_ceilings(ceilings, quantities)` / `all_ceilings_fail(...)` —
     the §9.2 atomic-fail math (projected `spent + reserved + quantity <=
     limit` per resource per scope).
   - `settle_scope_quantity(...)` — delegates to the flat
     `core.budgets.settle_quantity` so the two ledgers cannot drift on the
     conservative repair/interrupt/uncertainty rules (§11.5).

2. **`services/budgets.py` (MODIFIED):**
   - `ScopeReserveDecision` — the reserve outcome (reserved / denials with
     the blocked canonical keys + crossed resources / the flat-ledger
     `scope:<key>` namespaced operation key).
   - `ScopeLedger.reserve(...)` — upserts each scope row in §9.2 canonical
     lock order (`_ensure_scope`: FOR UPDATE read, first-use insert inside a
     SAVEPOINT so a concurrent first-use conflict rolls back only the
     savepoint), checks ALL ceilings, then writes the `budget_reservations`
     settlement-ledger row + one `reservation_allocations` per
     scope×resource and the `reserved` projections. **Atomic all-ceilings
     fail:** any denial → no reservation row, no allocation, no projection
     write, one `budget.scope_exhausted` event. Idempotent per
     `reservation_key` (a replay returns the original decision).
   - `ScopeLedger.settle(...)` — conservative settlement (§9.1): the token
     dimension charges the actual usage when present else the reserved
     amount flagged uncertain; whole-unit dimensions settle at the reserved
     unit. **Non-additive (§9.2):** every scope charges the SAME per-
     operation actual, and the returned `actual` map records it ONCE — never
     summed across the nested scope allocations. Locks the scope rows in
     canonical order BEFORE any mutation (deadlock-safety, §9.2). No double
     release: a replayed settle is a no-op returning the recorded actual.

3. **Tests:**
   - `tests/unit/test_budget_scopes.py` (NEW, 29 tests, pure) — canonical
     key + lock order, ceiling fit (per-scope resource names, missing =
     unbounded, 0 = hard block), UTC-day window + rollover day math,
     `session_scope_refs` (four scopes; three when agent-less; `global_key`
     isolation), `scope_ceilings` per type (incl. promoted-research `{}`),
     `settle_scope_quantity` delegation (actual / interrupted-uncertain).
   - `tests/integration/test_budget_scopes_soc6.py` (NEW, 10 tests, dev DB,
     0 model calls) — (a) four-scope reserve + settle with real usage
     (75 tokens charge the actual on every scope, activations at the
     reserved unit) + replay no-op; (b) interrupted settle is conservative
     + uncertain (reserved charged, `uncertain` flagged on reservation +
     allocation); (c) **atomic all-ceilings-fail** (10^9 tokens denies all
     four, writes NO reservation/allocation, projections untouched, one
     `budget.scope_exhausted`); (d) **partial fail** names ONLY the crossed
     scope; (e) **midnight rollover** (a 23:00 reservation settles after
     midnight on the ORIGINAL day's rows; a post-midnight attempt reserves
     the fresh next-day rows; two distinct day rows coexist); (f)
     **first-use concurrent insert** (two overlapping transactions → one row
     per scope, both reservations on the shared projections, no
     duplicate-key error); (g) reserve replay is a no-op (no double
     projection); (h) locked/current availability serializes within a
     transaction (30k + 25k denied against the 50k session ceiling; 30k +
     20k exact-limit allowed); (i) §9.4 promoted-research scopes carry zero
     allowance (no minting rows); (j) the window math is calendar-UTC
     (midnight boundary, not rolling).

## Scope (out)

- **Consumer cutover** (SOC-9): the live reserve/settle callsites in the
  social dispatch path. SOC-6 ships the primitive; nothing calls it in
  production yet.
- Promoted-research **launch envelopes** (SOC-8): the §9.4
  `global_promoted_research` / `room_promoted_research` rows exist as scope
  types with zero allowance; the authorization/launch bridge that reserves
  against them is SOC-8.
- The mode stays `mode_not_enabled` until SOC-G2 (SOC-6 is pure accounting —
  no mode gate applies to it at all; it is mode-agnostic).

## Acceptance

- **Midnight rollover:** a reservation made at 23:00 UTC day N settles after
  midnight on day N+1's clock but charges day N's scope rows (its
  reservation day); a new attempt after midnight reserves the fresh day-N+1
  rows; day N's settled rows are untouched by the new attempt.
- **First-use concurrent insert:** two transactions that first-use the same
  scope at the same time produce exactly ONE scope row per
  `(type, key, window)` and both reservations land on the shared
  projections — no duplicate-key error, no lost reservation.
- **Atomic all-ceilings-fail:** a quantity that exceeds EVERY scope's
  ceiling is denied naming all four scopes, writes NO reservation row and NO
  allocation, leaves every projection at zero, and emits exactly one
  `budget.scope_exhausted`.
- **Non-additive settlement (§9.2):** a settle returns the per-operation
  actual ONCE (75 tokens → `{tokens: 75.0}`, not 300.0) while every scope
  row's `spent` advances by the same per-operation amount.
- The flat `BudgetLedger` (T6.3) is UNCHANGED — the scope primitive is
  additive (`scope:` namespaced operation keys), so the two ledgers never
  collide on `logical_operation`.

## GATE

- **ruff (canonical, backend/):** `uv run ruff check` → All checks passed;
  `uv run ruff format --check` → already formatted (touched files).
- **mypy (canonical, backend/):** `uv run mypy` → Success: no issues in
  **102** source files (101 + the new `core/budget_scopes.py`).
- **Full canonical suite (dev DB 127.0.0.1:5435, `soc1`):** `uv run pytest`
  → **2254 passed / 18 deselected** in ~167s (baseline 2215 + 29
  `test_budget_scopes.py` + 10 `test_budget_scopes_soc6.py`). No
  regressions.
- **SOC-6 unit gate** (`tests/unit/test_budget_scopes.py`): 29/29 — pure
  policy layer (lock order, ceiling fit, rollover, scope derivation,
  settlement delegation).
- **SOC-6 integration gate** (`tests/integration/test_budget_scopes_soc6.py`):
  10/10 against the live dev DB with **0 model calls** — the three §8
  acceptance cases (midnight rollover, first-use concurrent insert, atomic
  all-ceilings-fail) + partial fail, non-additive settlement, idempotency,
  availability serialization, §9.4 zero allowance.
- **Regression:** `tests/integration/test_budgets_t63.py` (flat T6.3
  ledger) green in the same run — the `scope:` namespacing keeps the two
  ledgers disjoint.

Verdict: **PASS** — the §9.1/§9.2 hierarchical scope reserve/settle
primitive (pure policy + `ScopeLedger` DB primitive) verified on the dev DB
without :8090 and without a migration. Consumer cutover is SOC-9; promoted-
research launch envelopes are SOC-8.
