# EXP REQ 13 first live burn — incomplete verdict (2026-12-26)

Artifact: `ops/research/exp_req_13/runs/burn-20261226/judge_report.json`
(2 tasks × no conditions; fired via `burn_driver --live`).

## Result: INCOMPLETE by construction, not by failure

The judge reports 3 task-cells (exact×2, semantic×1) and
`missing_cells` listing all 11 (arm × condition) combinations
except the base ones; `structural_m3`, `unknown_id_m2`,
`cost_m5`, and `flip` all judge `INCOMPLETE`. The burn ran
`burn_driver.burn()` — the 2-task driver — not the 3×4
variants grid (`exp_req_13.variants.burn_variants`). The
conditions (`renamed`, `uncommitted`, `stale-index+generated`)
were never applied, so no metric that depends on a condition
contrast can be computed. The 3 base cells localize at 1.0
(localization_rate), but with no condition contrast that is
not evidence for or against any EXP REQ 13 claim.

## Resolution

Full grid fired 2026-12-26 afternoon:
`python3 -m exp_req_13.variants --live --harness-cmd python3
ops/research/exp_req_13/hermes_harness.py --out-dir
ops/research/exp_req_13/runs/grid-20261226` (preflight 9/9
GREEN). Score `grid-20261226/judge_report.json` on landing;
this partial burn is superseded for all metrics.
