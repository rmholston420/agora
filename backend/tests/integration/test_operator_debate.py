"""``POST /api/operator/debate`` — native debate launch gates.

Hermetic scratch DB; the driver spawn is monkeypatched so no child
process or :8090 call happens. Preflight is made green by seeding a
profile version at the worker URL plus a usable capability report.
"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, update

import agora.api.operator as op_mod
from agora.db.models import (
    Activation,
    ActivationState,
    CapabilityReport,
    Run,
    RunState,
    WakeItem,
)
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
    with TestClient(
        create_app(_settings()),
        headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"},
    ) as c:
        yield c


@pytest.fixture(scope="module")
def session_factory():
    return create_app(_settings()).state.session_factory


@pytest.fixture(autouse=True)
def _clean_backlog_tables(session_factory):
    """The scratch DB is session-scoped and shared across integration
    files; leftover activations/wakes/nonterminal runs from earlier
    files make the backlog gate report not-ready_for_burn. Neutralize
    that global state before each test."""

    async def _wipe() -> None:
        async with session_factory() as session:
            # Retire leftover queued/running activations (drain and the
            # backlog gate only count queued/running; deleting would
            # cascade through context_bundles into model_calls).
            await session.execute(
                update(Activation)
                .where(Activation.state.in_((ActivationState.queued, ActivationState.running)))
                .values(state=ActivationState.failed)
            )
            await session.execute(delete(WakeItem))
            await session.execute(
                update(Run)
                .where(Run.state.in_((RunState.active, RunState.awaiting_operator)))
                .values(state=RunState.failed)
            )
            await session.commit()

    asyncio.run(_wipe())
    yield


async def _seed_usable_report(session_factory, version_id: str) -> None:
    async with session_factory() as session:
        session.add(
            CapabilityReport(
                id=str(uuid.uuid4()),
                profile_version_id=version_id,
                server_fingerprint="fake-server/1.0",
                runtime_fingerprint="test",
                suite_version="t7.1/1",
                test_results={"usable": True, "tests": {}},
                selected_mode="prompted",
                usable=True,
            )
        )
        await session.commit()


def _green_version(client: TestClient, session_factory) -> str:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"deb-{uuid.uuid4().hex[:10]}"},
        json={
            "name": f"prof-{uuid.uuid4().hex[:10]}",
            "endpoint": WORKER_URL,
            "model_id": "mu_d",
            "temperature": 1.0,
            "top_p": 1.0,
            "input_limit": 131_072,
            "output_limit": 8_000,
            "output_mode": "chat",
        },
    )
    assert r.status_code == 201, r.text
    vid = r.json()["current_version_id"]
    asyncio.run(_seed_usable_report(session_factory, vid))
    return vid


def _payload(vid: str) -> dict:
    return {
        "motion": "01",
        "motion_text": "Deterministic workflows vs LLM-driven loops",
        "arm": "default",
        "profile_version_id": vid,
        "wall_seconds": 600,
        "max_activations": 12,
    }


def test_launch_spawns_stub_driver_and_reports_status(client, session_factory, monkeypatch) -> None:
    spawned: list[tuple] = []

    def fake_spawn(req, ceilings):
        spawned.append((req, ceilings))
        return 4242

    monkeypatch.setattr(op_mod, "_spawn_debate_driver", fake_spawn)
    vid = _green_version(client, session_factory)
    r = client.post("/api/operator/debate", json=_payload(vid))
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["launch_id"].startswith("01-default-")
    assert body["ceilings"] == [600, 12, 5_000_000]
    assert body["child_pid"] == 4242
    assert len(spawned) == 1
    status = client.get(f"/api/operator/debate/{body['launch_id']}")
    assert status.status_code == 200
    assert status.json()["status"] == "launched"


def test_launch_blocked_when_preflight_red(client, session_factory) -> None:
    r = client.post("/api/operator/debate", json=_payload(str(uuid.uuid4())))
    assert r.status_code == 409
    assert r.json()["detail"]["gate"] == "profile_version"


def test_launch_rejects_brief_without_seat_enforce(client, session_factory) -> None:
    vid = _green_version(client, session_factory)
    payload = _payload(vid)
    payload.update(seat_enforce=False, auditor_brief="fact F")
    r = client.post("/api/operator/debate", json=payload)
    assert r.status_code == 409
    assert r.json()["detail"]["gate"] == "seat_enforce"


def test_stop_kills_driver_and_is_idempotent_guarded(client, session_factory, monkeypatch) -> None:
    killed: list[int] = []
    monkeypatch.setattr(op_mod, "_spawn_debate_driver", lambda req, ceilings: 4242)
    monkeypatch.setattr(op_mod, "_kill_debate_driver", killed.append)
    vid = _green_version(client, session_factory)
    body = client.post("/api/operator/debate", json=_payload(vid)).json()
    r = client.post(f"/api/operator/debate/{body['launch_id']}/stop")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "stopped"
    assert killed == [4242]
    # Second stop: already stopped -> 409.
    assert client.post(f"/api/operator/debate/{body['launch_id']}/stop").status_code == 409
    # Unknown launch -> 404.
    assert client.post("/api/operator/debate/nope/stop").status_code == 404


def test_unknown_launch_404(client) -> None:
    assert client.get("/api/operator/debate/nope").status_code == 404
