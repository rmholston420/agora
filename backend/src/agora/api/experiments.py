"""ADR-0090 operator surface: experiment proposals and results.

Operator reads (list/get) plus the two operator state transitions:
approve+freeze and record-result. Both transitions are state-guarded
(approve only from `proposed`, record only from `frozen`), so a
replay is rejected with a validation error rather than double-applying
— fail-closed without the idempotency-receipt ceremony. DomainError
is rendered by the global handler in main.py.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from agora.db.models import ExperimentProposal, ExperimentRun
from agora.db.session import session_scope
from agora.services import experiments as exp_svc

router = APIRouter(tags=["experiments"])


def _proposal_out(row: ExperimentProposal) -> dict[str, Any]:
    return {
        "id": row.id,
        "room_id": row.room_id,
        "run_id": row.run_id,
        "claim_id": row.claim_id,
        "author": row.author,
        "state": row.state.value,
        "plan": row.plan,
        "feasibility": row.feasibility,
        "plan_hash": row.plan_hash,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _run_out(row: ExperimentRun) -> dict[str, Any]:
    return {
        "id": row.id,
        "proposal_id": row.proposal_id,
        "plan_hash": row.plan_hash,
        "status": row.status.value,
        "measurements": row.measurements,
        "evidence_refs": row.evidence_refs,
        "decision": row.decision,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


class RecordResultBody(BaseModel):
    status: str = Field(pattern="^(completed|infra_failure|infeasible)$")
    measurements: dict[str, float] = Field(default_factory=dict)
    evidence_refs: list[str] = Field(default_factory=list)


@router.get("/api/experiments")
async def list_experiments(request: Request, room_id: str | None = None, limit: int = 50) -> Any:
    limit = max(1, min(limit, 200))
    async with session_scope(request.app.state.session_factory) as session:
        q = select(ExperimentProposal).order_by(ExperimentProposal.created_at, ExperimentProposal.id)
        if room_id:
            q = q.where(ExperimentProposal.room_id == room_id)
        rows = (await session.execute(q.limit(limit))).scalars().all()
        return [_proposal_out(r) for r in rows]


@router.get("/api/experiments/{proposal_id}")
async def get_experiment(request: Request, proposal_id: str) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        return _proposal_out(await exp_svc.get_proposal(session, proposal_id))


@router.get("/api/experiments/{proposal_id}/runs")
async def list_runs(request: Request, proposal_id: str) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        await exp_svc.get_proposal(session, proposal_id)
        rows = (
            (
                await session.execute(
                    select(ExperimentRun)
                    .where(ExperimentRun.proposal_id == proposal_id)
                    .order_by(ExperimentRun.created_at, ExperimentRun.id)
                )
            )
            .scalars()
            .all()
        )
        return [_run_out(r) for r in rows]


@router.post("/api/experiments/{proposal_id}/approve", status_code=200)
async def approve_experiment(request: Request, proposal_id: str) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        return _proposal_out(await exp_svc.approve_and_freeze(session, proposal_id))


@router.post("/api/experiments/{proposal_id}/launch", status_code=202)
async def launch_experiment(request: Request, proposal_id: str) -> Any:
    """Enqueue sandboxed DBOS execution of a frozen proposal. The
    enqueue target is the GPU queue iff the frozen plan is
    gpu_exclusive (ADR-0090 GPU scheduling). Re-launching is safe:
    deterministic workflow id + run_experiment's existing-run check."""
    async with session_scope(request.app.state.session_factory) as session:
        plan = await exp_svc.launch_experiment(session, proposal_id)
        row = await exp_svc.get_proposal(session, proposal_id)
    enqueuer = getattr(request.app.state, "experiment_enqueuer", None)
    if enqueuer is None:
        from agora.runtime.experiment_workflow import enqueue_experiment

        enqueuer = enqueue_experiment
    await enqueuer(proposal_id, gpu_exclusive=plan.gpu_exclusive)
    return {
        "proposal_id": proposal_id,
        "plan_hash": row.plan_hash,
        "state": row.state.value,
        "queued": True,
        "gpu_exclusive": plan.gpu_exclusive,
    }


@router.post("/api/experiments/{proposal_id}/result", status_code=201)
async def record_result(request: Request, proposal_id: str, body: RecordResultBody) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        run = await exp_svc.record_result(
            session,
            proposal_id,
            status=body.status,
            measurements=body.measurements,
            evidence_refs=tuple(body.evidence_refs),
        )
        return _run_out(run)
