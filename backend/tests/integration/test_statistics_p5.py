"""INT-EV-08: P5 approval gate + workflow execution (hermetic DB).

Unapproved P5 definitions are denied by the workflow core before any
sampling; approved ones execute through ``execute_model_run_job``
with the manifest seed threaded to the plugin.
"""

from __future__ import annotations

import os
import uuid

import anyio
import pytest
from fastapi.testclient import TestClient

from agora.db.models import Room, RoomMode, RoomStatus, Run, RunState
from agora.db.session import session_scope
from agora.main import create_app
from agora.runtime import statistics_workflow as wf
from agora.runtime.statistics_workflow import queue_model_run
from agora.services import statistics as svc
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:***@127.0.0.1:5435/agora")


def _settings() -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    with TestClient(
        create_app(_settings()),
        headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"},
    ) as c:
        yield c


def test_p5_unapproved_denied_then_approved_executes(client: TestClient) -> None:
    async def _run() -> None:
        factory = client.app.state.session_factory
        wf._require = lambda key: factory  # type: ignore[assignment]
        async with session_scope(factory) as session:
            room_id, run_id = str(uuid.uuid4()), str(uuid.uuid4())
            session.add(
                Room(
                    id=room_id,
                    title=f"p5-{room_id}",
                    mode=RoomMode.research,
                    status=RoomStatus.idle,
                    last_seq=1,
                )
            )
            session.add(
                Run(
                    id=run_id,
                    room_id=room_id,
                    state=RunState.active,
                    phase="framing",
                    config_snapshot={},
                    budget={},
                )
            )
            definition = await svc.register_definition(
                session, plugin_id="p5-hierarchical-beta-binomial", version="1.0.0"
            )
            assert definition.approval_status == "unapproved"
            queued = await queue_model_run(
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
            model_run_id = queued.id

        denied = await wf.execute_model_run_job(model_run_id)
        assert denied["status"] == "denied"
        assert denied["results"]["reason"].endswith("is unapproved")

        async with session_scope(factory) as session:
            from sqlalchemy import select

            from agora.db.models import ModelDefinition

            row = (
                await session.execute(select(ModelDefinition).where(ModelDefinition.id == definition.id))
            ).scalar_one()
            row.approval_status = "approved"
            await session.flush()
            # A denied run is terminal (replay short-circuit); the
            # operator flow is approve-then-queue, so queue a fresh run.
            approved_queued = await queue_model_run(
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
            approved_id = approved_queued.id

        done = await wf.execute_model_run_job(approved_id)
        assert done["status"] == "completed", done
        assert done["results"]["status"] == "ok"
        assert done["results"]["sampler_diagnostics"]["seed"] == 42
        assert 0.0 < done["results"]["population_mean_p"]["mean"] < 1.0

        again = await wf.execute_model_run_job(approved_id)
        assert again["status"] == "completed"  # replay-safe

    anyio.run(_run)
