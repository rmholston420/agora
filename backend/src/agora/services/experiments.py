"""ADR-0090 experiments service: propose / approve+freeze / record result.

Persistence + mechanical gates only. Execution (sandbox + DBOS workflow)
is the GO-gated phase 3 backend; this service is what the controller
applier and the operator API share, so the proposal lifecycle has one
implementation. Feasibility and result validation come from the pure
core (`agora.core.experiments`) — the service never reimplements them.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import DomainError, ErrorCode, not_found, validation_error
from agora.core.experiments import (
    Arm,
    ExperimentKind,
    ExperimentPlan,
    ExperimentResult,
    ResultError,
    assess_feasibility,
    freeze_plan,
    result_decision,
    validate_result,
)
from agora.db.models import ExperimentProposal, ExperimentProposalState, ExperimentRun, ExperimentRunStatus


def plan_from_payload(payload: dict[str, Any]) -> ExperimentPlan:
    """Build a core plan from the persisted JSONB payload (single shape)."""
    return ExperimentPlan(
        kind=ExperimentKind(payload["kind"]),
        claim_id=payload["claim_id"],
        hypothesis=payload["hypothesis"],
        prediction=payload["prediction"],
        null=payload["null"],
        arms=tuple(Arm(a["name"], dict(a.get("params") or {})) for a in payload["arms"]),
        metrics=tuple(payload["metrics"]),
        threshold=float(payload["threshold"]),
        seeds=tuple(int(s) for s in payload["seeds"]),
        budget_tokens=int(payload["budget_tokens"]),
        max_wall_seconds=int(payload["max_wall_seconds"]),
        egress_allowlist=tuple(payload.get("egress_allowlist") or ()),
        gpu_exclusive=bool(payload.get("gpu_exclusive", False)),
        sandbox_only=bool(payload.get("sandbox_only", True)),
    )


def plan_payload_from_action(action: Any) -> dict[str, Any]:
    """Canonical plan payload from a `ProposeExperiment` action (JSON mode)."""
    dump = action.model_dump(mode="json")
    return {
        "kind": dump["kind"],
        "claim_id": dump["claim_id"],
        "hypothesis": dump["hypothesis"],
        "prediction": dump["prediction"],
        "null": dump["null"],
        "arms": [{"name": a["name"], "params": a.get("params") or {}} for a in dump["arms"]],
        "metrics": list(dump["metrics"]),
        "threshold": dump["threshold"],
        "seeds": list(dump["seeds"]),
        "budget_tokens": dump["budget_tokens"],
        "max_wall_seconds": dump["max_wall_seconds"],
        "egress_allowlist": list(dump.get("egress_allowlist") or []),
        "gpu_exclusive": dump.get("gpu_exclusive", False),
        "sandbox_only": dump.get("sandbox_only", True),
    }


async def propose_experiment(
    session: AsyncSession, *, room_id: str, run_id: str, claim_id: str, author: str, payload: dict[str, Any]
) -> ExperimentProposal:
    """Persist a proposal + mechanical feasibility. Infeasible is recorded,
    not rejected — the debate sees *why* the experiment cannot run."""
    plan = plan_from_payload(payload)
    feas = assess_feasibility(plan)
    row = ExperimentProposal(
        room_id=room_id,
        run_id=run_id,
        claim_id=claim_id,
        author=author,
        state=ExperimentProposalState.infeasible if not feas.feasible else ExperimentProposalState.proposed,
        plan=payload,
        feasibility={"feasible": feas.feasible, "denials": list(feas.denials)},
    )
    session.add(row)
    await session.flush()
    return row


async def get_proposal(session: AsyncSession, proposal_id: str) -> ExperimentProposal:
    row = (
        await session.execute(select(ExperimentProposal).where(ExperimentProposal.id == proposal_id))
    ).scalar_one_or_none()
    if row is None:
        raise not_found("experiment proposal")
    return row


async def approve_and_freeze(session: AsyncSession, proposal_id: str) -> ExperimentProposal:
    """Operator approval: feasibility must pass, then the plan is hashed
    and frozen. Post-freeze edits are hash-detectable by construction."""
    row = await get_proposal(session, proposal_id)
    if row.state != ExperimentProposalState.proposed:
        raise DomainError(
            ErrorCode.validation_error,
            f"proposal in state {row.state.value} cannot be approved",
            details={"state": row.state.value},
        )
    plan = plan_from_payload(row.plan)
    feas = assess_feasibility(plan)
    if not feas.feasible:
        row.state = ExperimentProposalState.infeasible
        row.feasibility = {"feasible": False, "denials": list(feas.denials)}
        await session.flush()
        raise DomainError(
            ErrorCode.validation_error, "proposal infeasible", details={"denials": list(feas.denials)}
        )
    row.plan_hash = freeze_plan(plan)
    row.state = ExperimentProposalState.frozen
    await session.flush()
    return row


async def launch_experiment(session: AsyncSession, proposal_id: str) -> ExperimentPlan:
    """Operator launch: require a frozen, feasible proposal and return
    its plan so the caller can enqueue execution on the queue matching
    ``plan.gpu_exclusive``. Launching never mutates the proposal —
    ``run_experiment`` is replay-safe on the frozen plan hash."""
    row = await get_proposal(session, proposal_id)
    if row.state != ExperimentProposalState.frozen or not row.plan_hash:
        raise DomainError(
            ErrorCode.validation_error,
            f"proposal in state {row.state.value} has no frozen plan to launch",
            details={"state": row.state.value},
        )
    return plan_from_payload(row.plan)


async def record_result(
    session: AsyncSession,
    proposal_id: str,
    *,
    status: str,
    measurements: dict[str, Any],
    evidence_refs: tuple[str, ...] = (),
) -> ExperimentRun:
    """Validate + persist one execution of a frozen proposal.

    Mechanical validation (core) rejects: hash mismatch, undeclared
    metrics, missing primary metric, missing evidence refs on a
    completed run. The decision is the pre-registered rule, never
    post-hoc."""
    row = await get_proposal(session, proposal_id)
    if row.state != ExperimentProposalState.frozen or not row.plan_hash:
        raise DomainError(
            ErrorCode.validation_error,
            f"proposal in state {row.state.value} has no frozen plan to run against",
            details={"state": row.state.value},
        )
    plan = plan_from_payload(row.plan)
    result = ExperimentResult(
        plan_hash=row.plan_hash,
        status=status,
        measurements={k: float(v) for k, v in measurements.items()},
        evidence_refs=tuple(evidence_refs),
    )
    try:
        validate_result(result, plan)
    except ResultError as exc:
        raise validation_error(str(exc)) from exc
    decision = result_decision(result, plan)
    run = ExperimentRun(
        proposal_id=proposal_id,
        plan_hash=row.plan_hash,
        status=ExperimentRunStatus(status),
        measurements=result.measurements,
        evidence_refs=list(result.evidence_refs),
        decision=decision,
    )
    session.add(run)
    await session.flush()
    return run
