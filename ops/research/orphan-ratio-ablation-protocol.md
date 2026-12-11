# Motion 18 — orphan_ratio pre-gate (Candidate 1) — staged protocol

> **Provenance:** the pre-committed decisive test of motion 18
> (`ops/research/adjudications/debate-18/18-adjudication.md`, "The PRIMARY —
> correctly left UNRESOLVED"). The 41/41 series closed the *debate* (PASS full,
> gate) but the **PRIMARY** — the default lifetime discipline for a new,
> unclassified workflow — was deliberately left unresolved and gated by one
> measurement. This document stages that measurement as a fire-ready protocol.
>
> **Correction to `experiment-feasibility-triage.md`:** 18 was mislabelled there
> as a "zero-GPU workflow inventory." It is NOT. Its resolver is a **30-trial
> `debate_session.py` disconnect-injection run on :8090** — a ≥1h GPU burn under
> the operator rule. Nothing about it is free; what *is* free is this protocol
> (zero GPU to write) and the 12-point pre-flight (zero GPU to run).

## What it decides

The **primary** task-lifetime discipline for a new, unclassified local Python
workflow:

- **(b) untracked-primary** — operator memory IS the supervisor (N≤5); structure
  is optional.
- **(c) structured-primary** — the capacity-leak is large enough to justify
  request-scoped structured lifetimes as the default.

The converged **three-class hierarchy** (coupled / independent / durable) is
already settled as *design convention* by the 41/41 debate; this experiment does
**not** re-litigate it. It only measures whether the leak clears one of the two
thresholds that flip the *default*.

## The pre-declared decision rule (FIXED before the run — do not edit after)

| Measurement | → Decision |
|---|---|
| `orphan_ratio < 2%` AND `orphan_frequency = 0` | **(b) untracked-primary** wins |
| `orphan_ratio > 10%` OR `orphan_frequency > 0` | **(c) structured-primary** wins |
| `2% ≤ orphan_ratio ≤ 10%` AND `orphan_frequency = 0` | **(c) as design**, testability argument cited explicitly (gray band → conditional per-class mechanism battery) |

These thresholds were written in the motion-18 adjudication **before** the run.
They are load-bearing: editing them after seeing data is the exact post-hoc
rationalization the series forbids (S70h). If the gray band trips, the outcome is
"(c) as design + run the conditional mechanism battery," not a re-negotiated
threshold.

## The measurement (exact, grounded in the live schema)

**One trial** = one short `debate_session.py`-shaped run on the single :8090
profile, with the **client (the detached driver/poller) killed at t = 30%** of
the run's expected wall. After the kill, wait the orphan-settle window, then
read the DB and measure what continued to complete unwatched.

- **`orphan_ratio`** = (model work that **started before** the t=30% kill and
  **completed after** it) ÷ (all model work the trial committed). Per lane.
- **`orphan_frequency`** = fraction of the 30 trials in which **≥1** activation
  was still non-terminal (`state` not in the terminal set) at the kill instant,
  i.e. the disconnect actually left something in flight. (The "did the
  disconnect even orphan anything" guard — a 0.0 ratio from "nothing was running"
  is not the same as a 0.0 ratio from "everything was cleanly bounded.")

**Terminal activation states** (grounded): `completed`, `failed`, `cancelled`,
`rejected_epoch`. An orphan at the kill = any activation whose `state` is *not*
one of these **at the kill instant**, or that transitions to a terminal state
*after* the kill while no client is polling.

### Lane attribution — grounded quirk (do not re-derive)

- The debate driver fires **all four seats on one profile version** =
  `01a2077f-c474-76b9-81a6-f3fae7bbf0f3`, endpoint
  `http://host.docker.internal:8090/v1` (qwen3.8-27b-code). So in a
  debate-derived trial, **100% of model work is on the GPU (:8090) lane**; the
  CPU (:8092) lane is **structurally 0** for that trial.
- `model_calls.profile_version_id` is **NULL** on these forum-action rows (verified
  on the b-4 run: 56 calls, all NULL) — so the per-lane join
  `model_calls.profile_version_id → model_profile_versions.endpoint` **does not
  work** for debate calls. Attribute lane from the **driver's launch profile
  endpoint**, not that column. (The `logical_key` join pattern is
  `'act:' || activation_id::text || ':' || '%'` — the `%` wildcard is required or
  the join silently returns 0 rows.)
