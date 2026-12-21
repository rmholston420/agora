"""SOC-5 / ADR-0061 §8 acceptance: the demand-driven attention / scheduler.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
NO :8090 — the whole slice is mode-gated and model-free (§7.2 "it does not
invoke models"). SOC 7.1-7.3 acceptance exercised here:

  (a) mode gate: with AGORA_SOC_FORUM_ENABLED=False (the default until SOC-G2)
      BOTH the attention pass and the failure reconciler are no-ops (report
      disabled) — nothing is derived, no wake created, no session finalized.
  (b) §7.1 committed-content derive: a committed thread post (an outbox
      intent, as the forum-execution slice will emit) yields a durable
      attention group + ONE `scheduled` wake for the reply target (the author
      is excluded — no self-notification), and the intent is consumed
      (dispatched, not retried).
  (c) §7.2 step 7 producer->consumer seam: the EXISTING T3.6 Scheduler
      consumes the `scheduled` wakes the attention pass created into
      activations (profile_version_id present, fresh agents pass) — 0 model
      calls across both passes.
  (d) §7.3 MUST: a passive-only event (reaction / ballot vote) yields a
      passive notification and ZERO inference wakes.
  (e) §7.2 exploration: a due exploration checkpoint in a running session
      creates ONE exploration `scheduled` wake; with no running session it is
      an empty check — next_due advances once, no wake / activation / session.
  (f) §7.3 causal thread-window breaker: six live thread activations -> a
      seventh thread activity is DEFERRED (no new wake), projected-total
      semantics ("max six").
  (g) commit_failure live caller: a bounded session whose token budget is
      exhausted is finalized as `failed` with the PERSISTENT `failure` renewal
      hold (no restart loop); a non-exhausted session is untouched.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import func, select, text

from agora.core import social as soc
from agora.db.models import (
    Activation,
    ActivationState,
    Outbox,
    OutboxState,
    Post,
    Room,
    Run,
    RunState,
    SocialAttention,
    SocialCheckpoint,
    SocialNotification,
    Thread,
    WakeItem,
    WakeState,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.runtime.scheduler import Scheduler
from agora.runtime.social_scheduler import (
    CHECKPOINT_EXPLORATION,
    OUTBOX_ATTENTION_DERIVE_KIND,
    ForumFailureReconciler,
    SocialAttentionScheduler,
    emit_attention_intent,
)
from agora.services.forum_sessions import ForumSessionService
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def runid() -> str:
    return uuid.uuid4().hex[:10]


def _settings(*, forum_enabled: bool = True) -> AgoraSettings:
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
        AGORA_SOC_FORUM_ENABLED=forum_enabled,
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    """Forum-enabled app (SOC-G2 flag on — the machinery is dev-DB testable
    without :8090)."""
    app = create_app(_settings(forum_enabled=True))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(autouse=True)
async def _drain_before_each(session_factory):
    """Shared dev DB: drain foreign in-flight state before each test so the
    global slot budget + per-agent cooldown cannot be spent on other rooms."""
    async with session_factory() as s:
        await s.execute(
            text("UPDATE activations SET state = 'cancelled' WHERE state IN ('queued','running')")
        )
        await s.execute(text("UPDATE wake_items SET state = 'consumed' WHERE state IN ('pending','claimed')"))
        await s.commit()
    yield


# --- helpers -----------------------------------------------------------------


def mk_profile(client: TestClient) -> dict:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"soc5-{runid()}"},
        json={
            "name": f"prof-{runid()}",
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


def mk_agent(client: TestClient, role: str, profile_version_id: str) -> dict:
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": f"soc5-{runid()}"},
        json={
            "handle": f"fm5-{role}-{runid()}",
            "display_name": role,
            "default_role": role,
            "instructions": "You are a forum member.",
            "profile_version_id": profile_version_id,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _members(agents: list[dict], roles: list[str]) -> list[dict]:
    return [{"agent_id": a["id"], "role": roles[i]} for i, a in enumerate(agents)]


def _create_room(client: TestClient, mode: str, members: list[dict]) -> Response:
    return client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"soc5-{runid()}"},
        json={"title": f"forum5-{runid()}", "mode": mode, "members": members},
    )


def _three_member_room(client: TestClient) -> tuple[dict, list[dict]]:
    """A 3-member open_forum room. Returns (room, [agentA, agentB, agentC])."""
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    agents = [mk_agent(client, r, vid) for r in ("investigator", "critic", "auditor")]
    roles = ["investigator", "critic", "auditor"]
    room = _create_room(client, "open_forum", _members(agents, roles)).json()
    return room, agents


async def _create_forum_session(session_factory, room_id: str) -> str:
    svc = ForumSessionService(session_factory, _settings(forum_enabled=True))
    result = await svc.create_session(room_id=room_id)
    assert not hasattr(result, "error_code"), f"create_session failed: {result}"
    return result["run_id"]


async def _insert_thread_post(
    session_factory, room_id: str, run_id: str, author: str, *, thread_title: str = "thread"
) -> tuple[str, str]:
    """A committed thread + a post in it (the content the derive reacts to)."""
    async with session_factory() as s:
        thread = Thread(room_id=room_id, run_id=run_id, title=thread_title)
        s.add(thread)
        await s.flush()
        post = Post(
            thread_id=thread.id,
            room_id=room_id,
            run_id=run_id,
            author=author,
            kind="comment",
            body="committed content",
            origin_session_run_id=run_id,
        )
        s.add(post)
        await s.commit()
        return thread.id, post.id


async def _emit_intent(
    session_factory,
    room_id: str,
    event_seq: int,
    *,
    thread_id: str | None = None,
    author_agent_id: str | None = None,
    reason: str = "direct_reply",
    mention_agent_ids: list[str] | None = None,
    reply_target_agent_id: str | None = None,
    passive_only: bool = False,
) -> str:
    """Simulate the forum-execution slice emitting a committed-event intent."""
    async with session_factory() as s:
        row = emit_attention_intent(
            s,
            room_id=room_id,
            event_seq=event_seq,
            thread_id=thread_id,
            author_agent_id=author_agent_id,
            reason=reason,
            mention_agent_ids=mention_agent_ids,
            reply_target_agent_id=reply_target_agent_id,
            passive_only=passive_only,
        )
        await s.commit()
        return row.deduplication_key


async def _scheduled_wakes(session_factory, run_id: str | None = None) -> list[WakeItem]:
    async with session_factory() as s:
        q = select(WakeItem).where(WakeItem.reason == "scheduled")
        if run_id is not None:
            q = q.where(WakeItem.run_id == run_id)
        return list((await s.execute(q)).scalars().all())


async def _activations(session_factory, run_id: str) -> list[Activation]:
    async with session_factory() as s:
        return list((await s.execute(select(Activation).where(Activation.run_id == run_id))).scalars().all())


async def _activations_by_room(session_factory, room_id: str) -> list[Activation]:
    async with session_factory() as s:
        return list(
            (await s.execute(select(Activation).where(Activation.room_id == room_id))).scalars().all()
        )


async def _outbox_states(session_factory, dedup_key: str) -> list[str]:
    async with session_factory() as s:
        return list(
            (await s.execute(select(Outbox.state).where(Outbox.deduplication_key == dedup_key)))
            .scalars()
            .all()
        )


async def _run_row(session_factory, run_id: str) -> Run:
    async with session_factory() as s:
        return (await s.execute(select(Run).where(Run.id == run_id))).scalar_one()


async def _room_row(session_factory, room_id: str) -> Room:
    async with session_factory() as s:
        return (await s.execute(select(Room).where(Room.id == room_id))).scalar_one()


# --- (a) mode gate: both passes no-op with the flag off -----------------------


async def test_mode_gate_off_both_passes_noop(client: TestClient, session_factory) -> None:
    """SOC-G2 not accepted (flag off, the default): the attention pass AND the
    failure reconciler are no-ops — nothing derived, no wake, no finalize."""
    # Seed a committed event + a due checkpoint + an exhausted session, so the
    # no-op is asserted against REAL pending work (not an empty table).
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    thread_id, _ = await _insert_thread_post(session_factory, room["id"], run_id, agents[0]["id"])
    await _emit_intent(session_factory, room["id"], 1, thread_id=thread_id, author_agent_id=agents[0]["id"])
    async with session_factory() as s:
        s.add(
            SocialCheckpoint(
                room_id=room["id"],
                agent_id=agents[1]["id"],
                checkpoint_type=CHECKPOINT_EXPLORATION,
                next_due=datetime.now(UTC) - timedelta(seconds=1),
            )
        )
        run = (await s.execute(select(Run).where(Run.id == run_id))).scalar_one()
        run.spent = {"max_tokens": 999_999}  # exhausted -> would be finalized
        await s.commit()

    attn = await SocialAttentionScheduler(_settings(forum_enabled=False), session_factory).run_pass()
    assert attn.disabled is True
    assert attn.considered == 0 and attn.wakes_created == 0 and attn.notifications == 0
    fail = await ForumFailureReconciler(_settings(forum_enabled=False), session_factory).run_pass()
    assert fail.disabled is True
    assert fail.considered == 0 and fail.finalized == 0

    # Nothing was derived: no scheduled wake, no attention row, no finalize.
    assert await _scheduled_wakes(session_factory, run_id) == []
    run = await _run_row(session_factory, run_id)
    assert run.state is RunState.active  # NOT finalized by the disabled reconciler
    # The intent stays PENDING (unconsumed) — the mode-gated pass never claimed it.
    async with session_factory() as s:
        n = (
            await s.execute(
                select(func.count())
                .select_from(Outbox)
                .where(Outbox.kind == OUTBOX_ATTENTION_DERIVE_KIND, Outbox.state == OutboxState.pending)
            )
        ).scalar_one()
    # (the seeded intent is still pending; a foreign pending intent would also
    # count, so assert >=1 rather than ==1 on the shared dev DB.)
    assert n >= 1


# --- (b) §7.1 committed-content derive ---------------------------------------


async def test_committed_post_yields_attention_and_wake(client: TestClient, session_factory) -> None:
    """A committed thread post yields a durable attention group + ONE scheduled
    wake for the reply target; the author is excluded; the intent is consumed."""
    room, agents = _three_member_room(client)
    a, b, c = agents
    run_id = await _create_forum_session(session_factory, room["id"])
    thread_id, _ = await _insert_thread_post(session_factory, room["id"], run_id, a["id"])
    dedup = await _emit_intent(
        session_factory,
        room["id"],
        1,
        thread_id=thread_id,
        author_agent_id=a["id"],
        reason="direct_reply",
        reply_target_agent_id=b["id"],
    )

    rep = await SocialAttentionScheduler(_settings(forum_enabled=True), session_factory).run_pass()
    assert rep.disabled is False
    assert rep.wakes_created >= 1

    # The reply target got a scheduled wake; the author did NOT (no self-wake).
    wakes = await _scheduled_wakes(session_factory, run_id)
    woken = {w.agent_id for w in wakes}
    assert b["id"] in woken
    assert a["id"] not in woken, "author must not self-notify"

    # A durable attention group exists for the reply target in the thread scope.
    group = soc.attention_group_key(thread_id=thread_id, proposal_id=None, reason="direct_reply")
    async with session_factory() as s:
        attn = (
            await s.execute(
                select(SocialAttention).where(
                    SocialAttention.room_id == room["id"],
                    SocialAttention.agent_id == b["id"],
                    SocialAttention.group_key == group,
                )
            )
        ).scalar_one_or_none()
    assert attn is not None
    assert attn.latest_event_seq == 1

    # The intent was CONSUMED (dispatched), not retried.
    assert await _outbox_states(session_factory, dedup) == [OutboxState.dispatched]


async def test_attention_dedupes_recommitted_event(client: TestClient, session_factory) -> None:
    """A re-commit of the SAME event (same seq/scope/reason) dedupes: the
    intent is not re-inserted (unique dedup key) and a second pass creates no
    second wake (the group is already pended)."""
    room, agents = _three_member_room(client)
    a, b = agents[0], agents[1]
    run_id = await _create_forum_session(session_factory, room["id"])
    thread_id, _ = await _insert_thread_post(session_factory, room["id"], run_id, a["id"])
    await _emit_intent(
        session_factory,
        room["id"],
        7,
        thread_id=thread_id,
        author_agent_id=a["id"],
        reply_target_agent_id=b["id"],
    )
    rep1 = await SocialAttentionScheduler(_settings(forum_enabled=True), session_factory).run_pass()
    assert rep1.wakes_created >= 1
    wakes_after_first = len(await _scheduled_wakes(session_factory, run_id))

    # Re-emit the identical event: the dedup key is unique, so no second row.
    async with session_factory() as s:
        from sqlalchemy.exc import IntegrityError

        got_dup = False
        try:
            emit_attention_intent(
                s,
                room_id=room["id"],
                event_seq=7,
                thread_id=thread_id,
                reason="direct_reply",  # SAME event as the first emit -> same dedup key
                author_agent_id=a["id"],
                reply_target_agent_id=b["id"],
            )
            await s.commit()
        except IntegrityError:
            got_dup = True
            await s.rollback()
    assert got_dup, "same (room, seq, reason, thread) must dedupe (unique outbox key)"
    # A second pass over the (now absent) duplicate creates no extra wake.
    await SocialAttentionScheduler(_settings(forum_enabled=True), session_factory).run_pass()
    assert len(await _scheduled_wakes(session_factory, run_id)) == wakes_after_first


# --- (c) §7.2 producer -> consumer seam ---------------------------------------


async def test_t36_scheduler_consumes_forum_wakes(client: TestClient, session_factory) -> None:
    """The producer creates `scheduled` wakes; the EXISTING T3.6 Scheduler
    consumes them into activations (profile_version_id present) — 0 model
    calls across both passes (the demand-driven loop end-to-end)."""
    room, agents = _three_member_room(client)
    a, b, c = agents
    run_id = await _create_forum_session(session_factory, room["id"])
    thread_id, _ = await _insert_thread_post(session_factory, room["id"], run_id, a["id"])
    await _emit_intent(
        session_factory,
        room["id"],
        1,
        thread_id=thread_id,
        author_agent_id=a["id"],
        reply_target_agent_id=b["id"],
    )
    await SocialAttentionScheduler(_settings(forum_enabled=True), session_factory).run_pass()
    assert len(await _scheduled_wakes(session_factory, run_id)) >= 1  # producer made wakes

    # The unchanged T3.6 consumer turns them into activations.
    sched = await Scheduler(_settings(forum_enabled=True), session_factory).run_once()
    assert sched.scheduled >= 1
    acts = await _activations(session_factory, run_id)
    assert len(acts) >= 1
    for act in acts:
        assert act.state is ActivationState.queued
        # The consumer stamped the frozen profile (create_session's RunMember).
        assert act.frozen_config_refs.get("profile_version_id"), "activation needs a profile ref"
    # 0 model calls: the whole producer->consumer round made NO model request.
    async with session_factory() as s:
        mc = (
            await s.execute(
                text(
                    "SELECT count(*) FROM model_calls mc "
                    "JOIN context_bundles cb ON cb.id = mc.context_bundle_id "
                    "JOIN activations a ON a.id = cb.activation_id WHERE a.run_id = :rid"
                ),
                {"rid": run_id},
            )
        ).scalar_one()
    assert mc == 0


# --- (d) §7.3 MUST: passive-only events never trigger inference ---------------


async def test_passive_only_reaction_no_inference(client: TestClient, session_factory) -> None:
    """§7.3 MUST: reactions / ballot votes update projections + passive
    notifications ONLY — they MUST NOT create an inference wake."""
    room, agents = _three_member_room(client)
    a, b, c = agents
    run_id = await _create_forum_session(session_factory, room["id"])
    thread_id, _ = await _insert_thread_post(session_factory, room["id"], run_id, a["id"])
    await _emit_intent(
        session_factory,
        room["id"],
        3,
        thread_id=thread_id,
        author_agent_id=a["id"],
        reason="subscribed_update",
        reply_target_agent_id=b["id"],
        passive_only=True,
    )

    rep = await SocialAttentionScheduler(_settings(forum_enabled=True), session_factory).run_pass()
    assert rep.wakes_created == 0, "passive-only event must create NO inference wake"
    # But the passive notification IS delivered to the non-author recipients.
    async with session_factory() as s:
        n = (
            await s.execute(
                select(func.count())
                .select_from(SocialNotification)
                .where(
                    SocialNotification.room_id == room["id"],
                    SocialNotification.target_id == thread_id,
                )
            )
        ).scalar_one()
    assert n >= 1  # b and/or c received a passive notification
    # The attention group is still coalesced (inspectable) for the recipient.
    assert rep.considered >= 1


# --- (e) §7.2 exploration checkpoints -----------------------------------------


async def test_exploration_checkpoint_creates_one_wake(client: TestClient, session_factory) -> None:
    """A due exploration checkpoint in a RUNNING session creates ONE exploration
    `scheduled` wake and advances next_due (no backlog)."""
    room, agents = _three_member_room(client)
    b = agents[1]
    run_id = await _create_forum_session(session_factory, room["id"])
    async with session_factory() as s:
        s.add(
            SocialCheckpoint(
                room_id=room["id"],
                agent_id=b["id"],
                checkpoint_type=CHECKPOINT_EXPLORATION,
                next_due=datetime.now(UTC) - timedelta(seconds=1),
            )
        )
        await s.commit()

    before = datetime.now(UTC)
    rep = await SocialAttentionScheduler(_settings(forum_enabled=True), session_factory).run_pass()
    assert rep.wakes_created == 1, "one exploration opportunity per due checkpoint"
    # next_due advanced by the frozen exploration interval (no re-fire).
    async with session_factory() as s:
        ckpt = (
            await s.execute(
                select(SocialCheckpoint).where(
                    SocialCheckpoint.room_id == room["id"],
                    SocialCheckpoint.agent_id == b["id"],
                    SocialCheckpoint.checkpoint_type == CHECKPOINT_EXPLORATION,
                )
            )
        ).scalar_one()
    assert ckpt.next_due is not None and ckpt.next_due > before
    # The wake carries the exploration group key (reason encoded).
    wakes = [w for w in await _scheduled_wakes(session_factory, run_id) if w.agent_id == b["id"]]
    assert len(wakes) == 1
    assert wakes[0].ref_assignment and "room:exploration" in wakes[0].ref_assignment


async def test_exploration_checkpoint_empty_check_advances(client: TestClient, session_factory) -> None:
    """A due exploration checkpoint with NO running session is an empty check:
    next_due advances once, but no wake / activation / session is created
    (§7.2 step 5)."""
    room, agents = _three_member_room(client)
    b = agents[1]
    # open_forum room, NO session -> room idle, no active run.
    async with session_factory() as s:
        s.add(
            SocialCheckpoint(
                room_id=room["id"],
                agent_id=b["id"],
                checkpoint_type=CHECKPOINT_EXPLORATION,
                next_due=datetime.now(UTC) - timedelta(seconds=1),
            )
        )
        await s.commit()

    before = datetime.now(UTC)
    rep = await SocialAttentionScheduler(_settings(forum_enabled=True), session_factory).run_pass()
    assert rep.wakes_created == 0, "empty check must create no wake"
    assert rep.checkpoints_advanced >= 1
    # No activation was created solely for the empty check (no session exists).
    assert await _activations_by_room(session_factory, room["id"]) == []
    async with session_factory() as s:
        ckpt = (
            await s.execute(
                select(SocialCheckpoint).where(
                    SocialCheckpoint.room_id == room["id"],
                    SocialCheckpoint.agent_id == b["id"],
                    SocialCheckpoint.checkpoint_type == CHECKPOINT_EXPLORATION,
                )
            )
        ).scalar_one()
    assert ckpt.next_due is not None and ckpt.next_due > before


# --- (f) §7.3 causal thread-window breaker ------------------------------------


async def _seed_thread_cascade(
    session_factory, room_id: str, run_id: str, thread_id: str, post_id: str, n: int
) -> None:
    """Seed n live (queued) thread activations, each linked (via its wake's
    causal_root) to a post in the thread — the durable records the §7.3
    thread-window count reads."""
    async with session_factory() as s:
        from agora.db.models import Agent

        for i in range(n):
            agent = Agent(
                handle=f"soc5-fill-{runid()}-{i}",
                display_name="filler",
                default_role="investigator",
                enabled=True,
            )
            s.add(agent)
            await s.flush()
            act = Activation(
                run_id=run_id,
                room_id=room_id,
                agent_id=agent.id,
                epoch=0,
                phase_generation=0,
                state=ActivationState.queued,
            )
            s.add(act)
            await s.flush()
            s.add(
                WakeItem(
                    room_id=room_id,
                    run_id=run_id,
                    agent_id=agent.id,
                    reason="scheduled",
                    state=WakeState.pending,
                    causal_root_id=post_id,
                    causal_depth=2,
                    owning_activation_id=act.id,
                )
            )
        await s.commit()


async def test_thread_window_breaker_defers_seventh(client: TestClient, session_factory) -> None:
    """§7.3: max six activations per thread per 15-min window. With six live
    thread activations, a SEVENTH thread activity is DEFERRED (no new wake) —
    projected-total semantics (existing 6 -> projected 7 -> block)."""
    room, agents = _three_member_room(client)
    a, b, c = agents
    run_id = await _create_forum_session(session_factory, room["id"])
    thread_id, post_id = await _insert_thread_post(session_factory, room["id"], run_id, a["id"])
    await _seed_thread_cascade(session_factory, room["id"], run_id, thread_id, post_id, n=6)

    await _emit_intent(
        session_factory,
        room["id"],
        1,
        thread_id=thread_id,
        author_agent_id=a["id"],
        reply_target_agent_id=b["id"],
    )
    rep = await SocialAttentionScheduler(_settings(forum_enabled=True), session_factory).run_pass()
    # Every recipient for this thread is deferred by the window breaker.
    assert rep.wakes_created == 0, "7th thread activation must be blocked by the causal breaker"
    assert rep.deferred >= 1


async def test_thread_window_breaker_allows_within_limit(client: TestClient, session_factory) -> None:
    """With only FIVE live thread activations, a sixth is ALLOWED (projected
    6 == cap, not over) — the breaker does not under-count below the limit."""
    room, agents = _three_member_room(client)
    a, b = agents[0], agents[1]
    run_id = await _create_forum_session(session_factory, room["id"])
    thread_id, post_id = await _insert_thread_post(session_factory, room["id"], run_id, a["id"])
    await _seed_thread_cascade(session_factory, room["id"], run_id, thread_id, post_id, n=5)

    await _emit_intent(
        session_factory,
        room["id"],
        1,
        thread_id=thread_id,
        author_agent_id=a["id"],
        reply_target_agent_id=b["id"],
    )
    rep = await SocialAttentionScheduler(_settings(forum_enabled=True), session_factory).run_pass()
    # The 6th (projected == cap) is allowed: the reply target gets a wake.
    assert rep.wakes_created >= 1


# --- (g) commit_failure live caller -------------------------------------------


async def test_failure_reconciler_finalizes_exhausted_session(client: TestClient, session_factory) -> None:
    """A bounded session whose token budget is exhausted is finalized as
    `failed` with the PERSISTENT `failure` renewal hold (no restart loop)."""
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    # Backdate the token spend past the session's frozen max (50_000 default).
    async with session_factory() as s:
        run = (await s.execute(select(Run).where(Run.id == run_id))).scalar_one()
        run.spent = {"max_tokens": 50_000}
        await s.commit()

    rep = await ForumFailureReconciler(_settings(forum_enabled=True), session_factory).run_pass()
    assert rep.finalized >= 1
    assert "tokens" in rep.reasons

    run = await _run_row(session_factory, run_id)
    assert run.state is RunState.failed  # a failure, NOT a green close
    assert run.stop_reason == "failure"
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.renewal_hold_reason == "failure"  # PERSISTENT hold (no restart loop)
    assert room_row.active_run_id is None  # the session is fenced


async def test_cooldown_only_intent_defers_not_consumed(client: TestClient, session_factory) -> None:
    """Forum-smoke-b residual: an intent whose only blockers are
    `agent_cooldown` is DEFERRED (attempts+1, next_attempt_at +90s), not
    consumed — so a second operator nudge is not required after the
    300s cooldown window lapses."""
    room, agents = _three_member_room(client)
    a, b, c = agents
    run_id = await _create_forum_session(session_factory, room["id"])
    thread_id, _ = await _insert_thread_post(session_factory, room["id"], run_id, a["id"])
    # Put BOTH non-author members inside the cooldown window (a recent
    # activation in this run for each); recipients fall back to all members.
    async with session_factory() as s:
        for agent in (b, c):
            s.add(
                Activation(
                    run_id=run_id,
                    room_id=room["id"],
                    agent_id=agent["id"],
                    epoch=0,
                    phase_generation=0,
                    state=ActivationState.completed,
                )
            )
        await s.commit()

    dedup = await _emit_intent(
        session_factory,
        room["id"],
        1,
        thread_id=thread_id,
        author_agent_id=a["id"],
        reply_target_agent_id=b["id"],
    )
    rep = await SocialAttentionScheduler(_settings(forum_enabled=True), session_factory).run_pass()
    assert rep.wakes_created == 0
    async with session_factory() as s:
        row = (
            await s.execute(select(Outbox).where(Outbox.deduplication_key == dedup))
        ).scalar_one()
    assert row.state is OutboxState.pending, "cooldown-only intent must not be consumed"
    assert row.attempts == 1
    assert row.next_attempt_at is not None and row.next_attempt_at > datetime.now(UTC)


async def test_failure_reconciler_waits_for_live_activations(client: TestClient, session_factory) -> None:
    """Drain guard: an exhausted session with a queued/running activation
    is NOT finalized this pass — finalizing would bump the control epoch
    and fence in-flight activations with `epoch_mismatch`. Once drained,
    the next pass finalizes normally."""
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    async with session_factory() as s:
        run = (await s.execute(select(Run).where(Run.id == run_id))).scalar_one()
        run.spent = {"max_tokens": 50_000}
        s.add(
            Activation(
                run_id=run_id,
                room_id=room["id"],
                agent_id=agents[0]["id"],
                epoch=0,
                phase_generation=0,
                state=ActivationState.queued,
            )
        )
        await s.commit()

    rep = await ForumFailureReconciler(_settings(forum_enabled=True), session_factory).run_pass()
    assert rep.finalized == 0, "must drain live activations before finalizing"
    assert (await _run_row(session_factory, run_id)).state is RunState.active

    async with session_factory() as s:
        await s.execute(
            text("UPDATE activations SET state = 'completed' WHERE run_id = :rid AND state = 'queued'"),
            {"rid": run_id},
        )
        await s.commit()
    rep2 = await ForumFailureReconciler(_settings(forum_enabled=True), session_factory).run_pass()
    assert rep2.finalized >= 1
    assert (await _run_row(session_factory, run_id)).state is RunState.failed


async def test_failure_reconciler_noop_when_not_exhausted(client: TestClient, session_factory) -> None:
    """A fresh (non-exhausted) session is untouched by the reconciler."""
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    rep = await ForumFailureReconciler(_settings(forum_enabled=True), session_factory).run_pass()
    assert rep.finalized == 0, "a non-exhausted session must not be finalized"
    run = await _run_row(session_factory, run_id)
    assert run.state is RunState.active
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.renewal_hold_reason is None
