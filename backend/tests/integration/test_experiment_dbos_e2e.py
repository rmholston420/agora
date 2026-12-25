"""ADR-0090 phase 3: launched-DBOS E2E for both experiment queues.

The unit tests prove ``enqueue_experiment`` routes by ``gpu_exclusive``;
the plain-core integration test proves ``execute_frozen_proposal``.
These tests prove the real dispatch path: ``DBOS.launch()`` -> queue
registration -> ``enqueue_experiment`` -> durable workflow execution ->
persisted ``ExperimentRun``, on both the general queue and the
single-concurrency GPU queue, plus replay-safety (an existing run for
the frozen plan is returned instead of re-executing).

Simulation kind only (no model calls, no network). Runs against the
session's hermetic scratch DB pair; the dev worker never sees these
URLs.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import select

from agora.core.ids import new_id
from agora.db.models import Agent, Claim, ExperimentRun, Room, RoomMode, RoomStatus, Run, RunState
from agora.db.session import make_engine, make_session_factory, session_scope
from agora.runtime import experiment_workflow as ew
from agora.runtime.experiment_workflow import enqueue_experiment
from agora.services import experiments as exp_svc
from agora.services.mutations import MutationService
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


async def _seed_frozen(factory) -> str:
    room_id, run_id, agent_id, claim_id = (new_id() for _ in range(4))
    async with session_scope(factory) as session:
        session.add(
            Agent(
                id=agent_id,
                handle=f"exp-e2e-{room_id}",
                display_name=f"exp-e2e-{room_id}",
                default_role="investigator",
                tool_permissions={},
                enabled=True,
            )
        )
        session.add(
            Room(
                id=room_id,
                title=f"exp-e2e-{room_id}",
                mode=RoomMode.research,
                status=RoomStatus.idle,
                control_epoch=0,
                last_seq=1,
            )
        )
        session.add(
            Run(
                id=run_id,
                room_id=room_id,
                phase="FRAMING",
                config_snapshot={},
                budget={},
                state=RunState.active,
            )
        )
        await session.flush()
        session.add(Claim(id=claim_id, room_id=room_id, run_id=run_id, author="op", current_version="1"))
        await session.flush()
    payload = {
        "kind": "simulation",
        "claim_id": claim_id,
        "hypothesis": "Retrieval rounds raise contradiction detection.",
        "prediction": "Arm A detects >= 2x the pairs of Arm B.",
        "null": "Round count has no effect on pairs detected.",
        "arms": [{"name": "A", "params": {"rounds": 5}}, {"name": "B", "params": {"rounds": 1}}],
        "metrics": ["pairs_detected", "stale_cited"],
        "threshold": 2.0,
        "seeds": [1, 2, 3],
        "budget_tokens": 100_000,
        "max_wall_seconds": 120,
        "egress_allowlist": [],
        "gpu_exclusive": False,
        "sandbox_only": True,
    }
    async with session_scope(factory) as session:
        row = await exp_svc.propose_experiment(
            session, room_id=room_id, run_id=run_id, claim_id=claim_id, author=agent_id, payload=payload
        )
        await exp_svc.approve_and_freeze(session, row.id)
        return row.id


async def _wait_completed(factory, proposal_id: str, timeout_s: float = 120.0) -> ExperimentRun:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while True:
        async with session_scope(factory) as session:
            rows = (
                (
                    await session.execute(
                        select(ExperimentRun).where(ExperimentRun.proposal_id == proposal_id).limit(1)
                    )
                )
                .scalars()
                .all()
            )
            if rows and rows[0].status.value == "completed":
                return rows[0]
        if asyncio.get_event_loop().time() > deadline:
            raise TimeoutError(f"experiment {proposal_id} did not complete in {timeout_s}s")
        await asyncio.sleep(0.5)


def _launch_app(name: str, settings) -> None:
    from dbos import DBOS

    DBOS(
        config={
            "name": name,
            "system_database_url": settings.DBOS_SYSTEM_DATABASE_URL,
            "application_version": name,
            "executor_id": f"{name}-{uuid.uuid4().hex[:8]}",
            "log_level": "ERROR",
        }
    )


async def _run_queue_e2e(*, gpu_exclusive: bool) -> None:
    from dbos import DBOS

    from agora.runtime import workflow as _wf

    app_name = "agora-experiments-gpu-e2e" if gpu_exclusive else "agora-experiments-e2e"
    settings = load_settings()
    engine = make_engine(settings)
    factory = make_session_factory(engine)
    original = ew.EXPERIMENT_GPU_QUEUE_NAME if gpu_exclusive else ew.EXPERIMENT_QUEUE_NAME
    if gpu_exclusive:
        ew.EXPERIMENT_GPU_QUEUE_NAME = app_name
    else:
        ew.EXPERIMENT_QUEUE_NAME = app_name
    try:
        _wf.configure(
            session_factory=factory,
            mutation_service=MutationService(factory),
            gateway=None,
            settings=settings,
        )
        proposal_id = await _seed_frozen(factory)
        _launch_app(app_name, settings)
        try:
            DBOS.launch()
            # GPU queue is single-concurrency so two GPU experiments can
            # never overlap; the general queue allows two.
            await DBOS.register_queue_async(app_name, concurrency=1 if gpu_exclusive else 2)
            await enqueue_experiment(proposal_id, gpu_exclusive=gpu_exclusive)
            row = await _wait_completed(factory, proposal_id)
            assert row.proposal_id == proposal_id

            # Replay: enqueueing the same proposal again must return the
            # existing run, not record a duplicate.
            await enqueue_experiment(proposal_id, gpu_exclusive=gpu_exclusive)
            replayed = await _wait_completed(factory, proposal_id, timeout_s=30.0)
            assert replayed.id == row.id
            async with session_scope(factory) as session:
                count = len(
                    (
                        await session.execute(
                            select(ExperimentRun).where(ExperimentRun.proposal_id == proposal_id)
                        )
                    )
                    .scalars()
                    .all()
                )
            assert count == 1
        finally:
            DBOS.destroy()
    finally:
        if gpu_exclusive:
            ew.EXPERIMENT_GPU_QUEUE_NAME = original
        else:
            ew.EXPERIMENT_QUEUE_NAME = original
        await engine.dispose()


def test_general_queue_launched_dbos_e2e() -> None:
    asyncio.run(_run_queue_e2e(gpu_exclusive=False))


def test_gpu_queue_launched_dbos_e2e() -> None:
    asyncio.run(_run_queue_e2e(gpu_exclusive=True))
