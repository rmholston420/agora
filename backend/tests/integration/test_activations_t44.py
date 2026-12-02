"""T4.4 acceptance (spec §20.4 T4.4; §16.2; §17.2; §10.2).

* GET /api/activations — list with room_id/agent_id/state filters,
  pagination, agent handles, attempt/context counts.
* GET /api/activations/{id} — the inspector: EXACT persisted context
  bundles (messages/settings/manifest/hashes), every physical model
  attempt with outcome + raw output (the invalid-output repair is
  visible: invalid_output → invalid_output → ok), tool calls, action
  outcomes, and the activation's room events.
* 404 machine errors for unknown room/agent/activation.

The repair is produced by the REAL attempt loop (AttemptRunner + scripted
FakeGateway) recorded through the real db recorder into Postgres — no
mocking of the persistence path (spec §10.6: every physical attempt is
accounted; the inspector displays STORED content, §10.2).
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core.ids import new_id
from agora.db.models import Activation, ActivationState, Agent, ContextBundle, Event, ModelCall, Room
from agora.db.session import make_engine, make_session_factory
from agora.llm.attempts import make_db_recorder
from agora.llm.gateway import AttemptRunner, FakeGateway, ModelRequest
from agora.main import create_app
from agora.settings import AgoraSettings, load_settings

pytestmark = [pytest.mark.integration]

TOKEN = "t44-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4d6g8h0j2"


def _settings() -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=os.environ.get(
            "AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora"
        ),
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": "127.0.0.1:8400", "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def session_factory():
    engine = make_engine(load_settings())
    return make_session_factory(engine)


async def _seed(
    session_factory,
) -> tuple[str, str, str, str]:
    """Seed room + agent + activation + one exact context bundle; run the
    real attempt loop (invalid, invalid, ok) recorded into model_calls."""
    suffix = uuid.uuid4().hex[:10]
    room_id, agent_id, act_id = new_id(), new_id(), new_id()
    async with session_factory() as session:
        session.add(Room(id=room_id, title=f"t44-room-{suffix}", mode="research"))
        session.add(
            Agent(
                id=agent_id,
                handle=f"t44-agent-{suffix}",
                display_name="T44 Agent",
                default_role="investigator",
            )
        )
        await session.commit()
    async with session_factory() as session:
        session.add(
            Activation(
                id=act_id,
                room_id=room_id,
                agent_id=agent_id,
                epoch=1,
                phase_generation=1,
                state=ActivationState.completed,
                decision_counter=1,
            )
        )
        session.add(
            ContextBundle(
                id=new_id(),
                activation_id=act_id,
                decision_number=1,
                repair_number=0,
                messages={"messages": [{"role": "system", "content": "exact rendered request"}]},
                request_settings={"temperature": 0.7, "max_tokens": 2048},
                manifest={"selected": ["p1"], "truncated": [], "excluded": []},
                content_hash="a" * 64,
                renderer_version="agora-ctx-1",
                token_count=42,
                token_estimate=42,
            )
        )
        session.add(
            Event(
                room_id=room_id,
                room_seq=1,
                activation_id=act_id,
                actor_type="system",
                actor_id="worker",
                event_type="activation.started",
                schema_version=1,
                payload={"activation_id": act_id, "agent_id": agent_id, "epoch": 1},
            )
        )
        await session.commit()
    # Real attempt loop: two invalid outputs then a valid one (§9.3 repair).
    key = f"act:{act_id}:d1"
    gw = FakeGateway({key: [{"content": "bad"}, {"content": "bad"}, {"content": "good"}]})
    record = make_db_recorder(session_factory, context_bundle_id=None)
    runner = AttemptRunner(gw, validator=lambda c: c == "good", recorder=record)
    await runner.run(ModelRequest(logical_key=key, profile_model="fake-model", messages=[]))
    return room_id, agent_id, act_id, suffix


async def test_repair_visible_in_inspector(client: TestClient, session_factory) -> None:
    room_id, agent_id, act_id, _suffix = await _seed(session_factory)
    # --- inspector: exact request + attempts (repair visible) ---
    r = client.get(f"/api/activations/{act_id}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["activation"]["id"] == act_id
    assert body["activation"]["handle"] == f"t44-agent-{_suffix}"
    assert body["activation"]["model_calls"] == 3
    assert body["activation"]["context_bundles"] == 1
    # Exact persisted context (INV-12: stored content, not reconstruction).
    assert len(body["context_bundles"]) == 1
    bundle = body["context_bundles"][0]
    assert bundle["decision_number"] == 1
    assert bundle["messages"] == {"messages": [{"role": "system", "content": "exact rendered request"}]}
    assert bundle["manifest"]["selected"] == ["p1"]
    assert bundle["content_hash"] == "a" * 64
    assert bundle["renderer_version"] == "agora-ctx-1"
    assert bundle["token_count"] == 42
    # The invalid-output repair: two invalid_output attempts then ok.
    outcomes = [c["outcome"] for c in body["model_calls"]]
    assert outcomes == ["invalid_output", "invalid_output", "ok"]
    assert [c["attempt"] for c in body["model_calls"]] == [1, 2, 3]
    assert all(c["logical_key"] == f"act:{act_id}:d1" for c in body["model_calls"])
    assert body["model_calls"][2]["raw_response"] == "good"
    assert body["model_calls"][2]["usage"] is not None
    # The activation's room events are part of the inspector surface.
    assert [e["event_type"] for e in body["events"]] == ["activation.started"]
    assert body["tool_calls"] == []
    assert body["action_outcomes"] == []


async def test_list_filters_and_pagination(client: TestClient, session_factory) -> None:
    room_id, agent_id, act_id, _suffix = await _seed(session_factory)
    # Room filter: exactly the seeded activation (fresh room, unique).
    r = client.get("/api/activations", params={"room_id": room_id})
    assert r.status_code == 200, r.text
    page = r.json()
    assert [a["id"] for a in page["activations"]] == [act_id]
    row = page["activations"][0]
    assert row["model_calls"] == 3
    assert row["context_bundles"] == 1
    assert row["handle"].startswith("t44-agent-")

    # Agent filter: a real agent with no activations in this room -> empty.
    async with session_factory() as session:
        other = (await session.execute(select(Agent).where(Agent.id != agent_id).limit(1))).scalars().first()
        assert other is not None  # the dev DB is seeded
    r = client.get("/api/activations", params={"room_id": room_id, "agent_id": other.id})
    assert r.status_code == 200
    assert r.json()["activations"] == []

    # State filter: queued excludes the completed activation.
    r = client.get("/api/activations", params={"room_id": room_id, "state": "queued"})
    assert r.status_code == 200
    assert r.json()["activations"] == []

    # State filter: completed includes it.
    r = client.get("/api/activations", params={"room_id": room_id, "state": "completed"})
    assert [a["id"] for a in r.json()["activations"]] == [act_id]

    # Pagination: limit=1 on the shared dev DB (many activations) yields has_more.
    async with session_factory() as session:
        from sqlalchemy import func

        n = (await session.execute(select(func.count()).select_from(Activation))).scalar_one()
    assert n > 1
    r = client.get("/api/activations", params={"limit": 1})
    assert r.status_code == 200
    page = r.json()
    assert len(page["activations"]) == 1
    assert page["has_more"] is True
    assert page["limit"] == 1


async def test_list_cursor_pagination(client: TestClient, session_factory) -> None:
    """G3: the endpoint advertised ``has_more`` but had no cursor param, so
    page 2+ was unreachable. Now ``next_cursor`` (a keyset on the row id)
    pages the newest-first list. Seed one room with 3 activations at DISTINCT
    created_at so the (created_at DESC, id DESC) order is deterministic.
    """
    suffix = uuid.uuid4().hex[:10]
    room_id, agent_id = new_id(), new_id()
    a1, a2, a3 = new_id(), new_id(), new_id()
    async with session_factory() as session:
        session.add(Room(id=room_id, title=f"t44-cursor-{suffix}", mode="research"))
        session.add(
            Agent(
                id=agent_id,
                handle=f"t44-cursor-{suffix}",
                display_name="T44 Cursor",
                default_role="investigator",
            )
        )
        await session.commit()
    async with session_factory() as session:
        for aid in (a1, a2, a3):
            session.add(
                Activation(
                    id=aid,
                    room_id=room_id,
                    agent_id=agent_id,
                    epoch=1,
                    phase_generation=1,
                    state=ActivationState.completed,
                    decision_counter=1,
                )
            )
        await session.commit()
        # Force a deterministic newest-first order independent of insert timing.
        await session.execute(
            text("UPDATE activations SET created_at = now() - interval '10 seconds' WHERE id = :i"), {"i": a1}
        )
        await session.execute(
            text("UPDATE activations SET created_at = now() - interval '20 seconds' WHERE id = :i"), {"i": a2}
        )
        await session.execute(
            text("UPDATE activations SET created_at = now() - interval '30 seconds' WHERE id = :i"), {"i": a3}
        )
        await session.commit()

    # Page 1 (limit=2): the two NEWEST (a1, a2), has_more, next_cursor = a2.
    r = client.get("/api/activations", params={"room_id": room_id, "limit": 2})
    assert r.status_code == 200, r.text
    p1 = r.json()
    assert [a["id"] for a in p1["activations"]] == [a1, a2]
    assert p1["has_more"] is True
    assert p1["next_cursor"] == a2

    # Page 2 (cursor = a2): strictly older -> only a3, exhausted.
    r = client.get("/api/activations", params={"room_id": room_id, "limit": 2, "cursor": p1["next_cursor"]})
    assert r.status_code == 200, r.text
    p2 = r.json()
    assert [a["id"] for a in p2["activations"]] == [a3]
    assert p2["has_more"] is False
    assert p2["next_cursor"] == a3

    # No overlap across the two pages; together they are the whole room set.
    ids_p1 = {a["id"] for a in p1["activations"]}
    ids_p2 = {a["id"] for a in p2["activations"]}
    assert ids_p1.isdisjoint(ids_p2)
    assert ids_p1 | ids_p2 == {a1, a2, a3}

    # A cursor that resolves to no row is treated as "no cursor" (the house
    # pattern, claims.py) -> the unfiltered first page, identical to omitting it.
    r_known = client.get("/api/activations", params={"room_id": room_id, "limit": 2, "cursor": new_id()})
    r_none = client.get("/api/activations", params={"room_id": room_id, "limit": 2})
    assert r_known.status_code == 200
    assert r_known.json()["activations"] == r_none.json()["activations"]


async def test_not_found_machine_errors(client: TestClient) -> None:
    r = client.get("/api/activations", params={"room_id": new_id()})
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"

    r = client.get("/api/activations", params={"agent_id": new_id()})
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"

    r = client.get(f"/api/activations/{new_id()}")
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"


async def test_model_calls_rows_match_attempts(client: TestClient, session_factory) -> None:
    """The inspector is authoritative: it shows exactly what the recorder
    persisted (no hidden attempts, no dropped ones)."""
    room_id, agent_id, act_id, _suffix = await _seed(session_factory)
    async with session_factory() as session:
        db_rows = (
            (await session.execute(select(ModelCall).where(ModelCall.logical_key == f"act:{act_id}:d1")))
            .scalars()
            .all()
        )
    r = client.get(f"/api/activations/{act_id}")
    body = r.json()
    assert len(body["model_calls"]) == len(db_rows) == 3
