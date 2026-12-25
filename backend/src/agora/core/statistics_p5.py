"""ADR-0093 INT-EV-08: P5 hierarchical beta-binomial sampler plugin.

The first reviewed P5 model. Per study/group *i*::

    y_i ~ Binomial(n_i, p_i)
    logit(p_i) = mu + u_i,   u_i ~ Normal(0, tau)
    mu ~ Normal(0, 2.5)      (weakly informative, logit scale)
    tau ~ HalfNormal(1)      (weakly informative heterogeneity)

This is the partial-pooling generalisation of P2 (single-study
beta-binomial) and replaces P4's ad-hoc spread flag with a posterior
for ``tau``. It is a *trusted, allowlisted* plugin over frozen
inputs — never model-supplied code. PyMC/ArviZ are imported lazily
inside :func:`fit_hierarchical_beta_binomial` so the API process
never loads them; only the ``agora-statistics`` DBOS worker executes
this plugin.

Failure discipline (spec §659): any failed convergence/divergence
gate yields ``diagnostic_failure`` with diagnostics only — no
posterior claims. Insufficient or malformed data yields
``not_quantifiable``. Definitions ship ``unapproved`` and never
execute until operator-approved.
"""

from __future__ import annotations

import math
from typing import Any

# Production sampler settings; a frozen run may override them via the
# ``sampler`` input key (recorded in the manifest). Defaults are the
# spec's operational gates' natural companions: 4 chains, enough draws
# for bulk/tail ESS >= 400 on two scalar parameters.
DEFAULT_SAMPLER: dict[str, Any] = {
    "draws": 1000,
    "tune": 1000,
    "chains": 4,
    "target_accept": 0.95,
}

R_HAT_MAX = 1.01
ESS_MIN = 400


def _not_quantifiable(reason: str) -> dict[str, Any]:
    return {"status": "not_quantifiable", "reason": reason}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_inputs(inputs: dict[str, Any]) -> tuple[list[tuple[int, int]], dict[str, Any]] | dict[str, Any]:
    studies = inputs.get("studies")
    if not isinstance(studies, list) or len(studies) < 2:
        return _not_quantifiable("P5 requires at least 2 studies with detections/trials")
    parsed: list[tuple[int, int]] = []
    for study in studies:
        if not isinstance(study, dict):
            return _not_quantifiable("each study must be a {detections, trials} mapping")
        detections, trials = study.get("detections"), study.get("trials")
        if (
            not isinstance(detections, int)
            or isinstance(detections, bool)
            or not isinstance(trials, int)
            or isinstance(trials, bool)
        ):
            return _not_quantifiable("study detections and trials must be integers")
        if trials <= 0 or not 0 <= detections <= trials:
            return _not_quantifiable("study trials must be > 0 and 0 <= detections <= trials")
        parsed.append((detections, trials))
    sampler = dict(DEFAULT_SAMPLER)
    override = inputs.get("sampler")
    if override is not None:
        if not isinstance(override, dict):
            return _not_quantifiable("sampler override must be a mapping")
        for key in ("draws", "tune", "chains"):
            if key in override:
                if not _is_int(override[key]) or override[key] <= 0:
                    return _not_quantifiable(f"sampler.{key} must be a positive integer")
                sampler[key] = override[key]
        if "target_accept" in override:
            if not isinstance(override["target_accept"], (int, float)) or isinstance(
                override["target_accept"], bool
            ):
                return _not_quantifiable("sampler.target_accept must be a number in (0, 1)")
            if not 0 < float(override["target_accept"]) < 1:
                return _not_quantifiable("sampler.target_accept must be in (0, 1)")
            sampler["target_accept"] = float(override["target_accept"])
    return parsed, sampler


