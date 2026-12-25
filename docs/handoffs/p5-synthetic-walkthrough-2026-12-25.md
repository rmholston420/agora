# P5 synthetic walkthrough — operator flow (2026-12-25)

End-to-end demonstration of the approved `p5-hierarchical-beta-binomial`
1.0.0 definition on a synthetic frozen input, run against the dev DB
(head `ev0094`) through the workflow core. Script:
`~/.hermes/cache/scratch/p5_walkthrough.py` (one-off, not repo code).

## Flow

1. Look up the definition by `(plugin_id, version)` — the dev-DB row
   registered and transitioned to `approved` on 2026-12-25
   (id `01a2ac8d-2fb7-751e-8624-59356ebf24c7`).
2. `queue_model_run` with a frozen manifest: 4 synthetic studies
   `[(8,10), (3,10), (9,12), (1,8)]`, sampler
   `{draws: 1000, tune: 1000, chains: 4}`, `seed: 42`.
3. `execute_model_run_job(model_run_id)` — approval check, plugin
   dispatch with manifest seed, result persisted.
4. Re-execute the same run id — replay short-circuit returns the
   persisted result unchanged.

## Observed result (run `01a2acca-a2c3-7b83-8436-0961ba5af542`)

- Row status: `completed`; plugin result status: `ok`.
- Population mean detection probability: mean 0.505, 94% HDI
  [0.274, 0.732] — partial pooling shrinks the per-study estimates
  (study 1: 0.365, study 3: 0.266) toward the population.
- Heterogeneity: `tau` mean 1.158 (94% HDI [0.191, 2.133]).
- Sampler diagnostics: max R-hat 1.0045, min ESS bulk 1396, min ESS
  tail 969, divergences 0, MCSE mu 0.0185 / tau 0.0130 / p 0.0031 —
  all gates pass (R-hat ≤ 1.01, ESS ≥ 400, zero divergences).
- Prior and posterior predictive checks stored; library versions
  recorded: pymc 6.5.1, arviz 1.4.0, numpy 2.5.5, scipy 1.18.1.
- Replay: identical `completed` status.

## Notes

- PyMC is imported lazily inside the `agora-statistics` worker only;
  the API process never imports it.
- An unapproved definition is denied before any sampling (covered by
  `tests/integration/test_statistics_p5.py`); a denied run is terminal,
  so the operator flow is approve-then-queue a fresh run.
- Gate failures persist `diagnostic_failure` (diagnostics only, no
  posterior claims); malformed/insufficient input persists
  `not_quantifiable`. Both are replay-safe.
