"""ADR-0090 phase 3 orchestrator: frozen proposal -> recorded run.

Loads a frozen proposal, executes it in the sandbox
(`runtime/experiment_executor`), aggregates, and records the result
through the phase-2 service — the only write path. Any infra failure
in any arm-seed records an explicit `infra_failure` run with empty
measurements (never a partial measurement set), so the decision stays
`None` and the debate sees the run as inconclusive-by-failure.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import ExperimentRun
from agora.db.session import session_scope
from agora.runtime.experiment_executor import aggregate_measurements, execute_plan
from agora.services import experiments as exp_svc


async def execute_frozen_proposal(
    session_factory: async_sessionmaker[AsyncSession], proposal_id: str
) -> ExperimentRun:
    # session_scope commits on success: bare `async with session_factory()`
    # rolls back on close, so record_result inserts would silently vanish
    # (found by the launched-DBOS E2E, ADR-0090 phase 3).
    async with session_scope(session_factory) as session:
        row = await exp_svc.get_proposal(session, proposal_id)
        if row.state.value != "frozen" or not row.plan_hash:
            raise DomainError(
                ErrorCode.validation_error,
                f"proposal in state {row.state.value} has no frozen plan to execute",
                details={"state": row.state.value},
            )
        plan = exp_svc.plan_from_payload(row.plan)

    per_arm = execute_plan(plan)
    async with session_scope(session_factory) as session:
        if per_arm is None:
            return await exp_svc.record_result(session, proposal_id, status="infra_failure", measurements={})
        measurements = aggregate_measurements(plan, per_arm)
        return await exp_svc.record_result(
            session,
            proposal_id,
            status="completed",
            measurements=measurements,
            evidence_refs=(f"experiment:{proposal_id}:{row.plan_hash}",),
        )
