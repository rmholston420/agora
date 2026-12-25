"""ADR-0093 statistics registry (pure-Python, P1-P4; P5 sampler).

Plugins are trusted, allowlisted functions over frozen inputs — never
model-supplied code. Every result carries diagnostics; insufficient
data yields ``not_quantifiable`` rather than a fabricated number.
No p-to-Bayes-factor conversion, no prestige arithmetic, and a
posterior is never reused as a likelihood.

P1 finite discrete exact (Dirichlet-multinomial posterior).
P2 beta-binomial detection probability.
P3 temporal order probability for uniform intervals (exact, via
   sorted breakpoints; both densities are constant per segment and
   P(B > a) is linear in a, so the trapezoid integral is exact).
P4 grouped sensitivity (per-group P1 posterior vs pooled, flagging
   heterogeneity above a fixed threshold).
P5 hierarchical beta-binomial (PyMC/NUTS, partial pooling across
   studies; see ``agora.core.statistics_p5`` — lazy imports, worker
   only, definitions ship unapproved).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from agora.core.statistics_p5 import fit_hierarchical_beta_binomial

HETEROGENEITY_THRESHOLD = 0.2


def _not_quantifiable(reason: str) -> dict[str, Any]:
    return {"status": "not_quantifiable", "reason": reason}


def _check_counts(counts: Any) -> list[int] | None:
    if not isinstance(counts, list) or not counts:
        return None
    if any(not isinstance(c, int) or isinstance(c, bool) or c < 0 for c in counts):
        return None
    return counts


def p1_finite_exact(inputs: dict[str, Any]) -> dict[str, Any]:
    counts = _check_counts(inputs.get("counts"))
    if counts is None or sum(counts) == 0:
        return _not_quantifiable("P1 requires non-empty non-negative counts with a positive total")
    prior = inputs.get("prior", [1.0] * len(counts))
    if (
        not isinstance(prior, list)
        or len(prior) != len(counts)
        or any(not isinstance(p, (int, float)) or p <= 0 for p in prior)
    ):
        return _not_quantifiable("P1 prior must be a positive vector matching counts")
    alpha = [float(p) + c for p, c in zip(prior, counts, strict=True)]
    total = sum(alpha)
    return {
        "status": "ok",
        "plugin": "p1-finite-exact",
        "posterior": [round(a / total, 12) for a in alpha],
        "alpha": alpha,
        "total": total,
        "entropy": round(-sum((a / total) * math.log(a / total) for a in alpha), 12),
    }


def p2_beta_binomial(inputs: dict[str, Any]) -> dict[str, Any]:
    detections = inputs.get("detections")
    trials = inputs.get("trials")
    if (
        not isinstance(detections, int)
        or not isinstance(trials, int)
        or isinstance(detections, bool)
        or isinstance(trials, bool)
        or trials <= 0
        or not 0 <= detections <= trials
    ):
        return _not_quantifiable("P2 requires integer 0 <= detections <= trials, trials > 0")
    alpha0 = float(inputs.get("prior_alpha", 1.0))
    beta0 = float(inputs.get("prior_beta", 1.0))
    if alpha0 <= 0 or beta0 <= 0:
        return _not_quantifiable("P2 prior parameters must be positive")
    alpha, beta = alpha0 + detections, beta0 + (trials - detections)
    return {
        "status": "ok",
        "plugin": "p2-beta-binomial",
        "posterior_alpha": alpha,
        "posterior_beta": beta,
        "predictive_detection_probability": round(alpha / (alpha + beta), 12),
    }


def _interval_probability(interval: Any) -> tuple[float, float] | None:
    if (
        not isinstance(interval, (list, tuple))
        or len(interval) != 2
        or any(not isinstance(x, (int, float)) for x in interval)
        or interval[0] >= interval[1]
    ):
        return None
    return float(interval[0]), float(interval[1])


def p3_temporal_order(inputs: dict[str, Any]) -> dict[str, Any]:
    a = _interval_probability(inputs.get("interval_a"))
    b = _interval_probability(inputs.get("interval_b"))
    if a is None or b is None:
        return _not_quantifiable("P3 requires two [lo, hi] intervals with lo < hi")
    (a_lo, a_hi), (b_lo, b_hi) = a, b
    points = sorted({a_lo, a_hi, b_lo, b_hi})
    prob = 0.0
    for lo, hi in zip(points, points[1:], strict=False):
        if hi <= a_lo or lo >= a_hi:
            continue
        seg_lo, seg_hi = max(lo, a_lo), min(hi, a_hi)
        if seg_hi <= seg_lo:
            continue
        density_a = 1.0 / (a_hi - a_lo)

        def p_b_after(x: float) -> float:
            if x <= b_lo:
                return 1.0
            if x >= b_hi:
                return 0.0
            return (b_hi - x) / (b_hi - b_lo)

        # Integral of density_a * p_b_after over the segment; p_b_after
        # is linear here, so the trapezoid rule is exact.
        prob += density_a * (seg_hi - seg_lo) * (p_b_after(seg_lo) + p_b_after(seg_hi)) / 2.0
    return {
        "status": "ok",
        "plugin": "p3-temporal-order",
        "p_a_before_b": round(min(max(prob, 0.0), 1.0), 12),
    }


def p4_grouped_sensitivity(inputs: dict[str, Any]) -> dict[str, Any]:
    groups = inputs.get("groups")
    if not isinstance(groups, dict) or not groups:
        return _not_quantifiable("P4 requires a non-empty groups mapping of counts")
    parsed: dict[str, list[int]] = {}
    for name, counts in groups.items():
        checked = _check_counts(counts)
        if checked is None or sum(checked) == 0:
            return _not_quantifiable(f"group {name!r} has invalid or empty counts")
        parsed[name] = checked
    widths = {len(c) for c in parsed.values()}
    if len(widths) != 1:
        return _not_quantifiable("P4 groups must share the same outcome width")
    per_group: dict[str, dict[str, Any]] = {}
    for name, counts in parsed.items():
        result = p1_finite_exact({"counts": counts})
        if result["status"] != "ok":
            return _not_quantifiable(f"group {name!r} failed P1")
        per_group[name] = result
    pooled_counts = [sum(counts[i] for counts in parsed.values()) for i in range(widths.pop())]
    pooled = p1_finite_exact({"counts": pooled_counts})
    spread = max(
        max(per_group[name]["posterior"][i] for name in per_group)
        - min(per_group[name]["posterior"][i] for name in per_group)
        for i in range(len(next(iter(per_group.values()))["posterior"]))
    )
    return {
        "status": "ok",
        "plugin": "p4-grouped-sensitivity",
        "per_group": {name: r["posterior"] for name, r in per_group.items()},
        "pooled": pooled["posterior"],
        "heterogeneity": round(spread, 12),
        "sensitive": bool(spread > HETEROGENEITY_THRESHOLD),
    }


PluginFn = Callable[[dict[str, Any]], dict[str, Any]]

PLUGINS: dict[str, tuple[PluginFn, dict[str, str], dict[str, str]]] = {
    "p1-finite-exact": (
        p1_finite_exact,
        {"counts": "list[int]", "prior": "list[float] (optional)"},
        {"posterior": "list[float]", "alpha": "list[float]", "entropy": "float"},
    ),
    "p2-beta-binomial": (
        p2_beta_binomial,
        {"detections": "int", "trials": "int", "prior_alpha": "float", "prior_beta": "float"},
        {"posterior_alpha": "float", "posterior_beta": "float", "predictive_detection_probability": "float"},
    ),
    "p3-temporal-order": (
        p3_temporal_order,
        {"interval_a": "[lo, hi]", "interval_b": "[lo, hi]"},
        {"p_a_before_b": "float"},
    ),
    "p4-grouped-sensitivity": (
        p4_grouped_sensitivity,
        {"groups": "dict[str, list[int]]"},
        {"per_group": "dict[str, list[float]]", "pooled": "list[float]", "sensitive": "bool"},
    ),
    "p5-hierarchical-beta-binomial": (
        fit_hierarchical_beta_binomial,
        {
            "studies": "list[{detections: int, trials: int}] (>= 2)",
            "sampler": "dict (optional: draws/tune/chains/target_accept)",
            "seed": "int (optional)",
        },
        {
            "mu": "dict (mean, hdi_94_lo/hi)",
            "tau": "dict (mean, hdi_94_lo/hi)",
            "population_mean_p": "dict (mean, hdi_94_lo/hi)",
            "per_study_p": "dict[str, dict]",
            "prior_predictive": "dict",
            "posterior_predictive": "dict",
            "sampler_diagnostics": "dict",
        },
    ),
}


def run_plugin(plugin_id: str, inputs: dict[str, Any], *, seed: int | None = None) -> dict[str, Any]:
    """Run an allowlisted plugin; unknown ids are denied, never executed.

    ``seed`` (from the frozen manifest) is passed through to plugins
    that accept it — currently P5 only — so sampler runs are
    reproducible. Plugin-supplied ``diagnostics`` are merged, never
    overwritten.
    """
    entry = PLUGINS.get(plugin_id)
    if entry is None:
        return {"status": "denied", "reason": f"plugin {plugin_id!r} is not allowlisted"}
    fn = entry[0]
    if seed is not None and "seed" not in inputs and plugin_id == "p5-hierarchical-beta-binomial":
        inputs = {**inputs, "seed": seed}
    result = fn(inputs)
    diagnostics = dict(result.get("diagnostics") or {})
    diagnostics.update({"plugin_id": plugin_id, "input_keys": sorted(inputs)})
    result["diagnostics"] = diagnostics
    return result