- **Consequence:** a single debate trial measures the GPU lane only. To make the
  "report :8090 and CPU lanes separately" clause non-trivial, a trial workload
  must **span both lanes** (e.g. add a Bolt :8092 second-opinion call to the
  run). For the first 30-trial round, treat the measurement as **GPU-lane**
  (where all the work is); the CPU split is recorded as 0 with that caveat noted.
  If the GPU result lands in the gray band and we want the two-lane refinement,
  round 2 adds the :8092 leg.

### Orphan-settle window

`AGORA_ACTIVATION_RECONCILE_GRACE_S` defaults to **120s** (settings.py:81). The
post-kill read must wait **≥120s** past the kill so a just-interrupted activation
has had its grace window to settle; reading before that races the reconciler and
under-counts.

## The trial count + budget (30, halved by the two-metric design)

- **30 trials**, t=30% disconnect, GPU lane (round 1).
- Both `orphan_ratio` and `orphan_frequency` come from the **same 30 trials**
  (the experimental-reviewer's audit note: halving operator time — one run yields
  both metrics).
- **Per-trial shape:** to keep 30 trials in one GPU window, use a **short**
  debate-shaped run (few rounds / small budget) — the measurement is *relative
  continuation after a 30% kill*, not the full 1–2h debate. Target ~5–10 min
  wall per trial → **~3–5h total** for 30 trials (≥1h rule applies).
- **Round 1 is directional-valid only if ≥3 trials show a genuine in-flight
  window at the kill** (orphan_frequency guard). If all 30 have frequency=0
  (nothing in flight at 30%), the disconnect timing is wrong (kill too early) —
  that is a *harness failure*, not a (b)-win; re-tune t and re-run before reading
  the rule.

## The disconnect injection (the one open design item — nail it in a dry-run)

The debate driver is **already detached** (a `docker exec` poller); the run
itself is worker/DBOS-driven in the container and **survives the poller dying**.
So "client disconnect" = **kill the poller/driver process at t=30%** and observe
whether the container-side work continues (untracked → orphan) or is bounded
(structured). Two candidate injection methods; **dry-run one trial on each and
pick the one that actually leaves work in flight**:

1. **`kill` the driver poller** (the detached `python /tmp/debate_session.py`
   host process) at t=30%. The run's DBOS workflow keeps running in the worker.
2. **`POST /api/rooms/{id}/commands/stop`** at t=30% (the graceful §15.4
   operator-stop). Measures the *graceful* path (should cleanly bound; orphans
   here = the leak the structured-primary exists to catch).

The experiment's *point* is the contrast: method 1 (hard client death) vs
method 2 (graceful stop) shows whether the current stack leaks on the path it
doesn't handle. **Decide the injection method in a single ~5-min dry-run trial
before committing to 30.** If method 1 produces zero in-flight continuations
(everything is already bounded), method 1 is not the right probe and the metric
collapses to method 2.

## Harness (write at GO, not now)

A small `ops/research/orphan_ratio_trial.py` that: (1) fires one short
debate-shaped run on the :8090 profile via the existing launcher path, (2) kills
the poller at t=30% (or calls stop), (3) sleeps ≥120s, (4) reads
`activations` + `model_calls` (via the `logical_key` + `%` join) for the trial's
run_id, (5) emits `{trial, lane, orphan_ratio, in_flight_at_kill, n_calls,
n_orphaned}`. 30 runs → aggregate → apply the pre-declared rule. The 12-point
pre-flight (`launch_debate.sh`, `PRE_FLIGHT_ONLY=1`) runs first; **fail-closed**
on any red.

## Fire gate (the GO)

- [ ] 12-point pre-flight `PRE_FLIGHT_ONLY=1` all-green
- [ ] 1 dry-run trial confirms the disconnect injection actually leaves work in
      flight (orphan_frequency guard ≠ spurious 0)
- [ ] t=30% timing validated against the short-run wall (kill lands mid-run, not
      post-run)
- [ ] GPU :8090 exclusive (no other burn queued), 10-min status lines during the
      30-trial run
- [ ] **operator GO** (≥1h GPU)

Until the GO, this document + the corrected triage are the deliverable. The
experiment is staged, the rule is frozen, and firing is a one-word yes.
