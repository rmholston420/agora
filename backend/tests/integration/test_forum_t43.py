"""T4.3 acceptance (spec §16.2): forum read endpoints.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

  - GET /api/rooms/{id}/threads  — thread list, oldest→newest, post counts
  - GET /api/threads/{id}/posts  — paginated posts (cursor + limit, max 500)
  - unknown room/thread → 404 machine errors
  - invalid limit → 422 machine error
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from agora.db.models import Post, PostKind, Room, Thread, Visibility
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-4f7c1e9a3b5d8f2e6a0c4b7d1e9f3a5c8b2d6e4f0a1c3b5d7e9f1a3c5b7d9e1"


def rid() -> str:
    return uuid.uuid4().hex[:10]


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
def engine():
    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


async def _seed_room(session_factory) -> str:
    tag = rid()
    r = Room(id=str(uuid.uuid4()), title=f"forum-{tag}", mode="research")
    async with session_factory() as session:
        session.add(r)
        await session.commit()
    return r.id


async def _seed_thread(
    session_factory, room_id: str, title: str, *, creator: str = "protocol-coordinator"
) -> str:
    tid = str(uuid.uuid4())
    t = Thread(id=tid, room_id=room_id, title=title, creator=creator)
    async with session_factory() as session:
        session.add(t)
        await session.commit()
    return tid


async def _seed_post(
    session_factory,
    room_id: str,
    thread_id: str | None,
    body: str,
    *,
    author: str = "agent",
    kind: PostKind = PostKind.finding,
    visibility: Visibility = Visibility.room,
    created_at: datetime | None = None,
) -> str:
    pid = str(uuid.uuid4())
    p = Post(
        id=pid,
        room_id=room_id,
        thread_id=thread_id,
        author=author,
        kind=kind,
        body=body,
        visibility=visibility,
    )
    if created_at is not None:
        p.created_at = created_at
    async with session_factory() as session:
        session.add(p)
        await session.commit()
    return pid


# --- threads list -----------------------------------------------------------------


async def test_list_threads_ordered_with_counts(client, session_factory):
    room_id = await _seed_room(session_factory)
    t1 = await _seed_thread(session_factory, room_id, f"alpha-{rid()}")
    t2 = await _seed_thread(session_factory, room_id, f"beta-{rid()}")
    await _seed_post(session_factory, room_id, t1, "first finding")
    await _seed_post(session_factory, room_id, t1, "second finding")
    # A post in the room but not in this thread's list must not inflate counts
    # of the other thread.
    await _seed_post(session_factory, room_id, t2, "one")

    r = client.get(f"/api/rooms/{room_id}/threads")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["room_id"] == room_id
    # Look the created threads up by id (titles carry unique suffixes).
    alpha = next(t for t in body["threads"] if t["id"] == t1)
    beta = next(t for t in body["threads"] if t["id"] == t2)
    assert alpha["post_count"] == 2
    assert beta["post_count"] == 1
    # Ordered oldest→newest: t1 before t2.
    order = [t["id"] for t in body["threads"]]
    assert order.index(t1) < order.index(t2)


async def test_list_threads_empty_room(client, session_factory):
    room_id = await _seed_room(session_factory)
    r = client.get(f"/api/rooms/{room_id}/threads")
    assert r.status_code == 200
    assert r.json() == {"room_id": room_id, "threads": []}


async def test_list_threads_unknown_room_404(client):
    r = client.get(f"/api/rooms/{str(uuid.uuid4())}/threads")
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"


# --- posts pagination -------------------------------------------------------------


async def test_posts_paginated_cursor(client, session_factory):
    room_id = await _seed_room(session_factory)
    tid = await _seed_thread(session_factory, room_id, f"paged-{rid()}")
    ids = [await _seed_post(session_factory, room_id, tid, f"post-{i}") for i in range(5)]

    r = client.get(f"/api/threads/{tid}/posts", params={"limit": 2})
    assert r.status_code == 200, r.text
    page = r.json()
    assert page["thread_id"] == tid
    assert page["room_id"] == room_id
    assert [p["id"] for p in page["posts"]] == ids[:2]
    assert page["has_more"] is True
    assert page["next_cursor"] == ids[1]

    r2 = client.get(f"/api/threads/{tid}/posts", params={"limit": 2, "cursor": ids[1]})
    assert r2.status_code == 200
    page2 = r2.json()
    assert [p["id"] for p in page2["posts"]] == ids[2:4]
    assert page2["has_more"] is True

    r3 = client.get(f"/api/threads/{tid}/posts", params={"limit": 2, "cursor": ids[3]})
    page3 = r3.json()
    assert [p["id"] for p in page3["posts"]] == ids[4:]
    assert page3["has_more"] is False
    assert page3["next_cursor"] == ids[4]


async def test_posts_fields_and_empty(client, session_factory):
    room_id = await _seed_room(session_factory)
    tid = await _seed_thread(session_factory, room_id, f"fields-{rid()}")
    await _seed_post(session_factory, room_id, tid, "body", author="operator", kind=PostKind.operator_note)

    r = client.get(f"/api/threads/{tid}/posts")
    assert r.status_code == 200
    post = r.json()["posts"][0]
    assert post["author"] == "operator"
    assert post["kind"] == "operator_note"
    assert post["visibility"] == "room"
    assert post["body"] == "body"
    assert post["citations"] == []  # citations wire in T5.6
    assert post["reply_target"] is None

    # Empty thread.
    t_empty = await _seed_thread(session_factory, room_id, f"empty-{rid()}")
    r2 = client.get(f"/api/threads/{t_empty}/posts")
    assert r2.status_code == 200
    assert r2.json() == {
        "thread_id": t_empty,
        "room_id": room_id,
        "posts": [],
        "next_cursor": None,
        "has_more": False,
    }


async def test_posts_limit_clamped_and_invalid(client, session_factory):
    room_id = await _seed_room(session_factory)
    tid = await _seed_thread(session_factory, room_id, f"clamped-{rid()}")

    r = client.get(f"/api/threads/{tid}/posts", params={"limit": 10_000})
    assert r.status_code == 200  # clamped to 500, not an error
    assert r.json()["posts"] == []

    r2 = client.get(f"/api/threads/{tid}/posts", params={"limit": 0})
    assert r2.status_code == 422
    assert r2.json()["code"] == "validation_error"


async def test_posts_unknown_thread_404(client):
    r = client.get(f"/api/threads/{str(uuid.uuid4())}/posts")
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"
