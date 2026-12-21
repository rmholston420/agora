# a-1 re-baseline on `mu_d` (2026-12-21)

Post-migration check that the a-1 pilot's A-arm baseline reproduces under
the new main model (`mu_d`, Muse-Glimmer-1.5-30B INT4-Q4_K on :8090,
via the `mu-d-main` profile). Same harness, same tasks/seeds/settings as
the 2026-12-15 pilot — only the model changed.

## Run

- Pre-flight: `ops/research/preflight.py` against PVID
  `01a29721-bf95-76a8-8029-20747be084c0` — all GREEN (endpoint equality,
  §21.5 tripwire open, ADR-0085 audit-only failover).
- Runner: `run_tier2_abc.py --arms A --model mu_d --tasks 03 06 18
  --seeds 3` (9 draws; head-salted prompts, temp 1.0 / top_p 0.95 /
  max_tokens 3000, pilot-identical). Two harness fixes landed first:
  `--model` parameterisation and `wait_for_slot` proceeding when the
  router's model-scoped `/metrics` returns 400.
- Output: `results-mu-d-rebaseline.jsonl`; scored with
  `score_tier2_ablation.py` → `a-1-scoring-report-mu-d-rebaseline.json`
  (canonical `a-1-scoring-report.json` re-generated from the pilot after).
- Wall time: ~2.2 min for all 9 draws. No truncation, no errors.

## Result

| | easy (03) | medium (06) | hard (18) | overall | cost/correct |
|---|---|---|---|---|---|
| qwen3.8-27b-code (pilot A) | 1.0 | 0.0 | 0.0 | 0.333 | 2,839 tok |
| `mu_d` (re-baseline A) | 1.0 | 0.0 | 0.0 | 0.333 | 3,955 tok |

Band profile identical. Seed variance identical (0.4714, structural).
`mu_d` spends ~39% more completion tokens per correct decision
(thinking-model reasoning burn) at the same correctness.

## Reading

The model-floor suspicion from the pilot readout is unchanged: medium and
hard fail on both models at single-shot, so deliberation depth (B/C/D)
remains the open question — and `mu_d`'s cost profile makes the
budget-match question sharper, not easier. A full fire (A/B/C + D) would
now be a *new* experiment on `mu_d`, not a continuation of the pilot
evidence. Decision (a)–(d) still with the operator.
