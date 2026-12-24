# EXP REQ 14 C2 — corrected paired result, 2026-12-24

Supersedes `exp-req-14-c2-paired-result-2026-12-24.md` (which
compared arm B's real-token run against arm A's pre-`--usage-file`
run, whose `tokens_spent: 1324` was the chars/4 fallback).

Both arms re-fired live on `mu_d` (coder profile), acceptance
suite only, preflight 12/12 GREEN, real `--usage-file`
accounting:

- **Arm A (unconstrained, r2):** F1 session 232,229 tokens;
  F2 session 237,032 refused by the guard
  (232,229 + 237,032 > 250,000). Recorded `budget_exceeded:
  true`, post-session checkpoint **2/5**, F3–F5 never
  attempted. The original arm A 5/5 run completed only
  because its tokens were never charged.
- **Arm B (sliced):** F1 132,048; F2 199,242 refused.
  Recorded `budget_exceeded: true`, **2/5**, F3–F5 never
  attempted.

Judge (machine metrics only): A-r2 and B are **identical** —
acceptance 0.4, peak regression 0. Verdict:
`inconclusive-human-inputs-missing` (metrics 4–5 never
collected for either arm, not inferred).

Headline: at the frozen 250k ceiling with real accounting,
slicing made no measurable difference — both arms die at
feature 2 with 2/5. The binding constraint is per-session
cost (~130k–237k per feature session on mu_d), not arm
structure. Any flip decision needs either a higher ceiling
(amends the frozen spec) or a cheaper model lane for the
coder profile — both are spec changes, not findings.
