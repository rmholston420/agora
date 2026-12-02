"""SOC-10 (10b) integration acceptance: the proposal + ballot API surface.

Run against the dev PostgreSQL on 127.0.0.1:5435 (integration marker). No
:8090 — the 10b routes are pure DB + domain effects (no model dispatch).

The 12 routes are exercised over real HTTP (ASGI TestClient -> the real app):
  POST   /api/rooms/{id}/proposals                              (201 create DRAFT)
  GET    /api/rooms/{id}/proposals                              (list + filters)
  GET    /api/rooms/{id}/proposals/{pid}                        (detail)
  POST   /api/rooms/{id}/proposals/{pid}/submit                 (DRAFT->DISCUSSION)
  POST   /api/rooms/{id}/proposals/{pid}/revise                 (new DRAFT version)
  POST   /api/rooms/{id}/proposals/{pid}/withdraw               (WITHDRAWN)
  POST   /api/rooms/{id}/proposals/{pid}/ballots                (201 open ballot)
  GET    /api/rooms/{id}/ballots/{bid}                          (tally)
  POST   /api/rooms/{id}/ballots/{bid}/votes                    (cast/CHANGE)
  POST   /api/rooms/{id}/ballots/{bid}/votes/{aid}/withdraw     (withdraw vote)
  POST   /api/rooms/{id}/ballots/{bid}/close                    (close at deadline)
  POST   /api/rooms/{id}/ballots/{bid}/cancel                   (operator cancel)

Plus the §16.2 idempotency contract on the mutation routes: same key + same
body -> the original response is replayed (no second effect); same key + a
CHANGED body -> 409 idempotency_conflict.

The forum session is created through the real ``ForumSessionService.
create_session`` so the RunMember rows carry the ``forum_participation``
permission flags (PROPOSE/VOTE) that the service's ``_agent_allowed``
authorizes against — a hand-rolled run would fail that guard.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core.errors import DomainError
from agora.db.models import Agent, Ballot, Room, RoomMember, RoomMode
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.forum_sessions import ForumSessionService
from agora.services.mutations import SYSTEM_STATE_ID
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-" + "s10b0p0t0k3n0s0c10b0t3s0t0k3n0abc01234567"

VOTE_RATIONALE = "The question is clearly within the room's charter."
WITHDRAW_RATIONALE = "superseded by a better proposal"


def uid() -> str:
    return str(uuid.uuid4())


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


# --- seeds -----------------------------------------------------------------------


async def _ensure_system_state(session_factory) -> None:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        await session.commit()


def _proposal_payload(question: str = "Should the commons fund the archive project?") -> dict:
    return {
        "title": "Fund the archive project",
        "question": question,
        "motivation": "The community has asked for this repeatedly across three threads.",
        "expected_value": "A maintained public archive with citations for the room.",
        "scope": "One investigation, one synthesis, published to the room library.",
        "suggested_method": "Independent investigation followed by cross-examination.",
        "requested_outcome": "A published synthesis with a claim-evidence table.",
        "known_objections": ["May duplicate the existing wiki."],
        "evidence_refs": [],
        "suggested_agent_handles": [],
        "requested_mode": "research",
    }


async def _mk_forum(session_factory, tag: str) -> tuple[str, list[str]]:
    """A 3-member open_forum room with a REAL forum session. Returns
    ``(room_id, [agent_id x3])``. All three members carry the default
    PROPOSE + VOTE permissions (via ``create_session``'s frozen participation)."""
    await _ensure_system_state(session_factory)
    agent_ids: list[str] = []
    async with session_factory() as session:
        room = Room(id=uid(), title=f"t10b-{tag}-{uuid.uuid4().hex[:6]}", mode=RoomMode.open_forum)
        session.add(room)
        await session.flush()
        for role in ("investigator", "critic", "auditor"):
            handle = f"t10b-{role}-{uuid.uuid4().hex[:6]}"
            agent = Agent(id=uid(), handle=handle, display_name=handle, default_role=role)
            session.add(agent)
            await session.flush()
            session.add(RoomMember(room_id=room.id, agent_id=agent.id, protocol_role=role))
            agent_ids.append(agent.id)
        await session.commit()
    # Create the session through the real service (creates RunMember + flags).
    svc = ForumSessionService(session_factory, _settings())
    result = await svc.create_session(room_id=room.id)
    assert not isinstance(result, DomainError), f"create_session failed: {result}"
    return room.id, agent_ids


def _key(tag: str) -> str:
    return f"t10b-{tag}-{uuid.uuid4().hex[:16]}"


async def _set_ballot_deadline(session_factory, ballot_id: str, offset_seconds: float) -> None:
    """Test seam: move the ballot window relative to now (DB time is
    authoritative; the service re-checks it under the ballot lock)."""
    now = datetime.now(UTC)
    async with session_factory() as s:
        await s.execute(
            text("UPDATE ballots SET opens_at = :o, closes_at = :c WHERE id = :id"),
            {
                "o": now - timedelta(seconds=max(offset_seconds, 0) + 60),
                "c": now + timedelta(seconds=offset_seconds),
                "id": ballot_id,
            },
        )
        await s.commit()


# --- full lifecycle over HTTP ----------------------------------------------------


async def test_full_lifecycle(client: TestClient, session_factory) -> None:
    room_id, agents = await _mk_forum(session_factory, "lifecycle")
    a0, a1, a2 = agents

    # 1. create a DRAFT proposal (on behalf of member 0).
    r = client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": _key("create")},
        json={"agent_id": a0, "content": _proposal_payload()},
    )
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["state"] == "draft" and created["version"] == 1
    pid = created["proposal_id"]
    assert created["content_sha256"] and len(created["content_sha256"]) == 64

    # 2. list (all + state filter + author filter).
    lst = client.get(f"/api/rooms/{room_id}/proposals").json()
    assert any(p["proposal_id"] == pid for p in lst)
    assert all(
        p["state"] == "draft" for p in client.get(f"/api/rooms/{room_id}/proposals?state=draft").json()
    )
    by_author = client.get(f"/api/rooms/{room_id}/proposals?author_id={a0}").json()
    assert all(p["author_id"] == a0 for p in by_author)

    # 3. detail.
    det = client.get(f"/api/rooms/{room_id}/proposals/{pid}").json()
    assert det["proposal_id"] == pid and det["content"]["question"].startswith("Should the commons")
    assert det["execution_state"]  # derived (SOC-8) — NONE at DRAFT

    # 4. submit DRAFT -> DISCUSSION (author only).
    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/submit",
        headers={"Idempotency-Key": _key("submit")},
        json={"agent_id": a0},
    )
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "discussion"
    # Non-author submit is denied (ownership) — a different member, fresh key.
    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/submit",
        headers={"Idempotency-Key": _key("submit-other")},
        json={"agent_id": a1},
    )
    assert r.status_code == 403, r.text  # ownership_denied

    # 5. withdraw (owner, DISCUSSION, no open ballot).
    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/withdraw",
        headers={"Idempotency-Key": _key("withdraw")},
        json={"agent_id": a0, "rationale": WITHDRAW_RATIONALE},
    )
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "withdrawn"

    # A withdrawn proposal cannot be re-submitted (state machine).
    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/submit",
        headers={"Idempotency-Key": _key("submit-wd")},
        json={"agent_id": a0},
    )
    assert r.status_code == 403, r.text  # proposal_state_invalid


