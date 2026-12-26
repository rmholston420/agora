# EXP REQ 16 — verdict criteria (frozen before batch results)

Frozen: 2026-12-26, before any config_a/b/c batch results were read.
Batch: 30-instance tuning set × 3 configs (config_a / config_b /
config_c in `ops/research/exp_req_16_configs.py`), Hermes `coder`
profile on mu_d (:8090), max-attempts 3 per instance, infra never
retried. `psf__requests-2317` has no earned preset — its rows are
expected infra and excluded from rates.

## Primary metric: first-attempt pass rate

`first_attempt_rate` = fraction of instances passing on attempt 1
(bucket `valid`, `attempts == 1`), computed over non-infra instances
only. Infra is a harness failure, never a model failure; counting it
as a model failure would punish configs for env problems they did
not cause.

## Secondary metric: multi-attempt pass rate

`multi_attempt_rate` = fraction passing within 3 attempts. Reported
alongside, never instead of, the primary — a config that wins only
on retries is a different claim than one that wins first try.

## Ranking rule

Rank configs by multi-attempt rate, tie-broken by first-attempt
rate, then by infra count (lower better). A config is declared the
winner only if it leads on multi-attempt by ≥ 3 instances (10 pts on
n=29); smaller gaps are reported as ties with the raw numbers.

## ρ (config sensitivity)

ρ = the share of non-infra instances whose outcome (pass/fail,
first-attempt) differs between at least one pair of configs. High ρ
means the config choice matters for this harness; ρ ≈ 0 means the
configs are interchangeable and the ranking is noise. Report ρ
alongside the ranking, not as a replacement for it.

## Validity gates

- A config's run is valid only if its batch completed all 30
  instances (infra rows allowed, missing rows are not).
- Any instance returning infra in ≥ 2 of 3 configs is flagged as a
  preset/harness problem and excluded from ρ (it measures the
  harness, not the configs).
- No held-out instance may appear in any batch artifact. The
  tuning-only assert in `exp_req_16_tuning_run.py` is the gate.

## Scoring

`ops/research/exp_req_16_score.py` parses the per-instance lines
(or `--out` JSON) from `~/exp-req-16-runs/config_*.log` and prints
rates + ranking. The verdict doc, written after all three configs
complete, must quote only numbers the scorer produced.
