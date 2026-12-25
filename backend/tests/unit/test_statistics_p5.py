"""INT-EV-08: P5 hierarchical beta-binomial plugin (unit)."""

from __future__ import annotations

from agora.core.statistics import run_plugin
from agora.core.statistics_p5 import fit_hierarchical_beta_binomial

STUDIES = [
    {"detections": 8, "trials": 10},
    {"detections": 3, "trials": 10},
    {"detections": 9, "trials": 12},
    {"detections": 1, "trials": 8},
]


def test_single_study_is_not_quantifiable() -> None:
    result = fit_hierarchical_beta_binomial({"studies": [{"detections": 3, "trials": 5}]})
    assert result["status"] == "not_quantifiable"


def test_impossible_counts_are_not_quantifiable() -> None:
    result = fit_hierarchical_beta_binomial(
        {"studies": [{"detections": 6, "trials": 5}, {"detections": 1, "trials": 5}]}
    )
    assert result["status"] == "not_quantifiable"


def test_non_integer_counts_are_not_quantifiable() -> None:
    result = fit_hierarchical_beta_binomial(
        {"studies": [{"detections": 1.5, "trials": 5}, {"detections": 1, "trials": 5}]}
    )
    assert result["status"] == "not_quantifiable"


def test_bad_sampler_override_is_not_quantifiable() -> None:
    result = fit_hierarchical_beta_binomial({"studies": STUDIES, "sampler": {"draws": 0}})
    assert result["status"] == "not_quantifiable"


def test_fit_ok_with_diagnostics_and_predictive_checks() -> None:
    result = run_plugin(
        "p5-hierarchical-beta-binomial",
        {"studies": STUDIES, "sampler": {"draws": 1000, "tune": 1000, "chains": 4}},
        seed=42,
    )
    assert result["status"] == "ok", result
    assert 0.0 < result["population_mean_p"]["mean"] < 1.0
    assert result["population_mean_p"]["hdi_94_lo"] < result["population_mean_p"]["hdi_94_hi"]
    assert result["tau"]["mean"] > 0.0
    assert set(result["per_study_p"]) == {"0", "1", "2", "3"}
    assert result["posterior_predictive"]["observed_total_detections"] == 21
    assert result["prior_predictive"]["observed_total_detections"] == 21
    diag = result["sampler_diagnostics"]
    assert diag["max_rhat"] <= 1.01
    assert diag["min_ess_bulk"] >= 400
    assert diag["min_ess_tail"] >= 400
    assert diag["divergences"] == 0
    assert diag["seed"] == 42  # manifest seed threaded through run_plugin
    assert set(diag["library_versions"]) == {"pymc", "arviz", "numpy", "scipy"}
    # Generic registry diagnostics merged, not clobbered.
    assert result["diagnostics"]["plugin_id"] == "p5-hierarchical-beta-binomial"
