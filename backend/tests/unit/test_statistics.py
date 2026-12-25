"""INT-EV-05 statistics plugin tests (pure)."""

from __future__ import annotations

import pytest

from agora.core.statistics import (
    p1_finite_exact,
    p2_beta_binomial,
    p3_temporal_order,
    p4_grouped_sensitivity,
    run_plugin,
)


def test_p1_exact_posterior() -> None:
    result = p1_finite_exact({"counts": [3, 1], "prior": [1.0, 1.0]})
    assert result["status"] == "ok"
    assert result["posterior"] == [0.666666666667, 0.333333333333]
    assert result["alpha"] == [4.0, 2.0]


def test_p1_empty_is_not_quantifiable() -> None:
    assert p1_finite_exact({"counts": [0, 0]})["status"] == "not_quantifiable"
    assert p1_finite_exact({"counts": []})["status"] == "not_quantifiable"


def test_p2_predictive() -> None:
    result = p2_beta_binomial({"detections": 3, "trials": 5})
    assert result["posterior_alpha"] == 4.0
    assert result["predictive_detection_probability"] == pytest.approx(4 / 7)


def test_p2_rejects_impossible() -> None:
    assert p2_beta_binomial({"detections": 6, "trials": 5})["status"] == "not_quantifiable"


def test_p3_disjoint_and_identical() -> None:
    assert p3_temporal_order({"interval_a": [0.0, 1.0], "interval_b": [2.0, 3.0]})["p_a_before_b"] == 1.0
    assert p3_temporal_order({"interval_a": [2.0, 3.0], "interval_b": [0.0, 1.0]})["p_a_before_b"] == 0.0
    assert p3_temporal_order({"interval_a": [0.0, 2.0], "interval_b": [0.0, 2.0]})["p_a_before_b"] == 0.5


def test_p3_overlapping_exact() -> None:
    # a ~ U(0,2), b ~ U(1,3): P(a<b) = 1/2 (a<1) + (1/4)[3a - a^2/2] from 1 to 2
    # = 0.5 + 0.375 = 0.875
    assert p3_temporal_order({"interval_a": [0.0, 2.0], "interval_b": [1.0, 3.0]})["p_a_before_b"] == 0.875


def test_p4_heterogeneity_flag() -> None:
    result = p4_grouped_sensitivity({"groups": {"g1": [9, 1], "g2": [1, 9]}})
    assert result["status"] == "ok"
    assert result["sensitive"] is True
    assert result["pooled"] == [0.5, 0.5]


def test_unknown_plugin_denied() -> None:
    assert run_plugin("model-supplied", {})["status"] == "denied"
    assert run_plugin("p1-finite-exact", {"counts": [1, 1]})["status"] == "ok"
