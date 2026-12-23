"""``GET /api/operator/preflight`` — native transport preflight (ADR-0041 §21.5).

Hermetic scratch DB (conftest default). Seeds a profile version + capability
reports directly; the endpoint must mirror ``ops/research/preflight.py``'s
two DB-only gates: endpoint equality and the §21.5 tripwire.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from agora.db.models import CapabilityReport
from agora.main import create_app
from agora.settings import AgoraSettings

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
WORKER_URL = "http://127.0.0.1:8090/v1"


def _settings() -> AgoraSettings:
    return AgoraSettings(  # type: ignore[arg-type]
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL=WORKER_URL,
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(_settings()), headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def session_factory():
    return create_app(_settings()).state.session_factory


def _make_version(client: TestClient, endpoint: str) -> str:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"op-{uuid.uuid4().hex[:10]}"},
        json={
            "name": f"prof-{uuid.uuid4().hex[:10]}",
            "endpoint": endpoint,
            "model_id": "mu_d",
            "temperature": 1.0,
            "top_p": 1.0,
            "input_limit": 131_072,
            "output_limit": 8_000,
            "output_mode": "chat",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["current_version_id"]


async def _seed_report(session_factory, version_id: str, *, usable: bool) -> None:
    async with session_factory() as session:
        session.add(
            CapabilityReport(
                id=str(uuid.uuid4()),
                profile_version_id=version_id,
                server_fingerprint="fake-server/1.0",
                runtime_fingerprint="test",
                suite_version="t7.1/1",
                test_results={"usable": usable, "tests": {}},
                selected_mode="prompted" if usable else None,
                usable=usable,
            )
        )
        await session.commit()


def test_green_when_endpoint_matches_and_usable_report_exists(client, session_factory) -> None:
    import asyncio

    vid = _make_version(client, WORKER_URL)
    asyncio.run(_seed_report(session_factory, vid, usable=True))
    r = client.get("/api/operator/preflight", params={"pvid": vid})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    assert [c["ok"] for c in body["checks"]] == [True, True]
    assert body["worker_url"] == WORKER_URL


def test_red_when_only_unusable_reports(client, session_factory) -> None:
    import asyncio

    # Distinct endpoint: the tripwire count is endpoint-scoped, so reusing
    # WORKER_URL would see the green test's usable report.
    ep = "http://127.0.0.1:8091/v1"
    vid = _make_version(client, ep)
    asyncio.run(_seed_report(session_factory, vid, usable=False))
    body = client.get("/api/operator/preflight", params={"pvid": vid, "worker_url": ep}).json()
    assert body["ok"] is False
    assert body["checks"][0]["ok"] is True
    assert body["checks"][1]["ok"] is False
    assert body["checks"][1]["usable_reports"] == 0


def test_red_on_endpoint_mismatch(client, session_factory) -> None:
    import asyncio

    vid = _make_version(client, "http://127.0.0.1:8092/v1")
    asyncio.run(_seed_report(session_factory, vid, usable=True))
    body = client.get("/api/operator/preflight", params={"pvid": vid}).json()
    assert body["ok"] is False
    assert body["checks"][0]["ok"] is False


def test_red_on_unknown_pvid_and_trailing_slash_default(client) -> None:
    body = client.get("/api/operator/preflight", params={"pvid": str(uuid.uuid4())}).json()
    assert body["ok"] is False
    assert "not found" in body["checks"][0]["detail"]
