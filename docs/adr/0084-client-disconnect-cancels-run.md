# ADR-0084: Client Disconnect Cancels the Run (Not Just Detaches the Viewer)

> **Status:** Implemented (`b16f57e`, 2026-12-13): `ops/research/launch_debate.sh`
> now fires the driver as a backgrounded host `docker exec` client and a
> watchdog makes the client lifetime the stop signal — 3-predicate drain on
> natural completion, graceful operator-stop 90s after an early client death,
> direct-archive fallback for a stuck teardown, and `AGORA_DEBATE_DETACHED=1`
> as the marked durable case. The Motion-18 harness opts into that flag (it
> kills its own client by design to measure orphan work).
> Motion-18 30/30 verdict (c) structured-primary, pooled orphan ratio 0.2813 —
> see `docs/research/motion18-orphan-ratio-closeout.md`.
> **Date:** 2026-12-13
> **Deciders:** operator (Lama) + Charles (Hermes)

## Context

Motion 18's 30-trial orphan-ratio ablation
(`ops/research/orphan-ratio-ablation-protocol.md`, rule frozen pre-run)
measured what happens to committed model work after the client vanishes at
t=30% of the trial wall, under both disconnect semantics the current stack
exposes:

- **Method 1 — hard client kill** (`docker exec` viewer SIGKILL): the run
  keeps executing in the container.
- **Method 2 — graceful operator-stop** (the documented stop path): the run
  is stopped — *but only after* the operator issues it; a disconnected client
  never issues it, so the run keeps executing.

Both methods produced orphaned post-kill model work on **every single trial**
(`in_flight_at_kill=2` on 22/22 draws; pooled orphan ratio 0.269). The
frozen decision rule's (c) structured-primary branch tripped at trial 3 and
was **irrevocably locked by trial 18** (`orphan_frequency` cumulative,
(b)-branch needs `freq==0` — impossible after one in-flight draw).

The structural finding: on the current stack, **client detach and client
death are indistinguishable to the run's lifetime**. The only thing that
cancels a run is an explicit stop command from a *present* operator. A client
that leaves — crashed, killed, or simply walked away — abandons a run that
continues to burn the single :8090 slot until its natural terminal state.
Detached viewer is the *default* outcome of the launcher's own
foreground-`docker exec` pattern (host timeout kills the viewer, container
process survives — a known, documented behavior), so this is not an edge case;
it is the normal path for unattended launches.

## Decision

**Client disconnect cancels the run.** The run's lifetime is bound to the
client session, not to the operator's presence:

1. **The launcher** (`launch_debate.sh`, `orphan_ratio_trial.py`, and any
   future `docker exec`-foreground driver) registers a host-side poller that
   treats *client-viewer death* as a stop signal: kill the viewer → issue the
   graceful operator-stop against `run_id` (the same path method 2 already
   exercises) → wait for the room to archive.
2. **The harness drain-wait** (run terminal → activations terminal → room
   archived; the three-predicate wait of commits `1509402` / `e9b4b55` /
   `669ca32`) becomes the standard post-stop barrier, not a Motion-18
   special case.
3. **Explicit opt-out** for intentional fire-and-forget: a future
   `--detached` flag makes the launcher record the abandonment *deliberately*
   (log + a named `durable` marker on the run) rather than silently leaking.
   Untracked spawning remains valid for that marked case — it is the
   residual the structured-primary discipline exists to keep visible, not
   the default.

## Consequences

- The ~27% post-kill completion rate measured in the ablation becomes a
  **budget line, not a leak**: a disconnected run costs at most
  (stop-latency + teardown) worth of :8090, not (trial wall − 30%).
- Method 2's teardown cost (~14 min stop→archive for a full debate driver,
  ~2 min for the short-trial driver) is the price of graceful cancellation;
  it is already absorbed by the 1200s drain bound.
- The single-slot :8090 is protected: an abandoned run can no longer hold the
  lane for hours while nobody watches.
- `debate_session.py`'s existing post-stop teardown (transcript → telemetry →
  metrics → archive) is unchanged — this ADR only changes *what triggers it*.

## Rejected alternatives

- **Detached viewers by default (status quo):** measured to orphan ~27% of
  post-kill work with no visibility; the ablation exists to retire this.
- **Hard-kill on disconnect:** loses the driver's teardown artifacts
  (transcript/metrics/archive) — method 2's graceful stop is strictly better
  and already proven; hard kill only as the teardown-fallback after a bounded
  wait.
- **Per-run token/wall budget as the only guard:** a budget bounds the cost
  but not the *attribution* — an abandoned run still occupies the slot for its
  whole budget. Cancellation on disconnect is the primary; budgets are the
  backstop.
