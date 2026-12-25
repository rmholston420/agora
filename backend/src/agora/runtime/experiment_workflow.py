"""ADR-0090 phase 3: durable experiment execution workflow.

Thin DBOS wrapper over `services/experiment_execution` — the durable
step identity is the proposal id, so a crash/replay re-executes the
same frozen plan deterministically (seeds are pre-registered) and the
record_result state guard prevents a duplicate run row from being
accepted on replay... except that record_result itself is not
idempotent by design: a replay after a successful record would raise
`validation_error` because the proposal is still frozen (record does
not change proposal state). To keep replay safe, the workflow first
checks for an existing run for the frozen plan_hash and returns it
instead of re-executing.
"""

from __future__ import annotations

from typing import Any

from dbos import DBOS, SetWorkflowID
from sqlalchemy import select

from agora.db.models import ExperimentRun
from agora.services.experiment_execution import execute_frozen_proposal

EXPERIMENT_QUEUE_NAME = "agora-experiments"
EXPERIMENT_GPU_QUEUE_NAME = "agora-experiments-gpu"


async def enqueue_experiment(proposal_id: str, *, gpu_exclusive: bool) -> None:
    """Enqueue ``run_experiment`` as ``exp:<proposal_id>``.

    GPU-exclusive plans go on the single-concurrency
    ``agora-experiments-gpu`` queue so two GPU experiments can never
    overlap across worker processes; other plans use the general
    queue. Callers decide ``gpu_exclusive`` from the frozen plan.
    """
    queue = EXPERIMENT_GPU_QUEUE_NAME if gpu_exclusive else EXPERIMENT_QUEUE_NAME
    with SetWorkflowID(f"exp:{proposal_id}"):
        await DBOS.enqueue_workflow_async(queue, run_experiment, proposal_id)


def _require(key: str) -> Any:
    from agora.runtime.workflow import _require as _wf_require

    return _wf_require(key)


@DBOS.workflow()
async def run_experiment(proposal_id: str) -> dict[str, Any]:
    """Execute a frozen experiment proposal once and return its run."""
    session_factory = _require("session_factory")
    async with session_factory() as session:
        existing = (
            await session.execute(
                select(ExperimentRun).where(ExperimentRun.proposal_id == proposal_id).limit(1)
            )
        ).scalar_one_or_none()
    if existing is not None:
        return {"run_id": existing.id, "proposal_id": proposal_id, "status": existing.status.value}
    run = await execute_frozen_proposal(session_factory, proposal_id)
    return {"run_id": run.id, "proposal_id": proposal_id, "status": run.status.value}
