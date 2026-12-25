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

from dbos import DBOS
from sqlalchemy import select

from agora.db.models import ExperimentRun
from agora.services.experiment_execution import execute_frozen_proposal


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
