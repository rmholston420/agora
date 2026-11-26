# SOC-9 — accounting consumers cutover onto the hierarchical scope ledger

**Owner:** Charles (operator: Lama). **Source contract:** ADR-0061 D3
("every reserve/settle consumer touched in one task (SOC-9); lock order per
§9.2; allocations across nested scopes are non-additive in reports") + spec
§9.1/§9.2 (SOC 9.1/9.2). SOC-6 built the `ScopeLedger` primitive; **this slice
is the cutover** — no production consumer uses it yet.

**Status:** **COMPLETE** (2026-11-26; ADR-0063). Sub-slices — 9a: dispatch
seam (workflow.py `run_model_step` reserve/settle + tools.py tool path,
`social_scope_lease`/`tool_call_scope_refs`/`scope_report` helpers); 9b:
non-additive report; 9c: tests + gate. Gates: ruff/format/mypy clean, unit
13/13, integration 8/8 on dev DB :5435, regression 79/79.

## Context — what SOC-6 shipped (the primitive) vs what SOC-9 ships (the wiring)

SOC-6 added `ScopeLedger` (services/budgets.py:341) + `core/budget_scopes.py`
(`BudgetScopeRef`, `scope_ref`, `canonical_scope_key`, `order_scopes`,
`session_scope_refs`, `scope_ceilings`, `fits_ceilings`, `settle_scope_quantity`)
and the `resource_budget_scopes` / `reservation_allocations` tables (SOC-1 DDL).
**Nothing calls it in production.** The flat `BudgetLedger` (services/budgets.py:110)
is still the live accounting at the two dispatch seams, and it writes
**flat** `budget_reservations` rows (no scope projections, no allocations).

SOC-9 routes the SOCIAL (open_forum / hybrid) dispatch onto `ScopeLedger` —
the 4 social scopes (`global_social` / `room_social` / `agent_social` /
`session`), non-additive — while **research/debate keep the flat
`BudgetLedger`** (their §11.5/§11.6 machinery — `research_exhausted`,
reserved-synthesis-allowance, phase-exit chain — is separate and unchanged).
The `research_protocol` run path is byte-for-byte the same as before; only the
`forum_session` run path changes its accounting ledger.

## The cutover surface (every reserve/settle consumer)

| # | Consumer | Today | SOC-9 |
|---|----------|-------|-------|
| 1 | **Forum model step** reserve — `run_model_step` (workflow.py:555) | flat `ledger.reserve(quantities={TOKEN_DIM: in+out})` | `ScopeLedger.reserve` across `session_scope_refs(room, agent, run, now)` with `scope_ceilings` from the frozen §4.1 policy |
| 2 | **Forum model step** settle — `run_model_step` (workflow.py:650) | flat `ledger.settle(usage=...)` | `ScopeLedger.settle` (tokens actual-or-uncertain; activations/tool_calls settle at the reserved unit) |
| 3 | **Forum tool call** reserve+settle — `execute_tool` (tools.py:301) | flat `BudgetReservation(max_tool_calls=1)` write | scope reserve+settle on the `tool_calls` dimension (agent_social + session scopes) |
| 4 | **Report** (non-additive) | none (no consumer reads the scope tables) | `scope_report(...)` → per-resource `spent`/`reserved`/`uncertain` **taking each operation's actual ONCE** (never summed across the nested scopes that share it) |

Research (`run.kind == research_protocol`) is NOT in this table — it keeps the
flat `BudgetLedger` untouched.

## Decisions

### D1 — the seam branches on `run.kind` (research path is byte-identical)

`run_model_step` already holds the room lock + loads the `run` in the reserve
branch. SOC-9 adds a small `social_scope_lease(run, ...)` helper that returns
the per-run-kind scope context:

- `research_protocol` → the existing flat reserve/settle (unchanged, including
  the `research_exhausted` gate and the post-reserve `session.commit()`).
- `forum_session` → `session_scope_refs` + `scope_ceilings` + `ScopeLedger`.

The forum branch does **NOT** call `research_exhausted` (that gate reads the
research-phase `run.budget` + SYNTHESIS allowance — research machinery that
does not apply to a cadence-driven forum session). A scope ceiling denial is
the forum's "cap forbids this request" path (`budget.scope_exhausted` event +
`rejected_budget=True` — the same `ModelStepOut` shape, so the phase-exit /
finalization downstream is unchanged).

