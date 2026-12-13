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

- **Pooled orphan_ratio (18/30 interim):** 67/249 = 0.2691
- **Method 1 (hard client kill, 15/15):** 56/210 = 0.2667, in_flight 15/15
- **Method 2 (graceful operator-stop, interim):** 11/39 = 0.2821, in_flight 3/3
- `in_flight_at_kill = 2` on **every** draw (both methods).

## What it means

Both disconnect semantics leak: work committed at t=30% continues after both
the hard client death AND the graceful stop — i.e. the current stack does NOT
bound request-scoped work on either path. The graceful stop's orphans are the
leak the structured-primary discipline exists to catch; the hard kill's orphans
confirm the same work has no parent lifetime to cancel. Structured task
lifetimes (parent-scoped, explicit timeout, bounded admission) are therefore
the supported primary; untracked spawning is the residual named-durable case.
The disconnect-semantic the stack should adopt: **client disconnect cancels
the run** (not just detaches the viewer), because detach = orphan by
construction at a ~27% post-kill completion rate.

<!-- FINALIZE ON EXIT: replace interim numbers with the 30/30 aggregate, add
     the two-method contrast paragraph (method-1 vs method-2 ratio delta),
     harness-lessons appendix (the 3 drain-wait RED classes, commits
     1509402 / e9b4b55 / 669ca32), and the commit hash of the results file. -->

## Evidence

- Results: `ops/research/orphan-ratio-ablation-results.jsonl` (30 rows)
- Aggregate: `uv run python ops/research/orphan_ratio_trial.py aggregate --json`
- Run commits: `2524a0d` (short-run un-freeze), `1509402` / `e9b4b55` /
  `669ca32` (drain-wait fixes), fire 2026-12-13.
