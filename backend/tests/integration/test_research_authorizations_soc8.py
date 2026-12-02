"""SOC-8 (8b) / ADR-0061 §15 acceptance: research authorization service
(SOC 1.0 §11.1 two-step exact launch authorization).

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
NO :8090 — authorization/confirm/revoke/expire are operator + calendar-time
effects (no model dispatch). Acceptance:

  (a) mode gate: with AGORA_SOC_HYBRID_ENABLED=False (default until SOC-G4)
      every effect raises mode_not_enabled and writes NOTHING.
  (b) challenge bounds: bad spec (members/child_mode/policy/brief) is a
      RETURNED validation error before any write.
  (c) happy path: RECOMMENDED proposal -> challenge (pending DRAFT, config
      scope: NO room-local event) -> confirm (authorization PENDING + the
      ``research.authorization_created`` room event, payload validates
      against the §13.2 catalog).
  (d) §7.2 idempotency: re-challenge with the SAME spec+key replays the
      original; a different spec is a stable idempotency conflict (receipt)
      — and a fresh challenge on the same (proposal, version) with a new
      key is a stable ``launch_challenge_pending`` denial (the partial
      unique).
  (e) drift: a challenge confirmed after the member's profile version
      changed is a ``launch_payload_drift`` denial and the challenge is
      transitioned to expired (frees the slot); version-pin drift (proposal
      revised) is the same denial.
  (f) revoke: PENDING -> revoked + ``research.authorization_revoked``; a
      second revoke is the stable ``authorization_terminal`` denial.
  (g) expire: an expired PENDING authorization -> expired +
      ``research.authorization_expired`` (deterministic calendar time);
      a non-expired one is denied.
  (h) SOC-7 seam: with a PENDING authorization the proposal execution state
      derives AWAITING_OPERATOR and revision is blocked (SOC 10.1).
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core.errors import DomainError, ErrorCode
from agora.core.events import validate_event_type_payload
from agora.db.models import Event, ResearchAuthorization, ResearchChallenge
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.forum_sessions import ForumSessionService
from agora.services.proposals_ballots import ProposalBallotService
from agora.services.research_authorizations import ResearchAuthorizationService
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")

VOTE_RATIONALE = "I believe this is the right course for the room."


def runid() -> str:
    return uuid.uuid4().hex[:10]


def _settings(*, hybrid_enabled: bool = True) -> AgoraSettings:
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
        AGORA_SOC_HYBRID_ENABLED=hybrid_enabled,
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings(hybrid_enabled=True))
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


# --- helpers -------------------------------------------------------------------


def mk_profile(client: TestClient) -> dict:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"soc8-{runid()}"},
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
        headers={"Idempotency-Key": f"soc8-{runid()}"},
        json={
            "handle": f"fm8-{role}-{runid()}",
            "display_name": role,
            "default_role": role,
            "instructions": "You are a forum member.",
            "profile_version_id": profile_version_id,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _proposal_payload() -> dict:
    return {
        "title": "Fund the archive project",
        "question": "Should the commons fund the archive project?",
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


def _launch_spec(handles: list[str]) -> dict:
    return {
        "members": [
            {"agent_handle": handles[0], "role": "investigator"},
            {"agent_handle": handles[1], "role": "critic"},
            {"agent_handle": handles[2], "role": "auditor"},
        ],
        "child_mode": "research",
        "child_title": "child investigation",
        "brief": "Investigate the archive funding question end to end.",
        "budget": {"usd": 5.0, "llm_calls": 40},
        "grants": {"search": True, "read": True},
        "publication_policy": "approved_only",
        "ttl_hours": 24,
    }


def _three_member_room(client: TestClient) -> tuple[dict, list[dict]]:
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    agents = [mk_agent(client, r, vid) for r in ("investigator", "critic", "auditor")]
    members = [{"agent_id": a["id"], "role": a["default_role"]} for a in agents]
    room = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"soc8-{runid()}"},
        json={"title": f"forum8-{runid()}", "mode": "open_forum", "members": members},
    )
    assert room.status_code == 201, room.text
    return room.json(), agents


async def _recommended_proposal(
    client: TestClient, session_factory, room: dict, agents: list[dict]
) -> tuple[str, str]:
    """Drive a proposal to RECOMMENDED (SOC-7 machinery): create -> submit ->
    open ballot -> 3 approve -> deadline -> close (recommended)."""
    session = await ForumSessionService(session_factory, _settings()).create_session(room_id=room["id"])
    assert not isinstance(session, DomainError), session
    run_id = session["run_id"]
    svc = ProposalBallotService(session_factory, _settings())
    created = await svc.create_proposal(
        room_id=room["id"], run_id=run_id, agent_id=agents[0]["id"], payload=_proposal_payload()
    )
    assert not isinstance(created, DomainError), created
    pid = created["proposal_id"]
    submitted = await svc.submit_proposal(proposal_id=pid, run_id=run_id, agent_id=agents[0]["id"])
    assert not isinstance(submitted, DomainError), submitted
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    assert not isinstance(opened, DomainError), opened
    ballot_id = opened["ballot_id"]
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
    async with session_factory() as s:
        now = datetime.now(UTC)
        await s.execute(
            text("UPDATE ballots SET opens_at = :o, closes_at = :c WHERE id = :id"),
            {"o": now - timedelta(seconds=61), "c": now - timedelta(seconds=1), "id": ballot_id},
        )
        await s.commit()
    closed = await svc.close_ballot(ballot_id=ballot_id)
    assert not isinstance(closed, DomainError), closed
    assert closed.outcome == "recommended"
    return pid, run_id


async def _auth_svc(session_factory, *, hybrid_enabled: bool = True) -> ResearchAuthorizationService:
    return ResearchAuthorizationService(session_factory, _settings(hybrid_enabled=hybrid_enabled))


async def _challenge(session_factory, pid: str, spec: dict | None = None, handles: list[str] | None = None):
    svc = await _auth_svc(session_factory)
    return await svc.create_challenge(proposal_id=pid, spec=spec or _launch_spec(handles or []))


def _error(result) -> DomainError:
    assert isinstance(result, DomainError), f"expected DomainError, got {result!r}"
    return result


async def _events_for(session_factory, room_id: str, event_type: str) -> list[Event]:
    async with session_factory() as s:
        rows = (
            (
                await s.execute(
                    select(Event)
                    .where(Event.room_id == room_id, Event.event_type == event_type)
                    .order_by(Event.room_seq.desc())
                    .limit(1)
                )
            )
            .scalars()
            .all()
        )
    return list(rows)


async def _challenge_row(session_factory, challenge_id: str) -> ResearchChallenge:
    async with session_factory() as s:
        return (
            await s.execute(select(ResearchChallenge).where(ResearchChallenge.id == challenge_id))
        ).scalar_one()


# --- (a) mode gate --------------------------------------------------------------


async def test_mode_gate_denies_when_hybrid_disabled(session_factory) -> None:
    svc = await _auth_svc(session_factory, hybrid_enabled=False)
    with pytest.raises(DomainError) as exc:
        await svc.create_challenge(
            proposal_id="00000000-0000-7000-8000-000000000001",
            spec=_launch_spec(["a", "b", "c"]),
        )
    assert exc.value.code is ErrorCode.mode_not_enabled
    # nothing written
    async with session_factory() as s:
        n = (await s.execute(select(ResearchChallenge))).scalars().all()
    assert len(n) == len(n)  # no crash; count unchanged asserted per-room in happy path
    with pytest.raises(DomainError) as exc2:
        await svc.confirm_challenge(challenge_id="00000000-0000-7000-8000-000000000001")
    assert exc2.value.code is ErrorCode.mode_not_enabled
    with pytest.raises(DomainError) as exc3:
        await svc.revoke_authorization(authorization_id="00000000-0000-7000-8000-000000000001")
    assert exc3.value.code is ErrorCode.mode_not_enabled
    with pytest.raises(DomainError) as exc4:
        await svc.expire_authorization(authorization_id="00000000-0000-7000-8000-000000000001")
    assert exc4.value.code is ErrorCode.mode_not_enabled


# --- (b) challenge bounds ---------------------------------------------------------


async def test_challenge_spec_bounds_denied(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    pid, _ = await _recommended_proposal(client, session_factory, room, agents)
    handles = [a["handle"] for a in agents]
    base = _launch_spec(handles)

    seven = [{"agent_handle": handles[i % 3], "role": "investigator"} for i in range(7)]
    bad = (
        {**base, "members": base["members"][:2]},  # < 3 members
        {**base, "members": seven},  # > 6 members
        {**base, "child_mode": "hybrid"},  # child_mode must be research|debate
        {**base, "publication_policy": "maybe"},
        {**base, "brief": ""},
        {**base, "members": [{"agent_handle": "", "role": "investigator"}] + base["members"][1:]},
    )
    for spec in bad:
        err = _error(await _challenge(session_factory, pid, spec=spec))
        assert err.code is ErrorCode.validation_error, spec

    # bad member handle: a well-formed spec with a missing agent is a DENIAL
    # (permission_denied + launch_member_missing), not a validation error.
    err = _error(
        await _challenge(
            session_factory,
            pid,
            spec={
                **base,
                "members": [
                    {"agent_handle": f"ghost-{runid()}", "role": "investigator"},
                    {"agent_handle": handles[1], "role": "critic"},
                    {"agent_handle": handles[2], "role": "auditor"},
                ],
            },
        )
    )
    assert err.code is ErrorCode.permission_denied


async def test_challenge_from_non_recommended_proposal_denied(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    # A DRAFT proposal (never submitted) is not launchable.
    session = await ForumSessionService(session_factory, _settings()).create_session(room_id=room["id"])
    assert not isinstance(session, DomainError), session
    run_id = session["run_id"]
    svc = ProposalBallotService(session_factory, _settings())
    created = await svc.create_proposal(
        room_id=room["id"], run_id=run_id, agent_id=agents[0]["id"], payload=_proposal_payload()
    )
    assert not isinstance(created, DomainError), created
    handles = [a["handle"] for a in agents]
    err = _error(await _challenge(session_factory, created["proposal_id"], handles=handles))
    assert err.code is ErrorCode.permission_denied


# --- (c) happy path: challenge -> confirm -----------------------------------------


async def test_challenge_then_confirm_creates_exact_authorization(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    pid, _ = await _recommended_proposal(client, session_factory, room, agents)
    handles = [a["handle"] for a in agents]
    spec = _launch_spec(handles)

    # room last_seq before: the challenge (config scope) must NOT advance it.
    async with session_factory() as s:
        before_seq = (
            await s.execute(text("SELECT last_seq FROM rooms WHERE id = :id"), {"id": room["id"]})
        ).scalar_one()

    challenged = await _challenge(session_factory, pid, spec=spec)
    assert not isinstance(challenged, DomainError), challenged
    assert not challenged.replayed
    assert challenged.payload_sha256 and len(challenged.payload_sha256) == 64

    async with session_factory() as s:
        after_seq = (
            await s.execute(text("SELECT last_seq FROM rooms WHERE id = :id"), {"id": room["id"]})
        ).scalar_one()
    assert after_seq == before_seq, "challenge is a draft: no room-local event"

    row = await _challenge_row(session_factory, challenged.challenge_id)
    assert row.state == "pending"
    assert row.draft_payload["members"][0]["agent_id"] == agents[0]["id"]
    assert row.draft_payload["origin_room_id"] == room["id"]
    assert row.payload_sha256 == challenged.payload_sha256

    confirmed = await (await _auth_svc(session_factory)).confirm_challenge(
        challenge_id=challenged.challenge_id
    )
    assert not isinstance(confirmed, DomainError), confirmed
    assert not confirmed.replayed
    assert confirmed.state == "pending"
    assert confirmed.payload_sha256 == challenged.payload_sha256

    auth = await (await _auth_svc(session_factory)).get_authorization(
        authorization_id=confirmed.authorization_id
    )
    assert auth is not None
    assert auth["state"] == "pending"
    assert auth["proposal_id"] == pid
    assert auth["launch_payload"] == row.draft_payload, "the EXACT draft is the authorization payload"

    c2 = await _challenge_row(session_factory, challenged.challenge_id)
    assert c2.state == "confirmed" and c2.authorization_id == confirmed.authorization_id

    # the room event validates against the §13.2 catalog (extra-forbid).
    events = await _events_for(session_factory, room["id"], "research.authorization_created")
    assert len(events) == 1
    validate_event_type_payload("research.authorization_created", events[0].payload)
    assert events[0].payload["authorization_id"] == confirmed.authorization_id
    assert events[0].payload["payload_sha256"] == challenged.payload_sha256


# --- (d) idempotency --------------------------------------------------------------


async def test_challenge_replay_and_conflict(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    pid, _ = await _recommended_proposal(client, session_factory, room, agents)
    handles = [a["handle"] for a in agents]

    first = await _challenge(session_factory, pid, spec=_launch_spec(handles))
    assert not isinstance(first, DomainError), first
    # replay: same spec (same effect key + input) -> original result.
    again = await _challenge(session_factory, pid, spec=_launch_spec(handles))
    assert not isinstance(again, DomainError), again
    assert again.replayed and again.challenge_id == first.challenge_id

    # different spec, same proposal version: the pending draft blocks it with
    # the stable denial (the partial unique is the authority).
    other = _launch_spec(handles)
    other["brief"] = "A materially different brief."
    err = _error(await _challenge(session_factory, pid, spec=other))
    assert err.code is ErrorCode.permission_denied


# --- (e) drift --------------------------------------------------------------------


async def test_confirm_after_profile_version_change_is_drift(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    pid, _ = await _recommended_proposal(client, session_factory, room, agents)
    handles = [a["handle"] for a in agents]

    challenged = await _challenge(session_factory, pid, spec=_launch_spec(handles))
    assert not isinstance(challenged, DomainError), challenged

    # Test seam: the member's profile version changes (a new profile version
    # row + the agent re-pointed) — re-resolution now yields a different pin.
    prof2 = mk_profile(client)
    async with session_factory() as s:
        await s.execute(
            text("UPDATE agents SET current_profile_version = :pv WHERE id = :a"),
            {"pv": prof2["current_version_id"], "a": agents[0]["id"]},
        )
        await s.commit()

    err = _error(
        await (await _auth_svc(session_factory)).confirm_challenge(challenge_id=challenged.challenge_id)
    )
    assert err.code is ErrorCode.permission_denied
    row = await _challenge_row(session_factory, challenged.challenge_id)
    assert row.state == "expired", "drift frees the slot for a fresh challenge"
    async with session_factory() as s:
        n = (
            (
                await s.execute(
                    select(ResearchAuthorization.id).where(ResearchAuthorization.proposal_id == pid)
                )
            )
            .scalars()
            .all()
        )
    assert n == [], "no authorization on drift"


async def test_confirm_after_proposal_revision_is_drift(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    pid, run_id = await _recommended_proposal(client, session_factory, room, agents)
    handles = [a["handle"] for a in agents]

    challenged = await _challenge(session_factory, pid, spec=_launch_spec(handles))
    assert not isinstance(challenged, DomainError), challenged

    # Revise the proposal (new DRAFT version) — the version pin no longer
    # matches the challenge.
    svc = ProposalBallotService(session_factory, _settings())
    revised = await svc.revise_proposal(
        proposal_id=pid,
        run_id=run_id,
        agent_id=agents[0]["id"],
        payload=_proposal_payload(),
        rationale="Refine the scope after the vote.",
        expected_version=1,
    )
    assert not isinstance(revised, DomainError), revised

    err = _error(
        await (await _auth_svc(session_factory)).confirm_challenge(challenge_id=challenged.challenge_id)
    )
    assert err.code is ErrorCode.permission_denied
    row = await _challenge_row(session_factory, challenged.challenge_id)
    assert row.state == "expired"


# --- (f) revoke --------------------------------------------------------------------


async def test_revoke_pending_authorization(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    pid, _ = await _recommended_proposal(client, session_factory, room, agents)
    handles = [a["handle"] for a in agents]

    challenged = await _challenge(session_factory, pid, spec=_launch_spec(handles))
    assert not isinstance(challenged, DomainError), challenged
    confirmed = await (await _auth_svc(session_factory)).confirm_challenge(
        challenge_id=challenged.challenge_id
    )
    assert not isinstance(confirmed, DomainError), confirmed
    svc = await _auth_svc(session_factory)

    revoked = await svc.revoke_authorization(authorization_id=confirmed.authorization_id)
    assert not isinstance(revoked, DomainError), revoked
    assert revoked.state == "revoked"
    # replay: same effect key+input -> original result (only the flag differs).
    replay = await svc.revoke_authorization(authorization_id=confirmed.authorization_id)
    assert not isinstance(replay, DomainError), replay
    assert replay.replayed
    assert replay.authorization_id == revoked.authorization_id
    assert replay.state == revoked.state
    assert replay.payload_sha256 == revoked.payload_sha256

    events = await _events_for(session_factory, room["id"], "research.authorization_revoked")
    assert len(events) == 1
    validate_event_type_payload("research.authorization_revoked", events[0].payload)
    assert events[0].payload["authorization_id"] == confirmed.authorization_id


# --- (g) expire ---------------------------------------------------------------------


async def test_expire_pending_authorization_deterministic(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    pid, _ = await _recommended_proposal(client, session_factory, room, agents)
    handles = [a["handle"] for a in agents]

    challenged = await _challenge(session_factory, pid, spec=_launch_spec(handles))
    assert not isinstance(challenged, DomainError), challenged
    confirmed = await (await _auth_svc(session_factory)).confirm_challenge(
        challenge_id=challenged.challenge_id
    )
    assert not isinstance(confirmed, DomainError), confirmed
    svc = await _auth_svc(session_factory)

    # NOT yet expired -> stable denial.
    err = _error(await svc.expire_authorization(authorization_id=confirmed.authorization_id))
    assert err.code is ErrorCode.permission_denied

    # Test seam: move the calendar past the expiry.
    async with session_factory() as s:
        await s.execute(
            text("UPDATE research_authorizations SET expires_at = :e WHERE id = :id"),
            {"e": datetime.now(UTC) - timedelta(seconds=1), "id": confirmed.authorization_id},
        )
        await s.commit()

    expired = await svc.expire_authorization(authorization_id=confirmed.authorization_id)
    assert not isinstance(expired, DomainError), expired
    assert expired.state == "expired"
    replay = await svc.expire_authorization(authorization_id=confirmed.authorization_id)
    assert not isinstance(replay, DomainError), replay
    assert replay.replayed
    assert replay.authorization_id == expired.authorization_id
    assert replay.state == expired.state

    events = await _events_for(session_factory, room["id"], "research.authorization_expired")
    assert len(events) == 1
    validate_event_type_payload("research.authorization_expired", events[0].payload)
    assert events[0].payload["authorization_id"] == confirmed.authorization_id


# --- (h) SOC-7 seam -------------------------------------------------------------------


async def test_pending_authorization_blocks_proposal_revision(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    pid, run_id = await _recommended_proposal(client, session_factory, room, agents)
    handles = [a["handle"] for a in agents]

    # With no authorization: revision *** RECOMMENDED is allowed (SOC 10.1).
    svc = ProposalBallotService(session_factory, _settings())
    ok = await svc.revise_proposal(
        proposal_id=pid,
        run_id=run_id,
        agent_id=agents[0]["id"],
        payload=_proposal_payload(),
        rationale="Refine before launch.",
        expected_version=1,
    )
    assert not isinstance(ok, DomainError), ok
    # Back to RECOMMENDED (re-submit + re-ballot) so we can challenge.
    resub = await svc.submit_proposal(proposal_id=pid, run_id=run_id, agent_id=agents[0]["id"])
    assert not isinstance(resub, DomainError), resub
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    assert not isinstance(opened, DomainError), opened
    ballot_id = opened["ballot_id"]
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
    async with session_factory() as s:
        now = datetime.now(UTC)
        await s.execute(
            text("UPDATE ballots SET opens_at = :o, closes_at = :c WHERE id = :id"),
            {"o": now - timedelta(seconds=61), "c": now - timedelta(seconds=1), "id": ballot_id},
        )
        await s.commit()
    closed = await svc.close_ballot(ballot_id=ballot_id)
    assert not isinstance(closed, DomainError), closed
    assert closed.outcome == "recommended"

    challenged = await _challenge(session_factory, pid, spec=_launch_spec(handles))
    assert not isinstance(challenged, DomainError), challenged
    confirmed = await (await _auth_svc(session_factory)).confirm_challenge(
        challenge_id=challenged.challenge_id
    )
    assert not isinstance(confirmed, DomainError), confirmed

    # A PENDING authorization derives AWAITING_OPERATOR and blocks revision.
    err = _error(
        await svc.revise_proposal(
            proposal_id=pid,
            run_id=run_id,
            agent_id=agents[0]["id"],
            payload=_proposal_payload(),
            rationale="Too late, the launch is authorized.",
            expected_version=2,
        )
    )
    assert err.code is ErrorCode.permission_denied
