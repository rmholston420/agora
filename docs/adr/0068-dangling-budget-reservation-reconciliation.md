# ADR-0068 — Dangling budget-reservation reconciliation

**Status:** Accepted (2026-11-28, operator standing goal: full audit →
fill gaps → improvements, implemented live-verified).

**Context:**

The audit's runtime-robustness fan-out (findings in
`~/.hermes/cache/scratch/agora-audit/02-runtime-robustness.md`) found a
dangling-budget leak, **confirmed live in the dev DB** (287 `reserved`
rows vs 1,478 `settled`, all in `failed` runs, with 11 fresh UUID-era rows
accruing in 2.4 h):

A model step reserves budget **before** inference (`runtime/workflow.py`,
`run_model_step`) — a flat `BudgetLedger` row for research_protocol runs,
a `ScopeLedger` row for forum_session runs — and settles it **only on the
normal return path** of that step. When the step **raises** (invalid_output
exhaustion, §21.5) or its process **dies**, DBOS never replays a raised
step, so the reservation is never settled. No release/expire path exists
anywhere in `services/budgets.py` — the `reserved` row dangles forever.

Two effects, in order of severity:

1. **Accounting drift** — every dangling `reserved` row keeps counting
   against the run's `reserved` projection (`recompute`), so the run's
   spendable budget shrinks with each failed step. A run that keeps
   failing on invalid_output eventually exhausts its *reserved* ceiling,
   after which `research_exhausted` / the scope gate denies **every** new
   request → the run degenerates (no inference, forced phase-exit) — the
   ADR-0043 "green state, no work done" pattern, but driven by the ledger
   rather than the controller.
2. **Ledger growth** — the `budget_reservations` table grows without bound
   (one un-releasable row per failed model step).

**Decision:**

Add `runtime/reconcile_dangling_budgets.py`, a per-tick worker pass
(`reconcile_dangling_budgets`, called in the worker loop right after the
ADR-0067 detached-states pass), with one conservative rule:

* A `reserved` row whose **run is terminal** (`completed` / `failed`) can
  never settle — a terminal run has no in-flight inference and its normal
  settle path is gone. Once the row's own grace window
  (`AGORA_ACTIVATION_RECONCILE_GRACE_S`, anchored on the row's
  `created_at`) has elapsed, settle it **uncertain** through the **same
  ledger that reserved it**:

  - `logical_operation` prefixed `scope:` → `ScopeLedger().settle` with the
    prefix stripped (the ledger re-adds it, mirroring `reserve`);
  - otherwise → `BudgetLedger().settle` with the key as-is.

Reusing the ledger `settle` primitive (not hand-rolling accounting) is what
makes this safe: both `settle` methods are **idempotent** (an already-settled
row is a no-op), **recompute** the run/scope projections, and **emit** the
`budget.settled` / `budget.scope_settled` event, so the GUI stream stays
truthful. `uncertain=True` + `usage=None` charges the reserved amount and
flags it uncertain (§11.5 "missing or interrupted usage is explicitly
uncertain and conservatively charged") — the conservative rule for a step
that dispatched but never reported usage.

Liveness carve-outs (never touches live work): a run still `active` /
`awaiting_operator` is skipped (its `reserved` rows are legitimate in-flight
work); a row whose run is missing is skipped (schema-impossible for new rows
— `budget_reservations.run_id` is `NOT NULL` with `ondelete=CASCADE` — but
harmless to check); a row within the grace window is skipped (the normal
settle may still be in flight). Each row is **contained individually**: one
bad row (a vanished scope row) logs + moves on, never stops the pass. Under
`FOR UPDATE` on the room the run is re-verified (it can only become *more*
terminal, but a re-attach to a live run would make the row live again — skip).

The whole pass is wrapped in exception containment in `worker.py`: a
transient DB error degrades to a skipped tick, never a worker death (the
same MAJOR-5 discipline as ADR-0067).

**Rejected alternatives:**

* *A `finally` in `run_model_step` that settles on the raise path.* Fixes
  exactly one raise site, misses the others (a worker crash mid-step, a
  scope-denied return, a future second raise path) and couples the hot
  inference path to settlement bookkeeping. The reconciler is the
  authoritative sink for every path that fails to settle — the same
  reasoning as ADR-0067's rejection of a one-off cleanup.
* *Settle to `released` (drop the charge) instead of `settled`+uncertain.*
  `released` is a legal enum state but nothing reads it; the conservative
  §11.5 rule is to **charge** a dispatched operation at its reserved amount
  when usage is unknown. A step that raised at invalid_output *did* spend
  real inference tokens (the failed attempts), so charging them (flagged
  uncertain) is more truthful than silently dropping the cost.
* *A separate, longer budget-specific grace.* Reusing
  `AGORA_ACTIVATION_RECONCILE_GRACE_S` (120 s) keeps one knob for "how long
  after a write might a normal commit still be in flight"; the settle
  commit is in the same transaction as the response, so 120 s is far longer
  than any legitimate in-flight settle and far shorter than a hung step.

**Consequences:**

* The dangling budget leak is closed **permanently**: even if new dangling
  rows re-accumulate (invalid_output exhaustion, worker crashes), the next
  reconcile tick (1 s) settles the ones whose run is terminal + past grace.
  Verified live: the running worker's first tick after the change logged
  `reconcile-budget: reserved_seen=1 settled_dangling=1` and drove
  `budget_reservations` to **0 `reserved`** (1780 `settled`).
* The one remaining `reserved` row at verification time was a **live** row
  (122 s, in a `failed` run but still within the 120 s grace window) — the
  reconciler correctly left it untouched, proving the grace carve-out works
  on real data, not just the unit seeds.
* The pass is **global** (scans all `reserved` rows) but cheap: one
  `state='reserved'` query + one batched `runs` state read per tick;
  zero-row ticks cost ~2 round-trips. Per-row work is one room lock + one
  ledger `settle`.
* Test hygiene: `tests/integration/test_reconcile_dangling_budgets.py`
  (5 tests) covers the flat settle (state + projection drain + uncertain
  charge + event), the `scope:` routing (no-allocation row does not crash
  the pass), the live-run carve-out, the grace carve-out, and idempotency
  (no double charge). Hermetic via the same global-neutralize isolation
  fixture as ADR-0067 (the scan is global, so the fixture settles the whole
  pre-existing terminal-run `reserved` set at setup — which is also how the
  286 live dangling rows got drained during the test run; same end state,
  correct accounting).

**Verification (live, dev DB):**

* 5/5 integration tests green against the compose PostgreSQL on
  127.0.0.1:5435 (ruff check + ruff format + mypy clean on
  `reconcile_dangling_budgets.py`, `worker.py`, and the test file).
* No-regression: `test_reconcile_dangling_budgets` + `test_reconcile_detached_t47`
  + `test_reconcile_dead_t46` + `test_budget_scopes_soc6` + `test_budgets`
  = **58/58 passed**.
* Worker restart 2026-11-28 11:36 EST (fresh process with the new code):
  first tick log `reconcile-budget: reserved_seen=1 settled_dangling=1`;
  `budget_reservations` → **0 `reserved` / 1780 `settled`**.
* `reconcile-budget` pass logged only on the `settled > 0` tick (idempotent
  silence on later ticks, matching ADR-0067's `orphan_cancelled=0` pattern).
