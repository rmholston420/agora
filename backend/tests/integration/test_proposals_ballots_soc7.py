"""SOC-7 / ADR-0061 §8 acceptance: proposals + ballots service (§10.1-10.4).

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
NO :8090 — the whole slice is mode-gated and model-free (closure "never
calls a model or launches research", §10.3). Acceptance:

  (a) mode gate: with AGORA_SOC_FORUM_ENABLED=False (default until SOC-G2)
      every effect raises mode_not_enabled and writes NOTHING.
  (b) §10.1 lifecycle: create (DRAFT, immutable SHA'd version) -> submit
      (DISCUSSION, owner only) -> withdraw (WITHDRAWN, owner, no open ballot);
      non-author agents are denied; submit from non-DRAFT is denied.
  (c) §10.1 revision: revise to a NEW DRAFT version from a terminal state
      (REJECTED) with expected-version CAS; wrong CAS version is a stable
      conflict.
  (d) §10.2 opening (operator only): freezes the electorate (enabled
      room members with the vote flag, version-pinned), snapshots exact
      policy, sets the proposal BALLOT_OPEN; infeasible quorum denied;
      second open on the same proposal denied (one open per proposal).
  (e) §10.2 voting: cast/CHANGE with expected-revision CAS, rationale
      bounds, electorate-only (non-member + disabled agent denied),
      window rechecked under the ballot lock, unique current vote +
      immutable history; withdrawal sets active=false (tally drops) and
      creates history.
  (f) §10.3 closure: early closure DENIED (cancel instead); at/after the
      deadline the exact-integer outcome is computed ONCE (recommended /
      rejected / expired), the immutable closure payload (counts,
      electorate size, policy fraction/hash, closure time, outcome) is
      snapshotted, the proposal lands terminal; the closed ballot cannot
      be re-closed (stable denial, no double write).
  (g) §10.2 operator cancel: ballot -> cancelled, votes remain history,
      proposal returns to DISCUSSION and a NEW ballot may be opened
      (distinct effect, not a replay conflict).
  (h) §7.2 idempotency: replaying a committed effect (same key+input)
      returns the original result without a second write.
  (i) §13.2 events + SOC-5 seam: each effect emits its typed room event
      (payloads validate against the §7.5 catalog, extra-forbid) and a
      deduped ``forum.attention.derive`` outbox intent (passive for
      votes/proposals — never an inference wake).
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from agora.core.errors import DomainError, ErrorCode
from agora.core.events import validate_event_type_payload
from agora.db.models import (
    Agent,
    Ballot,
    BallotElectorate,
    BallotVote,
    BallotVoteHistory,
    Event,
    Outbox,
    Proposal,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.runtime.social_scheduler import OUTBOX_ATTENTION_DERIVE_KIND
from agora.services.forum_sessions import ForumSessionService
from agora.services.proposals_ballots import ProposalBallotService
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")

VOTE_RATIONALE = "I believe this is the right course for the room."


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
        headers={"Idempotency-Key": f"soc7-{runid()}"},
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
        headers={"Idempotency-Key": f"soc7-{runid()}"},
        json={
            "handle": f"fm7-{role}-{runid()}",
            "display_name": role,
            "default_role": role,
            "instructions": "You are a forum member.",
            "profile_version_id": profile_version_id,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _proposal_payload(*, question: str = "Should the commons fund the archive project?") -> dict:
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


async def _svc(session_factory, *, forum_enabled: bool = True) -> ProposalBallotService:
    return ProposalBallotService(session_factory, _settings(forum_enabled=forum_enabled))


def _three_member_room(client: TestClient) -> tuple[dict, list[dict]]:
    """A 3-member open_forum room (all with default permissions: PROPOSE+VOTE)."""
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    agents = [mk_agent(client, r, vid) for r in ("investigator", "critic", "auditor")]
    members = [{"agent_id": a["id"], "role": a["default_role"]} for a in agents]
    room = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"soc7-{runid()}"},
        json={"title": f"forum7-{runid()}", "mode": "open_forum", "members": members},
    )
    assert room.status_code == 201, room.text
    return room.json(), agents


async def _create_forum_session(session_factory, room_id: str) -> str:
    svc = ForumSessionService(session_factory, _settings(forum_enabled=True))
    result = await svc.create_session(room_id=room_id)
    assert not isinstance(result, DomainError), f"create_session failed: {result}"
    return result["run_id"]


async def _create_and_submit(session_factory, *, room: dict, run_id: str, author: str) -> str:
    svc = await _svc(session_factory)
    created = await svc.create_proposal(
        room_id=room["id"], run_id=run_id, agent_id=author, payload=_proposal_payload()
    )
    assert not isinstance(created, DomainError), f"create failed: {created}"
    submitted = await svc.submit_proposal(proposal_id=created["proposal_id"], run_id=run_id, agent_id=author)
    assert not isinstance(submitted, DomainError), f"submit failed: {submitted}"
    return created["proposal_id"]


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


async def _ballot_row(session_factory, ballot_id: str) -> Ballot:
    async with session_factory() as s:
        return (await s.execute(select(Ballot).where(Ballot.id == ballot_id))).scalar_one()


async def _proposal_row(session_factory, proposal_id: str) -> Proposal:
    async with session_factory() as s:
        return (await s.execute(select(Proposal).where(Proposal.id == proposal_id))).scalar_one()


async def _electorate_count(session_factory, ballot_id: str) -> int:
    async with session_factory() as s:
        return (
            await s.execute(
                select(func.count())
                .select_from(BallotElectorate)
                .where(BallotElectorate.ballot_id == ballot_id)
            )
        ).scalar_one()


async def _attention_intents(session_factory) -> list[str]:
    """Dedup keys of the most recent attention-derive outbox intents."""
    async with session_factory() as s:
        rows = (
            (
                await s.execute(
                    select(Outbox)
                    .where(Outbox.kind == OUTBOX_ATTENTION_DERIVE_KIND)
                    .order_by(Outbox.created_at)
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        return [r.deduplication_key for r in rows]


async def _error(result) -> DomainError:
    assert isinstance(result, DomainError), f"expected DomainError, got {result!r}"
    return result


# --- (a) mode gate ------------------------------------------------------------


async def test_mode_gate_off_writes_nothing(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory, forum_enabled=False)
    with pytest.raises(DomainError) as exc:
        await svc.create_proposal(
            room_id=room["id"], run_id=run_id, agent_id=agents[0]["id"], payload=_proposal_payload()
        )
    assert exc.value.code is ErrorCode.mode_not_enabled
    # the gate fires before any DB lookup (fake ids, no room/proposal involved)
    with pytest.raises(DomainError) as exc2:
        await svc.open_ballot(proposal_id="0" * 8 + "1" * 8, run_id=run_id)
    assert exc2.value.code is ErrorCode.mode_not_enabled
    with pytest.raises(DomainError) as exc3:
        await svc.close_ballot(ballot_id="0" * 8 + "1" * 8)
    assert exc3.value.code is ErrorCode.mode_not_enabled
    with pytest.raises(DomainError) as exc4:
        await svc.cancel_ballot(ballot_id="0" * 8 + "1" * 8, rationale="x")
    assert exc4.value.code is ErrorCode.mode_not_enabled
    async with session_factory() as s:
        count = (
            await s.execute(select(func.count()).select_from(Proposal).where(Proposal.room_id == room["id"]))
        ).scalar_one()
    assert count == 0


# --- (b) §10.1 lifecycle: create / submit / withdraw --------------------------


async def test_create_submit_withdraw_lifecycle(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    author, other = agents[0], agents[1]
    svc = await _svc(session_factory)

    created = await svc.create_proposal(
        room_id=room["id"], run_id=run_id, agent_id=author["id"], payload=_proposal_payload()
    )
    assert not isinstance(created, DomainError), created
    pid = created["proposal_id"]
    assert created["state"] == "draft" and created["version"] == 1
    assert len(created["content_sha256"]) == 64

    # non-author cannot submit (ownership is a state-dependent commit check)
    err = await _error(await svc.submit_proposal(proposal_id=pid, run_id=run_id, agent_id=other["id"]))
    assert err.code is ErrorCode.ownership_denied

    submitted = await svc.submit_proposal(proposal_id=pid, run_id=run_id, agent_id=author["id"])
    assert not isinstance(submitted, DomainError), submitted
    assert submitted["state"] == "discussion"

    # submit from non-DRAFT is a stable state denial
    err = await _error(await svc.submit_proposal(proposal_id=pid, run_id=run_id, agent_id=author["id"]))
    assert err.code is ErrorCode.permission_denied

    withdrawn = await svc.withdraw_proposal(
        proposal_id=pid, run_id=run_id, agent_id=author["id"], rationale="superseded by a better plan"
    )
    assert not isinstance(withdrawn, DomainError), withdrawn
    assert withdrawn["state"] == "withdrawn"
    row = await _proposal_row(session_factory, pid)
    assert row.lifecycle_state == "withdrawn"


async def test_create_proposal_payload_denials(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)

    bad = _proposal_payload()
    bad["title"] = ""  # below the title lower bound
    err = await _error(
        await svc.create_proposal(room_id=room["id"], run_id=run_id, agent_id=agents[0]["id"], payload=bad)
    )
    assert err.code is ErrorCode.permission_denied  # payload field out of bounds

    bad2 = _proposal_payload()
    bad2["requested_mode"] = "everything"
    err2 = await _error(
        await svc.create_proposal(room_id=room["id"], run_id=run_id, agent_id=agents[0]["id"], payload=bad2)
    )
    assert err2.code is ErrorCode.permission_denied


# --- (c) §10.1 revision (terminal state -> new DRAFT version) ------------------


async def test_revise_from_rejected_new_draft_version(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    author = agents[0]["id"]
    svc = await _svc(session_factory)

    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=author)
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    assert not isinstance(opened, DomainError), opened
    ballot_id = opened["ballot_id"]

    # A approves, B rejects, C abstains -> decisive 2, 1*3=3 < 3*2=6 -> REJECTED
    a = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=agents[0]["id"],
        choice="approve",
        rationale=VOTE_RATIONALE,
        expected_vote_revision=0,
    )
    b = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=agents[1]["id"],
        choice="reject",
        rationale=VOTE_RATIONALE,
        expected_vote_revision=0,
    )
    c = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=agents[2]["id"],
        choice="abstain",
        rationale=VOTE_RATIONALE,
        expected_vote_revision=0,
    )
    assert not isinstance(a, DomainError) and not isinstance(b, DomainError)
    assert not isinstance(c, DomainError)

    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)
    closed = await svc.close_ballot(ballot_id=ballot_id)
    assert not isinstance(closed, DomainError), closed
    assert closed.outcome == "rejected"
    assert (closed.participation, closed.decisive, closed.electorate_size) == (3, 2, 3)

    # revision from REJECTED is allowed (no launch authorization in SOC-7)
    revised = await svc.revise_proposal(
        proposal_id=pid,
        run_id=run_id,
        agent_id=author,
        payload=_proposal_payload(question="Should the commons fund the archive project, phase two?"),
        rationale="phase one was rejected; this narrows the scope",
        expected_version=1,
    )
    assert not isinstance(revised, DomainError), revised
    assert revised["version"] == 2 and revised["state"] == "draft"
    row = await _proposal_row(session_factory, pid)
    assert row.current_version == 2 and row.lifecycle_state == "draft"

    # wrong expected version is a stable CAS conflict
    err = await _error(
        await svc.revise_proposal(
            proposal_id=pid,
            run_id=run_id,
            agent_id=author,
            payload=_proposal_payload(),
            rationale="another revision attempt",
            expected_version=1,
        )
    )
    assert err.code is ErrorCode.version_conflict


# --- (d) §10.2 opening (operator only) ----------------------------------------


async def test_open_ballot_freezes_electorate_and_policy(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=agents[0]["id"])

    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    assert not isinstance(opened, DomainError), opened
    ballot_id = opened["ballot_id"]
    assert opened["proposal_version"] == 1
    row = await _ballot_row(session_factory, ballot_id)
    assert row.state == "open"
    snapshot = row.policy_snapshot
    assert snapshot["policy"]["ballot_min_participation"] == 3
    assert snapshot["policy"]["ballot_approval_fraction"] == [2, 3]
    assert row.closes_at > row.opens_at  # default 86400s window

    assert await _electorate_count(session_factory, ballot_id) == 3

    # second open on the same proposal denied (one open ballot per proposal)
    err = await _error(await svc.open_ballot(proposal_id=pid, run_id=run_id))
    assert err.code is ErrorCode.permission_denied
    p = await _proposal_row(session_factory, pid)
    assert p.lifecycle_state == "ballot_open" and p.active_ballot_id == ballot_id


async def test_open_ballot_infeasible_quorum_denied(client, session_factory) -> None:
    """Default policy needs min_participation=3: an electorate smaller than
    the quorum cannot open (a disabled member is not eligible, §14.2 needs
    3-6 members so the shortfall comes from a disabled member, not headcount)."""
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=agents[0]["id"])
    # disable one member -> eligible electorate = 2 < min_participation 3
    async with session_factory() as s:
        await s.execute(text("UPDATE agents SET enabled = false WHERE id = :id"), {"id": agents[2]["id"]})
        await s.commit()
    err = await _error(await svc.open_ballot(proposal_id=pid, run_id=run_id))
    assert err.code is ErrorCode.permission_denied


# --- (e) §10.2 voting ----------------------------------------------------------


async def test_vote_cast_change_withdraw_protocol(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=agents[0]["id"])
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]
    a, b, c = agents[0]["id"], agents[1]["id"], agents[2]["id"]

    # cast approve (revision 1)
    r1 = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=a,
        choice="approve",
        rationale=VOTE_RATIONALE,
        expected_vote_revision=0,
    )
    assert not isinstance(r1, DomainError) and r1["revision"] == 1

    # wrong expected revision -> stable CAS conflict (not a silent override)
    err = await _error(
        await svc.cast_ballot(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=a,
            choice="reject",
            rationale=VOTE_RATIONALE,
            expected_vote_revision=0,
        )
    )
    assert err.code is ErrorCode.version_conflict

    # change to reject (revision 2) with history
    r2 = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=a,
        choice="reject",
        rationale="On reflection the scope is too broad.",
        expected_vote_revision=1,
    )
    assert not isinstance(r2, DomainError) and r2["revision"] == 2
    async with session_factory() as s:
        hist = list(
            (
                await s.execute(
                    select(BallotVoteHistory)
                    .where(BallotVoteHistory.ballot_id == ballot_id, BallotVoteHistory.agent_id == a)
                    .order_by(BallotVoteHistory.revision)
                )
            )
            .scalars()
            .all()
        )
    assert [(h.revision, h.choice, h.last_effect) for h in hist] == [
        (1, "approve", "cast"),
        (2, "reject", "change"),
    ]

    # rationale below the 10-char bound is denied
    err = await _error(
        await svc.cast_ballot(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=b,
            choice="approve",
            rationale="short",
            expected_vote_revision=0,
        )
    )
    assert err.code is ErrorCode.permission_denied

    # b votes approve; withdraw sets active=false (tally drops, b gone)
    r3 = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=b,
        choice="approve",
        rationale=VOTE_RATIONALE,
        expected_vote_revision=0,
    )
    assert not isinstance(r3, DomainError)
    view = await svc.get_ballot_state(ballot_id=ballot_id)
    assert not isinstance(view, DomainError)
    assert (view.approve, view.reject, view.abstain) == (1, 1, 0)

    w = await svc.withdraw_ballot_vote(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=b,
        rationale="I need more evidence before deciding.",
        expected_vote_revision=1,
    )
    assert not isinstance(w, DomainError) and w["revision"] == 2
    view = await svc.get_ballot_state(ballot_id=ballot_id)
    assert not isinstance(view, DomainError)
    assert (view.approve, view.reject, view.abstain) == (0, 1, 0)  # b no longer counts

    # withdrawal without a current vote is denied (c has never voted)
    err = await _error(
        await svc.withdraw_ballot_vote(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=c,
            rationale="I never voted on this at all.",
            expected_vote_revision=0,
        )
    )
    assert err.code is ErrorCode.permission_denied

    # non-electorate agent (not a room member) is denied
    async with session_factory() as s:
        row = (await s.execute(select(Agent).order_by(Agent.created_at).limit(1))).scalars().first()
    outsider = mk_agent(client, "critic", row.current_profile_version)
    err = await _error(
        await svc.cast_ballot(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=outsider["id"],
            choice="approve",
            rationale=VOTE_RATIONALE,
            expected_vote_revision=0,
        )
    )
    assert err.code is ErrorCode.permission_denied


async def test_vote_window_enforced_under_lock(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=agents[0]["id"])
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]

    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)  # window past
    err = await _error(
        await svc.cast_ballot(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=agents[0]["id"],
            choice="approve",
            rationale=VOTE_RATIONALE,
            expected_vote_revision=0,
        )
    )
    assert err.code is ErrorCode.permission_denied  # window closed (no grace period)


async def test_disabled_agent_cannot_vote(client, session_factory) -> None:
    """SOC 10.2: disabling prevents NEW votes immediately (existing remain)."""
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=agents[0]["id"])
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]

    async with session_factory() as s:
        await s.execute(text("UPDATE agents SET enabled = false WHERE id = :id"), {"id": agents[1]["id"]})
        await s.commit()
    err = await _error(
        await svc.cast_ballot(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=agents[1]["id"],
            choice="approve",
            rationale=VOTE_RATIONALE,
            expected_vote_revision=0,
        )
    )
    assert err.code is ErrorCode.permission_denied
    # the enabled agents can still vote
    r = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=agents[0]["id"],
        choice="approve",
        rationale=VOTE_RATIONALE,
        expected_vote_revision=0,
    )
    assert not isinstance(r, DomainError)


# --- (f) §10.3 closure ---------------------------------------------------------


async def test_close_recommended_exact_integer_math(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=agents[0]["id"])
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]

    # 3 approve, 0 reject: participation 3 >= 3, 3*3 >= 3*2 -> RECOMMENDED
    for i in range(3):
        r = await svc.cast_ballot(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=agents[i]["id"],
            choice="approve",
            rationale=VOTE_RATIONALE,
            expected_vote_revision=0,
        )
        assert not isinstance(r, DomainError), r

    # EARLY closure is denied (deadline still in the future)
    err = await _error(await svc.close_ballot(ballot_id=ballot_id))
    assert err.code is ErrorCode.validation_error

    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)
    closed = await svc.close_ballot(ballot_id=ballot_id)
    assert not isinstance(closed, DomainError), closed
    assert closed.outcome == "recommended" and closed.approved
    row = await _ballot_row(session_factory, ballot_id)
    assert row.state == "closed" and row.outcome == "recommended"
    counts = row.closure_counts
    assert counts["approve"] == 3 and counts["reject"] == 0 and counts["abstain"] == 0
    assert counts["participation"] == 3 and counts["decisive"] == 3
    assert counts["electorate_size"] == 3 and counts["min_participation"] == 3
    assert counts["approval_fraction"] == [2, 3]
    assert len(counts["policy_hash"]) == 64
    assert counts["proposal_version"] == 1
    assert counts["closure_time"]
    p = await _proposal_row(session_factory, pid)
    assert p.lifecycle_state == "recommended"
    assert p.last_completed_ballot_id == ballot_id and p.active_ballot_id is None

    # re-closing the SAME ballot is an idempotent replay (§7.2): the original
    # result is returned with no second write
    replay = await svc.close_ballot(ballot_id=ballot_id)
    assert not isinstance(replay, DomainError), replay
    assert replay == closed
    row2 = await _ballot_row(session_factory, ballot_id)
    assert row2.version == row.version


async def test_close_expired_without_quorum(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=agents[0]["id"])
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]

    # one abstain: participation 1 < 3 -> EXPIRED (quorum unmet)
    r = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=agents[0]["id"],
        choice="abstain",
        rationale=VOTE_RATIONALE,
        expected_vote_revision=0,
    )
    assert not isinstance(r, DomainError), r
    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)
    closed = await svc.close_ballot(ballot_id=ballot_id)
    assert not isinstance(closed, DomainError), closed
    assert closed.outcome == "expired" and not closed.approved
    p = await _proposal_row(session_factory, pid)
    assert p.lifecycle_state == "expired"


async def test_close_rejected_at_exact_threshold(client, session_factory) -> None:
    """1 approve / 2 reject: decisive 3, 1*3=3 < 3*2=6 -> REJECTED (exact
    integer boundary: 2/3 of 3 decisive needs 2 approves, one is below)."""
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=agents[0]["id"])
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]
    for i, choice in enumerate(["approve", "reject", "reject"]):
        r = await svc.cast_ballot(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=agents[i]["id"],
            choice=choice,
            rationale=VOTE_RATIONALE,
            expected_vote_revision=0,
        )
        assert not isinstance(r, DomainError), r
    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)
    closed = await svc.close_ballot(ballot_id=ballot_id)
    assert not isinstance(closed, DomainError), closed
    assert closed.outcome == "rejected"


# --- (g) §10.2 operator cancel --------------------------------------------------


async def test_cancel_ballot_returns_proposal_to_discussion(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=agents[0]["id"])
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]
    r = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=agents[0]["id"],
        choice="approve",
        rationale=VOTE_RATIONALE,
        expected_vote_revision=0,
    )
    assert not isinstance(r, DomainError)

    cancelled = await svc.cancel_ballot(ballot_id=ballot_id, rationale="scope needs rework")
    assert not isinstance(cancelled, DomainError), cancelled
    row = await _ballot_row(session_factory, ballot_id)
    assert row.state == "cancelled"
    p = await _proposal_row(session_factory, pid)
    assert p.lifecycle_state == "discussion" and p.active_ballot_id is None
    # existing votes remain history
    async with session_factory() as s:
        n = (
            await s.execute(
                select(func.count()).select_from(BallotVote).where(BallotVote.ballot_id == ballot_id)
            )
        ).scalar_one()
    assert n == 1

    # a NEW ballot can be opened (a distinct effect, not a replay conflict)
    reopened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    assert not isinstance(reopened, DomainError), reopened
    assert reopened["ballot_id"] != ballot_id

    # re-cancelling the SAME ballot with the SAME input is an idempotent
    # replay (§7.2, one-shot terminal effect): the original committed result
    # is returned with no second write (a *changed* rationale would 409)
    replayed = await svc.cancel_ballot(ballot_id=ballot_id, rationale="scope needs rework")
    assert not isinstance(replayed, DomainError), replayed
    assert replayed == cancelled
    row3 = await _ballot_row(session_factory, ballot_id)
    assert row3.state == "cancelled" and row3.version == row.version


# --- (h) §7.2 idempotency --------------------------------------------------------


async def test_vote_replay_is_idempotent(client, session_factory) -> None:
    """Replaying the SAME effect (same key + input) returns the original
    result without a second write."""
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=agents[0]["id"])
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]

    first = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=agents[0]["id"],
        choice="approve",
        rationale=VOTE_RATIONALE,
        expected_vote_revision=0,
    )
    assert not isinstance(first, DomainError)
    replay = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=agents[0]["id"],
        choice="approve",
        rationale=VOTE_RATIONALE,
        expected_vote_revision=0,
    )
    # replay returns the ORIGINAL result (same revision 1), not a conflict
    assert not isinstance(replay, DomainError)
    assert replay == first
    async with session_factory() as s:
        n = (
            await s.execute(
                select(func.count())
                .select_from(BallotVoteHistory)
                .where(
                    BallotVoteHistory.ballot_id == ballot_id,
                    BallotVoteHistory.agent_id == agents[0]["id"],
                )
            )
        ).scalar_one()
    assert n == 1  # one history row: the replay wrote nothing


# --- (i) §13.2 events + SOC-5 attention seam -------------------------------------


async def test_effects_emit_typed_events_and_attention_intents(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    run_id = await _create_forum_session(session_factory, room["id"])
    svc = await _svc(session_factory)

    created = await svc.create_proposal(
        room_id=room["id"], run_id=run_id, agent_id=agents[0]["id"], payload=_proposal_payload()
    )
    assert not isinstance(created, DomainError)
    pid = created["proposal_id"]
    await svc.submit_proposal(proposal_id=pid, run_id=run_id, agent_id=agents[0]["id"])
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]
    for i in range(3):
        await svc.cast_ballot(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=agents[i]["id"],
            choice="approve",
            rationale=VOTE_RATIONALE,
            expected_vote_revision=0,
        )
    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)
    await svc.close_ballot(ballot_id=ballot_id)

    # every event payload validates against the §7.5 catalog (extra-forbid)
    async with session_factory() as s:
        rows = (
            (
                await s.execute(
                    select(Event)
                    .where(
                        Event.room_id == room["id"],
                        Event.event_type.in_(
                            [
                                "proposal.created",
                                "proposal.submitted",
                                "ballot.opened",
                                "ballot.vote_recorded",
                                "ballot.closed",
                            ]
                        ),
                    )
                    .order_by(Event.room_seq)
                )
            )
            .scalars()
            .all()
        )
    assert [r.event_type for r in rows] == [
        "proposal.created",
        "proposal.submitted",
        "ballot.opened",
        "ballot.vote_recorded",
        "ballot.vote_recorded",
        "ballot.vote_recorded",
        "ballot.closed",
    ]
    for r in rows:
        model = validate_event_type_payload(r.event_type, r.payload)
        assert model is not None
    assert rows[0].payload["proposal_id"] == pid
    assert rows[0].payload["content_sha256"] == created["content_sha256"]
    assert rows[2].payload["ballot_id"] == ballot_id
    assert rows[-1].payload["outcome"] == "recommended"

    # the SOC-5 attention seam: each agent-facing effect enqueued a deduped
    # forum.attention.derive outbox intent (passive for votes/proposals).
    intents = await _attention_intents(session_factory)
    assert len(intents) >= 4  # created + submitted + opened + closed (at least)
    assert len(set(intents)) == len(intents)  # deduped, no duplicates
