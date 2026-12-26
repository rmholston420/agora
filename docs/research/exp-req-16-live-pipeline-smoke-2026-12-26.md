# EXP REQ 16 — live pipeline smoke (fixture form), 2026-12-26

What was proven against a **real** SWE-bench record
(`psf__requests-1142`, base_commit `22623bd8…`, 62 FAIL_TO_PASS +
320 PASS_TO_PASS, no `eval_script` on the HF parquet record):

- `load_instance` on the real record — `eval_script` absent, as
  expected; dispatcher falls through to pytest-direct.
- Real seed clone from GitHub at the exact `base_commit`.
- Real `git apply` of the instance's `test_patch`.
- Hermes driver argv `hermes -p coder -z <prompt>` with cwd at the
  seed dir (fake runner, no model call).
- `run_tests_default` → pytest-direct (fake runner marking all
  required tests PASSED).
- `evaluate()` → `run_instance(live=True)` returned `('valid', True)`.

## Still unproven (next fire, not done)

1. A real `hermes -p coder -z` edit on the seeded repo.
2. Real pytest execution — requires a per-repo environment
   (`sys.executable` with the repo's deps). The tuning set's
   requests instances are versions 1.1 / 2.0 (era-pinned suites);
   environment setup is per-repo work, not a code blocker.

Preconditions for that fire: 9/9 preflight, clean tree, exclusive
`:8090`, and a seed venv with the repo's test deps installed.
