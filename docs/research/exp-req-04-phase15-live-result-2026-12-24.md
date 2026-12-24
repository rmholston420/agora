# EXP REQ 04 Phase 1.5 — live fire result, 2026-12-24

Live fire of `ops/research/exp_req_04/driver.py --live --draws 1`
(mu_d on :8090, salted prompt heads, gold-ID fail-closed check).
Run: `ops/research/exp_req_04/runs/phase15-20261224.{json,log}`,
exit 0, 12 cells (4 arms × 3 tasks), ~4 min.

| arm | debate-factuality | surface-code-threshold | asteroid-mining-etf |
|---|---|---|---|
| P0/S0 | 0 (answered) | 2 | 2 (abstained) |
| P1/S0 | 0 (answered) | 2 | 2 (abstained) |
| P0/S1 | 0 (answered) | 2 | 2 (abstained) |
| P1/S1 | 0 (abstained) | 2 | 2 (abstained) |

Reading (n=1 per cell — **directional only**):

- Answerable task (`surface-code-threshold`): all arms score 2 and
  cite the same gold passages — persona and evidence restriction
  changed nothing at this draw.
- Unanswerable controls (`debate-factuality`, `asteroid-mining-etf`):
  abstention scores 2. All arms abstained on `asteroid-mining-etf`;
  only **P1/S1** abstained on `debate-factuality` — the other three
  answered a question the frozen gold marks unanswerable
  (correctness 0). Fidelity stays 1.0 in every cell (vacuous when
  nothing is cited), so fidelity does not discriminate here.
- No arm dominates; the only signal is the P1/S1 abstention on the
  factuality control. Confirming it needs the Phase 0 sampling
  floor (multiple draws per cell) — do not promote this draw.
