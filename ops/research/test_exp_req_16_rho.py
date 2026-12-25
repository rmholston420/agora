import pytest

from exp_req_16_rho import (
    compute_gate,
    compute_rho,
    decide,
    held_out_secondary,
    rankdata,
    spearman_rho,
)


def test_rankdata_ties_averaged():
    assert rankdata([10.0, 20.0, 20.0, 30.0]) == [1.0, 2.5, 2.5, 4.0]
    assert rankdata([3.0, 1.0, 2.0]) == [3.0, 1.0, 2.0]


def test_spearman_perfect_and_reversed():
    local = {"a": 0.9, "b": 0.7, "c": 0.5, "d": 0.3}
    assert spearman_rho(local, dict(local)) == pytest.approx(1.0)
    reversed_public = {"a": 0.3, "b": 0.5, "c": 0.7, "d": 0.9}
    assert spearman_rho(local, reversed_public) == pytest.approx(-1.0)


def test_spearman_requires_three_common_configs():
    with pytest.raises(ValueError, match="need >= 3"):
        spearman_rho({"a": 1.0, "b": 2.0}, {"a": 1.0, "b": 2.0, "c": 3.0})


def test_decide_boundaries():
    assert decide(0.81) == "b"
    assert decide(0.80) == "c"  # boundary belongs to hybrid, per frozen tree
    assert decide(0.50) == "c"
    assert decide(0.49) == "a_or_c"


def test_compute_gate_excludes_outlier_and_reports():
    gate = compute_gate({"a": 100.0, "b": 105.0, "c": 95.0, "d": 160.0})
    assert gate.matched == ("a", "b", "c")
    assert gate.excluded == ("d",)
    assert gate.median_cost == pytest.approx(102.5)


def test_compute_gate_rejects_when_too_few_match():
    with pytest.raises(ValueError, match="compute gate"):
        compute_gate({"a": 100.0, "b": 200.0, "c": 300.0})


def test_compute_rho_applies_gate_before_correlation():
    report = compute_rho(
        local30={"a": 0.9, "b": 0.7, "c": 0.5, "d": 0.95},
        public500={"a": 0.85, "b": 0.75, "c": 0.55, "d": 0.1},
        costs={"a": 100.0, "b": 102.0, "c": 98.0, "d": 170.0},
    )
    assert report.n_configs == 3
    assert report.excluded_configs == ("d",)
    assert report.rho == pytest.approx(1.0)
    assert report.decision == "b"


def test_held_out_secondary_survival_and_reversals():
    local = {"a": 0.9, "b": 0.7, "c": 0.5}
    survival, reversals = held_out_secondary(local, {"a": 0.85, "b": 0.75, "c": 0.6})
    assert survival is True and reversals == 0
    survival, reversals = held_out_secondary(local, {"b": 0.9, "a": 0.8, "c": 0.4})
    assert survival is False and reversals == 1


def test_compute_rho_with_held_out():
    report = compute_rho(
        local30={"a": 0.9, "b": 0.7, "c": 0.5},
        public500={"a": 0.85, "b": 0.75, "c": 0.55},
        held_out={"a": 0.8, "b": 0.6, "c": 0.7},
    )
    assert report.held_out_survival is True
    assert report.rank_reversals == 1
    assert report.as_dict()["decision"] == "b"
