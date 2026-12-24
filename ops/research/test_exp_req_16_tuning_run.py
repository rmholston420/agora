import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp_req_16_tuning_run import (  # noqa: E402
    assert_tuning_only,
    fixture_runner,
    load_tuning,
    run_tuning,
)


def test_load_tuning_is_exactly_30():
    tuning = load_tuning()
    assert len(tuning) == 30
    assert all("instance_id" in t and "repo" in t for t in tuning)


def test_refuses_non_tuning_ids():
    tuning = load_tuning()
    with pytest.raises(ValueError, match="not a tuning instance"):
        assert_tuning_only("pydata__xarray-99999", tuning)


def test_fixture_run_scores_all_tuning_with_buckets():
    run = run_tuning(fixture_runner)
    assert len(run.results) == 30
    assert {r.bucket for r in run.results} <= {"valid", "task-failure"}
    assert 0.0 <= run.first_attempt_rate <= 1.0
    assert run.multi_attempt_rate == run.first_attempt_rate  # fixture runner never fails-then-passes


def test_multi_attempt_success_counted():
    calls = {"n": 0}

    def flaky(instance):
        calls["n"] += 1
        return ("valid", calls["n"] >= 2)

    run = run_tuning(flaky, tuning=[{"instance_id": "x__y-1"}])
    assert run.results[0].passed and run.results[0].attempts == 2
    assert run.results[0].first_attempt is False
    assert run.multi_attempt_rate == 1.0 and run.first_attempt_rate == 0.0


def test_infra_not_retried():
    def broken(instance):
        return "infra", False

    run = run_tuning(broken, tuning=[{"instance_id": "x__y-1"}])
    assert run.results[0].bucket == "infra" and run.results[0].attempts == 1
