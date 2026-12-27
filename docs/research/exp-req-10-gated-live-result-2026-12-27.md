# EXP REQ 10 gated-live overshoot — result 2026-12-27

Fire (batch 10 #11, after one relaunch — first attempt exited in
160s with `--live requires --agent-cmd`; the pilot's agent-cmd
`python3 exp_req_10/hermes_agent_p2hard.py` was added):
`EXP_REQ_10_LIVE=1 python3 -m exp_req_10.agent_overshoot --live
--policies P2 --draws 3 --agent-cmd python3
exp_req_10/hermes_agent_p2hard.py --gate-budget-file
exp_req_10/runs/p2-step-budget-frozen-20261227.json --out
exp_req_10/runs/gated-live-20261227.json` on :8090 (mu_d).
Preflight GREEN 5/5. Gate: frozen step budget 5, 3 tasks.

## Result (from the run file, read in this turn)

- n = 9 draws, mean overshoot **0.378**, max overshoot 0.400.

## Verdict

**Gate failed.** Pre-registered bar was mean overshoot ≤ 0.10 with
every draw truncated to ≤ 5 steps. Gated P2 (0.378) barely moved
from the ungated `--raw-out` pilot baseline (0.400) — the
structural gate truncates step *count* but does not reduce the
overshoot *rate*: draws still exceed their budget on the
attempts that matter. This confirms the P2-hard null direction:
prompt hardening and step gating each move overshoot by ~0.02,
an order of magnitude short of the target.

Next lever is not a re-fire of the same gate: either a tighter
per-task budget (re-freeze at median, not median + 1 IQR) with a
pre-registered re-test, or a different enforcement point
(gate at attempt-issue time rather than post-hoc truncation).
Do not lower the ≤ 0.10 bar.

## Sources

- `ops/research/exp_req_10/runs/gated-live-20261227.json`
- Frozen budgets: `ops/research/exp_req_10/runs/p2-step-budget-frozen-20261227.json`
- Baseline: `docs/research/exp-req-10-p2-raw-out-pilot-result-2026-12-27.md` (0.400)
- Pre-registered template: `docs/research/exp-req-10-gated-live-result-template.md`
