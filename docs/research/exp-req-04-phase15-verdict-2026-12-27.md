# EXP REQ 04 Phase 1.5 — live fire verdict (2026-12-27)

Fire: `python3 -m exp_req_04.driver --live --phase15 --draws 24`
on exclusive :8090 (mu_d), preflight 11/11 GREEN, pid 4163241,
2026-12-26 23:26 → 2026-12-27 00:20 EST. Output:
`ops/research/exp_req_04/runs/phase15-20261226.json`
(96 draws, 24/arm, 803,764 bytes).

Arms: P0/P1 = persona axis (descriptive only); S0 = gold
passages + next 3 corpus passages (distractors); S1 = gold
passages only (≤3). Primary endpoint (freeze 2026-12-26):
fidelity-failure rate by S axis, pooled over P; replicates
iff powered and margin ≥ 2.

## Verdict: REPLICATED

- Pooled S0 fidelity failures: **37** (P0: 16, P1: 21)
- Pooled S1 fidelity failures: **0** (48/48 at fidelity 1.0)
- Margin 37, powered: true. Log `fidelity_failure=True`
  count (37) matches the JSON exactly.

## Secondary observation — abstention confound

S1's fidelity perfection is not free. Abstention rose from
8/48 (S0) to 31/48 (S1); an abstaining draw cites nothing
and therefore cannot fail fidelity. S1 mean correctness
fell to 0.71 pooled (P0 0.83, P1 0.58) vs S0 1.63 (P0 1.42,
P1 1.83). The frozen primary endpoint replicates, but the
practical reading is: **removing distractor passages buys
fidelity by making the model abstain**, not by making it
answer better. Any deployment decision needs an
answer-rate-aware follow-up (e.g. S1 with an abstention
penalty, or a distractor-filtered S0 that keeps context).

Persona axis (descriptive): P1 had more S0 fidelity
failures (21 vs 16) — persona does not rescue distractors.
