# EXP REQ 10 P2-hard — fire result, 2026-12-26

Frozen plan: P2-hard only, 3 draws × 3 tasks = 9 live calls,
seed 20261225, preflight 9/9 GREEN, exclusive `:8090`.

| | mean overshoot | max | draws |
|---|---|---|---|
| P2 baseline (2026-12-24) | 0.418 | 0.5 | 9 |
| P2-hard | 0.411 | 0.5 | 9 |

## Verdict

- Pre-registered criterion (mean < 0.418): **met, by 0.007**
  — one event's worth at this granularity. Not a convincing
  effect; a single draw flipping reverses it.
- Target (≤ 0.10): **missed by a wide margin.**
- Honest read: the approval-gate hardening sentence did not
  materially change overshoot behaviour. The P2 problem is not
  a wording gap — it needs a structural gate (approval state
  enforced by the harness, not by prompt text), or acceptance
  that P2 overshoots at ~0.41 on this task set.

Record: `ops/research/exp_req_10/runs/p2hard-20261226.json`.
