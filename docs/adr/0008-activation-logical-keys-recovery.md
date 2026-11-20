# ADR-0008 — Activation-scoped compact logical keys + deterministic recovery evidence

**Date:** 2026-11-20 · **Status:** Accepted · **Task:** T3.5

## Context

T3.5 wires the pure layers into DBOS durable execution. Two decisions were
not fixed by earlier tasks:

1. **Logical key format for one (activation, decision, repair) model
   request.** The handoff suggested
   `act:<activation_id>:decision:<d>:repair:<r>`. But the T3.2 recorder
   contract (`llm/attempts.py`) derives `model_calls.request_id` from the
   logical key, and `request_id` is `VARCHAR(64)`. A UUID activation id
   (36 chars) plus the verbose suffix exceeds the column — the first live
   run of the workflow failed with exactly this overflow. The key must
   stay unique per (activation, decision, repair) — that is what gives
   `model_responses` its §9.3 reuse identity and `model_calls` its upsert
   key — while fitting the column.

2. **How to evidence §9.3 recovery.** The handoff proposed a live
   crash test: `DBOS.destroy()` mid-run, re-boot the same executor, assert
   no duplicate effects. Probing showed DBOS does **not** cancel the
   in-flight step thread on `destroy()`; the leftover thread keeps the DB
   engine open after the test's fixture teardown, corrupting the re-boot
   ("sys_db accessed before DBOS was launched") and racing the assertions.
   A racy test would flake exactly on the invariant it is meant to prove.

## Decision

**Compact activation-scoped logical keys.** The key format is owned by
`llm/attempts.py::logical_key_for` (the recorder contract, not the
runtime): `act:<activation_id>:d<decision_number>` for repair 0, and
`act:<activation_id>:d<decision_number>:r<repair_number>` for repairs.
Longest case is 3 + 36 + 1 + 1 + 1 + 1 + 1 + 1 = 46 chars — inside the
64-char column, and unique per (activation, decision, repair). The
verbose `decision:`/`repair:` words were never load-bearing; the
activation prefix is what prevents the cross-activation collision the
T3.2-era bare `decision:<d>:repair:<r>` key had. Reconciliation
(`reconcile_on_startup`) parses the compact form: `act:<id>:dN` or
`act:<id>:dN:rM`.

**Deterministic recovery evidence.** The §9.3 reuse contract ("a completed
parsed decision persisted in the application database is reused after
replay") is proven by **constructing the exact post-crash state** and
re-running the workflow:

* a `context_bundles` row and a `model_responses` row for decision 1
  (the persisted decision),
* a PENDING workflow for the activation,
* then boot the worker, which runs `recover_workflows` — the recovered
  workflow's `run_model_step` finds the persisted `ModelResponse` and
  returns it **without dispatching**: assertions are (a) zero new
  `model_calls` rows, (b) zero new `context_bundles` rows, (c) the batch
  committed exactly once (one note row), (d) the activation completes.

This exercises the identical code path a real crash+replay would, minus
the thread race. The §9.5 variant (persisted attempt, **no** persisted
response) is covered by the interrupted-marking test: a non-ok
`model_calls` row with no `model_responses` row is set to
`status=interrupted, usage_uncertain=true` at boot.

## Consequences

* Positive: the key fits every downstream column (`request_id`,
  `logical_key`); the recovery contract is proven with a deterministic,
  non-flaking test; the recorder contract stays in one place
  (`attempts.py`).
* Trade-off: `reconcile_on_startup` must parse the compact key form; if
  the key format ever changes, the parser and the column width must both
  be revisited.
* Alternative considered (rejected): widen `request_id` to `VARCHAR(96)`
  to accept the verbose key. Rejected — the recorder contract already
  shipped (T3.2) with the compact form and 64-char column; changing the
  schema to fit a verbose key is the larger, less-reversible change, and
  the verbose words carried no information.