### D2 — scope reservation quantities mirror the flat path's dimensions exactly

A forum model attempt reserves **`{tokens: input+output}`** across the 4 scopes
— the SAME single dimension the flat research model step reserves (workflow.py:560
`quantities={TOKEN_DIM}`) — so the cutover is a true 1:1 swap of the accounting
mechanism, not a behavior change. `fits_ceilings` denies ATOMICALLY if ANY
scope's token ceiling would be crossed. `tool_calls` is NOT reserved at the model
step — it is charged by the tool path (D3). The forum `activations` cap is NOT
reserved here either: it is already enforced at wake-claim (open_forum.py
`run_activations < max_activations`, a row count) — reserving it again at the
reserve seam would double-count. `scope_ceilings` is the single source of the
numbers (never re-derived per callsite): global/room/agent ceilings come from
the frozen `run.forum_policy_snapshot["policy"]`, the session ceiling from
`run.config_snapshot["budget"]`. A `0` ceiling = "not allowed" (denied); a
missing key = unbounded on that scope.

The `ScopeLedger` writes a `scope:<reservation_key>`-namespaced flat
`budget_reservations` row (the operation's settlement ledger, D3 of ADR-0061)
+ one `reservation_allocations` row per (scope, resource), so the two ledgers
never collide on `logical_operation` and no scope slice is released twice.

### D3 — the tool path reserves+settles the `tool_calls` dimension

`execute_tool` (tools.py) already holds the session + resolves the
principal. For a `forum_session` run, after a successful tool execution it
reserves+settles `{tool_calls: 1}` on the `agent_social` + `session` scopes
(reusing the tool's `logical_key` as the scope reservation key → idempotent
per logical operation). For a `research_protocol` run it keeps the existing
flat `max_tool_calls=1` write (unchanged). This is what enforces
`agent_social ... tool_calls` + `session.max_tool_calls` (default `0` = tools
disabled on a forum session until the operator raises the ceiling).

### D4 — the non-additive report is a pure read

`scope_report(run_id | room_id, ...)` (in `services/budgets.py`) reads the
run/room's scope rows + allocations and returns `{resource: {spent, reserved,
uncertain}}` where the per-operation actual is taken **ONCE** (the token charge
is the operation's usage; whole units settle at the reserved quantity) — never
summed across the 4 nested scopes that share it (the SOC-6 invariant: "the same
tokens are not counted four times"). This is the consumer that makes the
hierarchy observable in a report/UI without double-counting.

### D5 — the §9.4 promoted-research scope reserve is a FOLLOW-UP, not SOC-9

ADR-0061 row 9 attributes the §9.4 `global_promoted_research` /
`room_promoted_research` scope reserve to SOC-8, but `research_launch.py` never
reserved it (verified: no `SCOPE_*_PROMOTED` reference in the launch). These
scopes are ZERO-allowance until an operator configures them (`scope_ceilings`
returns `{}`) and are NOT on the live social path. SOC-9 keeps them out (they
are a launch-envelope concern, not a dispatch cutover) and the gap is recorded
in ADR-0063 as a deferred wire for when promoted research is enabled.

## Scope (out)

- **Research accounting** — `research_protocol` stays on the flat
  `BudgetLedger` (D1). No change to `research_exhausted`, the SYNTHESIS
  allowance, or the phase-exit budget chain.
- **The §9.4 promoted-research scope reserve** (D5 — follow-up).
- **The `soc6s` NULLS-NOT-DISTINCT migration** (still DEFERRED — the schema
  defect is separate from the dispatch cutover).
- **Any migration** — the scope tables already exist (SOC-1); this is pure
  dispatch-path wiring + a pure report. (If the tool path needs a column it
  already has — the flat row is reused via the `scope:` namespacing.)

## Acceptance

- **Cutover is social-only:** a `research_protocol` run reserves/settles the
  flat `budget_reservations` exactly as before (the research integration tests
  stay green unchanged); a `forum_session` run writes `scope:<key>` rows +
  `reservation_allocations` and does NOT touch the flat research path.
- **Atomic all-ceilings-fail:** a forum model attempt whose tokens exceed ANY
  of the 4 scopes' ceilings is denied atomically — `budget.scope_exhausted`,
  `rejected_budget=True`, NO scope `spent`/`reserved` mutation, NO allocation,
  NO inference dispatch (mirrors the flat path's T-BUD behaviour).
- **Non-additive report:** after N forum attempts each crossing all 4 scopes,
  `scope_report` shows `spent.tokens == sum of per-attempt actuals` (NOT
  `4 × sum`) — the same operation's tokens counted once, activations once.
- **Midnight rollover carried from SOC-6:** a reservation made at 23:00 UTC day
  N settles after midnight charging day-N's scope rows (its reservation day);
  a new attempt after midnight reserves fresh day-N+1 rows. (SOC-6's
  `utc_day_window`/`scope_ref` already provide this; the cutover must not
  regress it — a forum attempt stamped with an injected `now` lands on the
  injected day's scope rows.)
- **First-use concurrent insert carried from SOC-6:** two forum attempts that
  first-use the same scope row concurrently produce exactly ONE scope row per
  `(type, key, window)` (the atomic SAVEPOINT upsert), both reservations land
  on the shared projections.
- **Tool path:** a forum tool call reserves+settles `tool_calls:1` on the
  agent + session scopes (denied if either ceiling is 0); a research tool call
  keeps the flat `max_tool_calls=1` write.
- **Replay is a no-op:** re-running the same forum model step / tool call
  (same `logical_key`) does not double-reserve or double-settle.

## Verification plan

- **Unit:** `core/budget_scopes` + `ScopeLedger` (SOC-6 has these; add the
  cutover-specific cases: `social_scope_lease` routing by `run.kind`, the
  quantities/ceilings projection, `scope_report` non-additivity).
- **Integration (dev DB :5435, no :8090 — pure accounting + deterministic
  dispatch seam, 0 model calls):** a forum run reserves across the 4 scopes,
  settles non-additively, denies atomically on a ceiling, rolls over midnight,
  and the research run is untouched. Seed the forum run via the existing
  forum-session machinery (frozen `forum_policy_snapshot` + `config_snapshot
  budget`) and drive `ScopeLedger`/`scope_report` directly + the `run_model_step`
  branch for the seam.
- **Gate:** ruff (110) + ruff format + mypy (package `agora`) clean; targeted
  integration on :5435; the full research budget integration tests stay green
  (research path unchanged). Full ~90-min canonical replay only on release
  close / explicit request (house MCL-friction rule).

## Files touched

- `backend/src/agora/services/budgets.py` — `scope_report` (non-additive read);
  (the `ScopeLedger` primitive is reused, not modified, unless a seam gap is
  found).
- `backend/src/agora/runtime/workflow.py` — `run_model_step` reserve (L555) +
  settle (L650) branch on `run.kind`; `social_scope_lease` helper.
- `backend/src/agora/runtime/tools.py` — `execute_tool` forum tool-call
  scope reserve+settle.
- `backend/src/agora/runtime/worker.py` — build a `ScopeLedger` alongside the
  `BudgetLedger` (shared `app.state`, both passed into the workflow config).
- `backend/tests/unit/` + `backend/tests/integration/` — the acceptance cases.
- `docs/adr/0063-soc-9-accounting-consumers-cutover.md` — the ADR (at close).
