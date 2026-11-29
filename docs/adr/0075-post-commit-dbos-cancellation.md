# ADR-0075: Post-commit DBOS workflow cancellation + cancellation progress (G1)

**Status:** Accepted
**Date:** 2026-11-29
**Deciders:** Charles (operator directive: implement gap G1 from the 2026-11-28 audit)

## Context

The control commands (pause / stop / global-kill) commit a durable **fencing**
effect: the room is paused/terminated, the control epoch is bumped, and
old-epoch research effects can no longer commit (the INV-6 gate). But the fence
only stops *new* effects — it does nothing to work already in flight. Spec §15.1
says:

> "After commit, request workflow and HTTP cancellation. The pause response
> returns committed control state and cancellation progress separately. It must
> not claim all server-side generation is already stopped."

Before this ADR, a paused room kept spending model inference on its in-flight
activations until each one drained on its own, and a stop left its queued
activations sitting in the queue with no cancel request ever issued. §15.5
(global kill: "request cancellation, and record per-room results") and §16.2
("Holds and cancellation progress") had the same gap.

Constraint: the API process **owns no live DBOS context** — only the worker
launches one (`worker.py:170`). The API must therefore cancel *cross-process*.

## Decision

### The installed DBOS API is the cross-process primitive (T0.5 / T0.5b verified)

The API process builds one shared lazy `DBOSClient`
(`system_database_url=settings.DBOS_SYSTEM_DATABASE_URL, lazy=True`) in
`create_app` and stores it on `app.state`. `DBOSClient` "talks only to the
system database … without registering or running any workflow code itself",
which is exactly the cross-process semantics needed.

Verified out of band (T0.5, T0.5b — fresh process, no DBOS context):
`DBOSClient.cancel_workflows(["act:<id>"])` issues a guarded UPDATE on
`dbos.workflow_status` (`status NOT IN (SUCCESS, ERROR)` → `CANCELLED`,
child cascade). Terminal rows are untouched; ids with no row match zero rows
— so cancelling the whole in-flight set in one batch is safe and idempotent
(a re-cancel of a terminal row is a no-op). T0.5b additionally verified
`DELAYED` → `CANCELLED` (the guarded set matches DELAYED) while `SUCCESS`
stays untouched.

### The side effect is post-commit, best-effort, cancel-only

`runtime/control_cancellation.py` (`CancellationService`) runs the side
effect **after** the command commits (commands.py, `room_command` after
`arm_if_armed`; `global_kill` after `arm_if_armed("global_kill")`):

- batch `DBOSClient.cancel_workflows_async([...])` (the async variant
  offloads the sync sys-db UPDATE to a thread so the API event loop never
  blocks) for every in-flight `act:<id>` workflow of the room(s);
- **no app-state finalization** — the house already owns convergence:
  `reconcile_dead` (worker 0.5s tick) treats a CANCELLED workflow row as
  dead-immediately and finalizes the activation; queued activations stay
  held by the fence (the epoch bump + the scheduler's room-status check mean
  they are never dispatched; `reconcile_orphaned_queued` catches the
  orphaned case). The first implementation also finalized queued
  activations from the control path, which broke the house invariant that a
  pause emits exactly one `run.paused` event (a competing `activation.failed`
  event appeared in the room sequence) — that path was removed.
- if the DBOS system database is unreachable (client is `None`) the pass
  degrades to a no-op; the durable fence + `reconcile_dead` remain the
  guarantee. A cancellation failure never fails the already-committed
  command.

Running workflows have no `preemptible` steps: they finish the in-flight
model call and abort at the next step boundary (the epoch fence keeps the
batch from committing). Nothing claims generation is already stopped.

### The progress snapshot lives in the durable command receipt

§15.1 requires the response to return "committed control state and
cancellation progress **separately**". The snapshot (in-flight counts at
fence time: `requested`, `in_flight`, `queued`, `mode`, `reason`) is
deterministic at commit time, so it is computed **inside the command
transaction** (`room_snapshot` for pause/stop; `global_snapshot` for kill,
passed into `apply_global_kill` as `progress_fn`) and stored in the
`CommandReceipt.original_response`. Consequences:

- an idempotent replay (T2.2 "byte-identical to the wire response") returns
  the exact original response **including** `cancellation_progress`, and the
  side effect is never re-run on replay (the guarded UPDATE is idempotent
  anyway, so re-running it would be harmless — but the receipt rule makes the
  response stable by construction);
- the first implementation computed the snapshot post-commit in the route,
  which made the replay (receipt body, stored at commit) diverge from the
  fresh response and broke the two T2.4 replay-exactness tests
  (`test_command_idempotency_replay_and_conflict`,
  `test_global_kill_…` replay) — moving the snapshot into the transaction is
  the fix, and it required no test weakening.

`apply_global_kill` therefore now returns `(kill_generation, progress)` and
stores the progress in the receipt body; the route runs
`run_global_side_effect()` post-commit.

### Live progress: `GET /api/global/state`

§16.2 "Holds and cancellation progress": the state endpoint now also returns
a live `cancellation_progress` — the current in-flight view per room
(`{mode: idle|draining|error, per_room: {<room>: {in_flight, queued}}}`),
read-only, no mutation. `mode: idle` (empty map) is the observable "all
drained" signal.

## Verification

- Unit/integration: `tests/integration/test_cancel_g1.py` (new) — real app
  with a real lazy `DBOSClient` against dev `agora_dbos`: seeded a RUNNING
  activation whose `act:<id>` workflow is DELAYED (an hour out, so no executor
  — including the running dev worker — can claim it; deterministic, no
  :8090). `stop` → response carries the in-transaction snapshot
  (`dbos_cancelled`, requested 1 / in_flight 1 / queued 0); the DBOS row
  flips DELAYED → CANCELLED post-commit; the house
  `reconcile_dead_activations` pass (run in-process, exactly as the worker
  tick runs it) finalizes the activation `failed`; replay of the same
  idempotency key returns byte-identical bytes; `/api/global/state` reports
  the live progress map.
- Regression: the T2.4 control-command suites (pause/stop/resume/
  global-kill + both idempotency-replay-exactness tests) all green; the
  event-sequence invariant (`pause` → exactly one `run.paused` event) holds.
- Gates: ruff clean, mypy clean (package), format clean.

## Consequences

- Pause/stop/kill now actually request workflow cancellation; convergence
  latency for in-flight work is bounded by the current model call + one
  0.5s worker tick instead of the full remaining decision loop.
- The receipt now carries one extra field for pause/stop/kill; all
  idempotent replays of those commands remain byte-stable (the snapshot is
  part of the stored response, not recomputed).
- The API process opens no DBOS connection at startup (lazy client; one
  batched guarded UPDATE per control command that has in-flight work).
- If the DBOS system DB is down, control commands still commit their fence
  and degrade to fence-only convergence (the pre-G1 behavior) — the
  `mode` field in the response/snapshot makes that visible
  (`no_client`).
