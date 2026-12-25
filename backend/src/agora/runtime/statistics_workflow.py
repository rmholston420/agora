"""ADR-0093: durable statistics workflow on a dedicated queue.

``queue_model_run`` persists a queued ``ModelRun``; ``run_model``
executes its allowlisted plugin and fills in results/status.
Replay-safe: a completed run returns without re-executing. The plain
``execute_model_run_job`` core is unit-testable without DBOS launch.
"""

from __future__ import annotations

from typing import Any

from dbos import DBOS, SetWorkflowID
from sqlalchemy import select

from agora.core.statistics import run_plugin
from agora.db.models import ModelDefinition, ModelRun
from agora.db.session import session_scope

STATISTICS_QUEUE_NAME = "agora-statistics"


def _require(key: str) -> Any:
    from agora.runtime.workflow import _require as _wf_require

    return _wf_require(key)


async def queue_model_run(
    session: Any,
    *,
    room_id: str,
    run_id: str,
    definition_id: str,
    inputs: dict[str, Any],
    seed: int | None = None,
) -> ModelRun:
    """Persist a queued ModelRun and freeze its manifest (no execution)."""
    from agora.core.ids import new_id

    row = ModelRun(
        id=new_id(),
        room_id=room_id,
        run_id=run_id,
        definition_id=definition_id,
        manifest={
            "room_id": room_id,
            "run_id": run_id,
            "definition_id": definition_id,
            "inputs": inputs,
            "seed": seed,
        },
        status="queued",
        seed=seed,
    )
    session.add(row)
    await session.flush()
    return row


@DBOS.workflow()
async def run_model(model_run_id: str) -> dict[str, Any]:
    """Execute one persisted queued ModelRun."""
    return await execute_model_run_job(model_run_id)


async def execute_model_run_job(model_run_id: str) -> dict[str, Any]:
    """Idempotent core of ``run_model``."""
    factory = _require("session_factory")
    async with session_scope(factory) as session:
        row = (
            await session.execute(select(ModelRun).where(ModelRun.id == model_run_id))
        ).scalar_one_or_none()
        if row is None:
            raise LookupError(f"model run {model_run_id} not found")
        if row.status in ("completed", "not_quantifiable", "denied", "diagnostic_failure"):
            return {"model_run_id": row.id, "status": row.status, "results": row.results}
        definition_id = row.definition_id
        definition = (
            await session.execute(select(ModelDefinition).where(ModelDefinition.id == definition_id))
        ).scalar_one_or_none()
        if definition is None:
            raise LookupError(f"model definition {definition_id} not found")
        if definition.approval_status != "approved":
            row.status = "denied"
            row.results = {
                "status": "denied",
                "reason": f"definition {definition_id} is {definition.approval_status}",
            }
            await session.flush()
            return {"model_run_id": row.id, "status": "denied", "results": row.results}
        plugin_id = definition.plugin_id
        manifest = dict(row.manifest or {})
    result = run_plugin(plugin_id, manifest.get("inputs", {}), seed=manifest.get("seed"))
    async with session_scope(factory) as session:
        row = (await session.execute(select(ModelRun).where(ModelRun.id == model_run_id))).scalar_one()
        row.results = result
        row.diagnostics = result.get("diagnostics")
        row.status = "completed" if result.get("status") == "ok" else result.get("status", "denied")
        await session.flush()
        return {"model_run_id": row.id, "status": row.status, "results": row.results}


async def enqueue_model_run(model_run_id: str) -> Any:
    """Enqueue ``run_model`` under a deterministic workflow id."""
    with SetWorkflowID(f"model:{model_run_id}"):
        return await DBOS.enqueue_workflow_async(STATISTICS_QUEUE_NAME, run_model, model_run_id)
