# INT-EV-08 — P5 hierarchical beta-binomial (first reviewed P5 model)

Date: 2026-12-25. Executor: Hermes (per ADR-0093 §1 amendment; the
verification pass below is a separate Hermes pass, not independent
human review — human scientific review and operator approval remain
required before any definition is approved for production use).

## Model

Plugin `p5-hierarchical-beta-binomial` (`backend/src/agora/core/statistics_p5.py`),
registered in the `PLUGINS` allowlist in `core/statistics.py`.

```
y_i ~ Binomial(n_i, p_i)
logit(p_i) = mu + u_i,  u_i = tau * z_i,  z_i ~ Normal(0, 1)  (non-centered)
mu  ~ Normal(0, 2.5)
tau ~ HalfNormal(1)
```

Partial-pooling generalisation of P2; replaces P4's ad-hoc spread
flag with a heterogeneity posterior. Exact binomial likelihood at
small *n* — no two-stage normal approximation.

## Sampler & gates

- PyMC NUTS, 4 chains, 1000 warmup / 1000 draws, `target_accept=0.95`,
  seed from the frozen manifest (threaded through `run_plugin` →
  `execute_model_run_job`); `sampler` input may override draws/tune/
  chains/target_accept.
- Gates: max R-hat ≤ 1.01, min bulk ESS ≥ 400, min tail ESS ≥ 400,
  zero divergences. Any failure → `diagnostic_failure` with
  diagnostics only (no posterior claims); malformed/insufficient
  inputs → `not_quantifiable`.
- Outputs: population mean detection probability (integrated over
  the random-effect distribution), shrunken per-study `p_i`, 94% HDIs,
  MCSE, prior + posterior predictive summaries, sampler settings,
  seed, and library versions.
- PyMC/ArviZ are imported lazily inside the fit function — the API
  process never loads them; only the `agora-statistics` DBOS worker
  executes this plugin.
- Definitions ship `unapproved`; the workflow approval gate denies
  unapproved definitions before sampling. A denied run is terminal
  (replay short-circuit) — approve, then queue a fresh run.
- `diagnostic_failure` added to the workflow replay short-circuit so
  a failed-gate run is never silently re-sampled.

## Dependencies

`uv add 'scipy>=1.14' 'pymc>=5.20' 'arviz>=0.19'` → PyMC 6.5.1,
scipy 1.18.1, arviz 1.4.0, numpy 2.5.5. This is the adoption the
2026-12-25 lockfile review had deferred pending a reviewed model.
(ArviZ 1.4 API notes found in implementation: `az.hdi(..., prob=...)`
not `hdi_prob=`; prior predictive lives under the `prior_predictive`
group.)

## Verification (actual results)

- `pytest tests/unit/test_statistics_p5.py tests/integration/test_statistics_p5.py -q` → **6 passed** (5 warnings in 4.61s).
- Regression: `pytest tests/unit/test_statistics.py tests/integration/test_statistics.py tests/integration/test_statistics_dbos_e2e.py tests/unit/test_statistics_p5.py tests/integration/test_statistics_p5.py -q` → **17 passed**.
- `ruff check src/ tests/` → all passed; `ruff format --check` on the 6 touched files → clean; `mypy src/` → no issues (163 files).

## Limitations

- Test fixtures use 4 synthetic studies at the production sampler
  budget; real frozen-input behaviour is unproven until a live run.
- First divergence at 400 draws was fixed by the non-centered
  parameterization; gate calibration on real heterogeneity remains
  to be observed.
- The definition is `unapproved` — no production run is possible
  until a human operator approves it.
