"""ADR-0066f (f7) — FORUM ATTENTION-INTENT EMISSION integration test (dev DB).

Closes the cascade gap discovered on the live :8090 attempt: the SOC-5
``emit_attention_intent`` docstring assigns the emission contract to "the
forum-execution slice" (ADR-0066), but only the class-b services
(``proposals_ballots.py``) emitted it. A committed AGENT post — the forum's
main content path — produced no ``forum.attention.derive`` outbox intent, so
the demand-driven attention pass had nothing to derive: no peer woke, no
inference cascade. ADR-0066f adds the emission to the class-a appliers
(``publish_post`` active, ``set_reaction`` passive-only per §7.3 MUST) and to
the operator nudge path (``operator_assignment``), making §7.1 fan-out real.

These tests assert the REAL rows land (no mocks for DB paths):

  (a) a ``publish_post`` batch committed through the REAL durable worker chain
      writes a ``forum.attention.derive`` outbox intent with the post's
      thread/reason, and the SOC-5 attention pass then derives a real
      ``scheduled`` wake for a PEER (not the author) — the forum now cascades;
  (b) a ``set_reaction`` batch writes a ``passive_only=True`` intent — the
      attention pass creates NO scheduled wake for it (§7.3 MUST: reactions
      never trigger inference), only the passive attention-group upsert;
  (c) an OPERATOR nudge (POST /api/rooms/{id}/commands/nudge over TestClient)
      commits the operator-note post AND writes an active
      ``operator_assignment`` intent — the spec's operator demand path now
      actually wakes the agents (the cold-start bootstrap for a bounded
      forum session).

Seeding mirrors test_forum_execution_soc66.py (f5); (c) drives the real
HTTP command route the way an operator would.
"""

from __future__ import annotations

