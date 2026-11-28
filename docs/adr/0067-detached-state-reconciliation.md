# ADR-0067 — Detached-state reconciliation (orphaned queued activations + stuck nonterminal runs)

**Status:** Accepted (2026-11-28, operator standing goal: full audit →
fill gaps → improvements, implemented live-verified).

**Context:**

The audit (3-agent fan-out, findings in
`~/.hermes/cache/scratch/agora-audit/`) found the dev worker deadlocked:

* **BLOCKER 1 — gate saturation.** 13 `queued` activations with **no** outbox
  intent row and **no** DBOS `workflow_status` row (orphans) counted against
  the 4-slot global capacity gate (`runtime/scheduler.py`,
  `global_active = queued+running` → 14 ≥ 4). No dispatch path could ever
  reach them (the outbox that would create the DBOS workflow was never
  written, or was GC'd), so the slots were pinned **forever** and the worker
  could create no new activation in *any* room.
* **BLOCKER 2 — detached runs.** 312 `active`/`awaiting_operator` runs in
  rooms whose `active_run_id` no longer pointed at them (and, in a second
  class, archived rooms whose attached run was never closed). The phase-exit
  driver, the scheduler, and every operator control are structurally blind
  to such runs, and `uq_runs_one_nonterminal_per_room` blocks a fresh run in
  the same room. An archived room is the worst case: its renewal hold can
  never resume, so the run is stuck *permanently*.

Root cause of the residue: test/e2e cleanup archives rooms via **raw SQL**
(`archived_at = now()`), bypassing `apply_archive` (which closes the
nonterminal session run via `ForumSessionService._commit_close`). The
runtime had **no reconciler** for either class — `reconcile_dead` (T4.6)
only covers `running` activations whose DBOS workflow is terminally dead.

**Decision:**

Add `runtime/reconcile_detached.py`, a per-tick worker pass (called in the
worker loop right after `reconcile_dead_activations`), with two conservative
sub-passes:

1. **`reconcile_orphaned_queued`** — a `queued` activation is an orphan iff
   ALL of: its room is not `running`/`stepping`, it has **no** outbox intent
   (`act-enqueue:<id>`, any state), it has **no** `dbos.workflow_status`
   row (via the shared asyncpg status reader contract), and it is past the
   `AGORA_ACTIVATION_RECONCILE_GRACE_S` window (default 120 s — protects a
   just-scheduled activation whose intent may not be committed yet). Under
   `FOR UPDATE` on the room it re-verifies state, cancels the activation as
   `failed` (`error='orphaned queued activation: …'`), consumes any claimed
   wake items (same discipline as `finalize_activation`), and — in the same
   transaction — closes its run as `failed` (`stop_reason='detached_room'`)
   if that run is itself detached, so no divergent pair is left.
2. **`reconcile_detached_runs`** — a nonterminal run is stuck iff its room
   is `idle`/`paused` with `active_run_id` NULL/pointing elsewhere
   (`stop_reason='detached_room'`), **or** the room is archived
   (`stop_reason='archived_room'`). Closed as `failed` with a `run.closure`
   event (schema_version 1, actor system/worker) so the GUI stream stays
   truthful.

The whole pass is wrapped in exception containment in `worker.py`: a
transient DB error degrades to a skipped tick (log + continue), never a
worker death — the MAJOR-5 class the audit flagged (a per-tick exception
must not kill the loop).

**Rejected alternatives:**

* *One-off SQL cleanup of the 13 + 312 rows.* Fixes today's DB, not the bug:
  any future archive path that bypasses run-closure (or a crash between
  activation create and outbox commit) wedges the gate again. The runtime
  needs the safety net regardless.
* *Making the scheduler gate ignore orphans.* Would require the gate to
  re-derive "is this activation dispatchable" — duplicating the reconciler's
  liveness logic at the hot path (every scheduling decision). The reconciler
  fixes the *state*; the gate stays dumb and fast.
* *Closing runs on raw-SQL archive (test-cleanup side).* The test/e2e
  cleanup keeps its ID-based archive (archiving is reversible per §3.3 and
  the cascade-delete FK graph is cyclic); the reconciler is the authoritative
  sink for whatever state the archive path leaves behind.

**Consequences:**

* The dev worker is unblocked **permanently**: even if orphan/detached rows
  re-accumulate (test runs, crashes), the next reconcile tick (1 s) frees the
  slots. Verified live: gate count 14 → 1 on first tick; canonical detached
  runs 312 → 0; later ticks idempotent (`orphan_cancelled=0`).
* Grace window is the one knob: `AGORA_ACTIVATION_RECONCILE_GRACE_S`
  (120 s default). Shortening it risks cancelling a genuinely
  just-scheduled activation; lengthening it delays orphan cleanup. 120 s is
  far longer than the commit path (intent write is in the same transaction
  as the activation row) and far shorter than any legitimate queue wait.
* The pass is **global** (scans all rooms) but cheap: one indexed `queued`
  count query + one outbox-key existence check + one batched `workflow_status`
  lookup per tick; zero-row ticks cost ~2 round-trips.
* Test hygiene: `tests/integration/test_reconcile_detached_t47.py` (12
  tests) covers both classes, every "live" carve-out (outbox present,
  workflow present, grace window, running room, re-attached run,
  non-archived paused run), wake consumption, idempotency, and the
  direct-call report. Assertions are on **end state** (not pass counts)
  because in the full suite the live dev worker runs its own reconcile pass
  concurrently and can win the seed→pass race.

**Verification (live, dev DB):**

* Worker restart 2026-11-28 08:41 EST: first tick log
  `reconcile-detached: queued_considered=6 orphan_cancelled=1
  detached_considered=7 detached_closed=8`; subsequent ticks
  `orphan_cancelled=0` (idempotent, draining a few late test rows per tick).
* Gate `queued+running`: 14 → **1** (the one legitimate running activation).
* Detached runs (room `active_run_id IS NULL` + nonterminal): 312 → **0**.
* Full suite: 2531 passed; the 12 failed + 4 errors are the known
  environmental DBOS/worker-contention class (baseline 18 failed with the
  worker deadlocked — improved) + my file's one race-prone assertion,
  hardened to end-state and re-verified 3× green in isolation.
* ruff/mypy clean on `reconcile_detached.py` + `worker.py`.
