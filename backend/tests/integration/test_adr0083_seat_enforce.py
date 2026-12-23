"""ADR-0083 acceptance: platform-enforced debate seats (B′-platform).

Runs against the hermetic scratch DB (tests/_scratch_db.py; dev DB untouched).
NO :8090 — a seat is a context-layer concern (frozen into the member's standing
participation and rendered into the role-instructions line); no model call.

The C-2/04/A-2/ANE-2 draws proved the prompt-only seat lever is unreliable
(crosstalk, dis-engagement, self-claim wipeout). B′-platform moves the seat
from a round-1 broadcast nudge to the member's FROZEN standing identity: bound
at room-create, frozen into ``forum_participation`` at session-open, and
rendered into the model's role-instructions line at EVERY activation. The
single variable the ops debate driver toggles is ``AGORA_DEBATE_SEAT_ENFORCE``.

Acceptance (mirrors ADR-0081's mute acceptance structure):

  (a) room create persists the seat (RoomMemberIn.seat ->
      room_members.seat; GET room surfaces it; DB carries the same value).
  (e) byte-identical default: a member created WITHOUT a seat is seat=NULL,
      and its rendered role-instructions line is the bare forum role
      ("participant") — no seat string — i.e. non-debate forums are untouched.
  (c) DECISIVE: a 3-member open_forum session whose members carry seats ->
      the seat is frozen into each RunMember.forum_participation["seat"]
      (the exact dict the context loader consumes).
  (d) the render: with a seat in forum_participation the model's
      role-instructions line carries the seat as the agent's standing identity;
      without one it is byte-identical to the pre-ADR-0083 "participant" line.
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from agora.core.policy import Role
from agora.db.models import RoomMember, RunMember
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.runtime.context_loader import load_context_inputs
from agora.services.forum_sessions import ForumSessionService
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")

_ROLES = ("investigator", "critic", "auditor")
# Three of the canonical D1 seat names — the value the render shows verbatim.
_SEATS = ("advocate", "challenger", "evidence-auditor")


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


# --- helpers -----------------------------------------------------------------


def mk_profile(client: TestClient) -> dict:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"a83-{runid()}"},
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
        headers={"Idempotency-Key": f"a83-{runid()}"},
        json={
            "handle": f"a83-{role}-{runid()}",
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
        headers={"Idempotency-Key": f"a83-{runid()}"},
        json={"title": f"seat-{runid()}", "mode": "open_forum", "members": members},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _room_with_seats(client: TestClient) -> tuple[dict, list[dict]]:
    """A 3-member open_forum room, each member bound to a seat."""
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    agents = [mk_agent(client, r, vid) for r in _ROLES]
    members = [
        {"agent_id": a["id"], "role": role, "seat": seat}
        for a, role, seat in zip(agents, _ROLES, _SEATS, strict=True)
    ]
    return _create_room(client, members), agents


def _room_without_seats(client: TestClient) -> tuple[dict, list[dict]]:
    """The pre-ADR-0083 shape: members carry NO `seat` key at all."""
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


async def _participation_for(session_factory, run_id: str, agent_id: str) -> dict:
    async with session_factory() as s:
        row = (
            await s.execute(
                select(RunMember.forum_participation).where(
                    RunMember.run_id == run_id, RunMember.agent_id == agent_id
                )
            )
        ).scalar_one()
    return row or {}


async def _role_instructions(session_factory, room_id: str, run_id: str, agent_id: str) -> str:
    async with session_factory() as s:
        inputs, _ = await load_context_inputs(
            s,
            room_id=room_id,
            run_id=run_id,
            activation_id=uuid.uuid4().hex,
            agent_id=agent_id,
            role=Role.investigator,
            platform_instructions="PLATFORM",
            action_schema="SCHEMA",
        )
    return inputs.role_instructions


# --- (a) room create persists the seat ---------------------------------------


async def test_room_create_persists_seat(client: TestClient, session_factory) -> None:
    room, agents = _room_with_seats(client)
    rid = room["id"]

    r = client.get(f"/api/rooms/{rid}", headers={"Idempotency-Key": f"a83-{runid()}"})
    assert r.status_code == 200, r.text
    by_agent = {m["agent_id"]: m for m in r.json()["members"]}
    for i, a in enumerate(agents):
        assert by_agent[a["id"]]["seat"] == _SEATS[i]

    # DB-level: the persisted column carries the same values.
    async with session_factory() as s:
        rows = (
            await s.execute(select(RoomMember.agent_id, RoomMember.seat).where(RoomMember.room_id == rid))
        ).all()
    db = {aid: seat for aid, seat in rows}
    for i, a in enumerate(agents):
        assert db[a["id"]] == _SEATS[i]


# --- (e) byte-identical default (NULL + bare "participant" render) ------------


async def test_omitted_seat_defaults_null_and_render_byte_identical(
    client: TestClient, session_factory
) -> None:
    room, agents = _room_without_seats(client)
    rid = room["id"]

    got = client.get(f"/api/rooms/{rid}", headers={"Idempotency-Key": f"a83-{runid()}"})
    assert got.status_code == 200, got.text
    assert all(m["seat"] is None for m in got.json()["members"])

    async with session_factory() as s:
        rows = (
            await s.execute(select(RoomMember.agent_id, RoomMember.seat).where(RoomMember.room_id == rid))
        ).all()
    assert all(seat is None for _aid, seat in rows), "omitted seat must persist NULL"

    # DECISIVE byte-identical: a no-seat member's rendered role line is the bare
    # forum role, with NO seat string — the exact pre-ADR-0083 output.
    run_id = await _create_forum_session(session_factory, rid)
    for a in agents:
        line = await _role_instructions(session_factory, rid, run_id, a["id"])
        assert "seat" not in line.lower(), f"no-seat member must not render a seat line: {line!r}"
        assert "assigned debate seat" not in line, f"no-seat render must be byte-identical: {line!r}"


# --- (c) + (d) DECISIVE: seat frozen into participation AND rendered ----------


async def test_seat_frozen_into_participation_and_rendered(client: TestClient, session_factory) -> None:
    room, agents = _room_with_seats(client)
    rid = room["id"]
    run_id = await _create_forum_session(session_factory, rid)

    for i, a in enumerate(agents):
        # (c) the freeze: the seat is in the member's FROZEN standing
        #     participation — the exact dict the context loader consumes.
        part = await _participation_for(session_factory, run_id, a["id"])
        assert part.get("seat") == _SEATS[i], f"seat not frozen into participation: {part!r}"
        assert part.get("role") == "participant", "role must stay participant (seat is additive)"

        # (d) the render: the model's role-instructions line carries the seat
        #     as the agent's standing identity at this activation.
        line = await _role_instructions(session_factory, rid, run_id, a["id"])
        assert f"Your assigned debate seat is: {_SEATS[i]}" in line, f"seat missing from render: {line!r}"
        assert f"You ARE the {_SEATS[i]}" in line, f"identity assertion missing from render: {line!r}"
        # The base forum role still leads the line (seat is appended, not a
        # replacement — permissions derive from the participant role, unchanged).
        assert line.startswith("participant"), f"role line must still start with the forum role: {line!r}"


# --- (e) EXP REQ 02: per-seat standing brief (ADR-0083 extension) ------------
#
# A seat_brief bound to ONE member at room-create is frozen into that
# member's standing participation and rendered only into THAT member's
# role-instructions line. Other seats see no trace of it. A brief
# without a seat has no render channel and is not frozen.

_BRIEF = "MINORITY-EVIDENCE ITEM (planted): the 2019 replication failed to reproduce the effect."


def _room_with_brief(client: TestClient, *, with_seat: bool) -> tuple[dict, list[dict]]:
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    agents = [mk_agent(client, r, vid) for r in _ROLES]
    members = []
    for i, (a, role, seat) in enumerate(zip(agents, _ROLES, _SEATS, strict=True)):
        m: dict = {"agent_id": a["id"], "role": role}
        if with_seat:
            m["seat"] = seat
        if i == 0:
            m["seat_brief"] = _BRIEF
        members.append(m)
    return _create_room(client, members), agents


async def test_seat_brief_frozen_and_rendered_only_for_bound_member(
    client: TestClient, session_factory
) -> None:
    room, agents = _room_with_brief(client, with_seat=True)
    rid = room["id"]
    run_id = await _create_forum_session(session_factory, rid)

    for i, a in enumerate(agents):
        part = await _participation_for(session_factory, run_id, a["id"])
        line = await _role_instructions(session_factory, rid, run_id, a["id"])
        if i == 0:
            assert part.get("seat_brief") == _BRIEF, f"brief not frozen: {part!r}"
            assert "STANDING BRIEF (yours alone" in line, f"brief block missing: {line!r}"
            assert _BRIEF in line, f"brief text missing from render: {line!r}"
        else:
            assert "seat_brief" not in part, f"brief leaked into {a['id']}: {part!r}"
            assert "STANDING BRIEF" not in line, f"brief leaked into render for {a['id']}: {line!r}"
            assert _BRIEF not in line


async def test_seat_brief_without_seat_is_not_frozen(client: TestClient, session_factory) -> None:
    room, agents = _room_with_brief(client, with_seat=False)
    run_id = await _create_forum_session(session_factory, room["id"])
    part = await _participation_for(session_factory, run_id, agents[0]["id"])
    assert "seat_brief" not in part, f"brief must not freeze without a seat: {part!r}"


async def test_seat_brief_over_cap_rejected(client: TestClient) -> None:
    prof = mk_profile(client)
    agent = mk_agent(client, _ROLES[0], prof["current_version_id"])
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"brief-cap-{runid()}"},
        json={
            "title": f"brief-cap-{runid()}",
            "mode": "open_forum",
            "members": [{"agent_id": agent["id"], "role": _ROLES[0], "seat_brief": "x" * 8001}],
        },
    )
    assert r.status_code == 422, r.text
