# EXP REQ 16 — verdict (2026-12-26)

Batch: 30-instance tuning set × 3 configs, Hermes `coder` on mu_d
(:8090), max-attempts 3, infra never retried. Re-fire after the
infra-misclassification fix (`cee43b7`); the first fire
(2026-12-26 03:13–04:39) is void and archived as
`config_a.VOID-infra-bug.log`. Artifacts:
`ops/research/exp_req_16/runs/config_{a,b,c}.json`.

Criteria frozen pre-results in
`exp-req-16-verdict-criteria-2026-12-26.md`: primary =
first-attempt rate over non-infra only; secondary = multi-attempt
rate; ranking by multi-attempt, then first-attempt, then infra
count; a winner requires a ≥3-instance lead; ρ = share of
instances whose first-attempt outcome differs across config pairs
(infra-in-≥2 excluded).

## Results

| config | non-infra n | first-attempt | multi-attempt | infra | task-fail |
|--------|-------------|---------------|---------------|-------|-----------|
| config_a | 29 | 19/29 = 0.655 | 19/29 = 0.655 | 1 | 10 |
| config_b | 29 | 17/29 = 0.586 | 18/29 = 0.621 | 1 | 11 |
| config_c | 27 | 17/27 = 0.630 | 17/27 = 0.630 | 3 | 10 |

Scorer (`exp_req_16_score.py`, n=30 denominator) ranking:
config_a > config_b > config_c. ρ = **0.1034** over 29 eligible
instances — config sensitivity is low: on ~90% of instances all
three `--reasoning` settings give the same first-attempt outcome.

## Verdict: no winner

The best config (a, 19 multi-attempt passes) leads the next
best by **1 instance** (b: 18, c: 17) — below the frozen
≥3-instance threshold. The `--reasoning` axis is not shown to
matter on this tuning set; the differences are within noise.
Do not select a config on this evidence.

## Infra accounting

- `psf__requests-2317` infra in all three configs — expected:
  no earned preset (live-network P2P artifacts), excluded from
  rates by design.
- `psf__requests-1724` / `-1766` infra only in config_c, both at
  env validation P2P 78/79 — a single live-httpbin P2P flake
  (the same class of failure that excludes 2317). Not a
  config effect: both passed validation and ran in a/b.

## Limitations (carried from batch-limitations note)

No `--usage-file` token capture, so `exp_req_16_rho.compute_gate`
(±10%-of-median cost check) cannot run on this batch;
compute-matching rests on design (single `--reasoning` axis,
same profile/model). A re-fire with token capture is required
before any cost-matched claim.

## Next

Held-out set stays sealed. No config selection; if a
selection is needed, re-fire with `--usage-file` and a
pre-registered margin, or accept config_a as the nominal
default on first-attempt rate alone (not a declared winner).
