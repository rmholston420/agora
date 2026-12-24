"""``POST /api/operator/drain`` — fail-closed, dry-run-first.

Seeds one queued activation + one pending wake + today's global_social
scope, then proves: default dry-run writes nothing, mutation without
confirm is 400, confirmed drain applies, and a running activation
refuses with 409.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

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
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"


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
def app():
    return create_app(_settings())


@pytest.fixture(scope="module")
def client(app):
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def session_factory(app):
    return app.state.session_factory


@pytest.fixture(scope="module", autouse=True)
def _clean_drain_tables(session_factory):
    """The scratch DB is session-scoped and shared across integration
    files; earlier files leave queued activations / budget scopes that
    the drain counts. Clear the tables this file asserts on, once
    before the file's seed sequence (the tests build on each other)."""

    async def _wipe() -> None:
        async with session_factory() as session:
            # Retire leftover queued/running activations (the drain only
            # counts queued/running; deleting would cascade through
            # context_bundles into model_calls). Wakes are drained too.
            await session.execute(
                update(Activation)
                .where(Activation.state.in_((ActivationState.queued, ActivationState.running)))
                .values(state=ActivationState.failed)
            )
            await session.execute(delete(WakeItem))
            await session.execute(
                delete(ResourceBudgetScope).where(
                    ResourceBudgetScope.scope_type == "global_social",
                    ResourceBudgetScope.scope_key == "global",
                )
            )
            await session.commit()

    asyncio.run(_wipe())
    yield


async def _seed(session_factory, *, running: bool = False) -> None:
    suffix = uuid.uuid4().hex[:10]
    room_id, agent_id = new_id(), new_id()
    async with session_factory() as session:
        session.add(Room(id=room_id, title=f"drain-{suffix}", mode="research"))
        session.add(
            Agent(
                id=agent_id,
                handle=f"drain-agent-{suffix}",
                display_name="Drain Agent",
                default_role="investigator",
            )
        )
        await session.commit()
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    async with session_factory() as session:
        session.add(
            Activation(
                id=new_id(),
                room_id=room_id,
                agent_id=agent_id,
                epoch=1,
                phase_generation=1,
                state=ActivationState.running if running else ActivationState.queued,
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
                    window_end=today,
                    ceilings={"tokens": 200_000},
                    spent={"tokens": 12345},
                    reserved={"tokens": 555},
                )
            )
        await session.commit()


def test_default_is_dry_run_and_writes_nothing(client, session_factory) -> None:
    asyncio.run(_seed(session_factory))
    r = client.post("/api/operator/drain", json={})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["dry_run"] is True
    assert body["applied"] is False
    assert body["actions"]["fail_queued_activations"]["count"] == 1
    assert body["actions"]["consume_open_wakes"]["count"] == 1
    # DB unchanged: backlog still shows the queued activation.
    assert client.get("/api/operator/backlog").json()["activations"]["queued"] == 1


def test_mutation_without_confirm_is_400(client) -> None:
    r = client.post("/api/operator/drain", json={"dry_run": False})
    assert r.status_code == 400


def test_confirmed_drain_applies(client, session_factory) -> None:
    r = client.post("/api/operator/drain", json={"dry_run": False, "confirm": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["applied"] is True
    assert body["actions"]["fail_queued_activations"]["applied"] is True
    assert body["actions"]["consume_open_wakes"]["applied"] is True
    assert body["actions"]["reset_today_budgets"]["applied"] is False
    backlog = client.get("/api/operator/backlog").json()
    assert backlog["activations"]["queued"] == 0
    assert backlog["wake_items"]["pending"] == 0


def test_budget_reset_is_opt_in(client, session_factory) -> None:
    async def _spent() -> dict:
        async with session_factory() as session:
            scope = (
                (
                    await session.execute(
                        select(ResourceBudgetScope).where(
                            ResourceBudgetScope.scope_type == "global_social",
                            ResourceBudgetScope.scope_key == "global",
                        )
                    )
                )
                .scalars()
                .first()
            )
            return dict(scope.spent) if scope else {}

    before = asyncio.run(_spent())
    assert before.get("tokens", 0) >= 12345
    r = client.post(
        "/api/operator/drain",
        json={"dry_run": False, "confirm": True, "reset_today_budgets": True},
    )
    assert r.status_code == 200 and r.json()["actions"]["reset_today_budgets"]["applied"] is True
    assert asyncio.run(_spent()) == {}


def test_running_activation_refuses_409(client, session_factory) -> None:
    asyncio.run(_seed(session_factory, running=True))
    r = client.post("/api/operator/drain", json={"dry_run": False, "confirm": True})
    assert r.status_code == 409
    assert r.json()["detail"]["refusals"]
    # Running row untouched.
    assert client.get("/api/operator/backlog").json()["activations"]["running"] >= 1
