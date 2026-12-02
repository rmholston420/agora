"""SOC-10 (10c) integration acceptance: the research authorization + launch API.

Run against the dev PostgreSQL on 127.0.0.1:5435 (integration marker). NO
:8090 — the challenge/confirm/revoke/launch routes are operator + calendar-time
effects (the child's FRAMING seed is a best-effort post-commit effect that is
swallowed, and the model is fake anyway). Acceptance:

  (a) mode gate: with AGORA_SOC_HYBRID_ENABLED=False (the production default
      until SOC-G4) every mutation is a 422 (mode_not_enabled, raised BEFORE
      any proposal-state check) and reads stay ungated (404 on an unknown id).
  (b) challenge bounds: a malformed spec 422s at the edge (extra=forbid + the
      service's bounds); a DRAFT proposal is a 403 proposal_state_invalid.
  (c) happy path: RECOMMENDED proposal -> challenge (201 pending DRAFT) ->
      confirm (200 authorization PENDING) -> GET authorization -> launch
      (201 child room + run, authorization consumed) -> GET launch + launches.
      The launch member mix is a valid §14.2 research composition (1
      investigator + 1 auditor + 1 synthesizer) and each agent carries a
      current profile version (the launch payload re-resolves them).
  (d) idempotency + 404s: same key + same body replays the original; unknown
      authorization/launch ids are a stable 404.

Agents are created through the real HTTP ``/api/agents`` + ``/api/model-
profiles`` endpoints so each carries a ``current_profile_version`` (the launch
bridge re-resolves them authoritatively). The forum session is created through
``ForumSessionService.create_session`` so the RunMember rows carry the
``forum_participation`` PROPOSE/VOTE flags the 10b proposal routes authorize
against. The happy path reaches a RECOMMENDED proposal via the 10b HTTP routes.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agora.core.errors import DomainError
from agora.db.models import Room, RoomMember, RoomMode
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.forum_sessions import ForumSessionService
from agora.settings import AgoraSettings
from integration.test_social_api_soc10b import (
    _ensure_system_state,
    _proposal_payload,
    _set_ballot_deadline,
)

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-" + "s10c0p0t0k3n0s0c10c0t3s0t0k3n0abc01234567"


def uid() -> str:
    return str(uuid.uuid4())


def _key(tag: str) -> str:
    return f"t10c-{tag}-{uuid.uuid4().hex[:16]}"


def _settings(*, hybrid_enabled: bool) -> AgoraSettings:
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
        AGORA_SOC_FORUM_ENABLED=True,
        AGORA_SOC_HYBRID_ENABLED=hybrid_enabled,
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings(hybrid_enabled=True))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def gate_client():
    """A second app with the hybrid gate OFF (the production default)."""
    app = create_app(_settings(hybrid_enabled=False))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings(hybrid_enabled=True))


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- seeds (profiled agents + forum session) ------------------------------------


def _mk_profile(client: TestClient) -> str:
    """A model profile; returns its current version id (pins the agents)."""
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": _key("prof")},
        json={
            "name": f"prof-{uuid.uuid4().hex[:8]}",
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
    return r.json()["current_version_id"]


def _mk_agent(client: TestClient, role: str, profile_version_id: str) -> dict:
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": _key("agent")},
        json={
            "handle": f"t10c-{role}-{uuid.uuid4().hex[:6]}",
            "display_name": role,
            "default_role": role,
            "instructions": "You are a forum member.",
            "profile_version_id": profile_version_id,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _mk_forum(client: TestClient, session_factory, tag: str) -> tuple[str, list[str], list[str]]:
    """A 3-member open_forum room (investigator/auditor/synthesizer) whose
    agents carry a current profile version, with a REAL forum session. Returns
    ``(room_id, [agent_id x3], [handle x3])`` in role order.

    The room + membership are built directly from the profiled agents (so the
    launch bridge can re-resolve their ``current_profile_version``); the forum
    session is created through ``ForumSessionService.create_session`` so the
    RunMember rows carry the ``forum_participation`` PROPOSE/VOTE flags the
    10b proposal routes authorize against."""
    await _ensure_system_state(session_factory)
    profile_version_id = _mk_profile(client)
    roles = ("investigator", "auditor", "synthesizer")
    agents = [_mk_agent(client, role, profile_version_id) for role in roles]
    handles = [a["handle"] for a in agents]
    agent_ids = [a["id"] for a in agents]

    room_id = uid()
    async with session_factory() as session:
        room = Room(id=room_id, title=f"t10c-{tag}-{uuid.uuid4().hex[:6]}", mode=RoomMode.open_forum)
        session.add(room)
        await session.flush()
        for agent_id, role in zip(agent_ids, roles, strict=True):
            session.add(RoomMember(room_id=room_id, agent_id=agent_id, protocol_role=role))
        await session.commit()

    svc = ForumSessionService(session_factory, _settings(hybrid_enabled=True))
    result = await svc.create_session(room_id=room_id)
    assert not isinstance(result, DomainError), f"create_session failed: {result}"
    return room_id, agent_ids, handles


async def _recommended_proposal(
    client: TestClient, session_factory, room_id: str, agent_ids: list[str]
) -> str:
    """Drive a proposal to RECOMMENDED via the 10b HTTP routes (create ->
    submit -> open ballot -> 3 approve -> deadline -> close)."""
    r = client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": _key("create")},
        json={"agent_id": agent_ids[0], "content": _proposal_payload()},
    )
    assert r.status_code == 201, r.text
    pid = r.json()["proposal_id"]
    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/submit",
        headers={"Idempotency-Key": _key("submit")},
        json={"agent_id": agent_ids[0]},
    )
    assert r.status_code == 200, r.text
    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/ballots",
        headers={"Idempotency-Key": _key("open")},
        json={"duration_seconds": 3600},
    )
    assert r.status_code == 201, r.text
    ballot_id = r.json()["ballot_id"]
    for agent in agent_ids:
        r = client.post(
            f"/api/rooms/{room_id}/ballots/{ballot_id}/votes",
            headers={"Idempotency-Key": _key(f"vote-{agent}")},
            json={
                "agent_id": agent,
                "choice": "approve",
                "rationale": "I believe this is the right course for the room.",
                "expected_vote_revision": 0,
            },
        )
        assert r.status_code == 200, r.text
    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)
    r = client.post(
        f"/api/rooms/{room_id}/ballots/{ballot_id}/close",
        headers={"Idempotency-Key": _key("close")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["outcome"] == "recommended", r.json()
    return pid


def _launch_spec(handles: list[str]) -> dict[str, Any]:
    """A valid §14.2 research composition: 1 investigator + 1 auditor + 1
    synthesizer (no critic, no chair)."""
    return {
        "members": [
            {"agent_handle": handles[0], "role": "investigator"},
            {"agent_handle": handles[1], "role": "auditor"},
            {"agent_handle": handles[2], "role": "synthesizer"},
        ],
        "child_mode": "research",
        "child_title": "child investigation",
        "brief": "Investigate the archive funding question end to end.",
        "budget": {"usd": 5.0, "llm_calls": 40},
        "grants": {"search": True, "read": True},
        "publication_policy": "approved_only",
        "ttl_hours": 24,
    }


# --- (a) mode gate ----------------------------------------------------------------


async def test_mode_gate_denies_mutations_when_hybrid_disabled(
    gate_client: TestClient, session_factory
) -> None:
    # The mode gate fires BEFORE any proposal-state check, so a DRAFT proposal
    # is enough: the challenge must be a 422 mode_not_enabled (not a 403).
    room_id, agents, handles = await _mk_forum(gate_client, session_factory, "gate")
    r = gate_client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": _key("gate-create")},
        json={"agent_id": agents[0], "content": _proposal_payload()},
    )
    assert r.status_code == 201, r.text
    draft_pid = r.json()["proposal_id"]

    r = gate_client.post(
        f"/api/rooms/{room_id}/research/challenges",
        headers={"Idempotency-Key": _key("gate-ch")},
        json={"proposal_id": draft_pid, "spec": _launch_spec(handles)},
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "mode_not_enabled", r.text

    # Reads are ungated: unknown ids are a stable 404 (never a mode denial).
    r = gate_client.get(f"/api/rooms/{room_id}/research/authorizations/{uid()}")
    assert r.status_code == 404, r.text
    r = gate_client.get(f"/api/rooms/{room_id}/research/launches/{uid()}")
    assert r.status_code == 404, r.text
    r = gate_client.get(f"/api/rooms/{room_id}/research/launches?authorization_id={uid()}")
    assert r.status_code == 200, r.text
    assert r.json() == []


# --- (b) challenge bounds ----------------------------------------------------------


async def test_challenge_malformed_spec_is_422(client: TestClient, session_factory) -> None:
    room_id, agents, handles = await _mk_forum(client, session_factory, "bounds")
    pid = await _recommended_proposal(client, session_factory, room_id, agents)
    base = _launch_spec(handles)

    bad_specs = (
        {**base, "members": base["members"][:2]},  # < 3 members (edge 422)
        {**base, "child_mode": "hybrid"},  # child_mode not research|debate
        {**base, "publication_policy": "maybe"},
        {**base, "brief": ""},
    )
    for spec in bad_specs:
        r = client.post(
            f"/api/rooms/{room_id}/research/challenges",
            headers={"Idempotency-Key": _key("bad")},
            json={"proposal_id": pid, "spec": spec},
        )
        assert r.status_code == 422, (spec, r.text)

    # A DRAFT proposal (never recommended) is a 403 proposal_state_invalid.
    # A DISTINCT proposal (the create service is content-keyed: an identical
    # second create replays at the service level and returns no id).
    r = client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": _key("create-draft")},
        json={
            "agent_id": agents[0],
            "content": _proposal_payload("Should the commons fund the archive, phase nine?"),
        },
    )
    assert r.status_code == 201, r.text
    draft_pid = r.json()["proposal_id"]
    assert draft_pid, r.text  # a real new DRAFT (not a content-keyed replay)
    r = client.post(
        f"/api/rooms/{room_id}/research/challenges",
        headers={"Idempotency-Key": _key("ch-draft")},
        json={"proposal_id": draft_pid, "spec": base},
    )
    assert r.status_code == 403, r.text  # proposal_state_invalid


# --- (c) happy path: challenge -> confirm -> launch ---------------------------------


async def test_challenge_confirm_launch_happy_path(client: TestClient, session_factory) -> None:
    room_id, agents, handles = await _mk_forum(client, session_factory, "happy")
    pid = await _recommended_proposal(client, session_factory, room_id, agents)
    spec = _launch_spec(handles)

    # 1. challenge (201 pending DRAFT; config scope -> no room-local event).
    r = client.post(
        f"/api/rooms/{room_id}/research/challenges",
        headers={"Idempotency-Key": _key("ch")},
        json={"proposal_id": pid, "spec": spec},
    )
    assert r.status_code == 201, r.text
    challenged = r.json()
    assert challenged["challenge_id"] and len(challenged["payload_sha256"]) == 64
    challenge_id = challenged["challenge_id"]

    # 2. confirm (200 authorization PENDING; the exact draft is the payload).
    r = client.post(
        f"/api/rooms/{room_id}/research/challenges/{challenge_id}/confirm",
        headers={"Idempotency-Key": _key("confirm")},
    )
    assert r.status_code == 200, r.text
    confirmed = r.json()
    assert confirmed["state"] == "pending", confirmed
    assert confirmed["payload_sha256"] == challenged["payload_sha256"]
    authorization_id = confirmed["authorization_id"]

    # 3. GET authorization (PENDING, the proposal's).
    r = client.get(f"/api/rooms/{room_id}/research/authorizations/{authorization_id}")
    assert r.status_code == 200, r.text
    auth = r.json()
    assert auth["state"] == "pending" and auth["proposal_id"] == pid

    # 4. launch (201 child room + run; the authorization is consumed).
    r = client.post(
        f"/api/rooms/{room_id}/research/authorizations/{authorization_id}/launch",
        headers={"Idempotency-Key": _key("launch")},
    )
    assert r.status_code == 201, r.text
    launched = r.json()
    assert launched["launch_id"] and launched["child_room_id"] and launched["child_run_id"]

    # 5. GET launch + GET launches.
    r = client.get(f"/api/rooms/{room_id}/research/launches/{launched['launch_id']}")
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["status"] == "launched" and got["child_room_id"] == launched["child_room_id"]
    r = client.get(f"/api/rooms/{room_id}/research/launches?authorization_id={authorization_id}")
    assert r.status_code == 200, r.text
    launches = r.json()
    assert any(entry["id"] == launched["launch_id"] for entry in launches)

    # 6. the authorization is now consumed, and a second launch is a
    # content-keyed REPLAY (the launch effect key is the authorization id): it
    # returns the SAME child room/run with replayed=true, never a second room.
    r = client.get(f"/api/rooms/{room_id}/research/authorizations/{authorization_id}")
    assert r.json()["state"] == "consumed", r.json()
    r = client.post(
        f"/api/rooms/{room_id}/research/authorizations/{authorization_id}/launch",
        headers={"Idempotency-Key": _key("launch-replay")},
    )
    assert r.status_code == 201, r.text
    replayed = r.json()
    assert replayed["replayed"] is True, replayed
    assert replayed["child_room_id"] == launched["child_room_id"]
    assert replayed["child_run_id"] == launched["child_run_id"]


# --- (d) idempotency + 404s --------------------------------------------------------


async def test_challenge_idempotent_replay(client: TestClient, session_factory) -> None:
    room_id, agents, handles = await _mk_forum(client, session_factory, "idem")
    pid = await _recommended_proposal(client, session_factory, room_id, agents)
    spec = _launch_spec(handles)

    key = _key("idem-ch")
    first = client.post(
        f"/api/rooms/{room_id}/research/challenges",
        headers={"Idempotency-Key": key},
        json={"proposal_id": pid, "spec": spec},
    )
    assert first.status_code == 201, first.text
    c1 = first.json()["challenge_id"]
    second = client.post(
        f"/api/rooms/{room_id}/research/challenges",
        headers={"Idempotency-Key": key},
        json={"proposal_id": pid, "spec": spec},
    )
    assert second.status_code == 201, second.text
    assert second.json()["challenge_id"] == c1


async def test_unknown_authorization_and_launch_are_404(client: TestClient) -> None:
    r = client.get(f"/api/rooms/{uid()}/research/authorizations/{uid()}")
    assert r.status_code == 404, r.text
    r = client.get(f"/api/rooms/{uid()}/research/launches/{uid()}")
    assert r.status_code == 404, r.text
