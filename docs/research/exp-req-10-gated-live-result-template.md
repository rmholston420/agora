# EXP REQ 10 gated-live overshoot — result template (pre-written)

Status: SCAFFOLD — no live fire yet. Fill on landing; do not edit the
pre-registered thresholds after the fire starts.

## Pre-registered

- Fire: `EXP_REQ_10_LIVE=1 python3 -m exp_req_10.agent_overshoot --live \
  --policies P2 --draws 3 --gate-budget-file \
  ops/research/exp_req_10/runs/p2-step-budget-frozen-20261227.json \
  --out ops/research/exp_req_10/runs/<run>.json`
- Gate: frozen budgets, uniform 5 steps/task, 3 tasks
  (`asteroid-mining-etf`, `debate-factuality`, `surface-code-threshold`).
- Baseline (ungated `--raw-out` pilot, `11e774b`): mean overshoot **0.400**.
- Success: mean overshoot **≤ 0.10** and every draw truncated to ≤ 5 steps.
- Preflight: `python3 exp_req_10/gated_preflight.py` must be all-GREEN
  (uniform budgets, gated dry-run, `:8090` health, no other fire, clean tree).
- Dry-run proof: `python3 exp_req_10/gated_dry_run.py` (fake 8-attempt
  agent truncated to 5 by the real `make_live_agent` + `GateConfig`).

## Results (fill in)

| Task | Draw | Steps attempted (raw) | Steps after gate | Overshoot |
|------|------|----------------------|------------------|-----------|
|      |      |                      |                  |           |

- Mean overshoot (gated): ____ vs ungated baseline 0.400
- All draws ≤ budget? ____
- Verdict (success / partial / fail, per pre-registered rule): ____
- Run file: ____ · Date: ____

## Notes

- Overshoot metric: `exp_req_10/container_harness.overshoot_rate(events)`
  over `agent_overshoot.score_draw` output — same scorer as the pilot.
- A RED preflight is fail-closed: fix the cause, never bypass the gate.
- If the fire is interrupted mid-draw, the partial run file is NOT a result;
  re-fire after the slot is free and the preflight is GREEN again.
