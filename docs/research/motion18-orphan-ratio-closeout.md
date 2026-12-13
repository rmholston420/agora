# Motion 18 — 30-trial orphan-ratio ablation closeout

> **Provenance:** pre-committed decisive test of motion 18
> (`ops/research/motions/18.md`) — "structured task lifetimes vs untracked
> background spawning" for request-scoped agent work on the local stack.
> Protocol: `ops/research/orphan-ratio-ablation-protocol.md` (rule frozen
> pre-run). Harness: `ops/research/orphan_ratio_trial.py` (committed at GO).
> Run: 30 short debate-shaped trials (900 s wall / 16-act cap), t=30%
> disconnect, GPU lane, fired 2026-12-13 on operator GO ("Execute 1").

## Verdict

**(c) structured-primary WINS — and the verdict was locked before the final
trial.** By trial 18, `orphan_frequency = 18/18` (every trial had ≥1 activation
in flight at the t=30% kill), which makes `freq > 0` permanently true — the
rule's (b)-branch (untracked-primary) requires `freq == 0`, which is
mathematically impossible once any trial banks an in-flight draw. The final
12 trials were completed anyway (frozen protocol: run all 30) to give the
per-method contrast and the full pooled ratio.

**Final numbers (30/30, `aggregate` at round exit 2026-12-13):**

| Lane | n trials | orphans / calls | orphan_ratio | in_flight |
|------|----------|-----------------|--------------|-----------|
| **Pooled** | 30 | 110 / 391 | **0.2813** | 30/30 |
| Method 1 — hard client kill | 15 | 56 / 210 | **0.2667** | 15/15 |
| Method 2 — graceful operator-stop | 15 | 54 / 181 | **0.2983** | 15/15 |

`in_flight_at_kill = 2` on **every one of the 30 draws** (both methods).
`orphan_frequency = 30/30 = 1.000`, directional-valid (needs ≥3 in-flight).

## Two-method contrast

The graceful stop does **not** beat the hard kill — it orphans *slightly more*
(0.2983 vs 0.2667, +3.2pp). The method-2 denominator is smaller (181 vs 210
post-kill calls) because the stop lands the run into its terminal state faster,
but the same ~27-30% of committed work still completes after the disconnect.
Interpretation: the leak is not an artifact of the kill mechanism — it is the
**absence of a parent lifetime to cancel**. A graceful stop *stops the run's
scheduler* but the already-admitted in-flight model calls (and their queued
follow-on acts) finish regardless; a hard kill leaves the same work running
because nothing was ever told to stop. Either way the single :8090 slot keeps
burning for the run's residual lifetime with no attribution.

## What it means

- The stack does **not** bound request-scoped work on either disconnect path.
- The graceful stop's orphans are the leak the structured-primary discipline
  exists to catch; the hard kill's orphans confirm the same work has no parent
  lifetime to cancel.
- **Disconnect semantic to adopt (ADR-0084): client disconnect cancels the
  run** (not just detaches the viewer) — at a ~28% post-kill completion rate,
  detach is orphan-by-construction. The launcher's own foreground-`docker
  exec` pattern (host timeout kills the viewer, container process survives)
  makes this the *normal* path for unattended launches, not an edge case.
- Untracked spawning survives only as the **marked `--detached` durable case**
  (explicit, logged, named) — the residual the structured-primary discipline
  keeps visible, not the default.

## Harness lessons (this round)

Three fail-closed RED classes were hit across four fires, each a drain-wait
gap — the pre-flight sub-check counted a row the async teardown had not yet
settled. All three fixed in the drain-wait, then **zero REDs for 13 consecutive
trials** (17→30):

1. **Run-row lag** — `runs.state` terminal before the trial's last activation
   finishes its ~120 s reconcile grace. Fix: `wait_run_drained` waits for the
   SAME global activation predicate pre-flight point-7 uses (`1509402`).
2. **Activation reconcile grace** — run terminal but 1 activation still
   `queued/running` in the 120 s window. Fix: activation-terminal predicate
   added, mirroring point-7's exact SQL (`e9b4b55`).
3. **Room-archive lag** — driver archives the room in *post-stop* teardown
   (~14 min stop→archive for a full debate driver), so pre-flight point-8
   (≤5 unarchived `open_forum`/`hybrid` rooms) tripped at 6. Fix: room-archive
   predicate added + drain bound 720→1200 s, calibrated off trial 17's
   measured 14-min teardown (`669ca32`).

General rule (now in the pre-GPU-burn checklist): a drain-wait against a
multi-sub-check pre-flight must enumerate the pre-flight's predicates and wait
on each one's exact SQL, not a proxy of one row.

## Evidence

- Results: `ops/research/orphan-ratio-ablation-results.jsonl` (30 rows,
  committed `052ea9b`)
- Aggregate: `uv run python ops/research/orphan_ratio_trial.py aggregate`
- Round: 30 trials, ~6.5 h wall (re-fire at 17/30 → 30/30), 0 REDs post-fix
- Run commits: `2524a0d` (short-run un-freeze), `1509402` / `e9b4b55` /
  `669ca32` (drain-wait fixes), `052ea9b` (results)
- Decision: ADR-0084 (`docs/adr/0084-client-disconnect-cancels-run.md`)