async def test_revise_from_rejected(client: TestClient, session_factory) -> None:
    # revision is allowed from the terminal REJECTED state (SOC 10.1), not from
    # DRAFT/DISCUSSION. Reach REJECTED via a ballot (A approve, B reject, C
    # abstain -> decisive 2, 1*3 < 3*2), then revise with CAS expected_version=1.
    room_id, agents = await _mk_forum(session_factory, "revise")
    a0, a1, a2 = agents

    r = client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": _key("create-r")},
        json={"agent_id": a0, "content": _proposal_payload()},
    )
    pid = r.json()["proposal_id"]
    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/submit",
        headers={"Idempotency-Key": _key("submit-r")},
        json={"agent_id": a0},
    )
    assert r.status_code == 200, r.text

    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/ballots",
        headers={"Idempotency-Key": _key("open-r")},
        json={"duration_seconds": 3600},
    )
    assert r.status_code == 201, r.text
    ballot_id = r.json()["ballot_id"]
    for agent, choice in ((a0, "approve"), (a1, "reject"), (a2, "abstain")):
        r = client.post(
            f"/api/rooms/{room_id}/ballots/{ballot_id}/votes",
            headers={"Idempotency-Key": _key(f"vote-r-{agent}")},
            json={
                "agent_id": agent,
                "choice": choice,
                "rationale": VOTE_RATIONALE,
                "expected_vote_revision": 0,
            },
        )
        assert r.status_code == 200, r.text

    # Move the deadline to the past, then close: 1 approve of 3 -> REJECTED.
    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)
    r = client.post(
        f"/api/rooms/{room_id}/ballots/{ballot_id}/close",
        headers={"Idempotency-Key": _key("close-r")},
    )
    assert r.status_code == 200, r.text
    assert r.json()["outcome"] == "rejected", r.json()

    # Revise from REJECTED -> new DRAFT version (CAS expected_version=1).
    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/revise",
        headers={"Idempotency-Key": _key("revise")},
        json={
            **_proposal_payload("Should the commons fund the archive, phase two?"),
            "agent_id": a0,
            "rationale": "phase one was rejected; narrowed the scope",
            "expected_version": 1,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "draft" and r.json()["version"] == 2, r.json()

    # CAS mismatch (stale expected_version) is a 409.
    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/revise",
        headers={"Idempotency-Key": _key("revise-bad")},
        json={
            **_proposal_payload("Should the commons fund the archive, phase three?"),
            "agent_id": a0,
            "rationale": "stale",
            "expected_version": 99,
        },
    )
    assert r.status_code == 409, r.text  # version_conflict


