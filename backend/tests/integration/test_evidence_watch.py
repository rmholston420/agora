"""ADR-0092 watch integration tests (fake search/fetch, hermetic DB).

Proves: newness is content-hash based across scans (repeat scan ->
new_unique 0, no re-ingest); changed content -> exactly the new
source; due_watches respects interval_days.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from agora.core.evidence_gathering import SearchHit
from agora.db.models import (
    Agent,
    Claim,
    EvidenceWatch,
    EvidenceWatchAlert,
    Room,
    RoomMode,
    RoomStatus,
    Run,
    RunState,
    SourceAccessGrant,
    SourceVersion,
)
from agora.db.session import session_scope
from agora.main import create_app
from agora.services import evidence_watch as watch_svc
from agora.settings import AgoraSettings
from agora.tools.transport import FetchOutcome, FetchResult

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
    with TestClient(create_app(_settings()), headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


def _fetch_ok(url: str, body: bytes) -> FetchResult:
    return FetchResult(
        outcome=FetchOutcome.OK, status=200, final_url=url, content_type="text/html", body=body
    )


def _page(title: str, body: str) -> bytes:
    return (
        f"<html><head><title>{title}</title></head><body><h1>{title}</h1><p>{body}</p></body></html>"
    ).encode()


async def _seed(client: TestClient, rid: str, runid: str) -> str:
    cid = str(uuid.uuid4())
    async with session_scope(client.app.state.session_factory) as session:
        session.add(
            Agent(
                id=str(uuid.uuid4()),
                handle=f"wth-{rid}",
                display_name=f"wth-{rid}",
                default_role="investigator",
                tool_permissions={},
                enabled=True,
            )
        )
        await session.flush()
        session.add(
            Room(
                id=rid,
                title=f"wth-{rid}",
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
        session.add(Claim(id=cid, room_id=rid, run_id=runid, author="op", current_version="1"))
        await session.flush()
    return cid


def test_watch_scans_find_only_new_content(client: TestClient) -> None:
    import anyio

    rid, runid = str(uuid.uuid4()), str(uuid.uuid4())

    async def _run():
        await _seed(client, rid, runid)
        factory = client.app.state.session_factory
        async with session_scope(factory) as session:
            watch = await watch_svc.create_watch(
                session, room_id=rid, seed_queries=["topic"], interval_days=7
            )
            watch_id = watch.id
        bodies = {
            "https://w.example/1": _page(
                "Paper one",
                "Multiagent debate improves factuality on benchmark tasks, with "
                "critic agents catching unsupported claims that a single model misses.",
            ),
            "https://w.example/2": _page(
                "Paper two",
                "Debate reduces hallucination rates in controlled experiments, though "
                "gains shrink when agents share the same underlying model weights.",
            ),
        }

        def make_adapters():
            async def search_fn(query: str):
                return [SearchHit(u, "w.example") for u in bodies]

            async def fetch_fn(url: str):
                return _fetch_ok(url, bodies[url])

            return search_fn, fetch_fn

        s1, f1 = make_adapters()
        a1 = await watch_svc.scan_watch(factory, watch_id=watch_id, search_fn=s1, fetch_fn=f1)
        async with session_scope(factory) as session:
            n_sources = len(
                (await session.execute(select(SourceAccessGrant).where(SourceAccessGrant.room_id == rid)))
                .scalars()
                .all()
            )
        s2, f2 = make_adapters()
        a2 = await watch_svc.scan_watch(factory, watch_id=watch_id, search_fn=s2, fetch_fn=f2)
        async with session_scope(factory) as session:
            n_sources_after = len(
                (await session.execute(select(SourceAccessGrant).where(SourceAccessGrant.room_id == rid)))
                .scalars()
                .all()
            )
        bodies["https://w.example/2"] = _page(
            "Paper two",
            "Debate reduces hallucination rates in controlled experiments, though "
            "gains shrink when agents share the same underlying model weights. "
            "A 2026 revision adds a follow-up study showing the effect persists "
            "across two model families and a larger benchmark set.",
        )
        s3, f3 = make_adapters()
        a3 = await watch_svc.scan_watch(factory, watch_id=watch_id, search_fn=s3, fetch_fn=f3)
        async with session_scope(factory) as session:
            alerts = (
                (
                    await session.execute(
                        select(EvidenceWatchAlert).where(EvidenceWatchAlert.watch_id == watch_id)
                    )
                )
                .scalars()
                .all()
            )
            # Filter to this room's sources only.
            n_versions = len(
                (
                    await session.execute(
                        select(SourceVersion)
                        .join(SourceAccessGrant, SourceAccessGrant.source_version_id == SourceVersion.id)
                        .where(SourceAccessGrant.room_id == rid)
                    )
                )
                .scalars()
                .unique()
                .all()
            )
        return a1, a2, a3, n_sources, n_sources_after, len(alerts), n_versions

    a1, a2, a3, n1, n2, n_alerts, n_versions = anyio.run(_run)
    assert a1.new_unique == 2 and n1 == 2
    assert a2.new_unique == 0 and n2 == 2  # no re-ingest
    assert a3.new_unique == 1  # only the changed body
    # Revision = a NEW SourceVersion; the original version is retained.
    assert n_versions == 3
    assert n_alerts == 3


def test_due_watches_field_dependent_cadence(client: TestClient) -> None:
    """Cadence is per-watch, not global: fast-moving fields scan daily,
    slow fields quarterly. A daily watch is due after 2 days but not
    after 12 hours; a 90-day watch is due after 91 days but not 30."""
    import anyio

    rid, runid = str(uuid.uuid4()), str(uuid.uuid4())

    async def _run():
        await _seed(client, rid, runid)
        factory = client.app.state.session_factory
        ids = {}
        for label, days in (("daily", 1), ("quarterly", 90)):
            async with session_scope(factory) as session:
                watch = await watch_svc.create_watch(
                    session, room_id=rid, seed_queries=[label], interval_days=days
                )
                ids[label] = watch.id
        now = datetime.now(UTC)
        async with session_scope(factory) as session:
            row = (
                await session.execute(select(EvidenceWatch).where(EvidenceWatch.id == ids["daily"]))
            ).scalar_one()
            row.last_scan_at = now - timedelta(hours=12)
            row2 = (
                await session.execute(select(EvidenceWatch).where(EvidenceWatch.id == ids["quarterly"]))
            ).scalar_one()
            row2.last_scan_at = now - timedelta(days=30)
            await session.flush()
        async with session_scope(factory) as session:
            due = {w.id for w in await watch_svc.due_watches(session, now)}
        assert ids["daily"] not in due and ids["quarterly"] not in due
        async with session_scope(factory) as session:
            row = (
                await session.execute(select(EvidenceWatch).where(EvidenceWatch.id == ids["daily"]))
            ).scalar_one()
            row.last_scan_at = now - timedelta(days=2)
            row2 = (
                await session.execute(select(EvidenceWatch).where(EvidenceWatch.id == ids["quarterly"]))
            ).scalar_one()
            row2.last_scan_at = now - timedelta(days=91)
            await session.flush()
        async with session_scope(factory) as session:
            due = {w.id for w in await watch_svc.due_watches(session, now)}
        assert ids["daily"] in due and ids["quarterly"] in due

    anyio.run(_run)


def test_due_watches_respects_interval(client: TestClient) -> None:
    import anyio

    rid, runid = str(uuid.uuid4()), str(uuid.uuid4())

    async def _run():
        await _seed(client, rid, runid)
        factory = client.app.state.session_factory
        async with session_scope(factory) as session:
            watch = await watch_svc.create_watch(session, room_id=rid, seed_queries=["t"], interval_days=7)
            watch_id = watch.id
        now = datetime.now(UTC)
        async with session_scope(factory) as session:
            due = await watch_svc.due_watches(session, now)
        assert any(w.id == watch_id for w in due)
        async with session_scope(factory) as session:
            row = (
                await session.execute(select(EvidenceWatch).where(EvidenceWatch.id == watch_id))
            ).scalar_one()
            row.last_scan_at = now - timedelta(days=3)
            await session.flush()
        async with session_scope(factory) as session:
            assert not any(w.id == watch_id for w in await watch_svc.due_watches(session, now))
        async with session_scope(factory) as session:
            row = (
                await session.execute(select(EvidenceWatch).where(EvidenceWatch.id == watch_id))
            ).scalar_one()
            row.last_scan_at = now - timedelta(days=8)
            await session.flush()
        async with session_scope(factory) as session:
            assert any(w.id == watch_id for w in await watch_svc.due_watches(session, now))

    anyio.run(_run)
