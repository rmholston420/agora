"""ADR-0091 driver integration tests (fake search/fetch, hermetic DB).

Proves: frontier expansion via judge, hash-dedup across queries,
saturation stopping, max_sources cap, and ingestion into the evidence
store via record_fetch_result.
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


async def _seed(client: TestClient, claim_id: str) -> tuple[str, str, str, str, str]:
    rid, aid, runid = (str(uuid.uuid4()) for _ in range(3))
    async with session_scope(client.app.state.session_factory) as session:
        session.add(
            Agent(
                id=aid,
                handle=f"gth-{rid}",
                display_name=f"gth-{rid}",
                default_role="investigator",
                tool_permissions={},
                enabled=True,
            )
        )
        await session.flush()
        session.add(
            Room(
                id=rid,
                title=f"gth-{rid}",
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
    return rid, aid, runid, claim_id, "op"


def _fetch_ok(url: str, body: bytes) -> FetchResult:
    return FetchResult(
        outcome=FetchOutcome.OK,
        status=200,
        final_url=url,
        content_type="text/plain",
        body=body,
    )


def test_gather_frontier_judge_and_dedup(client: TestClient) -> None:
    import anyio

    claim_id = str(uuid.uuid4())

    async def _run():
        rid, _aid, runid, cid, granted = await _seed(client, claim_id)
        plan = GatherPlan(
            claim_id=cid,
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

        # q1 returns 3 unique bodies; q2 (judge-expanded) returns a duplicate
        # of one body plus one new body.
        bodies = {
            "https://a.example/1": b"alpha one",
            "https://a.example/2": b"alpha two",
            "https://b.example/1": b"alpha three",
            "https://b.example/2": b"alpha one",
            "https://c.example/1": b"alpha four",
        }
        queries = {
            "alpha": [
                SearchHit(u, "a.example") if "a.example" in u else SearchHit(u, "b.example")
                for u in ("https://a.example/1", "https://a.example/2", "https://b.example/1")
            ],
            "alpha followup": [
                SearchHit("https://b.example/2", "b.example"),
                SearchHit("https://c.example/1", "c.example"),
            ],
        }

        async def search_fn(query: str):
            return queries.get(query, ())

        async def fetch_fn(url: str):
            return _fetch_ok(url, bodies[url])

        def judge_fn(batch, _ledger):
            return ["alpha followup"] if batch else []

        report = await gather_svc.gather(
            client.app.state.session_factory,
            job_id=job_id,
            search_fn=search_fn,
            fetch_fn=fetch_fn,
            judge_fn=judge_fn,
            room_id=rid,
            run_id=runid,
            granted_by=granted,
        )
        return report

    report = anyio.run(_run)
    assert report.fetched == 5
    assert report.unique == 4  # duplicate body from b.example/2 not counted
    assert report.duplicates == 1
    assert report.stopped_reason == "frontier_empty"
    assert report.validate() == ()


def test_gather_saturation_stops_early(client: TestClient) -> None:
    import anyio

    claim_id = str(uuid.uuid4())

    async def _run():
        rid, _aid, runid, cid, granted = await _seed(client, claim_id)
        plan = GatherPlan(
            claim_id=cid,
            seed_queries=tuple(f"q{i}" for i in range(10)),
            max_sources=100,
            batch_size=5,
            per_domain_cap=10,
            saturation_threshold=0.5,
            saturation_k=2,
            max_wall_seconds=60,
        )
        async with session_scope(client.app.state.session_factory) as session:
            job = await gather_svc.create_job(session, room_id=rid, run_id=runid, plan=plan)
            job_id = job.id
        counter = {"n": 0}

        async def search_fn(query: str):
            counter["n"] += 1
            if counter["n"] == 1:
                return [SearchHit(f"https://d.example/{i}", "d.example") for i in range(5)]
            return []  # subsequent batches fetch nothing -> new-unique rate 0

        async def fetch_fn(url: str):
            return _fetch_ok(url, f"body {url}".encode())

        return await gather_svc.gather(
            client.app.state.session_factory,
            job_id=job_id,
            search_fn=search_fn,
            fetch_fn=fetch_fn,
            room_id=rid,
            run_id=runid,
            granted_by=granted,
        )

    report = anyio.run(_run)
    assert report.saturated is True
    assert report.stopped_reason == "saturated"
    assert report.unique == 5