import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from agora.core.errors import DomainError
from agora.db.models import (
    ActivationState,
    Outbox,
    Post,
    PostKind,
    Room,
    RoomStatus,
    SocialAttention,
    Visibility,
    WakeItem,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.gateway import FakeGateway
from agora.main import create_app
from agora.runtime.social_scheduler import OUTBOX_ATTENTION_DERIVE_KIND, SocialAttentionScheduler
from agora.runtime.worker import Worker
from agora.services.forum_sessions import ForumSessionService
from agora.services.mutations import MutationService
from agora.settings import AgoraSettings, load_settings

from .test_forum_execution_soc66 import (
    _post_batch,
    _seed_activation,
    _seed_forum_room,
    _seed_profile,
    _seed_thread,
    _wait_state,
    _yield_batch,
)

pytestmark = [pytest.mark.integration]

FORUM_V2 = 2
TOKEN = "soc66f-test-token"
HOST = "127.0.0.1:8400"


def _settings() -> AgoraSettings:
    return AgoraSettings(  # type: ignore[call-arg]
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=load_settings().AGORA_DATABASE_URL,
        AGORA_ALLOWED_HOSTS=HOST,
        AGORA_ALLOWED_ORIGINS=f"http://{HOST}",
        AGORA_SOC_FORUM_ENABLED=True,
        AGORA_SOC_HYBRID_ENABLED=True,
        AGORA_MAX_DECISIONS=2,
    )


@pytest.fixture(scope="module")
def settings() -> AgoraSettings:
    return _settings()


@pytest.fixture(scope="module")
def engine(settings):
    return make_engine(settings)


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module")
def client(settings):
    app = create_app(settings)
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


def _react_batch(post_id: str) -> str:
    return json.dumps(
        {
            "schema_version": FORUM_V2,
            "summary": "forum reaction",
            "actions": [{"type": "set_reaction", "post_id": post_id, "reaction": "useful", "enabled": True}],
        },
        sort_keys=True,
    )


async def _start_forum_run(session_factory, room_id: str, run_id: str) -> None:
    """The derive pass is fail-closed on room state: it only derives wakes
    when the room is ``running`` with an active forum-session run (SOC-3
    bounded session). Flip the seeded room to exactly that state."""
    async with session_factory() as s:
        room = (await s.execute(select(Room).where(Room.id == room_id))).scalar_one()
        room.status = RoomStatus.running
        room.active_run_id = run_id
        await s.commit()


async def _attention_intents(session_factory, room_id: str) -> list[Outbox]:
    async with session_factory() as s:
        rows = (
            await s.execute(
                select(Outbox)
                .where(Outbox.kind == OUTBOX_ATTENTION_DERIVE_KIND)
                .order_by(Outbox.created_at.asc())
            )
        ).scalars()
        return [r for r in rows.all() if (r.payload or {}).get("room_id") == room_id]


async def _scheduled_wakes(session_factory, run_id: str) -> list[WakeItem]:
    """§7.2 step-7 inference wakes: ``reason=scheduled`` in a not-yet-consumed
    state. ("scheduled" is the wake REASON, not a state — wake_items.state is
    pending/claimed/consumed/dropped.)"""
    async with session_factory() as s:
        rows = (
            await s.execute(
                select(WakeItem).where(
                    WakeItem.run_id == run_id,
                    WakeItem.reason == "scheduled",
                    WakeItem.state.in_(["pending", "claimed"]),
                )
            )
        ).scalars()
        return list(rows.all())


async def _first_post_id(session_factory, room_id: str, thread_id: str) -> str:
    async with session_factory() as s:
        post_id = (
            (await s.execute(select(Post.id).where(Post.thread_id == thread_id, Post.room_id == room_id)))
            .scalars()
            .first()
        )
    assert post_id is not None
    return str(post_id)


# --- (a) agent post via REAL worker → attention intent → peer wake ---------------


async def test_agent_post_emits_intent_and_cascades_to_peer(session_factory, settings) -> None:
    """A committed AGENT post (class-a applier) writes the attention intent and
    the SOC-5 attention pass derives a real scheduled wake for a PEER — the
    §7.1 fan-out the live run proved was dead. The author is excluded."""
    room_id, agent_ids, run_id = await _seed_forum_room(
        session_factory, await _seed_profile(session_factory), participants=2
    )
    author_id, peer_id = agent_ids
    thread_id = await _seed_thread(session_factory, room_id)
    await _start_forum_run(session_factory, room_id, run_id)
    activation_id = await _seed_activation(session_factory, room_id, author_id, run_id)

    gw = FakeGateway(
        script={
            f"act:{activation_id}:d1": [
                {"content": _post_batch(thread_id, "ADR-0066f: a real post wakes a peer.")}
            ],
            f"act:{activation_id}:d2": [{"content": _yield_batch()}],
        }
    )
    worker = Worker(
        settings,
        session_factory,
        MutationService(session_factory),
        gw,
        executor_id=f"ex-soc66f-{activation_id[:8]}",
    )
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed, timeout_s=120)

        # The REAL post row exists (the applier ran) …
        post_id = await _first_post_id(session_factory, room_id, thread_id)
        async with session_factory() as s:
            post = (await s.execute(select(Post).where(Post.id == post_id))).scalar_one()
        assert post.author == author_id

        # … and (the ADR-0066f fix) the committed post's attention intent is in
        # the outbox: active (not passive), the post's thread, the author.
        intents = [
            i
            for i in await _attention_intents(session_factory, room_id)
            if i.payload.get("thread_id") == thread_id
        ]
        assert intents, "a committed agent post must emit the attention-derive intent"
        p = intents[-1].payload
        assert p["author_agent_id"] == author_id
        assert p["reason"] == "subscribed_update"
        assert p["passive_only"] is False

        # The attention pass DERIVES a scheduled wake for the peer; the author
        # never self-wakes (§7.1 no self-notification).
        rep = await SocialAttentionScheduler(_settings(), session_factory).run_pass()
        assert rep.disabled is False
        woken = {w.agent_id for w in await _scheduled_wakes(session_factory, run_id)}
        assert peer_id in woken, f"peer must be woken by the committed post, got {woken}"
        assert author_id not in woken, "author must not self-notify"
    finally:
        await worker.stop()


# --- (b) set_reaction → passive-only intent, NO inference wake -------------------


