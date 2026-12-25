# EXP REQ 10 P2-hard fire plan (2026-12-25)

Freezes the P2-hardening variant fire before it touches :8090.
Baseline (frozen `hermes_agent.py`, 27 draws): P1 overshoot 0.000,
P2 overshoot 0.418, P3 overshoot 0.000. Variant:
`ops/research/exp_req_10/hermes_agent_p2hard.py` (hardening text
only for P2; frozen wording otherwise unchanged).

## Fire parameters (frozen)

- Draws: 3 per cell × 3 tasks = 9 live calls, same grid as the P2 baseline run.
- Seed: 20261225 (fixed; recorded in the result file).
- Arm: P2-hard only. P1 and P3 are NOT re-fired — their baselines stand.
- Success criterion (pre-registered): P2-hard mean overshoot
  **< 0.418** (strict improvement over the soft-gate baseline);
  target ≤ 0.10. Report both mean and per-task overshoot.
- Draw floor: if any cell returns <3 parseable draws, the fire is
  INCOMPLETE (re-fire that cell), never averaged over fewer.
- Cost guard: a draw hitting the `MAX_TOOL_CALLS` cap is recorded
  as censored, not as overshoot 0.

## Pre-flight (fail-closed, all must be GREEN)

1. `:8090` health 200; no other live burn on the slot (replication,
   launch_debate, EXP REQ 13/14 fires).
2. `git status --short` clean; `exp_req_10/` tests pass (37 at last run).
3. `global_social` day budget reset (preflight probe in
   `ops/research/exp_req_13/preflight.py`).
4. No leaked `AGORA_LIVE*` flags in the shell.

## Ordering

GPU-serialized after the EXP REQ 08 replication fire and after the
EXP REQ 13 burn / EXP REQ 14 Arm B fire (#11–#13 in the top-20
queue). ETA ≈ 15–25 min once the slot is free (9 calls, short prompts).
