"""ADR-0091 DBOS gather workflow tests (fake adapters, hermetic DB).

Proves: run_gather executes the driver against a persisted job and
persists its report; a completed job is replay-safe (report returned,
no re-gather); POST /api/evidence-gather async_mode enqueues and
returns 202 without the 300s sync cap.
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from agora.core.evidence_gathering import GatherPlan, SearchHit
from agora.db.models import Agent, Claim, Room, RoomMode, RoomStatus, Run, RunState
from agora.db.session import session_scope
from agora.main import create_app
from agora.runtime import gather_workflow
from agora.runtime.gather_workflow import execute_gather_job
from agora.services import evidence_gathering as gather_svc
from agora.settings import AgoraSettings
from agora.tools.transport import FetchOutcome, FetchResult

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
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
    with TestClient(create_app(_settings()), headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


async def _seed(client: TestClient, claim_id: str) -> tuple[str, str]:
    rid, aid, runid = (str(uuid.uuid4()) for _ in range(3))
    async with session_scope(client.app.state.session_factory) as session:
        session.add(
            Agent(
                id=aid,
                handle=f"gw-{rid}",
                display_name=f"gw-{rid}",
                default_role="investigator",
                tool_permissions={},
                enabled=True,
            )
        )
        await session.flush()
        session.add(
            Room(
                id=rid,
                title=f"gw-{rid}",
                mode=RoomMode.research,
                status=RoomStatus.idle,
                control_epoch=0,
                last_seq=1,
            )
        )
        await session.flush()
        session.add(
            Run(id=runid, room_id=rid, state=RunState.active, phase="FRAMING", config_snapshot={}, budget={})
        )
        await session.flush()
        session.add(Claim(id=claim_id, room_id=rid, run_id=runid, author="op", current_version="1"))
        await session.flush()
    return rid, runid


def _page(body: str) -> bytes:
    return f"<html><head><title>t</title></head><body><h1>t</h1><p>{body}</p></body></html>".encode()


def test_run_gather_completes_and_replay_is_noop(client: TestClient, monkeypatch) -> None:
    import anyio

    claim_id = str(uuid.uuid4())

    async def search_fn(query: str):
        return [SearchHit("https://w.example/1", "w.example"), SearchHit("https://w.example/2", "w.example")]

    bodies = {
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
            outcome=FetchOutcome.OK, status=200, final_url=url, content_type="text/html", body=bodies[url]
        )

    calls = {"adapters": 0}

    def fake_adapters(settings: object):
        calls["adapters"] += 1
        return search_fn, fetch_fn

    monkeypatch.setattr(gather_workflow, "_production_adapters", fake_adapters)
    monkeypatch.setattr(
        gather_workflow,
        "_require",
        lambda key: client.app.state.session_factory if key == "session_factory" else object(),
    )

    async def _run():
        rid, runid = await _seed(client, claim_id)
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
        async with session_scope(client.app.state.session_factory) as session:
            job = await gather_svc.create_job(session, room_id=rid, run_id=runid, plan=plan)
            job_id = job.id
        first = await execute_gather_job(job_id)
        assert first["state"] == "completed"
        assert first["report"]["fetched"] == 2 and first["report"]["unique"] == 2
        # Replay: report already persisted -> no second gather.
        second = await execute_gather_job(job_id)
        assert second["report"] == first["report"]
        assert calls["adapters"] == 1

    anyio.run(_run)


def test_async_gather_enqueues_202_and_keeps_wall_time(client: TestClient) -> None:
    import anyio

    claim_id = str(uuid.uuid4())
    rid, runid = anyio.run(_seed, client, claim_id)
    enqueued: list[str] = []

    async def fake_enqueuer(job_id: str) -> None:
        enqueued.append(job_id)

    client.app.state.gather_enqueuer = fake_enqueuer
    try:
        resp = client.post(
            "/api/evidence-gather",
            json={
                "room_id": rid,
                "run_id": runid,
                "claim_id": claim_id,
                "seed_queries": ["alpha"],
                "max_wall_seconds": 3600,
                "async_mode": True,
            },
        )
        assert resp.status_code == 202, resp.text
        assert resp.json()["state"] == "pending"
        assert resp.json()["plan"]["max_wall_seconds"] == 3600  # not clamped to sync 300s
        assert enqueued == [resp.json()["id"]]
    finally:
        del client.app.state.gather_enqueuer
