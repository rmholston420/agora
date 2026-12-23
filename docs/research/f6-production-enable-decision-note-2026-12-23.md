# F6 code-reconciliation production-enable decision note (2026-12-23)

**Status: decision pending — operator call. Flag stays OFF.**
This note records the trade-off; it does not flip anything.

## What F6 is

`AGORA_FEATURE_F6_CODE_RECONCILE` (Motion 03-F6 / ADR-0015):
`CodeCheckpoint` ORM + guarded migration `f6cons`,
`reconcile_code_version.py` with `f6_instrumented` decorator
wired to all 8 durable steps, and a `reconcile_on_recovery`
orchestrator. When OFF (current default), checkpoint_step is
a true no-op (verified: value passthrough, no factory touch,
no DB writes — probe + 12/12 unit tests, commit `b0a905c`).

## Why it exists

Recovery after a crash must reconcile the code version the
worker ran under against the version now deployed, rather
than silently re-executing steps written by stale code.
MAX_REEXECUTE = 1.

## Trade-off

- **Enable:** recovery becomes version-aware; stale-code
  re-execution is caught instead of silently completing.
  Cost: one extra DB write per step, a new migration surface,
  and a recovery path that has only been exercised in tests
  and the 2026-12-14 live burn (which was stopped at the
  wall cap after 11 bug fixes; the burn passed its gates
  but was not a clean production soak).
- **Keep off:** byte-identical pre-F6 behavior; recovery
  re-executes whatever code is deployed. Cost: the stale-code
  failure mode F6 was built to catch remains open.

## Recommendation (for operator decision)

Do not enable until a clean production soak of the recovery
path (not a wall-capped burn) passes, and the F6 flag-on
path has a live integration test against a real Postgres/DBOS
pair. The flag-off no-op property is the safe default; the
risk of enabling is not the flag, it is an unsoaked recovery
path.

## Gate before any enable

1. Live integration test: kill worker mid-step, restart,
   assert reconciliation records the version delta.
2. Soak: ≥1 h of normal operation with the flag on, zero
   checkpoint-related errors.
3. Operator sign-off recorded in an ADR amendment.
