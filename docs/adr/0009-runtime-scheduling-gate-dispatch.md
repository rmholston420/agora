# ADR-0009 — Runtime scheduling: advisory-lock gate, outbox dispatch contract, budget source

**Date:** 2026-11-20 · **Status:** Accepted · **Task:** T3.6

## Context

T3.6 completes the §11 control plane. Several runtime decisions were not
fixed by the spec or earlier tasks:

1. **Inference gate mechanism (§11.3).** The spec requires cross-process
   capacity ("a process-local counter or semaphore alone is
   insufficient"). The gate is implemented as PostgreSQL advisory locks
   on one dedicated asyncpg connection per gate instance (spec: "Do not
   return that connection to a pool while it holds the lock"). One
   advisory key per slot, base `0xA6A6`; acquire polls the free keys
   with `pg_try_advisory_lock` (Postgres has no "lock any of N keys"
   primitive). Held slots are tracked in-memory per gate (one gate ==
   one dedicated connection == one process's capacity), so
   `held_slots` is exact without a `pg_locks` query. A dropped
   connection releases all its advisory locks, so re-opening clears the
   in-memory set (coordination-loss recovery, §11.3).
2. **Dispatcher hold precedence.** The spec (§9.5) says never dispatch
   over a hold; §11.4 defines the outbox pass. The dispatcher checks
   `system_state.scheduling_hold` BEFORE reclaiming/claiming — a hold
   makes the whole pass a no-op (claimed=0) without touching the
   outbox backoff schedule.
3. **Frozen run budget source.** §11.5 caps a run by its budget. The
   run-start API stores the operator-supplied budget in the
   `runs.budget` column (it does NOT copy it into
   `config_snapshot`), so the scheduler reads `runs.budget` first and
   falls back to `config_snapshot["budget"]` only for rows created
   before that convention. Default `max_activations` = 200 when the
   frozen budget omits the key.
4. **Outbox contract for activation enqueue.** Kind
   `activation.enqueue`, payload `{"activation_id": ...}`, dedup key
   `act-enqueue:<activation_id>`. The dispatcher enqueues with the
   stable workflow ID `act:<activation_id>` — verified on DBOS 3.6 that
   a duplicate enqueue of an existing workflow ID executes the workflow
   exactly once (T-REC-3), so the crash window between enqueue and
   acknowledge is harmless.
5. **Stepped-room guard.** A room in `stepping` with no (live,
   current-epoch, unconsumed) step permit may not run ANY activation —
   including non-stepped ones. INV-18 says one permit authorizes at most
   one stepped activation; the spec-faithful reading is that a stepping
   room's scheduling is permit-gated as a whole (wakes stay pending),
   not that non-stepped activations slip in.

## Decision

Adopt the five decisions above as implemented in
`runtime/gate.py`, `runtime/scheduler.py`, `runtime/dispatcher.py`.

## Consequences

* Gate capacity is per-Postgres-instance; running a second DB in
  production means per-instance capacity (acceptable — one Agora
  deployment per database is the deployment model).
* Dispatcher exhaustion finalizes the activation as `failed`; a queued
  (never-started) activation is finalizable (the T1.3 finalizer accepts
  `queued|running`), so no special case is needed.
* The pre-dispatch epoch guard in `run_model_step` is the runtime fence
  for T-EPOCH-1/2; `start_activation` deliberately does NOT check the
  epoch (a pause between queueing and start is still legal — the
  activation simply runs stale and is fenced at dispatch, or by the
  controller's commit-time epoch gate for any late research write).
