# ADR-SDX-017 — A terminal outbox row is not orphan liveness

**Status:** Accepted (orphan-reconciliation fix, 2026-12-01)
**Supersedes:** nothing (narrows the liveness rule ADR-0067-class reconciliation
introduced; the scan, grace window, and run-closure behaviour are unchanged).

## Context

`reconcile_orphaned_queued` frees a `queued` activation when **no dispatch path
can ever reach it** — it counts against `AGORA_GLOBAL_ACTIVATION_SLOTS` while
it sits `queued`, and once all slots are held the scheduler's global gate blocks
*every* room. A `queued` activation with neither an outbox intent nor a DBOS
workflow row is such an orphan: `dispatch_outbox` cannot claim it (no outbox row)
and `reconcile_dead` never scans `queued` rows.

The liveness rule was *"outbox intent row present (any state) → live"*. That
assumed the outbox row's presence implied the dispatcher would still drive the
activation. It does not. The outbox state machine (`OutboxService`) has only three
states, and the dispatcher's `claim_eligible` re-claims **`pending` rows only**
(`reclaim_expired` returns a stale `leased` row to `pending`, so that is covered
too). The other two states are **terminal**:

* `dispatched` — `ack`, *"Terminal success"* (`outbox.py:134`).
* `failed` — out of `max_attempts` (`outbox.py:151`); never re-claimed.

A `dispatched`/`failed` row is therefore **never re-driven**. The activation's
real owner is its DBOS workflow, and the outbox row's mere presence proves
nothing once that workflow is gone.

The known mechanism that produces exactly this state is a **`dbos.*` TRUNCATE**
(the durable recovery recipe for a wedged scheduler — see the standing ops rule:
"after a DBOS TRUNCATE, restart both API and worker"). A TRUNCATE deletes the
workflow rows but **leaves the outbox table intact**; an activation that had been
dispatched (outbox row `dispatched`, workflow row now deleted) becomes "live"
under the old rule and is reconciled to **never** — it pins its global slot
forever. This is the manual `UPDATE activations SET state='failed'` surgery the
2026-12-01 e2e runs needed, and it recurs on every TRUNCATE-based drain.

## Decision

The orphan scan's outbox liveness check counts **only non-terminal** rows
(`pending` / `leased`). A terminal (`dispatched` / `failed`) row no longer keeps
the activation "live"; it falls through to the DBOS-workflow check, and if that
row is gone the activation is an orphan and is cancelled as `failed` (with the
existing grace window, run-closure, and wake-consumption behaviour unchanged).

Concretely, `reconcile_orphaned_queued`'s `present` set now filters
`Outbox.state.in_([pending, leased])`. The liveness rule in the module docstring
is corrected to match.

### Why this is safe (never touches live work)

* A `pending`/`leased` row is still "live" — the dispatcher owns it, untouched.
* A `dispatched`/`failed` row with a **live workflow** is still "live" — the
  workflow branch catches it (covered by a dedicated control test).
* A `dispatched`/`failed` row with **no workflow** is exactly the unrecoverable
  orphan the rule exists for; nothing else can ever dispatch it, so cancelling it
  only frees a slot that is already permanently dead.
* The grace window still guards a just-scheduled activation whose outbox row has
  not committed yet, and the under-lock re-verify (room now `running`/`stepping`)
  still protects a live room.

## Consequences

* TRUNCATE-based scheduler drains no longer leave permanently pinned activations;
  the reconciler self-heals instead of needing manual `UPDATE activations …`.
  (The API+worker restart after a TRUNCATE is still required for the in-memory
  DBOS runtime, but the activation rows now converge on their own.)
* No schema migration: the change is a query predicate in the existing pass.
* Regression pin: `test_reconcile_detached_t47.py` gains three tests —
  `dispatched` + no workflow → orphan, `failed` + no workflow → orphan, and the
  control `dispatched` + live workflow → still live.
