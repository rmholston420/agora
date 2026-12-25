"""INT-EV-08 follow-up: launched-DBOS E2E for the P5 sampler plugin.

Proves the real dispatch path for a PyMC-backed plugin: DBOS.launch()
-> queue registration -> enqueue_model_run -> durable workflow
execution -> persisted posterior, with the manifest seed threaded
into the sampler. The plain-core test proves the approval gate; this
one proves P5 survives the launched worker.

Hermetic scratch DB pair only (see tests/_scratch_db.py).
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


async def _seed(factory) -> str:
    room_id, run_id = new_id(), new_id()
    async with session_scope(factory) as session:
        session.add(
            Room(
                id=room_id,
                title=f"p5-dbos-e2e-{room_id}",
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
        definition = await svc.register_definition(
            session, plugin_id="p5-hierarchical-beta-binomial", version="dbos-e2e-1"
        )
        definition.approval_status = "approved"
        await session.flush()
        row = await queue_model_run(
            session,
            room_id=room_id,
            run_id=run_id,
            definition_id=definition.id,
            inputs={
                "studies": [
                    {"detections": 8, "trials": 10},
                    {"detections": 3, "trials": 10},
                    {"detections": 9, "trials": 12},
                    {"detections": 1, "trials": 8},
                ],
                "sampler": {"draws": 1000, "tune": 1000, "chains": 4},
            },
            seed=42,
        )
        return row.id


async def _wait_terminal(factory, model_run_id: str, timeout_s: float = 300.0) -> ModelRun:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while True:
        async with session_scope(factory) as session:
            row = (await session.execute(select(ModelRun).where(ModelRun.id == model_run_id))).scalar_one()
            if row.status in ("completed", "denied", "not_quantifiable", "diagnostic_failure"):
                return row
        if asyncio.get_event_loop().time() > deadline:
            raise TimeoutError(f"P5 model run {model_run_id} did not terminate in {timeout_s}s")
        await asyncio.sleep(0.5)


def test_p5_launched_dbos_e2e() -> None:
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
            model_run_id = await _seed(factory)
            # DBOS queue names must be unique across applications sharing
            # one system database (the hermetic scratch pair). The P1
            # E2E already owns STATISTICS_QUEUE_NAME under its own app
            # name, so register this app under a distinct queue name;
            # enqueue_model_run reads the module global at call time.
            wf.STATISTICS_QUEUE_NAME = "agora-statistics-p5-e2e"
            try:
                DBOS(
                    config={
                        "name": "agora-statistics-p5-e2e",
                        "system_database_url": settings.DBOS_SYSTEM_DATABASE_URL,
                        "application_version": "agora-statistics-p5-e2e",
                        "executor_id": f"agora-statistics-p5-e2e-{uuid.uuid4().hex[:8]}",
                        "log_level": "ERROR",
                    }
                )
                try:
                    DBOS.launch()
                    await DBOS.register_queue_async(wf.STATISTICS_QUEUE_NAME, concurrency=1)
                    await enqueue_model_run(model_run_id)
                    row = await _wait_terminal(factory, model_run_id)
                    assert row.status == "completed", row.results
                    assert row.results["status"] == "ok"
                    assert row.manifest["seed"] == 42
                    assert row.results["sampler_diagnostics"]["seed"] == 42
                    assert 0.0 < row.results["population_mean_p"]["mean"] < 1.0
                    assert row.results["sampler_diagnostics"]["divergences"] == 0
                    assert row.results["sampler_diagnostics"]["max_rhat"] <= 1.01
                    assert row.results["sampler_diagnostics"]["min_ess_bulk"] >= 400

                    # Replay: re-enqueue must return the persisted result
                    # without re-sampling.
                    await enqueue_model_run(model_run_id)
                    replayed = await _wait_terminal(factory, model_run_id, timeout_s=60.0)
                    assert replayed.status == "completed"
                    assert replayed.results["population_mean_p"] == row.results["population_mean_p"]
                finally:
                    DBOS.destroy()
            finally:
                wf.STATISTICS_QUEUE_NAME = "agora-statistics"
        finally:
            await engine.dispose()

    asyncio.run(_run())
