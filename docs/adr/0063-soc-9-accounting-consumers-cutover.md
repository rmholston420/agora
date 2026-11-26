# ADR-0063 — SOC-9: accounting consumers cutover onto the hierarchical scope ledger

**Status:** Accepted (self-verified against the SOC-9 task-packet acceptance
tests + the gate below, 2026-11-26; operator policy: continue through every
phase gate, record verdict, roll decisions into the next digest).
**Date:** 2026-11-26
**Source contract:** ADR-0061 §15 row 9 — "every reserve/settle consumer
touched in one task (SOC-9); lock order per §9.2; allocations across nested
scopes are non-additive in reports" — plus spec §9.1/§9.2 (SOC 9.1/9.2).
**Branch:** `task/SOC-8-research-bridge` (carrying the SOC-8 + SOC-9 ladder;
main was at the SOC-7 merge `3da0e55` when this landed).

## Context

SOC-6 built the hierarchical `ScopeLedger` primitive (services/budgets.py) +
`core/budget_scopes.py` (the `BudgetScopeRef` / `scope_ceilings` /
`fits_ceilings` / `settle_scope_quantity` machinery) and the
`resource_budget_scopes` / `reservation_allocations` tables (SOC-1 DDL).
**Nothing in production called it.** The flat `BudgetLedger` remained the live
accounting at the two dispatch seams, writing flat `budget_reservations` rows
(no scope projections, no allocations).

SOC-9 is the cutover: route the SOCIAL (`forum_session`) dispatch onto
`ScopeLedger` — the §9.1 four social scopes (`global_social` / `room_social` /
`agent_social` / `session`), locked in canonical order, non-additive in
reports — while **research keeps the flat `BudgetLedger` byte-for-byte**.
ADR-0061 deliberately attributes every reserve/settle consumer to one task so
the cutover cannot leave a half-migrated seam; this ADR closes that row.

## Decisions

### D1 — the seam branches on `run.kind` (research path is byte-identical)

`run_model_step` (workflow.py) already holds the room lock + loads the `run`
in the reserve branch. A new `social_scope_lease(run, *, room_id, agent_id,
now, global_key="global")` (services/budgets.py) is the single source of the
per-run-kind routing so the model and tool seams stay in lockstep:

- `run.kind == forum_session` → the §9.1 four-scope lease: `session_scope_refs`
  (the four scope refs in canonical order; the agent-social scope is omitted
  for a room-level attempt with no acting agent) + `scope_ceilings` built from
  the **FROZEN** session snapshot — the §4.1 policy table off
  `run.forum_policy_snapshot["policy"]`, the session budget off
  `run.config_snapshot["budget"]` (never re-derived per callsite).
- `run.kind == research_protocol` → `None`: the reserve/settle stays on the
  flat `BudgetLedger`, including the `research_exhausted` gate, the
  reserved-synthesis allowance, and the post-reserve `session.commit()`. The
  research §11.5/§11.6 machinery is untouched.

The forum branch does NOT call `research_exhausted` (that gate reads the
research-phase `run.budget` + SYNTHESIS allowance — research machinery that
does not apply to a cadence-driven forum session). A scope ceiling denial is
the forum's "cap forbids this request" path: the same `ModelStepOut`
shape (`rejected_budget=True`), so the phase-exit / finalization downstream is
unchanged. `global_key` is a parameter (default `"global"`, one machine-wide
scope per UTC day) so a test can stand up an isolated global scope without
sharing the machine-wide row's accumulated projections.

### D2 — scope reservation quantities mirror the flat path's dimensions

A forum model attempt reserves **`{tokens: input+output}`** across the four
scopes — the SAME single dimension the flat research model step reserves — so
the cutover is a true 1:1 swap of the accounting mechanism, not a behavior
change. `fits_ceilings` denies **ATOMICALLY** if ANY scope's token ceiling
would be crossed (no partial reservation). `tool_calls` is NOT reserved at the
model step (it is charged by the tool path, D3). The forum `activations` cap is
NOT reserved here either: it is already enforced at wake-claim (open_forum.py
`run_activations < max_activations`, a row count) — reserving it again at the
reserve seam would double-count. `scope_ceilings` is the one source of the
numbers: a `0` ceiling = "not allowed" (denied); a missing key = unbounded on
that scope.

### D3 — the tool path reserves+settles the `tool_calls` dimension

`execute_tool_step` (tools.py) already holds the session + resolves the
principal. For a `forum_session` run it now, **before execution** (locked/
current — the §11 rule: the cap is judged on durable locked rows, not the
per-activation count):