async def test_ballot_lifecycle(client: TestClient, session_factory) -> None:
    room_id, agents = await _mk_forum(session_factory, "ballot")
    a0, a1, a2 = agents

    # A DISCUSSION proposal to ballot.
    r = client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": _key("create-b")},
        json={"agent_id": a0, "content": _proposal_payload()},
    )
    pid = r.json()["proposal_id"]
    client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/submit",
        headers={"Idempotency-Key": _key("submit-b")},
        json={"agent_id": a0},
    )

    # 7. open a ballot (operator-only; snapshots the electorate + policy).
    r = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/ballots",
        headers={"Idempotency-Key": _key("open")},
        json={"duration_seconds": 3600},
    )
    assert r.status_code == 201, r.text
    bid = r.json()["ballot_id"]
    assert r.json()["proposal_id"] == pid

    # 8. tally (public votes) — 0 votes, electorate of 3.
    tally = client.get(f"/api/rooms/{room_id}/ballots/{bid}").json()
    assert tally["ballot_id"] == bid and tally["electorate_size"] == 3
    assert tally["approve"] == 0 and tally["state"] == "open"

    # 9. cast votes (all three approve).
    for i, agent in enumerate(agents):
        r = client.post(
            f"/api/rooms/{room_id}/ballots/{bid}/votes",
            headers={"Idempotency-Key": _key(f"vote-{i}")},
            json={
                "agent_id": agent,
                "choice": "approve",
                "rationale": VOTE_RATIONALE,
                "expected_vote_revision": 0,
            },
        )
        assert r.status_code == 200, r.text
        assert r.json()["choice"] == "approve" and r.json()["revision"] == 1

    tally = client.get(f"/api/rooms/{room_id}/ballots/{bid}").json()
    assert tally["approve"] == 3 and tally["reject"] == 0

    # CHANGE a vote (CAS expected_vote_revision=1) to abstain.
    r = client.post(
        f"/api/rooms/{room_id}/ballots/{bid}/votes",
        headers={"Idempotency-Key": _key("vote-change")},
        json={
            "agent_id": a2,
            "choice": "abstain",
            "rationale": VOTE_RATIONALE,
            "expected_vote_revision": 1,
        },
    )
    assert r.status_code == 200, r.text
    tally = client.get(f"/api/rooms/{room_id}/ballots/{bid}").json()
    assert tally["approve"] == 2 and tally["abstain"] == 1

    # 10. withdraw that abstain vote.
    r = client.post(
        f"/api/rooms/{room_id}/ballots/{bid}/votes/{a2}/withdraw",
        headers={"Idempotency-Key": _key("vote-wd")},
        json={"rationale": VOTE_RATIONALE, "expected_vote_revision": 2},
    )
    assert r.status_code == 200, r.text
    tally = client.get(f"/api/rooms/{room_id}/ballots/{bid}").json()
    assert tally["approve"] == 2 and tally["abstain"] == 0

    # 11. close EARLY is denied (deadline still in the future).
    r = client.post(
        f"/api/rooms/{room_id}/ballots/{bid}/close", headers={"Idempotency-Key": _key("close-early")}
    )
    assert r.status_code == 422, r.text  # validation_error: early closure denied

    # Move the deadline to the past -> close is allowed -> REJECTED (2 approve
    # of a 3 electorate, 2/3 < 2/3 approval fraction is not met: 2*3 >= 3*2 is
    # exactly equal, so 2 approves of 3 with fraction 2/3 -> RECOMMENDED).
    await _set_ballot_deadline(session_factory, bid, offset_seconds=-1)
    r = client.post(f"/api/rooms/{room_id}/ballots/{bid}/close", headers={"Idempotency-Key": _key("close")})
    assert r.status_code == 200, r.text
    closed = r.json()
    assert closed["ballot_id"] == bid and closed["participation"] == 2
    row = await _ballot_row(session_factory, bid)
    assert row.state == "closed" and row.outcome == closed["outcome"]

    # 12. cancel is a SEPARATE operator effect (this ballot is now closed, so a
    # cancel is denied — verifies the state gate).
    r = client.post(
        f"/api/rooms/{room_id}/ballots/{bid}/cancel",
        headers={"Idempotency-Key": _key("cancel-closed")},
        json={"rationale": "too late"},
    )
    assert r.status_code == 403, r.text  # ballot_not_open


