# EXP REQ 16 era-preset survey (2026-12-26)

Grounding for per-instance `ENV_PRESETS` beyond the proven
`pallets__flask-5014` (uv Python 3.11.15 + era pins). Grounded in
the materialized 30-record tuning dataset (`/tmp/exp-req-16-tuning.jsonl`,
`exp_req_16_tuning_dataset.py`) plus `python_requires` probed at each
repo's `base_commit` via raw GitHub (2026-12-26).

## Findings

- **All 11 tuning repos predate Python 3.12 support.** Every probed
  `python_requires` is `>=3.5`–`>=3.7`; several repos (astropy 3.1,
  scikit-learn 0.20/0.22, sympy 1.6, pytest 5.x, pylint 2.9) are
  3.7–3.9 era. The default `python3.12` preset will fail validation
  for most of the tuning set, exactly as it did for Flask 2.3.
- **Host tooling:** uv has 3.12.14 / 3.11.15 installed; 3.10.20,
  3.9.25, 3.8.20 are downloadable on demand (`uv python install`).
  Presets should pin an explicit uv Python per repo, not rely on the
  system interpreter.
- **Test-volume spread is wide:** PASS_TO_PASS ranges 0
  (`pylint-4551`) to 786 (`matplotlib-25287`), FAIL_TO_PASS 1–20.
  `matplotlib` (C extensions) and `astropy`/`scikit-learn` (compiled
  deps) are the highest-risk env builds; `pytest` (pure Python) and
  `sphinx` are the lowest-risk next presets after Flask.

## Preset order (build + `validate_env` one repo at a time)

1. `pytest-dev/pytest` (v5.4, 3 F2P + 58 P2P) — pure Python; pin
   Python 3.8/3.9 + era pins for `py`/`attrs`.
2. `sphinx-doc/sphinx` (v3.5, 2 F2P + 1 P2P) — small; pin 3.9.
3. `pylint-dev/pylint` (v3.0, 1 F2P + 18 P2P) — pin 3.10.
4. `pydata/xarray` (2022.09) — pin 3.10 + `pandas<2`, `numpy<1.25`.
5. `mwaskom/seaborn` (0.12) — pin 3.10 + matplotlib/pandas era pins.
6. `sympy/sympy` (1.6) — pin 3.8.
7. `astropy`, `scikit-learn`, `matplotlib` — last; compiled deps,
   expect multi-attempt env builds.

Rule (from the Flask build): add a preset only after `validate_env`
returns `valid: True` on a real clone. Never guess pins — each
preset is earned by a passing oracle check.
