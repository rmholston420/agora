"""ADR-0093 INT-EV-07 follow-up: launched-DBOS E2E for the statistics queue.

The plain-core tests prove ``execute_model_run_job``; this test proves the
real dispatch path: ``DBOS.launch()`` -> queue registration ->
``enqueue_model_run`` -> durable workflow execution -> persisted result,
plus replay-safety when the same run id is enqueued twice.

Runs against the session's hermetic scratch DB pair (see
``tests/_scratch_db.py``); the dev worker never sees these URLs.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import select

from agora.core.ids import new_id
from agora.db.models import ModelRun, Room, RoomMode, RoomStatus, Run, RunState
from agora.db.session import make_engine, make_session_factory, session_scope
from agora.runtime import statistics_workflow as wf
from agora.runtime.statistics_workflow import enqueue_model_run, queue_model_run
from agora.services import statistics as svc
from agora.services.mutations import MutationService
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


async def _seed(factory) -> tuple[str, str, str]:
    room_id, run_id = new_id(), new_id()
    async with session_scope(factory) as session:
        session.add(
            Room(
                id=room_id,
                title=f"dbos-e2e-{room_id}",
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
                phase="framing",
                config_snapshot={},
                budget={},
                state=RunState.active,
            )
        )
        await session.flush()
        definition = await svc.register_definition(session, plugin_id="p1-finite-exact", version="dbos-e2e-1")
        definition.approval_status = "approved"
        await session.flush()
        row = await queue_model_run(
            session,
            room_id=room_id,
            run_id=run_id,
            definition_id=definition.id,
            inputs={"counts": [3, 1], "prior": [1.0, 1.0]},
            seed=7,
        )
        return room_id, run_id, row.id


async def _wait_completed(factory, model_run_id: str, timeout_s: float = 120.0) -> ModelRun:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while True:
        async with session_scope(factory) as session:
            row = (await session.execute(select(ModelRun).where(ModelRun.id == model_run_id))).scalar_one()
            if row.status == "completed":
                return row
            if row.status in ("denied", "not_quantifiable"):
                return row
        if asyncio.get_event_loop().time() > deadline:
            raise TimeoutError(f"model run {model_run_id} did not complete in {timeout_s}s")
        await asyncio.sleep(0.5)


def test_statistics_queue_launched_dbos_e2e() -> None:
    from dbos import DBOS

    from agora.runtime import workflow as _wf

    async def _run() -> None:
        settings = load_settings()
        engine = make_engine(settings)
        factory = make_session_factory(engine)
        try:
            _wf.configure(
                session_factory=factory,
                mutation_service=MutationService(factory),
                gateway=None,
                settings=settings,
            )
            _, _, model_run_id = await _seed(factory)
            # DBOS queue names must be unique across applications sharing
            # one system database (the hermetic scratch pair). Worker
            # tests register STATISTICS_QUEUE_NAME under app "agora"
            # first, so this app registers under a distinct queue name;
            # enqueue_model_run reads the module global at call time.
            wf.STATISTICS_QUEUE_NAME = "agora-statistics-e2e"
            try:
                DBOS(
                    config={
                        "name": "agora-statistics-e2e",
                        "system_database_url": settings.DBOS_SYSTEM_DATABASE_URL,
                        "application_version": "agora-statistics-e2e",
                        "executor_id": f"agora-statistics-e2e-{uuid.uuid4().hex[:8]}",
                        "log_level": "ERROR",
                    }
                )
                try:
                    DBOS.launch()
                    await DBOS.register_queue_async(wf.STATISTICS_QUEUE_NAME, concurrency=1)
                    await enqueue_model_run(model_run_id)
                    row = await _wait_completed(factory, model_run_id)
                    assert row.status == "completed", row.results
                    assert row.results["posterior"] == pytest.approx([2 / 3, 1 / 3])
                    assert row.results["alpha"] == [4.0, 2.0]
                    assert row.manifest["seed"] == 7

                    # Replay: enqueueing the same run id again must not
                    # re-execute or corrupt the completed result.
                    await enqueue_model_run(model_run_id)
                    replayed = await _wait_completed(factory, model_run_id, timeout_s=30.0)
                    assert replayed.status == "completed"
                    assert replayed.results["posterior"] == pytest.approx([2 / 3, 1 / 3])
                finally:
                    DBOS.destroy()
            finally:
                wf.STATISTICS_QUEUE_NAME = "agora-statistics"
        finally:
            await engine.dispose()

    asyncio.run(_run())
