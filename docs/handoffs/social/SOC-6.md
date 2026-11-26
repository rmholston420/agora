# SOC-6 handoff — hierarchical budget scopes

**Slice:** SOC-6 (SOC 1.0 §9.1/§9.2/§9.4) — scope reserve/settle primitive.
**Merged to main** on `task/SOC-6-budget-scopes` (branch commit + merge see
`git log`); gate 2254/18, ruff clean, mypy 102 files.

## What exists now (production code)

- `core/budget_scopes.py` — PURE scope policy (no DB, no clock):
  - `BudgetScopeRef` (type, key, UTC window) — the natural key of
    `resource_budget_scopes`.
  - `session_scope_refs(room_id, agent_id, session_run_id, now,
    global_key="global")` — the canonical four scopes in §9.2 order (three
    when `agent_id` is None). `global_key` is a test-isolation parameter —
    production always uses `"global"`.
  - `canonical_scope_key(ref)` = `f"{type}|{key}|{window_start iso}"` — the
    §9.2 lock-sort key; `order_scopes` sorts by it.
  - `scope_ceilings(type, *, policy, session_budget)` — the ONE source of
    the §4.1 ceiling maps. Per-scope resource names (`tokens` /
    `activations` / `tool_calls` / `fetch_bytes`) are DELIBERATELY different
    from the flat run-budget keys (`max_tokens`, …). Missing key = unbounded
    on that scope; `0` = hard block. Promoted-research scopes → `{}` (no
    minting).
  - `fits_ceilings` / `all_ceilings_fail` — projected
    `spent + reserved + qty <= limit`.
  - `settle_scope_quantity` → delegates to `core.budgets.settle_quantity`
    (the two ledgers cannot drift on conservative rules).
- `services/budgets.py` — `ScopeLedger`:
  - `reserve(session, *, room, run, reservation_key, quantities, scope_refs,
    ceilings) -> ScopeReserveDecision`. Lock order = sorted canonical keys;
    first-use insert in a SAVEPOINT; atomic all-ceilings-fail (no reservation
    row, no allocation, no projection writes, one
    `budget.scope_exhausted`); idempotent per `reservation_key`.
  - `settle(session, *, room, run, reservation_key, usage, uncertain=False)
    -> dict[str, float]`. **Non-additive (§9.2):** every scope charges the
    same per-operation actual; the returned map records it ONCE. Replayed
    settle = no-op returning the recorded actual. `scope:<key>` namespaced
    flat-ledger row keeps the two ledgers disjoint.

## What is NOT here (follow-ups)

- **SOC-9:** consumer cutover — nothing in production calls `ScopeLedger`
  yet; the social dispatch path still uses the flat `BudgetLedger`.
- **SOC-8:** §9.4 promoted-research launch envelopes (the
  `global_promoted_research` / `room_promoted_research` rows are reserved by
  the authorization/launch bridge; allowance stays zero until the operator
  configures them).
- Mode gating is SOC-3/G2 territory — SOC-6 is mode-agnostic pure
  accounting.

## Pitfalls learned (do not repeat)

1. **`pg_insert` does NOT apply Python-side column defaults** — the
   `ResourceBudgetScope.id` (ORM `default=uuid4`) must be passed explicitly
   in `.values()` or the INSERT fails.
2. **Non-windowed scopes (session) have NULL `window_start`/`window_end`** —
   SQL `=` never matches NULL; the match clause uses `IS NULL`. (The `soc1`
   unique constraint is plain `UNIQUE`, which in Postgres treats NULLs as
   distinct — a real-world concern only if a scope type ever needs BOTH
   windowed and non-windowed rows under the same `(type, key)`; today each
   scope type is either always windowed or never, so the plain unique holds.
   If that invariant is ever broken, the constraint needs `NULLS NOT
   DISTINCT` (PG 15+).)
3. **Per-test global scope isolation:** tests pass a per-test
   `global_key` (`glob-<tag>`) so they never share the machine-wide
   `global` row's accumulated projections. Production always uses
   `"global"`.
4. **Settlement is NON-ADDITIVE across nested scopes** (§9.2): the bug to
   watch for is summing the per-scope charges (75×4=300) — the actual map
   must record the per-operation amount ONCE. `ScopeLedger.settle` assigns
   (`actual[resource] = charged`), never accumulates.
5. **Rollover window math:** scope rows are stamped `[00:00, next 00:00)`
   UTC — a row's `window_start` is midnight, NOT the request time. Any
   test/helper comparing `window_start` must compare against
   `now.replace(hour=0, minute=0, second=0)`, not the request datetime.
6. **Room lock is required for event emission:** `Room.last_seq` advances on
   every `budget.scope_*` event — the caller must hold the room FOR UPDATE
   in the emitting transaction (the tests use `_locked_room`; production
   callers already hold the canonical-order room lock per §9.2).

## Test map (39 total, 0 model calls)

- `tests/unit/test_budget_scopes.py` — 29 pure.
- `tests/integration/test_budget_scopes_soc6.py` — 10 (dev DB): four-scope
  reserve+settle+replay, interrupted-uncertain, atomic all-fail, partial
  fail, midnight rollover, first-use concurrent insert, reserve replay no-op,
  availability serialization, §9.4 zero allowance, calendar-UTC window.
- Regression: `tests/integration/test_budgets_t63.py` unchanged & green.

## Gate numbers

- Full canonical: **2254 passed / 18 deselected** (~167s, dev DB `soc1`).
- mypy: 102 files clean. ruff: clean + formatted.
- Baseline was 2215 (post-SOC-5); +29 unit +10 integration = 2254.
