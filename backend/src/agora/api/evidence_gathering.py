"""ADR-0091 operator surface: exhaustive evidence gathering.

POST /api/evidence-gather creates a job. With ``async_mode=false``
(default) it runs in-request, wall-capped at 300s (server-side) so a
thousands-of-sources gather cannot hang an HTTP request. With
``async_mode=true`` it enqueues the durable DBOS gather workflow
(``runtime/gather_workflow``) and returns 202 — uncapped up to 24h
wall time, surviving worker restarts. GET returns the persisted
report (the measured exhaustiveness claim).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from agora.core.evidence_gathering import GatherPlan
from agora.db.models import EvidenceGatherJob
from agora.db.session import session_scope
from agora.services import evidence_gathering as gather_svc

router = APIRouter(tags=["evidence-gathering"])

_SYNC_WALL_CAP_S = 300
_ASYNC_WALL_CAP_S = 86_400
_MAX_SOURCES_CAP = 5_000


class GatherBody(BaseModel):
    room_id: str
    run_id: str
    claim_id: str
    seed_queries: list[str] = Field(min_length=1, max_length=32)
    max_sources: int = Field(default=5_000, ge=1, le=_MAX_SOURCES_CAP)
    batch_size: int = Field(default=25, ge=1, le=100)
    per_domain_cap: int = Field(default=20, ge=1, le=200)
    saturation_threshold: float = Field(default=0.05, gt=0.0, lt=1.0)
    saturation_k: int = Field(default=3, ge=1, le=20)
    max_wall_seconds: int = Field(default=300, ge=1, le=_ASYNC_WALL_CAP_S)
    async_mode: bool = False


def _job_out(row: EvidenceGatherJob) -> dict[str, Any]:
    return {
        "id": row.id,
        "room_id": row.room_id,
        "run_id": row.run_id,
        "claim_id": row.claim_id,
        "state": row.state,
        "plan": row.plan,
        "report": row.report,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/api/evidence-gather")
async def start_gather(request: Request, body: GatherBody) -> Any:
    wall_cap = _ASYNC_WALL_CAP_S if body.async_mode else _SYNC_WALL_CAP_S
    plan = GatherPlan(
        claim_id=body.claim_id,
        seed_queries=tuple(body.seed_queries),
        max_sources=body.max_sources,
        batch_size=body.batch_size,
        per_domain_cap=body.per_domain_cap,
        saturation_threshold=body.saturation_threshold,
        saturation_k=body.saturation_k,
        max_wall_seconds=min(body.max_wall_seconds, wall_cap),
    )
    denials = plan.validate()
    if denials:
        from agora.api.common import validation_http

        raise validation_http("invalid gather plan", {"denials": list(denials)})
    factory = request.app.state.session_factory
    async with session_scope(factory) as session:
        job = await gather_svc.create_job(session, room_id=body.room_id, run_id=body.run_id, plan=plan)
        job_id = job.id
    if body.async_mode:
        enqueuer = getattr(request.app.state, "gather_enqueuer", None)
        if enqueuer is None:
            from agora.runtime.gather_workflow import enqueue_gather

            enqueuer = enqueue_gather
        await enqueuer(job_id)
        async with session_scope(factory) as session:
            row = (
                await session.execute(select(EvidenceGatherJob).where(EvidenceGatherJob.id == job_id))
            ).scalar_one()
            return JSONResponse(status_code=202, content=_job_out(row))
    search_fn, fetch_fn = gather_svc.build_production_adapters(request.app.state.settings)
    await gather_svc.gather(
        factory,
        job_id=job_id,
        search_fn=search_fn,
        fetch_fn=fetch_fn,
        room_id=body.room_id,
        run_id=body.run_id,
        granted_by="operator",
    )
    async with session_scope(factory) as session:
        row = (
            await session.execute(select(EvidenceGatherJob).where(EvidenceGatherJob.id == job_id))
        ).scalar_one()
        return JSONResponse(status_code=201, content=_job_out(row))


@router.get("/api/evidence-gather/{job_id}")
async def get_gather(request: Request, job_id: str) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        row = (
            await session.execute(select(EvidenceGatherJob).where(EvidenceGatherJob.id == job_id))
        ).scalar_one_or_none()
        if row is None:
            from agora.api.common import not_found_http

            raise not_found_http("evidence gather job")
        return _job_out(row)
