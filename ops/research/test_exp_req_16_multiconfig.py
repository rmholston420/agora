import pytest

from exp_req_16_multiconfig import CONFIGS, decide_from_rates, make_fixture_runner, run_multi_config
from exp_req_16_rho import RhoReport


def test_fixture_multi_config_covers_30_instances_per_config():
    result = run_multi_config({c: make_fixture_runner(c) for c in CONFIGS})
    assert set(result.local30) == set(CONFIGS)
    for config in CONFIGS:
        assert len(result.runs[config].results) == 30
        assert 0.0 <= result.local30[config] <= 1.0


def test_fixture_configs_are_not_all_identical():
    result = run_multi_config({c: make_fixture_runner(c) for c in CONFIGS})
    assert len(set(result.local30.values())) > 1


def test_missing_runner_refused():
    with pytest.raises(ValueError, match="missing runners"):
        run_multi_config({"config_a": make_fixture_runner("config_a")})


def test_decide_from_rates_returns_rho_report():
    result = run_multi_config({c: make_fixture_runner(c) for c in CONFIGS})
    public500 = {"config_a": 0.62, "config_b": 0.55, "config_c": 0.48}
    report = decide_from_rates(result, public500, costs={"config_a": 100.0,
                                                         "config_b": 100.0,
                                                         "config_c": 100.0})
    assert isinstance(report, RhoReport)
    assert report.decision in ("b", "c", "a_or_c")


def test_decide_with_cost_outlier_fails_closed():
    # With exactly 3 configs, one outlier leaves < MIN_CONFIGS matched;
    # the gate must raise rather than decide on 2 configs.
    result = run_multi_config({c: make_fixture_runner(c) for c in CONFIGS})
    public500 = {"config_a": 0.62, "config_b": 0.55, "config_c": 0.48}
    with pytest.raises(ValueError, match="compute gate leaves 2 configs"):
        decide_from_rates(result, public500, costs={"config_a": 100.0,
                                                    "config_b": 100.0,
                                                    "config_c": 999.0})
