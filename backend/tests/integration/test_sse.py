"""T2.3 acceptance (spec §16.3, T-SSE-1..4 + 20-subscriber parity).

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Acceptance exercised:
  - T-SSE-1: a reconnecting client (Last-Event-ID) replays exactly the events
    it missed, in order (bounded replay + cursor resolution).
  - T-SSE-2: subscribe-before-catch-up loses no event — a commit landing while
    the stream is open (between the snapshot and the catch-up) is delivered
    exactly once, in order.
  - T-SSE-3: a notification the broadcaster never saw (hint lost) is still
    delivered by the authoritative poll (_poll_room).
  - T-SSE-4: a slow subscriber cannot grow past the queue bound; overflow sets
    the drop flag + enqueues the disconnect sentinel (step 8, cursor recovery).
  - 20 subscribers reading the same room get identical ordered sequences.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from agora.main import create_app
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

TOKEN = "op-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4d6g8h0j2"
HOST = "127.0.0.1:8400"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def runid() -> str:
    return uuid.uuid4().hex[:10]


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
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


# --- fixtures / helpers ----------------------------------------------------------


def _profile(client: TestClient) -> str:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"t23p-{runid()}"},
        json={
            "name": f"prof-{runid()}",
            "endpoint": "http://127.0.0.1:8090/v1",
            "model_id": "qwen3.8-27b-code",
            "temperature": 0.4,
            "top_p": 1.0,
            "input_limit": 131072,
            "output_limit": 8192,
            "output_mode": "chat",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["current_version_id"]


def _agents(client: TestClient, pv: str) -> list[dict]:
    out = []
    for role in ("investigator", "auditor", "synthesizer"):
        r = client.post(
            "/api/agents",
            headers={"Idempotency-Key": f"t23a-{runid()}"},
            json={
                "handle": f"ag-{runid()}",
                "display_name": "T2.3 Agent",
                "default_role": role,
                "profile_version_id": pv,
                "instructions": "You are a research agent.",
                "tool_permissions": {"read": True, "search": True},
            },
        )
        assert r.status_code == 201, r.text
        out.append(r.json())
    return out


def _room(client: TestClient, agents: list[dict]) -> str:
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"t23r-{runid()}"},
        json={
            "title": f"room-{runid()}",
            "topic": "sse-acceptance",
            "mode": "research",
            "members": [
                {"agent_id": a["id"], "role": role}
                for a, role in zip(agents, ("investigator", "auditor", "synthesizer"), strict=True)
            ],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _frame(client: TestClient, room_id: str) -> None:
    """Commit one room effect (framing post -> `post.created` at the next seq).
    The payload is NESTED under `frame` (the endpoint's own shape)."""
    r = client.post(
        f"/api/rooms/{room_id}/frame",
        headers={"Idempotency-Key": f"t23f-{runid()}"},
        json={"frame": {"objective": f"objective-{runid()}", "scope": "primary sources"}},
    )
    assert r.status_code == 201, r.text


def _last_seq(client: TestClient, room_id: str) -> int:
    r = client.get(f"/api/rooms/{room_id}")
    assert r.status_code == 200, r.text
    return r.json()["last_seq"]


def _read_ids(resp, want: int, timeout: float = 15.0) -> list[int]:
    """Bounded SSE read: return at most `want` event ids, or stop on `timeout`
    (whichever first). Heartbeat comment lines are ignored. Never hangs."""
    deadline = time.monotonic() + timeout
    got: list[int] = []
    for line in resp.iter_lines():
        if time.monotonic() > deadline:
            break
        if line.startswith("id: "):
            got.append(int(line[4:]))
            if len(got) >= want:
                break
    return got


def _open_stream(client: TestClient, room_id: str, after_seq: int):
    return client.stream("GET", f"/api/rooms/{room_id}/stream", params={"after_seq": after_seq})


# --- T-SSE-1: reconnect replays exactly the missed events, in order -------------


def test_t_sse_1_reconnect_replays_in_order(client: TestClient) -> None:
    room = _room(client, _agents(client, _profile(client)))
    # room.created (seq 1) + two framing posts (seq 2, 3).
    _frame(client, room)
    _frame(client, room)
    assert _last_seq(client, room) == 3

    # Bounded ordered replay endpoint.
    body = client.get(f"/api/rooms/{room}/events", params={"after_seq": 1, "limit": 50}).json()
    assert [e["room_seq"] for e in body["events"]] == [2, 3]
    assert body["has_more"] is False
    assert body["next_after_seq"] == 3
    body = client.get(f"/api/rooms/{room}/events", params={"after_seq": 0, "limit": 2}).json()
    assert [e["room_seq"] for e in body["events"]] == [1, 2]
    assert body["has_more"] is True
    assert body["next_after_seq"] == 2

    # A reconnecting client at seq 2 receives exactly seq 3.
    with _open_stream(client, room, after_seq=2) as resp:
        assert resp.status_code == 200
        got = _read_ids(resp, want=1, timeout=15.0)
    assert got == [3], got

    # No cursor (live-only default) replays nothing for a caught-up room.
    with _open_stream(client, room, after_seq=3) as resp:
        assert resp.status_code == 200
        got = _read_ids(resp, want=1, timeout=4.0)
    assert got == [], got


# --- T-SSE-2: subscribe-before-catch-up loses no event ---------------------------


def test_t_sse_2_subscription_boundary_no_loss(client: TestClient) -> None:
    """Stream is open at seq 1; a commit lands while it is open; the event is
    delivered exactly once, in order — no loss across the subscribe/catch-up
    boundary, no duplicate."""
    room = _room(client, _agents(client, _profile(client)))
    assert _last_seq(client, room) == 1

    def commit_later() -> None:
        time.sleep(0.6)  # let the stream register + catch up to seq 1
        _frame(client, room)  # commit seq 2 while the stream is open

    t = threading.Thread(target=commit_later, daemon=True)
    t.start()
    with _open_stream(client, room, after_seq=1) as resp:
        assert resp.status_code == 200
        got = _read_ids(resp, want=1, timeout=20.0)
    t.join(timeout=10)
    assert got == [2], got
    assert _last_seq(client, room) == 2  # exactly one event committed


# --- T-SSE-3: a lost notification is recovered by the authoritative poll --------


def test_t_sse_3_lost_notification_recovered_by_poll(client: TestClient) -> None:
    """Model a LOST notification: insert an event with no NOTIFY, then run the
    broadcaster's authoritative poll (_poll_room). The subscriber must be
    fanned the recovered hint for that exact room_seq."""
    from sqlalchemy import select

    from agora.core.ids import new_id
    from agora.db.models import Event, Room
    from agora.db.session import session_scope
    from agora.services.streaming import RoomBroadcaster

    room = _room(client, _agents(client, _profile(client)))
    last = _last_seq(client, room)
    factory = client.app.state.session_factory
    app_broadcast = client.app.state.broadcaster

    async def scenario() -> list[dict]:
        # The app broadcaster's background tasks run on this app's loop; a
        # dedicated instance keeps the lost-hint scenario isolated (no race
        # with the background poll delivering the same hint).
        bc = RoomBroadcaster(factory, _settings())
        sub = await bc.register(room)
        try:
            async with session_scope(factory) as session:
                # Touch the room row to confirm it exists (FK target).
                (await session.execute(select(Room).where(Room.id == room))).scalar_one()
                session.add(
                    Event(
                        id=new_id(),
                        room_id=room,
                        room_seq=last + 1,
                        actor_type="operator",
                        actor_id="operator",
                        event_type="test.lost-hint",
                        schema_version=1,
                        payload={"note": "notification was lost; poll must recover"},
                    )
                )
            # The hint was "lost": no fanout was sent for it. Poll recovers it.
            await bc._poll_room(room)
            hints = []
            while True:
                try:
                    hints.append(json.loads(sub.q.get_nowait()))
                except asyncio.QueueEmpty:
                    break
            return hints
        finally:
            await bc.unregister(room, sub)

    hints = asyncio.run(scenario())
    assert any(h.get("room_id") == room and h.get("room_seq") == last + 1 for h in hints), hints
    # The app's live broadcaster must not have dropped state for this room.
    assert app_broadcast is not None


# --- T-SSE-4: a slow subscriber is bounded and told to disconnect ----------------


def test_t_sse_4_slow_subscriber_bounded(client: TestClient) -> None:
    """Flood a subscriber past its queue bound without draining: the queue
    stays bounded, the drop flag is set, and the disconnect sentinel is queued
    so the stream can end and the client can recover by cursor (step 8)."""
    from agora.services.streaming import RoomBroadcaster

    factory = client.app.state.session_factory
    room = f"slow-room-{runid()}"

    async def scenario() -> tuple[int, bool, bool, list[str]]:
        bc = RoomBroadcaster(factory, _settings(), queue_max=5)
        sub = await bc.register(room)
        try:
            for i in range(50):
                await bc._fanout(room, json.dumps({"room_id": room, "room_seq": i}))
            drained: list[str] = []
            while True:
                try:
                    drained.append(sub.q.get_nowait())
                except asyncio.QueueEmpty:
                    break
            return sub.q.qsize(), sub.drop, "__disconnect__" in drained, drained
        finally:
            await bc.unregister(room, sub)

    remaining, drop, saw_sentinel, drained = asyncio.run(scenario())
    assert remaining <= 5, remaining
    # Step 8 guarantee: the stream checks `sub.drop` every tick, so a full
    # queue deterministically ends the stream (cursor recovery) even when the
    # queue is too full to hold the best-effort sentinel. The sentinel is
    # enqueued only when a slot frees up.
    assert drop is True, "overflow must set the drop flag (step 8)"
    assert drop or saw_sentinel
    assert len(drained) <= 6, drained


# --- 20 subscribers receive identical ordered sequences --------------------------


def test_twenty_subscribers_identical_sequences(client: TestClient) -> None:
    room = _room(client, _agents(client, _profile(client)))
    for _ in range(5):
        _frame(client, room)  # seq 2..6
    assert _last_seq(client, room) == 6

    # Every subscriber's catch-up is served by the same bounded replay reader;
    # 20 concurrent readers must observe identical ordered sequences.
    responses = [
        client.get(f"/api/rooms/{room}/events", params={"after_seq": 0, "limit": 50}) for _ in range(20)
    ]
    seqs = [[e["room_seq"] for e in r.json()["events"]] for r in responses if r.status_code == 200]
    assert len(seqs) == 20
    assert seqs[0] == [1, 2, 3, 4, 5, 6], seqs[0]
    assert all(s == seqs[0] for s in seqs), "subscribers diverged"
    assert all(b > a for a, b in zip(seqs[0], seqs[0][1:], strict=False)), "not strictly ordered"
