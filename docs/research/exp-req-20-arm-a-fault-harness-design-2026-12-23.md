# EXP REQ 20 — Arm A seeded-fault harness design (2026-12-23)

Status: **design only, not fired.** Blockers 1 (declared contract:
`backend/src/agora/contracts/lifecycle.py`) and 2 (Hypothesis
`RuleBasedStateMachine` model:
`backend/tests/unit/test_lifecycle_state_machine.py`, green) are
closed. This doc closes blocker 3 (seeded-fault harness) at the
design level. Fire last, after 01/02/07/13/14/16 are decided
(80 h/arm × 2 arms).

## Fault classes (from lifecycle invariants I1–I5)

| Fault | Injection point | Invariant probed | Expected outcome |
|---|---|---|---|
| F1 kill worker mid-claim | SIGKILL worker process between `wake_item` claim and `dbos.workflow_status` insert | I1, I2 | Orphan claim recovered or activation requeued; no double-owner |
| F2 kill worker mid-execution | SIGKILL during step execution | I5 (durable ≠ exactly-once) | Completed activation may replay; idempotent via stable op identity |
| F3 stale epoch submission | Submit with epoch < current room epoch | I4 | `rejected_epoch`, never silently run |
| F4 DB failover mid-write | Restart Postgres mid-transaction | I1 | Exactly one `workflow_status` row per activation |
| F5 duplicate completion | Deliver completed event twice | I3 | Second delivery is a no-op; terminal state sticky |
| F6 crash before terminal write | SIGKILL after final step, before terminal state write | I3, I5 | Activation resumes from last durable step, completes once |

## Harness shape

- Runner: `ops/research/exp_req_20_arm_a.py` (not built).
  Spawns worker + Postgres in a scratch DB pair (the hermetic
  `agora_test_*` pattern), seeds one activation per fault,
  injects at a deterministic step boundary (barrier in the
  worker, not wall-clock), then asserts the invariant.
- Oracle: direct SQL against `dbos.workflow_status` and
  `wake_items` (the I1/I2 checks), plus the contract module's
  `is_allowed`/`is_terminal` for transition legality.
- Seeded: fault injection order and timing derive from a
  fixed seed; every run records seed + fault schedule.
- Pass criterion: all six faults produce the expected outcome
  on 3 consecutive seeded runs (no flake tolerance — a flake
  is a finding).

## Arm B (already built)

`RuleBasedStateMachine` over the declared contract proves
closure, reachability, and terminal stickiness of the
transition table. It does **not** exercise DBOS persistence
(I1/I2/I5) — that is Arm A's job. Do not quote Arm B as
persistence evidence.

## Fire gate

All six faults green in a dry run against the scratch DB pair
before any production-adjacent run; 40 h/arm budget is the
engineering estimate, not a burn estimate.
