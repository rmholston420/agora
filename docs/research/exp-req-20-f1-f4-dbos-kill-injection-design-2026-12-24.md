# EXP REQ 20 — F1/F4 DBOS kill-injection design (2026-12-24)

Design only. F1 and F4 remain `FaultStatus.NOT_RUN` in
`ops/research/exp_req_20/arm_a.py`; nothing in this document fires
against a live worker or Postgres. The journal-level proof for
F2/F6 (`kill_injection.py`) covers the same idempotency mechanics
without the DBOS/Postgres boundary.

## F1 — kill worker mid-claim

Boundary: between the wake claim (activation transitions to
`running` / `claimed` in the Agora DB) and the first
`dbos.workflow_status` insert by the DBOS executor.

Injection: the worker runs as a subprocess under a step-boundary
barrier identical in shape to `kill_injection.py`'s "go" file —
the barrier fires after the claim write is durable and before the
executor's first workflow_status insert. SIGKILL at that barrier,
never wall-clock. Recovery: restart the worker; the scheduler
re-dispatches the activation; the executor must not duplicate the
workflow (stable op identity = activation id).

Oracle (scratch DB pair only — never the dev DB):
- exactly one `dbos.workflow_status` row per activation id;
- activation reaches exactly one terminal state;
- no duplicate step executions in the workflow's step log.

Preconditions: scratch DB pair (`agora_test_*`, per
`AGORA_TEST_SCRATCH` default), worker spawned from the same
code revision under test, barrier harness wired to the claim
write (requires a test-only hook in the claim path — the hook
must be inert in production builds).

## F4 — DB failover mid-write

Boundary: a Postgres restart injected between the workflow's
terminal transition and its durable commit, or mid-write of a
multi-row terminal update.

Injection: the Postgres container is stopped and restarted at a
deterministic write barrier (a pg trigger-free approach: the
worker pauses at a "go" file just before the terminal write;
`podman stop`/`podman start` the scratch Postgres; resume).
Never `kill -9` the DB process directly — container restart
exercises the real failover path (WAL replay).

Oracle (scratch DB pair only):
- post-restart state is either the pre-write or post-write state,
  never a torn intermediate;
- recovery re-runs the terminal write idempotently (I5);
- `rejected_epoch` guards (I4) hold if the epoch advanced during
  the restart.

Preconditions: scratch DB pair, Postgres container isolated from
the dev `agora-postgres` (separate container name/port), barrier
hook as in F1, and a pre-registered 3-consecutive-green pass bar
matching Arm A's other faults.

## Shared requirements

- Both faults run against the scratch pair only; the dev DB is
  never a target (memory: hermetic scratch by default).
- Both are 80h/arm long-pole work in the design doc and are
  fire-last by construction; they do not block the journal-level
  F2/F6 evidence already banked.
- Until built, `arm_a.run_faults()` must keep reporting F1/F4 as
  `NOT_RUN` — never `PASS` by inference from the journal layer.
