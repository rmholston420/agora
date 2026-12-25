"""INT-EV-05 statistics service + workflow tests (hermetic DB)."""

from __future__ import annotations

import os
import uuid

import anyio
import pytest
from fastapi.testclient import TestClient

from agora.core.errors import DomainError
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


def test_service_register_and_execute(client: TestClient) -> None:
    async def _run() -> None:
        factory = client.app.state.session_factory
        async with session_scope(factory) as session:
            with pytest.raises(DomainError):
                await svc.register_definition(session, plugin_id="not-a-plugin", version="1.0.0")
            definition = await svc.register_definition(session, plugin_id="p1-finite-exact", version="1.0.0")
            assert definition.approval_status == "unapproved"
            with pytest.raises(DomainError):
                await svc.execute_model_run(
                    session,
                    room_id=str(uuid.uuid4()),
                    run_id=str(uuid.uuid4()),
                    definition_id=definition.id,
                    inputs={"counts": [3, 1]},
                )
            definition.approval_status = "approved"
            await session.flush()
            room_id, run_id = str(uuid.uuid4()), str(uuid.uuid4())
            session.add(
                Room(
                    id=room_id,
                    title=f"stats-{room_id}",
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
            await session.flush()
            run = await svc.execute_model_run(
                session,
                room_id=room_id,
                run_id=run_id,
                definition_id=definition.id,
                inputs={"counts": [3, 1]},
            )
            assert run.status == "completed"
            assert run.results["posterior"] == [0.666666666667, 0.333333333333]

    anyio.run(_run)


def test_workflow_core_executes_queued_run(client: TestClient) -> None:
    async def _run() -> None:
        factory = client.app.state.session_factory
        wf._require = lambda key: factory  # type: ignore[assignment]
        async with session_scope(factory) as session:
            room_id, run_id = str(uuid.uuid4()), str(uuid.uuid4())
            session.add(
                Room(
                    id=room_id,
                    title=f"stats-wf-{room_id}",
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
            definition = await svc.register_definition(session, plugin_id="p2-beta-binomial", version="1.0.0")
            definition.approval_status = "approved"
            await session.flush()
            queued = await queue_model_run(
                session,
                room_id=room_id,
                run_id=run_id,
                definition_id=definition.id,
                inputs={"detections": 3, "trials": 5},
            )
            model_run_id = queued.id
        result = await wf.execute_model_run_job(model_run_id)
        assert result["status"] == "completed"
        assert result["results"]["predictive_detection_probability"] == pytest.approx(4 / 7)
        again = await wf.execute_model_run_job(model_run_id)
        assert again["status"] == "completed"  # replay-safe, no re-execution

    anyio.run(_run)