async def test_reaction_intent_is_passive_only_no_wake(session_factory, settings) -> None:
    """§7.3 MUST: a committed reaction writes an attention intent flagged
    passive_only=True; the attention pass creates NO scheduled wake for it
    (projections / passive notification only), but the attention group is
    still upserted."""
    room_id, agent_ids, run_id = await _seed_forum_room(
        session_factory, await _seed_profile(session_factory), participants=2
    )
    author_id = agent_ids[0]
    thread_id = await _seed_thread(session_factory, room_id)
    await _start_forum_run(session_factory, room_id, run_id)
    activation_id = await _seed_activation(session_factory, room_id, author_id, run_id)

    # Seed a real target post for the reaction.
    async with session_factory() as s:
        s.add(
            Post(
                thread_id=thread_id,
                room_id=room_id,
                author=agent_ids[1],
                kind=PostKind.comment,
                body="the target post",
                visibility=Visibility.room,
            )
        )
        await s.commit()
    post_id = await _first_post_id(session_factory, room_id, thread_id)

    gw = FakeGateway(
        script={
            f"act:{activation_id}:d1": [{"content": _react_batch(post_id)}],
            f"act:{activation_id}:d2": [{"content": _yield_batch()}],
        }
    )
    worker = Worker(
        settings,
        session_factory,
        MutationService(session_factory),
        gw,
        executor_id=f"ex-soc66f-{activation_id[:8]}",
    )
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed, timeout_s=120)

        # The reaction intent landed, flagged passive-only (§7.3).
        intents = [
            i
            for i in await _attention_intents(session_factory, room_id)
            if i.payload.get("thread_id") == thread_id
        ]
        assert intents, "a committed reaction must emit the attention-derive intent"
        r = intents[-1].payload
        assert r["passive_only"] is True
        assert r["author_agent_id"] == author_id

        # The attention pass creates NO scheduled wake for a passive event …
        await SocialAttentionScheduler(_settings(), session_factory).run_pass()
        wakes = await _scheduled_wakes(session_factory, run_id)
        assert wakes == [], f"passive-only reaction must not create inference wakes, got {wakes}"

        # … but the attention group IS upserted (passive notification path ran).
        async with session_factory() as s:
            groups = (
                (
                    await s.execute(
                        select(SocialAttention).where(
                            SocialAttention.room_id == room_id,
                            SocialAttention.group_key.isnot(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert groups, "a passive event must still upsert the attention group"
    finally:
        await worker.stop()


# --- (c) operator nudge over REAL HTTP → operator_assignment intent → wake -------


def _mk_profile(client: TestClient) -> dict:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"soc66f-{uuid.uuid4().hex[:8]}"},
        json={
            "name": f"prof66f-{uuid.uuid4().hex[:6]}",
            "endpoint": "http://127.0.0.1:8090/v1",
            "model_id": "qwen3.8-27b-code",
            "temperature": 0.4,
            "top_p": 0.9,
            "input_limit": 120_000,
            "output_limit": 8_000,
            "output_mode": "chat",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _mk_agent(client: TestClient, role: str, vid: str) -> dict:
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": f"soc66f-{uuid.uuid4().hex[:8]}"},
        json={
            "handle": f"f66f-{role}-{uuid.uuid4().hex[:6]}",
            "display_name": role,
            "default_role": role,
            "instructions": "You are a forum member.",
            "profile_version_id": vid,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_operator_nudge_wakes_agents(client: TestClient, session_factory) -> None:
    """The spec's operator demand path: a nudge commits the operator-note post
    AND writes an active ``operator_assignment`` intent (top attention
    priority); the attention pass then derives real scheduled wakes — the
    cold-start bootstrap for a bounded forum session (create_session itself
    seeds no wake, by design)."""
    prof = _mk_profile(client)
    vid = prof["current_version_id"]
    agents = [_mk_agent(client, r, vid) for r in ("investigator", "critic", "auditor")]
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"soc66f-{uuid.uuid4().hex[:8]}"},
        json={
            "title": f"forum66f-{uuid.uuid4().hex[:6]}",
            "mode": "open_forum",
            "members": [{"agent_id": a["id"], "role": a["default_role"]} for a in agents],
        },
    )
    assert r.status_code == 201, r.text
    room_id = r.json()["id"]

    # Open the bounded forum session (the real service; no HTTP route exists
    # for it — SOC-5 auto_renew is unwired). This sets the room running +
    # active_run_id, which the derive pass requires.
    try:
        result = await ForumSessionService(session_factory, _settings()).create_session(room_id=room_id)
    except DomainError as exc:
        raise AssertionError(f"create_session raised: {exc}") from exc
    assert not isinstance(result, DomainError), f"create_session failed: {result}"
    run_id = result["run_id"]

    # The operator nudge over the REAL command route.
    r = client.post(
        f"/api/rooms/{room_id}/commands/nudge",
        headers={"Idempotency-Key": f"soc66f-{uuid.uuid4().hex[:8]}"},
        json={"message": "Begin: state your initial position on the framed question."},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body.get("post_id"), f"nudge must commit the operator-note post: {body}"

    # The ADR-0066f fix: the nudge wrote an ACTIVE operator_assignment intent.
    op_intents = [
        i
        for i in await _attention_intents(session_factory, room_id)
        if i.payload.get("reason") == "operator_assignment"
    ]
    assert op_intents, "a nudge must emit an operator_assignment attention intent"
    p = op_intents[-1].payload
    assert p["passive_only"] is False
    assert p["author_agent_id"] is None

    # And the attention pass turns it into real scheduled wakes for the room's
    # agents (operator demand is priority 0 — the whole cold-start path).
    rep = await SocialAttentionScheduler(_settings(), session_factory).run_pass()
    assert rep.disabled is False
    woken = {w.agent_id for w in await _scheduled_wakes(session_factory, run_id)}
    assert woken, "the operator nudge must produce scheduled wakes (cold start)"
    assert len(woken) >= 2
