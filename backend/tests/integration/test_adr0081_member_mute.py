"""ADR-0081 acceptance: per-member mute for forum rooms.

Runs against the hermetic scratch DB (tests/_scratch_db.py; dev DB untouched).
NO :8090 — mute is a pure scheduling concern (no model calls).

The F5a canary evidence (runs 01a25414 / 01a25422, EXP-1 cost_baseline)
proved that a woken forum member grabs the visible role regardless of
prompt instruction, and that open_forum rooms are woken by `scheduled`
cadence wakes — consumed ONLY through scheduler._create_activation (the
single Activation constructor). Acceptance exercised here:

  (a) room create persists the muted flag (RoomMemberIn.muted ->
      room_members.muted; GET room surfaces it).
  (e) byte-identical default: a member created without the flag is
      muted=FALSE (pre-ADR-0081 behavior).
  (b) DECISIVE (the exact F5a path): a 3-member open_forum session with
      2 muted ballast members + `scheduled` wakes seeded for all three ->
      Scheduler.run_once() activates the working seat (>=1) and NEVER
      activates a muted seat (0, wakes stay pending).
  (c) control: an otherwise identical fully-unmuted room activates all
      three seats (the mute is the differentiator, not the setup).
  (d) the attention-path gate: _agent_eligible returns
      (False, "member_muted") for a muted member and (True, None) for an
      unmuted one, with all other gates clear.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.db.models import Activation, Room, RoomMember, Run, WakeItem, WakeState
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.runtime.scheduler import Scheduler
from agora.runtime.social_scheduler import SocialAttentionScheduler
from agora.services.forum_sessions import ForumSessionService
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")

_ROLES = ("investigator", "critic", "auditor")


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
        AGORA_SOC_FORUM_ENABLED=True,
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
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
    """Drain in-flight state before each test so the global slot budget +
    per-agent cooldown cannot be spent on other rooms (hermetic scratch DB,
    but a prior test in this module may leave queued activations behind)."""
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
        headers={"Idempotency-Key": f"a81-{runid()}"},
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
        headers={"Idempotency-Key": f"a81-{runid()}"},
        json={
            "handle": f"a81-{role}-{runid()}",
            "display_name": role,
            "default_role": role,
            "instructions": "You are a forum member.",
            "profile_version_id": profile_version_id,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _create_room(client: TestClient, members: list[dict]) -> dict:
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"a81-{runid()}"},
        json={"title": f"mute-{runid()}", "mode": "open_forum", "members": members},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _three_member_room(client: TestClient, *, muted: list[bool]) -> tuple[dict, list[dict]]:
    """A 3-member open_forum room (any role mix is valid). `muted` carries
    the per-member flag (one entry per member)."""
    assert len(muted) == 3
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    agents = [mk_agent(client, r, vid) for r in _ROLES]
    members = [
        {"agent_id": a["id"], "role": role, "muted": muted[i]}
        for i, (a, role) in enumerate(zip(agents, _ROLES, strict=True))
    ]
    return _create_room(client, members), agents


def _three_member_room_unflagged(client: TestClient) -> tuple[dict, list[dict]]:
    """The pre-ADR-0081 shape: members carry NO `muted` key at all."""
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    agents = [mk_agent(client, r, vid) for r in _ROLES]
    members = [{"agent_id": a["id"], "role": role} for a, role in zip(agents, _ROLES, strict=True)]
    return _create_room(client, members), agents


async def _create_forum_session(session_factory, room_id: str) -> str:
    svc = ForumSessionService(session_factory, _settings())
    result = await svc.create_session(room_id=room_id)
    assert not hasattr(result, "error_code"), f"create_session failed: {result}"
    return result["run_id"]


async def _seed_scheduled_wakes(session_factory, room_id: str, run_id: str, agent_ids: list[str]) -> None:
    """The exact F5a wake shape: one pending `scheduled` wake per member."""
    async with session_factory() as s:
        for aid in agent_ids:
            s.add(
                WakeItem(
                    room_id=room_id,
                    run_id=run_id,
                    agent_id=aid,
                    reason="scheduled",
                    state=WakeState.pending,
                    priority=0,
                )
            )
        await s.commit()


async def _activations_for(session_factory, run_id: str, agent_id: str) -> int:
    async with session_factory() as s:
        return len(
            (
                await s.execute(
                    select(Activation.id).where(
                        Activation.run_id == run_id, Activation.agent_id == agent_id
                    )
                )
            )
            .scalars()
            .all()
        )


async def _wake_states(session_factory, run_id: str, agent_id: str) -> list[str]:
    async with session_factory() as s:
        return list(
            (
                await s.execute(
                    select(WakeItem.state).where(WakeItem.run_id == run_id, WakeItem.agent_id == agent_id)
                )
            )
            .scalars()
            .all()
        )


# --- (a) room create persists the muted flag ----------------------------------


async def test_room_create_persists_muted(client: TestClient, session_factory) -> None:
    room, agents = _three_member_room(client, muted=[False, True, True])
    rid = room["id"]
    work, obs1, obs2 = agents

    r = client.get(f"/api/rooms/{rid}", headers={"Idempotency-Key": f"a81-{runid()}"})
    assert r.status_code == 200, r.text
    by_agent = {m["agent_id"]: m for m in r.json()["members"]}
    assert by_agent[work["id"]]["muted"] is False
    assert by_agent[obs1["id"]]["muted"] is True
    assert by_agent[obs2["id"]]["muted"] is True

    # DB-level: the persisted column carries the same values.
    async with session_factory() as s:
        rows = (
            await s.execute(
                select(RoomMember.agent_id, RoomMember.muted).where(RoomMember.room_id == rid)
            )
        ).all()
    db = {aid: muted for aid, muted in rows}
    assert db[work["id"]] is False
    assert db[obs1["id"]] is True
    assert db[obs2["id"]] is True


# --- (e) byte-identical default ------------------------------------------------


async def test_omitted_muted_defaults_false(client: TestClient) -> None:
    room, _agents = _three_member_room_unflagged(client)
    got = client.get(f"/api/rooms/{room['id']}", headers={"Idempotency-Key": f"a81-{runid()}"})
    assert got.status_code == 200, got.text
    assert all(m["muted"] is False for m in got.json()["members"])


# --- (b) DECISIVE: the F5a path through the universal scheduler gate ----------


async def test_muted_ballast_never_activated_f5a_path(client: TestClient, session_factory) -> None:
    """3-member session, 2 muted ballast, scheduled wakes for all three ->
    the scheduler activates the working seat and NEVER a muted seat."""
    room, agents = _three_member_room(client, muted=[False, True, True])
    rid = room["id"]
    work, obs1, obs2 = agents
    run_id = await _create_forum_session(session_factory, rid)
    await _seed_scheduled_wakes(session_factory, rid, run_id, [a["id"] for a in agents])

    await Scheduler(_settings(), session_factory).run_once()

    assert await _activations_for(session_factory, run_id, work["id"]) >= 1, "working seat must activate"
    assert await _activations_for(session_factory, run_id, obs1["id"]) == 0, "muted ballast MUST NOT activate"
    assert await _activations_for(session_factory, run_id, obs2["id"]) == 0, "muted ballast MUST NOT activate"
    # DISCRIMINATOR (gate vs. capacity): the room's per-pass capacity is
    # AGORA_ROOM_MAX_CONCURRENT (2). If the mute gate were ABSENT, the 3
    # pending wakes would fill capacity to 2 (a muted seat activating). The
    # room holds at exactly 1 — only the working seat — so the 0 on the muted
    # seats is the GATE, not capacity.
    cap = _settings().AGORA_ROOM_MAX_CONCURRENT
    total = 0
    for a in agents:
        total += await _activations_for(session_factory, run_id, a["id"])
    assert total == 1 and cap > 1, (
        f"room must hold at 1 activation (gate), not fill capacity to {cap}: {total}"
    )
    # The muted members' wakes stay pending (never claimed) — no activation
    # exists for the room to own them.
    assert await _wake_states(session_factory, run_id, obs1["id"]) == ["pending"]
    assert await _wake_states(session_factory, run_id, obs2["id"]) == ["pending"]


# --- (c) control: fully-unmuted room fills capacity (the differentiator) -------


async def test_unmuted_control_fills_capacity(client: TestClient, session_factory) -> None:
    """The unmuted mirror of (b). With NO mute, the same 3 pending wakes are
    limited ONLY by room capacity (AGORA_ROOM_MAX_CONCURRENT = 2): 2 seats
    activate, 1 stays pending. Contrast (b), where the identical room with 2
    muted ballast seats holds at 1 (below capacity) — so it is the GATE, not
    capacity, that keeps a muted seat out."""
    room, agents = _three_member_room(client, muted=[False, False, False])
    rid = room["id"]
    run_id = await _create_forum_session(session_factory, rid)
    await _seed_scheduled_wakes(session_factory, rid, run_id, [a["id"] for a in agents])

    await Scheduler(_settings(), session_factory).run_once()

    cap = _settings().AGORA_ROOM_MAX_CONCURRENT
    expected = min(len(agents), cap)  # 3 seats, capacity 2 -> 2 activate
    total = 0
    for a in agents:
        total += await _activations_for(session_factory, run_id, a["id"])
    assert total == expected == 2, (
        f"unmuted control must fill room capacity ({cap}): {total} activated"
    )


# --- (d) the attention-path gate (_agent_eligible) -----------------------------


async def test_agent_eligible_gate_muted_vs_unmuted(client: TestClient, session_factory) -> None:
    room, agents = _three_member_room(client, muted=[False, True, False])
    rid = room["id"]
    run_id = await _create_forum_session(session_factory, rid)

    async with session_factory() as s:
        r_room = (await s.execute(select(Room).where(Room.id == rid))).scalar_one()
        r_run = (await s.execute(select(Run).where(Run.id == run_id))).scalar_one()
        sched = SocialAttentionScheduler(_settings(), session_factory)
        now = datetime.now(UTC)
        unmuted = await sched._agent_eligible(
            s, agent_id=agents[0]["id"], room=r_room, run=r_run, depth=0, thread_id=None, now=now
        )
        muted = await sched._agent_eligible(
            s, agent_id=agents[1]["id"], room=r_room, run=r_run, depth=0, thread_id=None, now=now
        )

    assert muted == (False, "member_muted"), f"muted member must be ineligible: {muted}"
    assert unmuted == (True, None), f"unmuted member must be eligible (other gates clear): {unmuted}"