def _logistic(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    exp_x = math.exp(x)
    return exp_x / (1.0 + exp_x)


def fit_hierarchical_beta_binomial(inputs: dict[str, Any]) -> dict[str, Any]:
    """Fit the hierarchical beta-binomial; see module docstring.

    ``inputs``: ``studies`` (list of ``{detections, trials}``),
    optional ``sampler`` overrides, optional ``seed`` (the workflow
    passes the manifest seed through ``run_plugin``; an explicit
    ``seed`` input wins if both are present).
    """
    import importlib.metadata as metadata

    import numpy as np
    import pymc as pm

    validated = _validate_inputs(inputs)
    if isinstance(validated, dict):  # a not_quantifiable verdict
        return validated
    studies, sampler = validated
    y = np.array([d for d, _ in studies], dtype="int64")
    n = np.array([t for _, t in studies], dtype="int64")
    seed = inputs.get("seed", 1234)
    if not _is_int(seed):
        return _not_quantifiable("seed must be an integer")

    with pm.Model():
        mu = pm.Normal("mu", mu=0.0, sigma=2.5)
        tau = pm.HalfNormal("tau", sigma=1.0)
        # Non-centered: u = tau * z removes the funnel that otherwise
        # produces divergences at small tau.
        z = pm.Normal("z", mu=0.0, sigma=1.0, shape=len(studies))
        u = pm.Deterministic("u", tau * z)
        p = pm.Deterministic("p", pm.math.sigmoid(mu + u))
        pm.Binomial("y", n=n, p=p, observed=y)
        prior_pred = pm.sample_prior_predictive(draws=200, random_seed=seed + 1)
        idata = pm.sample(
            draws=sampler["draws"],
            tune=sampler["tune"],
            chains=sampler["chains"],
            target_accept=sampler["target_accept"],
            random_seed=seed,
            progressbar=False,
            return_inferencedata=True,
            compute_convergence_checks=False,
        )
        post_pred = pm.sample_posterior_predictive(
            idata, var_names=["y"], random_seed=seed + 2, progressbar=False
        )

    import arviz as az

    # Population mean detection probability: integrate logistic(mu + u)
    # over u ~ N(0, tau) per posterior draw (fixed-seed Monte Carlo).
    mu_draws = np.asarray(idata.posterior["mu"]).ravel()
    tau_draws = np.asarray(idata.posterior["tau"]).ravel()
    rng = np.random.default_rng(seed + 3)
    u_star = rng.normal(0.0, 1.0, size=(len(mu_draws), 200)) * tau_draws[:, None]
    p_pop = np.mean(1.0 / (1.0 + np.exp(-(mu_draws[:, None] + u_star))), axis=1)

    def _summary(values: np.ndarray) -> dict[str, float]:
        hdi = np.asarray(az.hdi(values.reshape(1, -1), prob=0.94)).reshape(-1)
        return {
            "mean": round(float(np.mean(values)), 6),
            "hdi_94_lo": round(float(hdi[0]), 6),
            "hdi_94_hi": round(float(hdi[1]), 6),
        }

    # Convergence diagnostics over the reported scalars + per-study p.
    rhat = az.rhat(idata, group="posterior")
    ess_bulk = az.ess(idata, group="posterior", method="bulk")
    ess_tail = az.ess(idata, group="posterior", method="tail")
    mcse = az.mcse(idata, group="posterior", method="mean")
    diverging = int(np.asarray(idata.sample_stats["diverging"]).sum())
    scalar_names = ["mu", "tau", "p"]
    max_rhat = float(max(float(rhat[name].max()) for name in scalar_names))
    min_ess_bulk = int(min(int(ess_bulk[name].min()) for name in scalar_names))
    min_ess_tail = int(min(int(ess_tail[name].min()) for name in scalar_names))
    diagnostics: dict[str, Any] = {
        "sampler": sampler,
        "seed": seed,
        "max_rhat": round(max_rhat, 4),
        "min_ess_bulk": min_ess_bulk,
        "min_ess_tail": min_ess_tail,
        "divergences": diverging,
        "mcse": {name: round(float(mcse[name].max()), 6) for name in scalar_names},
        "library_versions": {lib: metadata.version(lib) for lib in ("pymc", "arviz", "numpy", "scipy")},
    }
    if max_rhat > R_HAT_MAX or min_ess_bulk < ESS_MIN or min_ess_tail < ESS_MIN or diverging:
        return {
            "status": "diagnostic_failure",
            "reason": (
                f"sampler gates failed: max_rhat={max_rhat:.4f} (<= {R_HAT_MAX}), "
                f"min_ess_bulk={min_ess_bulk} (>= {ESS_MIN}), "
                f"min_ess_tail={min_ess_tail} (>= {ESS_MIN}), divergences={diverging} (== 0)"
            ),
            "sampler_diagnostics": diagnostics,
        }

    def _ppc_summary(pred_idata: Any, *, group: str) -> dict[str, float]:
        totals = np.asarray(pred_idata[group]["y"]).sum(axis=-1)
        observed = int(y.sum())
        return {
            "observed_total_detections": observed,
            "predictive_mean_total": round(float(np.mean(totals)), 4),
            "predictive_fraction_at_or_below_observed": round(float(np.mean(totals <= observed)), 4),
        }

    p_draws = np.asarray(idata.posterior["p"])  # (chain, draw, study)
    return {
        "status": "ok",
        "mu": _summary(mu_draws),
        "tau": _summary(tau_draws),
        "population_mean_p": _summary(p_pop),
        "per_study_p": {str(i): _summary(p_draws[:, :, i].ravel()) for i in range(len(studies))},
        "prior_predictive": _ppc_summary(prior_pred, group="prior_predictive"),
        "posterior_predictive": _ppc_summary(post_pred, group="posterior_predictive"),
        "sampler_diagnostics": diagnostics,
    }
