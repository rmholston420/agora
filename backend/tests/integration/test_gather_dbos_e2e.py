"""ADR-0091 follow-up: launched-DBOS E2E for the gather queue.

The plain-core tests prove ``execute_gather_job``; this test proves the
real dispatch path: ``DBOS.launch()`` -> queue registration ->
``enqueue_gather`` -> durable workflow execution -> persisted report,
plus replay-safety when the same job id is enqueued twice (the driver
must not run a second time once ``report`` is persisted).

Runs against the session's hermetic scratch DB pair (see
``tests/_scratch_db.py``); the dev worker never sees these URLs.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import select

from agora.core.evidence_gathering import GatherPlan, SearchHit
from agora.core.ids import new_id
from agora.db.models import Agent, Claim, EvidenceGatherJob, Room, RoomMode, RoomStatus, Run, RunState
from agora.db.session import make_engine, make_session_factory, session_scope
from agora.runtime import gather_workflow as gw
from agora.runtime.gather_workflow import enqueue_gather
from agora.services import evidence_gathering as gather_svc
from agora.services.mutations import MutationService
from agora.settings import load_settings
from agora.tools.transport import FetchOutcome, FetchResult

pytestmark = [pytest.mark.integration]


def _page(body: str) -> bytes:
    return f"<html><head><title>t</title></head><body><h1>t</h1><p>{body}</p></body></html>".encode()


async def search_fn(query: str):
    return [SearchHit("https://w.example/1", "w.example"), SearchHit("https://w.example/2", "w.example")]


_BODIES = {
    "https://w.example/1": _page(
        "Multiagent debate improves factuality on benchmark tasks, with critic agents catching "
        "unsupported claims that a single model misses on its own."
    ),
    "https://w.example/2": _page(
        "Debate reduces hallucination rates in controlled experiments, though gains shrink when "
        "agents share the same underlying model weights."
    ),
}


async def fetch_fn(url: str) -> FetchResult:
    return FetchResult(
        outcome=FetchOutcome.OK, status=200, final_url=url, content_type="text/html", body=_BODIES[url]
    )


async def _seed(factory) -> str:
    room_id, run_id, agent_id, claim_id = (new_id() for _ in range(4))
    async with session_scope(factory) as session:
        session.add(
            Agent(
                id=agent_id,
                handle=f"gw-e2e-{room_id}",
                display_name=f"gw-e2e-{room_id}",
                default_role="investigator",
                tool_permissions={},
                enabled=True,
            )
        )
        session.add(
            Room(
                id=room_id,
                title=f"gw-e2e-{room_id}",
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
        plan = GatherPlan(
            claim_id=claim_id,
            seed_queries=("alpha",),
            max_sources=100,
            batch_size=10,
            per_domain_cap=10,
            saturation_threshold=0.05,
            saturation_k=99,
            max_wall_seconds=60,
        )
        job = await gather_svc.create_job(session, room_id=room_id, run_id=run_id, plan=plan)
        return job.id


async def _wait_completed(factory, job_id: str, timeout_s: float = 120.0) -> EvidenceGatherJob:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while True:
        async with session_scope(factory) as session:
            row = (
                await session.execute(select(EvidenceGatherJob).where(EvidenceGatherJob.id == job_id))
            ).scalar_one()
            if row.report is not None:
                return row
        if asyncio.get_event_loop().time() > deadline:
            raise TimeoutError(f"gather job {job_id} did not persist a report in {timeout_s}s")
        await asyncio.sleep(0.5)


def test_gather_queue_launched_dbos_e2e() -> None:
    from dbos import DBOS

    from agora.runtime import workflow as _wf

    async def _run() -> None:
        settings = load_settings()
        engine = make_engine(settings)
        factory = make_session_factory(engine)
        calls = {"adapters": 0}

        def fake_adapters(_settings: object):
            calls["adapters"] += 1
            return search_fn, fetch_fn

        original_adapters = gw._production_adapters
        original_queue = gw.GATHER_QUEUE_NAME
        gw._production_adapters = fake_adapters  # type: ignore[assignment]
        # DBOS queue names must be unique across applications sharing one
        # system database; the real worker registers "agora-gather"
        # under app "agora" first in full-suite runs.
        gw.GATHER_QUEUE_NAME = "agora-gather-e2e"
        try:
            _wf.configure(
                session_factory=factory,
                mutation_service=MutationService(factory),
                gateway=None,
                settings=settings,
            )
            job_id = await _seed(factory)
            DBOS(
                config={
                    "name": "agora-gather-e2e",
                    "system_database_url": settings.DBOS_SYSTEM_DATABASE_URL,
                    "application_version": "agora-gather-e2e",
                    "executor_id": f"agora-gather-e2e-{uuid.uuid4().hex[:8]}",
                    "log_level": "ERROR",
                }
            )
            try:
                DBOS.launch()
                await DBOS.register_queue_async(gw.GATHER_QUEUE_NAME, concurrency=1)
                await enqueue_gather(job_id)
                row = await _wait_completed(factory, job_id)
                assert row.state == "completed", row.report
                assert row.report["fetched"] == 2 and row.report["unique"] == 2

                # Replay: enqueueing the same job id again must not
                # re-gather; the persisted report is returned as-is.
                await enqueue_gather(job_id)
                replayed = await _wait_completed(factory, job_id, timeout_s=30.0)
                assert replayed.report == row.report
                assert calls["adapters"] == 1
            finally:
                DBOS.destroy()
        finally:
            gw._production_adapters = original_adapters  # type: ignore[assignment]
            gw.GATHER_QUEUE_NAME = original_queue
            await engine.dispose()

    asyncio.run(_run())
