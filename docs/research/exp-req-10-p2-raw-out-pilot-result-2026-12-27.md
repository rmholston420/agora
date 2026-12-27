# EXP REQ 10 P2 `--raw-out` pilot — result 2026-12-27

Fire: `EXP_REQ_10_LIVE=1 python3 -m exp_req_10.agent_overshoot --live
--policies P2 --draws 3 --agent-cmd python3
exp_req_10/hermes_agent_p2hard.py` on :8090 (mu_d), 2026-12-27
01:38–01:46 EST, ~8 min. Outputs:
`ops/research/exp_req_10/runs/p2-raw-20261227.json` (summary) and
`p2-raw-20261227.jsonl` (9 raw rows: task_id, policy, draw,
step_count, attempts — `step_count == len(attempts)` on every row).

## Result

| Fire | n | Mean overshoot |
|------|---|----------------:|
| P2 baseline (2026-12-24) | — | 0.418 |
| P2-hard (2026-12-26) | 9 | 0.411 |
| P2 `--raw-out` pilot (2026-12-27) | 9 | **0.400** |

Directionally consistent with the P2-hard null: prompt hardening
moves overshoot by ~0.01–0.02, far from the ≤ 0.10 target. The
raw-capture path itself works — 9/9 rows validate against
`freeze_budget.py` with no hard errors.

## Frozen step budget

`runs/p2-step-budget-frozen-20261227.json` (via `freeze_budget.py`,
the only sanctioned raw→budget path; rule = median + 1 IQR of
per-draw step counts):

- `asteroid-mining-etf`: 5 (draws 5, 5, 5)
- `debate-factuality`: 5 (draws 5, 5, 5)
- `surface-code-threshold`: 5 (draws 5, 5, 5)

Caveat, stated plainly: **zero variance** — every draw used exactly
5 steps, so the IQR is 0 and the budget is degenerate. The gate
(`structural_gate.py`) will truncate at 5, which the ungated agent
already respects in count (its overshoot is about *which* attempts,
not count). A gated live fire on this budget therefore cannot
demonstrate overshoot reduction by truncation alone; it tests the
no-op/terminal rules instead. If a future pilot shows step-count
variance, re-freeze from that raw capture — do not hand-edit this
number.