- reserves `{tool_calls: 1}` on **agent-social + session only**
  (`tool_call_scope_refs` — a tool call is the agent's own action, so it does
  not consume the room/global SOCIAL token allowances) keyed
  `tool:<logical_key>` (idempotent per logical operation);
- a ceiling denial (default `session_max_tool_calls=0` = tools disabled on a
  forum session) is the forum's tool block (a durable `budget_exhausted`
  failure row, no slot spent);
- on success it settles at the reserved unit (1); on a FAILED execution it
  still settles at 1, flagged `uncertain` (the unit was consumed by the
  attempt either way, and settlement is the only exit from the reserved state,
  so no row dangles). The settle runs in its own transaction, mirroring the
  model path's reserve-then-settle two-transaction structure.

A `research_protocol` run keeps the existing flat `max_tool_calls=1` write,
byte-for-byte.

### D4 — the non-additive report is a pure read of one scope row

`scope_report(row, *, uncertain=0.0)` (services/budgets.py) reads the scope
row that **IS** the report's scope — the `room_social` row for a room report,
the `session` row for a run report. Each operation's charge lands exactly ONCE
on that row (the hierarchical ledger mirrors the same actual onto the nested
scopes, but any single row's `spent`/`reserved` maps are already the true
operation-summed projection for that scope), so the report reads the row's
maps directly — it never sums the nested scopes that share the operation
(summing would count the same tokens N×, N = scopes crossed — the SOC-6
invariant "the same tokens are not counted four times"). `uncertain` is passed
in as `scope_uncertain_total` over the scope's `scope:<key>` reservations
(`ResourceBudgetScope` carries no per-row uncertain column — uncertainty is
per-operation on the reservation, so it is derived and folded in).

`budget.scope_reserved` / `budget.scope_settled` / `budget.scope_exhausted`
were added to the §7.5 event catalog (core/events.py + `ScopeReservedPayload`
/ `ScopeSettledPayload` / `ScopeExhaustedPayload`): they fire on the production
path after the cutover and must be catalogued.

### D5 — the §9.4 promoted-research scope reserve is a FOLLOW-UP, not SOC-9

ADR-0061 row 9 attributes the §9.4 `global_promoted_research` /
`room_promoted_research` scope reserve to SOC-8, but `research_launch.py` never
reserved it (verified: no `SCOPE_*_PROMOTED` reference in the launch). These
scopes are ZERO-allowance until an operator configures them (`scope_ceilings`
returns `{}`) and are NOT on the live social path. SOC-9 keeps them out (they
are a launch-envelope concern, not a dispatch cutover) and records the gap
here as a deferred wire for when promoted research is enabled.

## Consequences

- The cutover is **social-only**: a `research_protocol` run reserves/settles
  the flat `budget_reservations` exactly as before (the full 1634-test unit
  suite + the research flat-budget integration stay green unchanged); a
  `forum_session` run writes `scope:<key>` rows + `reservation_allocations`
  and does NOT touch the flat research path.
- **No new migration** — the scope tables already exist (SOC-1); this is pure
  dispatch-path wiring + a pure report (the tool path reuses the flat row via
  the `scope:` namespacing).
- SOC-9 adds **no benchmark surface** (§23: it is the social accounting cutover;
  the v6 round-of-record `45dea27` stands). Dev-DB-testable without :8090
  (pure accounting + the deterministic dispatch-seam routing, 0 model calls).
- Gates (per house rules): ruff (110) + ruff format (198 files) + mypy
  (package `agora`, 106 files) clean; targeted integration on dev DB :5435 —
  SOC-9 unit 13/13, SOC-9 integration 8/8 (routing / non-additive report /
  tool-path ceiling-0 / atomic all-ceilings-fail / midnight rollover /
  replay no-op), plus the regression suites 79/79 (SOC-6 `ScopeLedger`
  primitive, research flat `BudgetLedger`, SOC-3/5/7/8 social). Full ~90-min
  canonical replay only on release close / explicit request (house
  MCL-friction rule).
- ADR-0061 §15 row 9 (SOC-9) is closed by this ADR; SOC-10 (operator policy
  versions / the §9.4 promoted-research wire is the deferred D5) is next in
  the SOC ladder.

## Related

ADR-0061 (SOC-0.2 amendment package — Option A supersedes ADR-0039; row 9 =
SOC-9), ADR-0062 (SOC-8 research bridge — the source that D5 notes never
wired the promoted-research scope), base spec §7.5 (event catalog), §9.1/§9.2
(scope reserve/settle + non-additive reports + canonical lock order),
§11.5/§11.6 (flat research budget machinery, unchanged), §23 (reproducibility).
