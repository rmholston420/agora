# ADR-0011 — Crash harness: production-restart recovery, T-REC-1 final state, per-decision dedup proof, queue poison-queue defense

**Date:** 2026-11-21 · **Status:** Accepted · **Task:** T3.8

## Context

T3.8 implements the §21.4 crash harness: SIGKILL against real fake-mode worker
processes at four fault points, five consecutive cycles each, with SQL/API
assertions. The spec names the crash points and the guarantees (no duplicate
effects, no lost effects, no crash-loop, correct terminal state) but leaves four
behaviors to be decided:

1. **Recovery mechanism.** §21.4 says "recover and prove no duplicate effects,"
   but not *how* a recovery is driven. The obvious test is to re-enqueue the
   crashed activation explicitly; the production path is a service restart
   (`Worker.start()` → `recover_workflows_async([executor_id])`).
2. **T-REC-1 final attempt state.** The spec row says "crash during inference
   records interrupted AND the retry attempts" — but does not state the *final*
   `model_calls` row outcome.
3. **T-REC-2 dedup proof.** "Crash after application commit creates no duplicate
   effect" — the test must pick an observable that actually proves dedup.
4. **Shared-queue hygiene.** The harness runs its own DBOS executor on the shared
   dev `agora_dbos` system database; a prior interrupted run can leave the queue
   clogged.

## Decision

1. **Recovery = the realistic service restart, no manual re-enqueue.** The
   recovery worker boots the SAME executor id in-process; DBOS startup recovery
   re-runs the SIGKILLed mid-run workflow from its last checkpoint. Verified
   live: a restarted worker completes a crashed activation (`state=completed`)
   with `recovered_workflows=0` (the reconcile counter) — DBOS's own recovery
   re-dispatches. The test's explicit `enqueue_activation()` was therefore a
   redundant crutch and was removed for T-REC-1/T-REC-2. T-REC-3 keeps
   `dispatch_outbox()`: that is the real §11.4 outbox recovery (the workflow is
   deduped by its stable `act:<id>` ID; the outbox row still needs the
   reclaim→ack pass), not a crutch.
2. **T-REC-1 final state is `outcome=ok` + an `interrupted_at_restart` note, NOT
   `outcome=interrupted`.** Recovery re-dispatches the model call; the dedicated
   `model_calls` recorder UPDATES the same `(logical_key, attempt)` row to `ok`
   while the interrupted-attempt uncertainty note is preserved. Both surfaces
   are asserted: the `interrupted_at_restart` reason (the "records interrupted"
   half) and the `ok` retry row (the "retry attempts" half).
3. **T-REC-2 dedup is proven by per-decision `ActionOutcome` counts, not
   note-content uniqueness.** The deterministic `FakeGateway` returns the SAME
   `write_note` batch for every decision, so a completed N-decision activation
   legitimately has N notes with identical content — `notes.count(content)==1`
   is the wrong assertion (it fails on a correct build). The real guarantee is
   at the `MutationService` boundary: the already-committed decision-1 effect
   applies exactly once (its `ActionOutcome` row count stays 1) and decision 2
   still applies (its own single `ActionOutcome` row) → exactly 2 notes total,
   one per decision.
4. **Poison-queue defense is load-bearing and test-scoped.** The DBOS
   `agora-activations` queue is a single-concurrency FIFO in the shared
   `agora_dbos` system DB. Stale ENQUEUED/PENDING rows from dead executors clog
   it (a new activation sits behind the backlog and never starts in the
   timeout); an orphaned `fault_runner` subprocess creates permanent poison
   items. The suite's session fixture purges dead-executor rows
   (`workflow_events_history` → `workflow_events` → output/input/operation
   outputs → `workflow_status`, FK-safe cascade) before and after the run.
   Harness code must always `finally: proc.kill()` a spawned worker so an
   interrupted test cannot orphan it.

## Consequences

* The crash harness is faithful to the production restart path (no test-only
  re-enqueue), so a regression in DBOS startup recovery fails the harness —
  exactly the §21.4 intent.
* T-REC-1/T-REC-2 assertions depend on the dedicated recorder's
   refresh-not-duplicate semantics (the `(logical_key, attempt)` upsert). Any
   change to that upsert (e.g. a per-attempt row per retry) must re-assert the
   T-REC-1 final-state and T-REC-2 per-decision counts.
* The poison-queue fixture is specific to the shared `agora_dbos` database and
   the `agora-activations` queue; a future harness on a different queue/DB must
  replicate the purge scoped to its own queue name.
