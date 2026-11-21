# ADR-0014: Worker main loop, dev fake gateway, and run-control correctness seams

**Date:** 2026-11-21
**Status:** Accepted (T4.5)

## Context

T4.5 (spec §15 / §16.2 / §17.3) turns the control plane into an observable,
operator-facing surface: a per-room control rail (pause/step/resume/stop), a
global kill/hold banner, and budget bars — plus the live acceptance proofs that
pause blocks work, resume continues it, step runs exactly one activation and
returns the room to paused, and kill survives a reload.

While driving the real stack end-to-end, five defects surfaced that the
deterministic unit/integration suites had never exercised:

1. `agora.runtime.worker` had **no `__main__` entry point** — `make dev-worker`
   spawned a process that exited immediately. The scheduler/dispatcher loop
   existed only inside tests.
2. The dev fake gateway returned `{"content": "ok"}`, a payload the controller
   structurally rejects — so a live dev run produced **zero actions** and the
   forum never moved. The e2e acceptance had nothing observable.
3. `FakeGateway`'s `delay` branch called `_sleeping_chunk(cancel, tick=0.02)`
   — a `while not cancel.is_set(): time.sleep(tick)` loop that is **infinite
   when cancel is never set**. `AttemptRunner` always passes
   `cancel=self._cancel` (unset in healthy runs), so the first delayed model
   call hung the worker for 30+ minutes. Tests never hit it (they pass
   `{"content": batch}` with no `delay` key).
4. The scheduler's cooldown check used
   `func.make_interval(secs=...)`, which SQLAlchemy cannot render → `TypeError`
   on the first real cooldown evaluation (dev default 5s; tests set 0).
5. `start_run` never consulted `system.scheduling_hold`, so a new run was
   **accepted while a global kill hold was active** (§15.5 violation).

Two further spec-faithfulness gaps:

6. **§14.3 / §14.5:** `ProtocolCoordinator.transition` was only ever called
   from tests. A real research run parked in FRAMING forever because nothing
   in production ever accepted the frame. (Full phase-exit driving is P6/T6;
   T4.5 needs only the run to be *controllable*.)
7. **§15.3:** `finalize_activation` did not return a stepped room to
   `paused` — after the single stepped activation the room stayed `stepping`
   with no permit and no path back.

## Decision

1. **Worker main loop.** `agora/runtime/worker.py` gains
   `async def main()`: build the app state (session factory, gate,
   scheduler, dispatcher), run `reconcile_on_startup` (including clearing
   orphaned `step_permit`/`step_activation` on stepping rooms whose activation
   is gone), then tick `scheduler.tick()` + `dispatcher.tick()` every
   `AGORA_WORKER_TICK_S` (default 0.5s — idempotent no-op passes are cheap).
   `__main__` runs `asyncio.run(main())`. Dev env: `AGORA_FAKE_DELAY_S`
   (default 0.0) stretches each fake decision so pause/step are observable in
   e2e.
2. **Dev fake gateway emits real work.** `main()` uses `_dev_fake_gateway`
   when `AGORA_MODEL_FAKE` is set: returns a valid `write_note` batch
   (deterministic note text per activation/decision counter) plus a `delay`
   entry when `AGORA_FAKE_DELAY_S > 0`. A live dev run now produces
   observable `note.written` events / `agent_notes` rows.
3. **FakeGateway delay fix.** The `delay` branch now runs a **bounded**
   `asyncio.sleep` countdown (50ms ticks, re-checks `cancel` per tick and
   returns early on cancel) instead of `_sleeping_chunk`. Two regression
   tests: delayed entry returns after the delay; mid-delay cancel returns
   promptly.
4. **Cooldown in Python.** `scheduler._in_cooldown` computes the cutoff as
   `datetime.now(timezone.utc) - timedelta(seconds=cooldown)` and compares
   against the last-completion timestamp — no SQL interval construction.
5. **§15.5 hold rejection.** `start_run` (in `api/rooms.py`) loads
   `SystemState` under the room lock; if `system.scheduling_hold` is set it
   raises 503 `kill_in_progress`. The kill integration test now asserts the
   rejection.
6. **§14.3 minimal frame→INDEPENDENT seam.** `start_run` checks for an
   accepted framing post on the room; if present, it drives
   `coord.transition(room_id, run_id, "frame_accepted")` so a research run
   starts in INDEPENDENT with its entry wakes queued. The run-start response
   reports the **actual** resulting phase (`TransitionResult.to_phase`), not a
   hardcoded `"FRAMING"`. Full phase-exit driving (INDEPENDENT → PUBLISH →
   CROSS_EXAM, §14.5) is explicitly deferred to T6 — the seam is the
   run-start one only.
7. **§15.3 step→paused.** `finalize_activation` (in `services/mutations.py`)
   checks, when the room is `stepping` and `step_activation == activation_id`,
   and emits `run.step_finished`, sets `room.status = paused`, and clears
   `step_permit` + `step_activation` in the same transaction.
8. **Scheduler paused-gate.** `_schedule` returns `False` for
   `RoomStatus.paused` rooms before any run-state work — pause observably
   blocks *new* activation scheduling (in-flight work is already fenced by
   the epoch bump + INV-6).
9. **Frontend lifecycle invalidation.** Worker-driven transitions
   (step→paused, pause, resume, activation complete/fail) change the room
   status with no client command. `RoomDetail` registers stream handlers for
   the lifecycle event set (`run.paused/resumed/step_requested/step_finished/
   completed/failed/awaiting_operator/closure`, `activation.completed/failed/
   cancelled`) that invalidate the `["room", roomId]` and `["run"]` queries —
   the stream event is the invalidation signal, REST remains authoritative
   (the T4.3 rule). Without this the rail shows stale `stepping` after a step
   completes.

## Consequences

- `make dev-worker` now works; the acceptance path is fully live:
  create → frame → run (INDEPENDENT) → notes flow → pause freezes → resume
  continues → step runs one activation and returns to paused → global kill
  holds across reload → clear-hold releases.
- The `delay` branch and the cooldown path are now covered by regression
  tests; both were invisible to the deterministic suites because they depend
  on dev defaults (delay key, 5s cooldown).
- Runs can no longer start under a kill hold; the 503 `kill_in_progress`
  contract is pinned in the kill test.
- The frame→INDEPENDENT seam is intentionally minimal: T6 owns phase
  progression beyond run start. The run-start response phase is truthful, so
  the UI never displays a stale `FRAMING` after a real start.
