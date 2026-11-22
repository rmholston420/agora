# ADR-0024 — Budget ledger is source of truth; run columns are projections (T6.3)

**Status:** Accepted
**Date:** 2026-11-22
**Deciders:** operator policy (autonomous continuation through phase gates, 2026-11-20)

## Context

Spec §11.5/§11.6 requires reserve-before-inference accounting, 80% warnings,
settlement with *actual* usage (never the reserved amount), interrupted-request
("uncertain") accounting, pause-aware active-wall budgets, and an absolute hard
deadline that stops all inference. Two design tensions had to be resolved:

1. **Where the numbers live.** The API surface (`GET /rooms/:id`) exposes
   `spent`/`reserved` on the run and the UI renders bars from it. But
   reservation/settlement happen deep in the worker (model step, tool step,
   scheduler) across many short transactions, and crashed/replayed steps
   re-execute. A run column updated incrementally in each path would drift
   under crash replay (the exact failure class §21.4 forbids).

2. **Which clock each budget uses.** §11.6 distinguishes the *default wall
   budget* (active time — pause suspended) from the *hard deadline* (absolute
   clock, pause included). Deriving the hard deadline from the default wall
   budget would double-count pause time against an absolute stop.

## Decision

- **`budget_reservations` is the single source of truth.** Each reserve is one
  row keyed by a namespaced logical operation (`budget:model:<act…>`,
  `budget:tool:<…>:tool`, `budget:activation:<…>`) — unique per logical
  operation (§11.5), so crash replay is a no-op (re-reserve finds the existing
  row and returns the same decision). `Run.spent`/`Run.reserved`/`Run.uncertain`
  are **projections**: `BudgetLedger.recompute()` re-derives them from the
  ledger rows on every reserve/settle, and the `max_activations` dimension is
  projected from live `Activation` row counts (not ledger rows). The ledger is
  session-scoped (the caller holds the room lock in an open session and
  commits; the ledger never commits), so a reserve + projection write is one
  transaction.
- **Denial math is locked/current (T-BUD-1).** Availability = limit −
  (spent + *reserved*) — in-flight reservations block concurrent overspend.
  The exact limit is allowed (spent+reserved+q == limit grants); only `> limit`
  denies. Warnings fire once per dimension, evaluated on PRE-reservation
  numbers (the reservation that pushes ≥80% is the one that warns).
- **Settlement charges actuals; interruption charges the reservation.**
  `settle(usage=…)` charges `usage_tokens` (real gateway usage — the fake
  gateway returns 2 tokens/decision, so a 2M default budget never false
  exhausts). `settle(usage=None, uncertain=True)` charges the *reserved*
  quantity and marks it in the `uncertain` projection (T-BUD-2: an
  interrupted request is accounted for, not lost). A settle without a
  reservation (request never dispatched) is a no-op.
- **`effective_budget` excludes `synthesis_reserve_fraction` from the limits
  map** — it is a fraction, not a spendable limit. Research token cap =
  `max_tokens × (1 − fraction)`; SYNTHESIS spends the full allowance (reserve
  released on the exhaustion transition).
- **Two clocks, two exhaustion helpers.** `active_wall(run, now)` = wall −
  (closed pause spans + open pause span) — powers the *default wall budget*
  via `research_exhausted` (tokens, research deadline, active wall).
  `hard_deadline_crossed(run)` = absolute `run.hard_deadline` (pause included)
  and applies to **all** non-terminal phases. `derive_deadlines` produces
  deadlines **only from explicit operator keys** (`research_deadline_seconds`,
  `hard_deadline_seconds`) — no wall-derived default (would double-count
  against the pause-aware default wall budget).
- **Exhaustion is a fenced transition, not a crash.** The phase-exit driver
  detects `hard_deadline_crossed` (all phases) or `research_exhausted`
  (research phases) and transitions: research → SYNTHESIS
  (`research_exhaustion`), non-research → COMPLETED. The transition passes
  `fence_wakes=True`: all PENDING `WakeItem`s drop to `WakeState.dropped`
  (the coordinator fences queued *activations* but not wakes, so without this
  the scheduler would dispatch pending research wakes as SYNTHESIS work).
  The scheduler independently skips exhausted rooms (both helpers), and the
  model step does a point-in-time `research_exhausted` check before each new
  model reservation (a hard cap forbids *another request* — T-BUD-3).
  A budget-denied model step finalizes the activation as COMPLETED (clean
  stop, no epoch fence).
- **Pause spans live on the run** (`paused_at`, `paused_seconds_total`,
  `wall_elapsed_seconds`): pause anchors `paused_at`, resume adds the span to
  the total and clears the anchor, stop records the final active wall. Idempotent
  (double-pause re-anchors nothing).

## Consequences

- Crash-replayed steps can never double-spend or double-warn: the ledger row
  key is the idempotency boundary; projections are re-derived, never
  incremented.
- The `max_tool_calls` dimension is recorded by the tool path's own settled
  rows (`tools.py`), picked up by `recompute` — no extra tool wiring needed.
- T5.5 tests that count reservations for a run now filter to tool rows
  (`logical_operation LIKE '%:tool'`) because model/activation rows are new.
- UI: `RunOut.uncertain` added (OpenAPI regenerated); `BudgetBars` renders
  `· uncertain N` when non-zero (acceptance: "UI shows reserved/spent/uncertain
  amounts").
- Frontend: the wizard's composition-issues list keys rows by index+text —
  identical issue strings (e.g. two un-picked agents → "agent  is listed
  twice" ×2) collided as React keys (`key={it}`), a live console warning.

## Gate (T6.3)

- Unit 1032 passed (was 1009; +23: T-BUD-1 overspend, T-BUD-2 warn-once/
  settle-uncertain, T-BUD-3 exhaustion, deadline/pause/hard-deadline helpers).
- Integration 501 passed (was 496; +5: reserve→settle→recompute, 80% warn
  exactly once, exhaustion fences wake + transitions to SYNTHESIS + blocks
  scheduler, pause suspends the active wall, hard deadline blocks scheduling).
- ruff check + format clean; mypy clean (68 files).
- Migration `i7d4e6f8a9c2` (4 columns on `runs`) applied; `test_schema.py`
  head pin updated.
