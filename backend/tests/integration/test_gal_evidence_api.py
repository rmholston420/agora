"""INT-EV-06 GAL API tests (hermetic DB, feature flags on)."""

from __future__ import annotations

import os
import uuid

import anyio
import pytest
from fastapi.testclient import TestClient

from agora.db.models import Room, RoomMode, RoomStatus, Run
from agora.db.session import session_scope
from agora.main import create_app
from agora.services import appraisal as appraisal_svc
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:***@127.0.0.1:5435/agora")


def _settings(**flags: bool) -> AgoraSettings:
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
        **flags,  # type: ignore[arg-type]
    )


def _client(settings: AgoraSettings) -> TestClient:
    return TestClient(
        create_app(settings),
        headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"},
    )


@pytest.fixture(scope="module")
def client():
    with _client(_settings(AGORA_FEATURE_EVIDENCE_APPRAISAL=True, AGORA_FEATURE_STATISTICS=True)) as c:
        yield c


def _seed_rubrics(client: TestClient) -> None:
    async def _run() -> None:
        async with session_scope(client.app.state.session_factory) as session:
            await appraisal_svc.seed_default_rubrics(session)

    anyio.run(_run)


def test_appraisal_api_flow(client: TestClient) -> None:
    _seed_rubrics(client)
    target_id = str(uuid.uuid4())
    resp = client.post(
        "/api/appraisals",
        json={
            "target_id": target_id,
            "reviewer": "operator",
            "kind": "source",
            "profile": {
                "dimensions": {
                    "S1": "met",
                    "S2": "met",
                    "S3": "partial",
                    "S4": "met",
                    "S5": "met",
                    "SU": "met",
                }
            },
        },
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["verdict"] == "qualified"
    listed = client.get("/api/appraisals", params={"target_id": target_id})
    assert listed.status_code == 200
    assert len(listed.json()) == 1


def test_feature_flag_off_blocks_appraisal() -> None:
    with _client(_settings()) as c:
        resp = c.post(
            "/api/appraisals",
            json={
                "target_id": str(uuid.uuid4()),
                "reviewer": "operator",
                "kind": "source",
                "profile": {"S1": "met"},
            },
        )
        assert resp.status_code in (401, 403, 422)


def test_statistics_api_register_and_execute(client: TestClient) -> None:
    async def _seed() -> None:
        factory = client.app.state.session_factory
        room_id, run_id = str(uuid.uuid4()), str(uuid.uuid4())
        async with session_scope(factory) as session:
            session.add(
                Room(
                    id=room_id,
                    title=f"gal-api-{room_id}",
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
                    state="active",
                    phase="framing",
                    config_snapshot={},
                    budget={},
                )
            )
            await session.flush()
        # store ids for the request below via client state
        client.app.state._gal_room_id = room_id
        client.app.state._gal_run_id = run_id

    anyio.run(_seed)
    resp = client.post(
        "/api/model-definitions", json={"plugin_id": "p1-finite-exact", "version": "api-test-1"}
    )
    assert resp.status_code == 201, resp.text
    definition_id = resp.json()["id"]
    assert resp.json()["approval_status"] == "unapproved"
    denied = client.post(
        "/api/model-runs",
        json={
            "room_id": client.app.state._gal_room_id,
            "run_id": client.app.state._gal_run_id,
            "definition_id": definition_id,
            "inputs": {"counts": [3, 1]},
        },
    )
    assert denied.status_code in (400, 422), denied.text
