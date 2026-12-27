#!/bin/sh
# EXP REQ 14 test runner. Pins the deps the suite actually imports:
# pytest, plus fastapi/httpx for acceptance/test_acceptance.py (TestClient)
# and its meta-test, which re-runs that module in a subprocess inheriting
# this environment. Bare `uv run --with pytest` fails collection of the
# two acceptance_meta tests (ModuleNotFoundError: fastapi) — verified
# 2026-12-26: with --with fastapi --with httpx the suite is green.
# Usage: sh exp_req_14/run_tests.sh [extra pytest args]
cd "$(dirname "$0")/.." || exit 1
exec uv run --with pytest --with fastapi --with httpx \
  python -m pytest exp_req_14/ -q -p no:cacheprovider "$@"
