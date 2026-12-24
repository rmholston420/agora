# EXP REQ 20 — F1/F4 test-only claim-path barrier hook (design, 2026-12-24)

Design only. Nothing here fires against a live worker or Postgres.
This document pins the hook the F1/F4 harness (`exp-req-20-f1-f4-dbos-kill-injection-design-2026-12-24.md`)
needs: a deterministic, env-gated barrier inside the claim path
that is **inert in production**.

## Attach point

`OutboxStore.claim_eligible` (`backend/src/agora/services/outbox.py`),
inside the claim transaction, **after** the lease `UPDATE` is issued
and **before** `session.commit()`:

```
SELECT ... FOR UPDATE SKIP LOCKED
UPDATE state='leased', lease_owner, lease_expires_at, attempts += 1
--- BARRIER HOOK (test-only) ---
session.commit()
```

The barrier sits after the lease write is durable-in-transaction
and before commit, which is the F1 boundary: the claim has been
decided but no `dbos.workflow_status` row exists yet. SIGKILL at
the barrier leaves the transaction uncommitted, so Postgres rolls
it back on recovery — the claim never happened and re-dispatch
must be idempotent (stable op identity = activation id).

## Gate and protocol

- Gate: `AGORA_TEST_BARRIER_DIR`. **Unset → the hook is a no-op**:
  no filesystem access, no branch beyond one `os.environ` lookup.
  Production images never set it; a CI grep asserts the variable
  appears nowhere outside `ops/research/` and this doc.
- Protocol (identical shape to `kill_injection.py`): on entry,
  write `<barrier_dir>/claim.ready`; poll for `<barrier_dir>/go`
  every 10 ms, up to `AGORA_TEST_BARRIER_TIMEOUT_S` (default 30).
  Timeout → raise `BarrierTimeout` (loud setup failure, never a
  silent skip). The harness SIGKILLs the worker only after
  `claim.ready` appears — never wall-clock timing.
- The harness then restarts the worker, writes `go` for the
  resume leg, and asserts the oracle: exactly one
  `dbos.workflow_status` row per activation id, one terminal
  state, no duplicate steps.

## F4 reuse

F4 (Postgres restart mid-write) reuses the same barrier
primitive at a second attach point — immediately before the
workflow's terminal transition write — but the Postgres
restart is the injection, not the worker kill. The two hooks
share the `go`-file protocol; they do not share a code path,
so an F1 regression cannot masquerade as an F4 result.

## Inertness proof (required before the harness build)

1. Unit test: `claim_eligible` with `AGORA_TEST_BARRIER_DIR`
   unset leases rows and commits (existing outbox tests cover
   this; no new behavior).
2. Unit test: with the variable set to a tmp dir, the call
   blocks until `go` appears, then commits; timeout raises.
3. CI grep gate: `AGORA_TEST_BARRIER_DIR` occurs only in
   `backend/src/agora/services/outbox.py` (the hook), its
   tests, and `ops/research/`.
4. No production default, no fallback value: unset means
   absent, not "disabled".

## Status

Hook **not built** — this is the design increment. F1/F4 stay
`FaultStatus.NOT_RUN` in `arm_a.run_faults()` until the hook,
scratch-DB-pair harness, and 3-consecutive-green bar exist.
