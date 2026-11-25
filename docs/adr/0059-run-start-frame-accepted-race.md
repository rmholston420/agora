# ADR-0059: run-start `frame_accepted` race — route tolerates a lost transition

## Status

Accepted (2026-11-25).

## Context

§14.1 defines `FRAMING --frame_accepted--> INDEPENDENT` as a research-phase
transition. `frame_accepted` is the **only** reason that exits FRAMING
(`protocol/transitions.py:94` — the single FRAMING row in the table).

In production that transition is dispatched from **two independent sites**
against the same run:

1. **The run-start route** — `POST /api/rooms/{id}/runs`
   (`api/rooms.py`) dispatches `frame_accepted` when an operator frame already
   exists (the wizard frames the room *before* starting the run, so nothing
   else would advance a framed research run past FRAMING).
2. **The §14.5 phase-exit driver** — `runtime/phase_exit.py` dispatches the
   **same** `frame_accepted` on its own tick for a run still in FRAMING.

The two are concurrent. The coordinator applies the transition through one
idempotent `MutationService` effect fenced on the run's `phase_generation`
(`services/protocol.py`); whichever dispatch commits first bumps the
generation, and the **loser** validates against the already-advanced run and
returns a `DomainError(validation_error)`
(`no transition from INDEPENDENT on frame_accepted`).

The driver already tolerates this — `phase_exit.py` treats the error as a
no-op (returns `None`, retries the next tick). But the **route** raised it, so
the losing side surfaced a **422 on a start that had already committed and
succeeded**: the run-start effect (the `run` row, the `run_member` rows, the
room → `running`) committed *before* the `frame_accepted` dispatch, so the run
was live and active, and the driver (the authoritative production caller) would
still drive it forward. The operator saw a failure for a start that worked.

## Decision

Make the run-start route's `frame_accepted` dispatch **fault-tolerant**,
mirroring the idempotent-replay no-op directly above it (`api/rooms.py`):

- On a `validation_error` from the route's dispatch, read back the run's
  current `state`/`phase`.
- If the run is **past FRAMING**, the driver already applied the identical
  transition — return the run's **live state** with `202 accepted` (the start
  succeeded). This is exactly the replay-500 no-op semantics: return current
  state, never re-dispatch, never 422 a successful start.
- If the run is **still in FRAMING**, it is a genuine fault (not a lost race)
  and is **still raised** as a 422.

Because `frame_accepted` is the *only* reason that exits FRAMING, a validation
failure from the route's dispatch can mean only one thing when the run has
advanced: the driver got there first. The "still in FRAMING" branch is kept so
the tolerance cannot swallow a real error.

## Consequences

- A losing run-start race returns `202` with the run's live state (typically
  `active` / `INDEPENDENT`) instead of a spurious 422. The run is the single
  original; no double-start, double-seed, or double-advance (the seed is a
  separate idempotent effect; the transition is fenced on generation).
- The driver remains the authoritative production caller; the route defers to
  its result on a lost race.
- Genuine faults while the run is still in FRAMING still surface as 422
  (locked by the negative test).
- Test-driven: the race is reproduced deterministically by patching the
  coordinator's `transition` so a single `frame_accepted` call applies the real
  transition twice (driver first, then the route's dispatch). The test is RED
  (422) without the fix and GREEN (202) with it; a negative test locks the
  still-FRAMING fault path.

## References

- `api/rooms.py` — run-start route `frame_accepted` dispatch + replay no-op.
- `runtime/phase_exit.py:230-256` — driver `frame_accepted` dispatch (tolerates).
- `services/protocol.py:240-277` — `transition()` + `TransitionError` → `validation_error`.
- `protocol/transitions.py:92-139` — §14.1 table; `frame_accepted` is FRAMING's only exit.
