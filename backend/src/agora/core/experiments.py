"""ADR-0090: debate-triggered experiments — pure core.

No I/O, no DB, no DBOS. Three mechanical gates, all unit-testable:

* :func:`assess_feasibility` — can this plan run at all? Typed
  denials, never a guess. Infeasible is a first-class outcome.
* :func:`freeze_plan` / :func:`verify_frozen` — pre-registration.
  The frozen hash is the comparability anchor: any post-freeze edit
  invalidates the run.
* :func:`validate_result` / :func:`result_decision` — mechanical
  result validation (declared metrics only, plan-hash match,
  explicit status) and the pre-registered decision rule. Success
  and staleness are never inferred from absence of evidence.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class ExperimentKind(StrEnum):
    code = "code"  # implement + run a program against a claim
    simulation = "simulation"  # model-based simulation
    analysis = "analysis"  # analysis of existing evidence/data only


@dataclass(frozen=True)
class Arm:
    name: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExperimentPlan:
    """A pre-registered experiment proposal (ADR-0090 §1–3)."""

    kind: ExperimentKind
    claim_id: str
    hypothesis: str
    prediction: str  # falsifiable: what must happen if the claim holds
    null: str  # what the control / no-effect condition predicts
    arms: tuple[Arm, ...]
    metrics: tuple[str, ...]  # declared measurement names, frozen
    threshold: float  # pre-registered decision threshold on the primary metric
    seeds: tuple[int, ...]
    budget_tokens: int
    max_wall_seconds: int
    egress_allowlist: tuple[str, ...] = ()
    gpu_exclusive: bool = False
    sandbox_only: bool = True

    @property
    def primary_metric(self) -> str:
        return self.metrics[0]


@dataclass(frozen=True)
class Feasibility:
    feasible: bool
    denials: tuple[str, ...] = ()

    def require(self) -> None:
        if not self.feasible:
            raise ValueError("infeasible experiment: " + "; ".join(self.denials))


def assess_feasibility(plan: ExperimentPlan) -> Feasibility:
    """Mechanical feasibility gate. Every denial is a typed code."""
    d: list[str] = []
    if not plan.hypothesis.strip():
        d.append("hypothesis_empty")
    if not plan.prediction.strip():
        d.append("prediction_missing")
    if not plan.null.strip():
        d.append("null_missing")
    if not plan.metrics:
        d.append("no_metrics_declared")
    # Arm-param shape per kind — the same contract the executor enforces;
    # a proposal missing it is infeasible, not a wasted execution.
    if plan.kind == ExperimentKind.code:
        for arm in plan.arms:
            script = arm.params.get("script")
            if not isinstance(script, str) or not script.strip():
                d.append(f"code_arm_script_missing:{arm.name}")
    elif plan.kind == ExperimentKind.analysis:
        for arm in plan.arms:
            values = arm.params.get("values")
            if not isinstance(values, list) or not values:
                d.append(f"analysis_arm_values_missing:{arm.name}")
    # Single-arm plans need a control condition via the null; require
    # the null to be explicitly distinguishable.
    if len(plan.arms) < 2 and (len(plan.arms) != 1 or not plan.null.strip()):
        d.append("need_two_arms_or_control")
    if len(set(a.name for a in plan.arms)) != len(plan.arms):
        d.append("duplicate_arm_names")
    if not plan.seeds:
        d.append("no_seeds_declared")
    if plan.budget_tokens <= 0:
        d.append("budget_not_positive")
    if plan.max_wall_seconds <= 0:
        d.append("wall_time_not_positive")
    if not plan.sandbox_only:
        d.append("sandbox_only_required")
    if plan.kind == ExperimentKind.analysis and plan.gpu_exclusive:
        # Analysis runs over declared values only; it never touches a GPU.
        d.append("gpu_exclusive_requires_gpu_kind")
    if plan.kind == ExperimentKind.code and not plan.egress_allowlist:
        # Code experiments need an explicit egress decision, even if empty.
        d.append("egress_allowlist_undeclared")
    return Feasibility(feasible=not d, denials=tuple(d))


def _canonical(plan: ExperimentPlan) -> str:
    payload = {
        "kind": plan.kind.value,
        "claim_id": plan.claim_id,
        "hypothesis": plan.hypothesis,
        "prediction": plan.prediction,
        "null": plan.null,
        "arms": [{"name": a.name, "params": a.params} for a in plan.arms],
        "metrics": list(plan.metrics),
        "threshold": plan.threshold,
        "seeds": list(plan.seeds),
        "budget_tokens": plan.budget_tokens,
        "max_wall_seconds": plan.max_wall_seconds,
        "egress_allowlist": list(plan.egress_allowlist),
        "gpu_exclusive": plan.gpu_exclusive,
        "sandbox_only": plan.sandbox_only,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def freeze_plan(plan: ExperimentPlan) -> str:
    """Pre-registration hash. Any post-freeze edit changes it."""
    return hashlib.sha256(_canonical(plan).encode("utf-8")).hexdigest()


def verify_frozen(plan: ExperimentPlan, frozen_hash: str) -> bool:
    return freeze_plan(plan) == frozen_hash


@dataclass(frozen=True)
class ExperimentResult:
    plan_hash: str
    status: str  # completed | infra_failure | infeasible — explicit, never inferred
    measurements: dict[str, float]
    evidence_refs: tuple[str, ...] = ()


class ResultError(ValueError):
    pass


def validate_result(result: ExperimentResult, plan: ExperimentPlan) -> None:
    """Mechanical gate. Raises ResultError on any violation."""
    if result.plan_hash != freeze_plan(plan):
        raise ResultError("plan_hash_mismatch")
    if result.status not in ("completed", "infra_failure", "infeasible"):
        raise ResultError(f"unknown_status:{result.status}")
    if result.status == "completed":
        undeclared = set(result.measurements) - set(plan.metrics)
        if undeclared:
            raise ResultError(f"undeclared_metrics:{sorted(undeclared)}")
        if plan.primary_metric not in result.measurements:
            raise ResultError("primary_metric_missing")
        if not result.evidence_refs:
            raise ResultError("evidence_refs_required")


def result_decision(result: ExperimentResult, plan: ExperimentPlan) -> str:
    """Pre-registered decision: supports / refutes / inconclusive."""
    validate_result(result, plan)
    if result.status != "completed":
        return "inconclusive"
    value = result.measurements[plan.primary_metric]
    if value >= plan.threshold:
        return "supports"
    return "refutes"


def experiment_guidance_text() -> str:
    """Agent-side guidance for authoring ``propose_experiment`` actions.

    Single source for what seats are told when they propose an
    experiment: embedded by :func:`agora.core.actions.action_schema_text`
    so the capability probe and production dispatch carry identical
    guidance (T7.4 lockstep). Mirrors the executor's actual contract
    (``runtime/experiment_executor``) and the mechanical feasibility
    gate above — guidance that diverges from either is a defect.
    """
    return (
        "For 'propose_experiment' (ADR-0090): propose only when evidence "
        "cannot settle the claim and a mechanical check can. The plan is "
        "pre-registered: hypothesis, a falsifiable prediction, and a "
        "null; at least two arms or one arm plus an explicit null; "
        "declared metrics (the FIRST metric is primary — the decision "
        "threshold applies to it); at least one seed; positive budget "
        "and wall time. Feasibility is mechanical — an infeasible "
        "proposal is recorded with typed denial reasons, not rejected. "
        "Kinds and their arm params (EXACT): "
        "'simulation' — each arm's params may set 'rounds' (int >= 1, "
        "default 1) and 'base_rate' (0..1, default 0.2); the executor "
        "runs a seeded simulator emitting 'pairs_detected' and "
        "'stale_cited', so declare exactly those metrics. "
        "'analysis' — each arm REQUIRES 'values': a non-empty list of "
        "numbers; the executor emits mean, median, min, max, count, std "
        "— declare only metrics you will use. "
        "'code' — each arm REQUIRES 'script': self-contained Python "
        "source, stdlib only (runs under python -I -S: no site "
        "packages, no imports from agora). The script receives "
        "sys.argv[1] = arm params as JSON and sys.argv[2] = the seed "
        "as a string; it MUST print exactly one JSON object as its "
        "last stdout line containing EVERY declared metric as a "
        "number. No network access unless the host is in the plan's "
        "egress_allowlist (declared even if empty); no file writes "
        "outside the temp workspace; keep runtime well under "
        "max_wall_seconds (hard cap 3600s per arm-seed). A script "
        "that exits nonzero, times out, or omits a declared metric "
        "records infra_failure for the whole run — never a partial "
        "result. Set gpu_exclusive=true when any arm needs the GPU "
        "(VRAM-heavy inference/training): GPU-exclusive arms run "
        "serially and never share the device with another experiment. "
        "Never set sandbox_only=false. The operator approves and "
        "freezes the plan (hash); post-freeze edits are invalid."
    )
