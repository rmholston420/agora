"""``GET /api/operator/backlog`` — read-only drain pre-check.

Hermetic scratch DB. Empty DB must report ready; a queued activation must
flip ``ready_for_burn`` and show up in the counts.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from agora.core.ids import new_id
from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    ResourceBudgetScope,
    Room,
    WakeItem,
    WakeState,
)
from agora.main import create_app
from agora.settings import AgoraSettings

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"


def _settings() -> AgoraSettings:
    return AgoraSettings(  # type: ignore[arg-type]
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:8090/v1",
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


def test_backlog_reports_shape(client) -> None:
    r = client.get("/api/operator/backlog")
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body["activations"]) == {"queued", "running"}
    assert set(body["wake_items"]) == {"pending", "claimed"}
    assert isinstance(body["runs"]["nonterminal"], int)
    assert isinstance(body["runs"]["nonterminal_ids"], list)
    # ready_for_burn must agree with the reported counts.
    assert body["ready_for_burn"] == (
        body["activations"]["queued"] == 0
        and body["activations"]["running"] == 0
        and body["wake_items"]["pending"] == 0
        and body["wake_items"]["claimed"] == 0
        and body["runs"]["nonterminal"] == 0
    )


async def _seed_queued_activation(session_factory) -> None:
    suffix = uuid.uuid4().hex[:10]
    room_id, agent_id = new_id(), new_id()
    async with session_factory() as session:
        session.add(Room(id=room_id, title=f"backlog-{suffix}", mode="research"))
        session.add(
            Agent(
                id=agent_id,
                handle=f"backlog-agent-{suffix}",
                display_name="Backlog Agent",
                default_role="investigator",
            )
        )
        await session.commit()
    async with session_factory() as session:
        session.add(
            Activation(
                id=new_id(),
                room_id=room_id,
                agent_id=agent_id,
                epoch=1,
                phase_generation=1,
                state=ActivationState.queued,
            )
        )
        session.add(
            WakeItem(
                id=new_id(),
                room_id=room_id,
                agent_id=agent_id,
                reason="test",
                state=WakeState.pending,
            )
        )
        await session.commit()


def test_queued_activation_and_pending_wake_show_up(client, session_factory) -> None:
    before = client.get("/api/operator/backlog").json()
    asyncio.run(_seed_queued_activation(session_factory))
    after = client.get("/api/operator/backlog").json()
    assert after["activations"]["queued"] == before["activations"]["queued"] + 1
    assert after["wake_items"]["pending"] == before["wake_items"]["pending"] + 1
    assert after["ready_for_burn"] is False


async def _seed_global_social_scope(session_factory) -> None:
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    async with session_factory() as session:
        existing = (
            (
                await session.execute(
                    select(ResourceBudgetScope).where(
                        ResourceBudgetScope.scope_type == "global_social",
                        ResourceBudgetScope.scope_key == "global",
                        ResourceBudgetScope.window_start == today,
                    )
                )
            )
            .scalars()
            .first()
        )
        if existing is None:
            session.add(
                ResourceBudgetScope(
                    id=new_id(),
                    scope_type="global_social",
                    scope_key="global",
                    window_start=today,
                    window_end=today.replace(day=today.day + 1) if today.day < 28 else today,
                    ceilings={"tokens": 200_000},
                    spent={"tokens": 12345},
                    reserved={"tokens": 555},
                )
            )
            await session.commit()


def test_global_social_today_reported(client, session_factory) -> None:
    asyncio.run(_seed_global_social_scope(session_factory))
    body = client.get("/api/operator/backlog").json()
    assert body["global_social_today"] is not None
    assert body["global_social_today"]["ceilings"]["tokens"] == 200_000
    assert isinstance(body["global_social_today"]["spent"], dict)
