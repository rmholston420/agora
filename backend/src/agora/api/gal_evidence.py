"""ADR-0093 operator surface: appraisal, dependency graph, statistics.

All writes go through the services (validation, supersession, approval
gates). Feature flags ``AGORA_FEATURE_EVIDENCE_APPRAISAL`` /
``AGORA_FEATURE_STATISTICS`` gate the appraisal and statistics routes
respectively; dependency routes are always available.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from agora.db.models import Assessment, DependencyEdge, ModelRun
from agora.db.session import session_scope
from agora.services import appraisal as appraisal_svc
from agora.services import dependency as dep_svc
from agora.services import statistics as stats_svc

router = APIRouter(tags=["gal-evidence"])


def _require_feature(settings: Any, flag: str) -> None:
    from agora.core.errors import DomainError, ErrorCode

    if not getattr(settings, flag, False):
        raise DomainError(ErrorCode.permission_denied, f"{flag} is disabled")


class AppraisalBody(BaseModel):
    target_id: str
    target_version: str | None = None
    reviewer: str
    kind: str = Field(pattern=r"^(source|evidence)$")
    profile: dict[str, Any]
    rubric_version: str = "1.0.0"
    rationale: str | None = None
    blind: bool = False
    critical_flags: list[str] = Field(default_factory=list)


def _assessment_out(row: Assessment) -> dict[str, Any]:
    return {
        "id": row.id,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "target_version": row.target_version,
        "reviewer": row.reviewer,
        "verdict": row.verdict,
        "rationale": row.rationale,
        "rubric_version": row.rubric_version,
        "profile": row.profile,
        "scope_claim_ids": row.scope_claim_ids,
        "critical_flags": row.critical_flags,
        "blind": row.blind,
        "adjudication": row.adjudication,
        "superseded_by": row.superseded_by,
        "created_at": row.created_at,
    }


@router.post("/api/appraisals", status_code=201)
async def propose_appraisal(request: Request, body: AppraisalBody) -> Any:
    _require_feature(request.app.state.settings, "AGORA_FEATURE_EVIDENCE_APPRAISAL")
    async with session_scope(request.app.state.session_factory) as session:
        profile = {**body.profile, **({"critical_flags": body.critical_flags} if body.critical_flags else {})}
        row = await appraisal_svc.propose_appraisal(
            session,
            target_type="evidence",
            target_id=body.target_id,
            target_version=body.target_version,
            reviewer=body.reviewer,
            profile=profile,
            rubric_version=body.rubric_version,
            kind=body.kind,
            blind=body.blind,
            rationale=body.rationale,
        )
        return _assessment_out(row)


@router.get("/api/appraisals")
async def list_appraisals(request: Request, target_id: str | None = None) -> Any:
    _require_feature(request.app.state.settings, "AGORA_FEATURE_EVIDENCE_APPRAISAL")
    async with session_scope(request.app.state.session_factory) as session:
        stmt = select(Assessment).where(Assessment.superseded_by.is_(None))
        if target_id:
            stmt = stmt.where(Assessment.target_id == target_id)
        rows = (await session.execute(stmt.order_by(Assessment.created_at.desc()))).scalars().all()
        return [_assessment_out(r) for r in rows]


class EdgeBody(BaseModel):
    room_id: str
    edge_type: str
    source_type: str
    source_id: str
    target_type: str
    target_id: str
    basis: dict[str, Any] | None = None
    verified: bool = False
    assessor: str = "operator"


def _edge_out(row: DependencyEdge) -> dict[str, Any]:
    return {
        "id": row.id,
        "room_id": row.room_id,
        "edge_type": row.edge_type,
        "source_type": row.source_type,
        "source_id": row.source_id,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "basis": row.basis,
        "verified": row.verified,
        "assessor": row.assessor,
        "created_at": row.created_at,
    }


@router.post("/api/dependency-edges", status_code=201)
async def add_edge(request: Request, body: EdgeBody) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        row = await dep_svc.add_edge(
            session,
            room_id=body.room_id,
            edge_type=body.edge_type,
            source_type=body.source_type,
            source_id=body.source_id,
            target_type=body.target_type,
            target_id=body.target_id,
            basis=body.basis,
            verified=body.verified,
            assessor=body.assessor,
        )
        return _edge_out(row)


@router.get("/api/dependency-edges")
async def list_edges(request: Request, room_id: str) -> Any:
    async with session_scope(request.app.state.session_factory) as session:
        rows = (
            (await session.execute(select(DependencyEdge).where(DependencyEdge.room_id == room_id)))
            .scalars()
            .all()
        )
        return [_edge_out(r) for r in rows]


class DefinitionBody(BaseModel):
    plugin_id: str
    version: str


class ExecuteBody(BaseModel):
    room_id: str
    run_id: str
    definition_id: str
    inputs: dict[str, Any]
    seed: int | None = None


@router.post("/api/model-definitions", status_code=201)
async def register_definition(request: Request, body: DefinitionBody) -> Any:
    _require_feature(request.app.state.settings, "AGORA_FEATURE_STATISTICS")
    async with session_scope(request.app.state.session_factory) as session:
        row = await stats_svc.register_definition(session, plugin_id=body.plugin_id, version=body.version)
        return {
            "id": row.id,
            "plugin_id": row.plugin_id,
            "version": row.version,
            "approval_status": row.approval_status,
            "input_schema": row.input_schema,
            "output_schema": row.output_schema,
        }


@router.post("/api/model-runs", status_code=201)
async def execute_model_run(request: Request, body: ExecuteBody) -> Any:
    _require_feature(request.app.state.settings, "AGORA_FEATURE_STATISTICS")
    async with session_scope(request.app.state.session_factory) as session:
        row = await stats_svc.execute_model_run(
            session,
            room_id=body.room_id,
            run_id=body.run_id,
            definition_id=body.definition_id,
            inputs=body.inputs,
            seed=body.seed,
        )
        return {
            "id": row.id,
            "room_id": row.room_id,
            "run_id": row.run_id,
            "definition_id": row.definition_id,
            "status": row.status,
            "seed": row.seed,
            "results": row.results,
            "diagnostics": row.diagnostics,
        }


@router.get("/api/model-runs")
async def list_model_runs(request: Request) -> Any:
    _require_feature(request.app.state.settings, "AGORA_FEATURE_STATISTICS")
    async with session_scope(request.app.state.session_factory) as session:
        rows = (await session.execute(select(ModelRun).order_by(ModelRun.created_at.desc()))).scalars().all()
        return [
            {
                "id": r.id,
                "room_id": r.room_id,
                "run_id": r.run_id,
                "definition_id": r.definition_id,
                "status": r.status,
                "results": r.results,
            }
            for r in rows
        ]
