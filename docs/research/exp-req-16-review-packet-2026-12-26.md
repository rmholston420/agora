# EXP REQ 16 — review packet (2026-12-26)

**Status:** code complete and fixture-proven; no live fire yet.
**Tree:** `b146219`. Suite: **49 passed**
(`pytest test_exp_req_16_*.py -q` from `ops/research/`).

## What this experiment asks

Does changing the *agent configuration* (profile, prompt, tool
set, model) change SWE-bench outcomes — and is that effect
large/stable enough to justify tuning, or is ρ (rank
correlation between config cost and config outcome across the
30-instance tuning set) too low to tune on?

Frozen decision tree (`exp_req_16_rho.py`):

| ρ | Verdict |
|---|---|
| > 0.80 | `b` — tune on cost/outcome trade-off |
| 0.50 – 0.80 | `c` — tune, with caution |
| < 0.50 | `a_or_c` — do not tune on this signal |

Compute gate: configs within ±10% of median config cost
(`MIN_CONFIGS = 3`); fails closed if fewer survive.

Frozen manifest (`docs/research/exp-req-16-manifest.json`,
frozen 2026-12-22, seed `exp-req-16/v1`): 30 tuning + 10
held-out (sealed) instances from `princeton-nlp/SWE-bench`
config `default`, split `test` (500). Tuning repos:
xarray ×4, pylint ×4, astropy ×4, requests ×4,
sphinx ×3, pytest ×3, scikit-learn ×3, seaborn ×2,
matplotlib, sympy, flask.

## The agent is Hermes Agent — nothing else

Operator correction 2026-12-26: Agora uses only Hermes Agent.
No OpenHands, no mini-swe, no mcl-lab engines. The earlier
Dec 24–25 docs framed this around a container engine; they
carry `CORRECTED 2026-12-26` headers and only the seed /
adapter / evaluation pieces carry over. The live path is:

```
hermes -p coder -z <prompt>   (cwd = seeded repo @ base_commit)
  → git apply test_patch
  → pytest FAIL_TO_PASS + PASS_TO_PASS
  → evaluate(): resolved iff all F2P pass AND no P2P regresses
```

## What is built (read these, in this order)

| File | Lines | What it does |
|---|---|---|
| `ops/research/exp_req_16_seed.py` | 67 | Clone repo, checkout exact `base_commit`; fail-closed, half-seeds removed. |
| `ops/research/exp_req_16_instance_adapter.py` | 116 | `load_instance` (full SWE-bench record → `Instance`), `instance_to_task`, `evaluate` (missing outcomes = failure, never imputed). |
| `ops/research/exp_req_16_hermes_driver.py` | 195 | `run_hermes`, `apply_test_patch`, `capture_patch`, `make_engine`; `run_tests_from_eval_script`, `run_tests_pytest_direct`, `run_tests_default` dispatcher. All fail-closed. |
| `ops/research/exp_req_16_live_runner.py` | 100 | Manifest-identity → dataset lookup → seed → engine. `--live` wires the Hermes driver. Exit codes: **0 pass, 1 judged fail, 2 infra** (fixed this cycle — infra was conflated with fail). |
| `ops/research/exp_req_16_rho.py` | 171 | Spearman ρ, compute gate, frozen decision tree. Pure computation. |
| `ops/research/exp_req_16_multiconfig.py` | 104 | Multi-config driver over the tuning set. |
| `ops/research/exp_req_16_tuning_run.py` | 141 | Tuning-run orchestration; consumes the live runner's exit codes. |
| `ops/research/exp_req_16_freeze_manifest.py` / `exp_req_16_verify.py` | 112 / 81 | Manifest freezing + verification. |

Tests: `ops/research/test_exp_req_16_*.py` (7 files, 49 tests,
all fake-runners / hermetic bare repos — zero model calls).

## What is proven

Real-record fixture smoke (2026-12-26, `psf__requests-1142`):
real GitHub clone at `base_commit`, real `test_patch` apply,
correct hermes argv/cwd, pytest-direct dispatch →
`run_instance(live=True)` returned `('valid', True)`.
Detail: `docs/research/exp-req-16-live-pipeline-smoke-2026-12-26.md`.

Key discovery this cycle: **current SWE-bench records carry no
`eval_script`** (the harness generates it at eval time), so
`run_tests_default` falls through to pytest-direct. The
eval-script path remains for records that do carry one.

## What is NOT proven

1. A real `hermes -p coder -z` edit on a seeded repo.
2. Real pytest execution — `sys.executable` must be a Python
   with the repo's deps installed. The tuning repos are
   era-pinned (requests 1.1/2.0, xarray 2022.09); environment
   setup is per-repo work, not a code blocker.

## Decisions needed from you

1. **Instance pick for the first live smoke.** Lightest is
   `psf/requests` (`psf__requests-1724`, v2.0, or
   `psf__requests-1142`, v1.1). Pick one, or say "your call".
2. **Environment approach.** (a) I build a per-repo venv
   installer for the picked repo and fire one smoke (needs
   preflight 9/9, clean tree, exclusive `:8090`; expect
   30–90 min including env setup); (b) you supply a prepared
   venv; (c) defer the live smoke until a tuning batch is
   worth firing end-to-end.
3. **GO for the smoke** once 1–2 are settled.

## How to verify it yourself

```bash
cd ~/dev/agora/ops/research
python3 -m pytest test_exp_req_16_hermes_driver.py \
  test_exp_req_16_live_runner.py test_exp_req_16_instance_adapter.py \
  test_exp_req_16_seed.py test_exp_req_16_multiconfig.py \
  test_exp_req_16_rho.py -q        # expect: 49 passed
python3 -m exp_req_16_live_runner --live definitely-not-an-instance
# expect exit 2 (infra), not 1
git log --oneline -- ops/research/exp_req_16*.py | head
```
