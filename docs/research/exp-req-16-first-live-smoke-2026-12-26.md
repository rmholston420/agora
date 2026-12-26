# EXP REQ 16 — first live smoke: `pallets__flask-5014` PASS

Date: 2026-12-26. Instance: `pallets__flask-5014` (Flask 2.3.0.dev0,
base `7ee9ceb7`). FAIL_TO_PASS: 1 (`test_empty_name_not_allowed`,
added by the test patch). PASS_TO_PASS: 59. All in
`tests/test_blueprints.py`.

## Pipeline (all real, no fakes)

1. `materialize_seed` — clone `pallets/flask`, checkout exactly
   `base_commit`.
2. `setup_env` — venv on uv Python 3.11.15 (Flask 2.3 era), editable
   install, era pins (`Werkzeug<3.0`, `Jinja2<4`, `itsdangerous<3`,
   `click<9`, `blinker<2`, `MarkupSafe<3`), `pytest>=7,<9`.
3. `validate_env` — oracle invariant at `base_commit`: F2P 1/1
   failing, P2P 59/59 passing. `valid: True`.
4. `hermes -p coder -z` in the seed dir (mu_d on :8090) — added an
   empty-name `ValueError` guard in `Blueprint.__init__` and in
   `Blueprint.register` (`src/flask/blueprints.py`, +7 lines) plus a
   `CHANGES.rst` entry. The guard matches the upstream fix's shape.
5. Test patch applied (`git apply`, +5 lines to `tests/test_blueprints.py`).
6. `run_tests_pytest_direct` in the venv: **60/60 passed** (verified
   independently after the fire by re-running the node list).

Exit contract: runner returns 0 = pass / 1 = judged fail / 2 = infra;
the fire's log was empty (no env errors) and the process exited, and
the independent re-run confirms the judged pass.

## Bugs this fire exposed and fixed (all fixture-caught except #3/#4)

1. datasets-server returns `FAIL_TO_PASS`/`PASS_TO_PASS` as
   JSON-encoded strings — `load_instance` now decodes both forms,
   fail-closed on malformed JSON.
2. An unpinned editable install pulls today's dependency majors
   (Werkzeug 3.x) — `setup_env` takes era `pins` installed after the
   editable install; per-instance presets live in `ENV_PRESETS`.
3. FAIL_TO_PASS tests are often *added by the test patch*, so a
   combined F2P+P2P run at `base_commit` aborts collection on the
   missing node and poisons P2P — `validate_env` runs the sets
   separately; absent F2P at base counts as failing.
4. The pytest-result regex rejected parametrized ids containing `/`
   (e.g. `[-/-/]`) — loosened to any non-space token containing `::`.
5. The live runner re-materializes a fresh seed, so a pre-built
   `.venv` could never be detected — the runner now builds and
   validates the env itself before Hermes edits anything; invalid
   env = infra (exit 2), never a judged failure.

## What this does and does not prove

Proves: the full live path end-to-end — seed → era env → oracle
validation → Hermes edit → test patch → judged pass — on one real
instance. Does not prove: anything about ρ / config ranking (that
needs the 30-instance tuning set × ≥3 configs, and the compute
gate), or that Hermes resolves other instances. This is a smoke,
not a result.

Next: materialize the full 30-record tuning dataset (same
datasets-server `filter` recipe, one call per instance id), add era
presets for the other repos as their envs fail validation, then run
the tuning driver. Held-out set stays sealed.
