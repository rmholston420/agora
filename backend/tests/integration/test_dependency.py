"""INT-EV-04 dependency core + service tests."""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from agora.core.dependency import (
    Edge,
    find_cycles,
    is_independent,
    stale_claim_versions,
)
from agora.core.errors import DomainError
from agora.db.models import Room, RoomMode, RoomStatus
from agora.db.session import session_scope
from agora.main import create_app
from agora.services import dependency as svc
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


def test_cycle_detection() -> None:
    edges = [
        Edge("derives_from", "source_version", "a", "source_version", "b", True),
        Edge("derives_from", "source_version", "b", "source_version", "a", True),
    ]
    assert find_cycles(edges)


def test_verified_path_breaks_independence() -> None:
    edges = [
        Edge("depends_on_sample", "source_version", "a", "claim_version", "c1", True),
    ]
    assert not is_independent(edges, node_type="source_version", node_id="a", against={"claim_version:c1"})
    unverified = [
        Edge("depends_on_sample", "source_version", "a", "claim_version", "c1", False),
    ]
    assert is_independent(unverified, node_type="source_version", node_id="a", against={"claim_version:c1"})


def test_stale_claim_versions_transitive() -> None:
    edges = [
        Edge("depends_on_sample", "claim_version", "c1", "source_version", "sv1", True),
        Edge("derives_from", "source_version", "sv1", "source_version", "sv0", True),
    ]
    assert stale_claim_versions(edges, "source_version", "sv0") == ["c1"]


def test_add_edge_rejects_cycle_and_basisless_verified(client: TestClient) -> None:
    import anyio

    async def _run() -> None:
        factory = client.app.state.session_factory
        room_id = str(uuid.uuid4())
        async with session_scope(factory) as session:
            session.add(
                Room(
                    id=room_id,
                    title=f"dep-{room_id}",
                    mode=RoomMode.research,
                    status=RoomStatus.idle,
                    control_epoch=0,
                    last_seq=1,
                )
            )
            await session.flush()
            await svc.add_edge(
                session,
                room_id=room_id,
                edge_type="derives_from",
                source_type="source_version",
                source_id="a",
                target_type="source_version",
                target_id="b",
                basis={"locator": "p.1"},
                verified=True,
            )
            with pytest.raises(DomainError):
                await svc.add_edge(
                    session,
                    room_id=room_id,
                    edge_type="derives_from",
                    source_type="source_version",
                    source_id="b",
                    target_type="source_version",
                    target_id="a",
                    basis={"locator": "p.2"},
                    verified=True,
                )
            with pytest.raises(DomainError):
                await svc.add_edge(
                    session,
                    room_id=room_id,
                    edge_type="derives_from",
                    source_type="source_version",
                    source_id="c",
                    target_type="source_version",
                    target_id="a",
                    verified=True,
                )
        async with session_scope(factory) as session:
            assert await svc.room_cycles(session, room_id=room_id) == []

    anyio.run(_run)