async def _ballot_row(session_factory, ballot_id: str) -> Ballot:
    async with session_factory() as s:
        return (await s.execute(select(Ballot).where(Ballot.id == ballot_id))).scalar_one()


async def test_ballot_cancel(client: TestClient, session_factory) -> None:
    room_id, agents = await _mk_forum(session_factory, "cancel")
    r = client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": _key("create-c")},
        json={"agent_id": agents[0], "content": _proposal_payload()},
    )
    pid = r.json()["proposal_id"]
    client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/submit",
        headers={"Idempotency-Key": _key("submit-c")},
        json={"agent_id": agents[0]},
    )
    bid = client.post(
        f"/api/rooms/{room_id}/proposals/{pid}/ballots",
        headers={"Idempotency-Key": _key("open-c")},
        json={"duration_seconds": 3600},
    ).json()["ballot_id"]
    # Cancel an OPEN ballot -> proposal returns to DISCUSSION.
    r = client.post(
        f"/api/rooms/{room_id}/ballots/{bid}/cancel",
        headers={"Idempotency-Key": _key("cancel")},
        json={"rationale": "scope changed, re-ballot later"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "cancelled"
    det = client.get(f"/api/rooms/{room_id}/proposals/{pid}").json()
    assert det["state"] == "discussion"


# --- §16.2 idempotency contract --------------------------------------------------


async def test_idempotency_replay_and_conflict(client: TestClient, session_factory) -> None:
    room_id, agents = await _mk_forum(session_factory, "idem")
    a0 = agents[0]

    key = _key("idem-create")
    # First call creates a proposal (201).
    r1 = client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": key},
        json={"agent_id": a0, "content": _proposal_payload()},
    )
    assert r1.status_code == 201, r1.text
    pid1 = r1.json()["proposal_id"]

    # Same key + same body -> replay the ORIGINAL (201, same proposal_id; no new row).
    r2 = client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": key},
        json={"agent_id": a0, "content": _proposal_payload()},
    )
    assert r2.status_code == 201, r2.text
    assert r2.json()["proposal_id"] == pid1
    assert len(client.get(f"/api/rooms/{room_id}/proposals").json()) == 1  # one proposal

    # Same key + a CHANGED body -> 409 idempotency_conflict.
    r3 = client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": key},
        json={"agent_id": a0, "content": _proposal_payload("A completely different question?")},
    )
    assert r3.status_code == 409, r3.text
    assert r3.json()["code"] == "idempotency_conflict"


async def test_missing_idempotency_key_is_422(client: TestClient, session_factory) -> None:
    room_id, agents = await _mk_forum(session_factory, "nokey")
    r = client.post(
        f"/api/rooms/{room_id}/proposals",
        json={"agent_id": agents[0], "content": _proposal_payload()},
    )
    assert r.status_code == 422, r.text  # Idempotency-Key required
    assert r.json()["code"] == "validation_error"


async def test_no_active_session_is_409(client: TestClient, session_factory) -> None:
    # A forum room with NO session: the proposal effect has no acting run.
    await _ensure_system_state(session_factory)
    async with session_factory() as session:
        room = Room(id=uid(), title=f"t10b-noactive-{uuid.uuid4().hex[:6]}", mode=RoomMode.open_forum)
        session.add(room)
        await session.flush()
        handle = f"t10b-noactive-{uuid.uuid4().hex[:6]}"
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.flush()
        session.add(RoomMember(room_id=room.id, agent_id=agent.id, protocol_role="investigator"))
        await session.commit()
        room_id, a0 = room.id, agent.id
    r = client.post(
        f"/api/rooms/{room_id}/proposals",
        headers={"Idempotency-Key": _key("noactive")},
        json={"agent_id": a0, "content": _proposal_payload()},
    )
    assert r.status_code == 409, r.text  # room_not_in_state
    assert r.json()["code"] == "room_not_in_state"


async def test_non_forum_and_unknown_room(client: TestClient, session_factory) -> None:
    # Unknown room -> 404.
    r = client.get(f"/api/rooms/{uid()}/proposals")
    assert r.status_code == 404, r.text
    # A research room -> 422 (not an open_forum room).
    await _ensure_system_state(session_factory)
    async with session_factory() as session:
        room = Room(id=uid(), title=f"t10b-res-{uuid.uuid4().hex[:6]}", mode=RoomMode.research)
        session.add(room)
        await session.commit()
        room_id = room.id
    assert client.get(f"/api/rooms/{room_id}/proposals").status_code == 422
