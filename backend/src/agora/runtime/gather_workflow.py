"""ADR-0091 follow-up: durable, uncapped evidence-gather workflow.

The synchronous ``POST /api/evidence-gather`` endpoint is wall-capped
at 300s so a thousands-of-sources gather cannot hang an HTTP request.
``run_gather`` is the durable counterpart: it runs the same
``services.evidence_gathering.gather`` driver as a DBOS workflow on a
dedicated single-concurrency queue, so long gathers survive worker
restarts and are not subject to the HTTP cap (plan wall-time up to
24h). Idempotent by job: a job whose ``report`` is already persisted
returns it without re-gathering, so a DBOS replay after completion is
a no-op (the driver itself is not re-entrant-safe once ``state`` is
``completed``).
"""

from __future__ import annotations

from typing import Any

from dbos import DBOS, SetWorkflowID
from sqlalchemy import select

from agora.db.models import EvidenceGatherJob
from agora.services import evidence_gathering as gather_svc

GATHER_QUEUE_NAME = "agora-gather"


def _require(key: str) -> Any:
    from agora.runtime.workflow import _require as _wf_require

    return _wf_require(key)


def _production_adapters(settings: Any) -> tuple[Any, Any]:
    """Patchable seam (tests substitute fake search/fetch adapters)."""
    return gather_svc.build_production_adapters(settings)


@DBOS.workflow()
async def run_gather(job_id: str) -> dict[str, Any]:
    """Run one persisted gather job to completion and return its report."""
    return await execute_gather_job(job_id)


async def execute_gather_job(job_id: str) -> dict[str, Any]:
    """Idempotent core of ``run_gather`` (plain async, unit-testable)."""
    session_factory = _require("session_factory")
    async with session_factory() as session:
        row = (
            await session.execute(select(EvidenceGatherJob).where(EvidenceGatherJob.id == job_id))
        ).scalar_one_or_none()
        if row is None:
            raise LookupError(f"evidence gather job {job_id} not found")
        if row.report is not None:
            return {"job_id": row.id, "state": row.state, "report": row.report}
        room_id, run_id = row.room_id, row.run_id
    search_fn, fetch_fn = _production_adapters(_require("settings"))
    report = await gather_svc.gather(
        session_factory,
        job_id=job_id,
        search_fn=search_fn,
        fetch_fn=fetch_fn,
        room_id=room_id,
        run_id=run_id,
        granted_by="operator",
    )
    return {
        "job_id": job_id,
        "state": "completed",
        "report": {
            "claim_id": report.claim_id,
            "fetched": report.fetched,
            "unique": report.unique,
            "duplicates": report.duplicates,
            "rejected": dict(report.rejected),
            "saturated": report.saturated,
            "stopped_reason": report.stopped_reason,
        },
    }


async def enqueue_gather(job_id: str) -> None:
    """Enqueue ``run_gather`` as ``gather:<job_id>`` (dedup by workflow id)."""
    with SetWorkflowID(f"gather:{job_id}"):
        await DBOS.enqueue_workflow_async(GATHER_QUEUE_NAME, run_gather, job_id)
