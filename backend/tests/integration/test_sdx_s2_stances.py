"""SDX Phase S2 integration: stances + sealed ballots (commit–reveal) + the
lineage quorum guard.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

The pure-logic core is covered by tests/unit/test_sdx_s2_stances.py. This file
exercises the DB-wired seams the unit tests cannot:
  * T2.2 — ``open_ballot`` creates the sealed phase inside the SAME mutation
           (DB row + ``ballot.sealed_phase_opened`` secondary event).
  * T-SDX-13 — a stance declared in the sealed phase is stored
           visibility=sealed + ballot-linked, and is invisible to every OTHER
           agent via ``list_stances`` while visible to its author + the operator.
  * §6.3 gate — ``cast_ballot`` during the SEALED window is DENIED
           (``sdx_sealed_voting_blocked``).
  * T-SDX-14 — ``close_ballot`` auto-reveals all sealed stances (idempotent
           flip) and emits exactly one ``ballot.stances_revealed`` event.
  * T-SDX-09 — the lineage quorum guard: a single-family electorate closes
           ``no_decision_lineage`` when ``min_distinct_families`` is set.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.db.models import Activation, Ballot, Event, Room, SdxBallotSealedPhase, SdxStance
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.forum_sessions import ForumSessionService
from agora.services.proposals_ballots import ProposalBallotService
from agora.services.stances import StanceService
from agora.settings import AgoraSettings

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def runid() -> str:
    return uuid.uuid4().hex[:10]


def _settings(*, sdx: bool) -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,  # type: ignore[call-overload]
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
        AGORA_SOC_FORUM_ENABLED=True,
        AGORA_FEATURE_SOCIAL_DYNAMICS=sdx,
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings(sdx=True))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings(sdx=True))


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


@dataclass
class _StanceAction:
    """Minimal action object shaped like core.forum_actions.DeclareStance."""

    type: str = "declare_stance"
    target_kind: str = "proposal_version"
    target_id: str = ""
    position: str = "support"
    confidence: float = 0.6
    rationale: str = "because the evidence supports it"
    evidence_refs: list[str] = field(default_factory=list)
    role_context: str = "organic"


def mk_profile(client: TestClient) -> dict:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"sdxs2-{runid()}"},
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


def set_lineage(client: TestClient, profile_id: str, family: str) -> None:
    r = client.put(
        f"/api/model-profiles/{profile_id}/lineage",
        headers={"Idempotency-Key": f"sdxs2-{runid()}"},
        json={"family": family, "weights_id": f"sha256:{runid()}", "quant": "Q4_K_M", "runtime": "llama.cpp"},
    )
    assert r.status_code == 201, r.text


def mk_agent(client: TestClient, role: str, profile_version_id: str) -> dict:
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": f"sdxs2-{runid()}"},
        json={
            "handle": f"sd-{role}-{runid()}",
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


def _create_room(client: TestClient, members: list[dict]) -> dict:
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"sdxs2-{runid()}"},
        json={"title": f"sdxs2-{runid()}", "mode": "open_forum", "members": members},
    )
    assert r.status_code in (200, 201), r.text
    return r.json()


def _proposal_payload() -> dict:
    return {
        "title": "Fund the archive project",
        "question": "Should the commons fund the archive project?",
        "motivation": "The community has asked for this repeatedly across three threads.",
        "expected_value": "A maintained public archive with citations.",
        "scope": "One investigation, one synthesis, published to the room library.",
        "suggested_method": "Independent investigation followed by cross-examination.",
        "requested_outcome": "A published synthesis with a claim-evidence table.",
        "known_objections": ["May duplicate the existing wiki."],
        "evidence_refs": [],
        "suggested_agent_handles": [],
        "requested_mode": "research",
    }


async def _svc(session_factory) -> ProposalBallotService:
    return ProposalBallotService(session_factory, _settings(sdx=True))


async def _create_forum_session(session_factory, room_id: str) -> str:
    svc = ForumSessionService(session_factory, _settings(sdx=True))
    result = await svc.create_session(room_id=room_id)
    assert isinstance(result, dict), result
    return str(result["run_id"])


async def _create_and_submit(session_factory, *, room: dict, run_id: str, author: str) -> str:
    svc = await _svc(session_factory)
    created = await svc.create_proposal(
        room_id=room["id"], run_id=run_id, agent_id=author, payload=_proposal_payload()
    )
    assert not isinstance(created, Exception), created
    pid = created["proposal_id"]
    submitted = await svc.submit_proposal(proposal_id=pid, run_id=run_id, agent_id=author)
    assert not isinstance(submitted, Exception), submitted
    return pid


def _req(app):
    """Duck-typed FastAPI ``Request`` (list_stances reads ``request.app``)."""

    class _R:
        pass

    r = _R()
    r.app = app
    return r


async def _seed_activation(session_factory, room_id: str, agent_id: str, run_id: str) -> str:
    """A real activation row (mutations.py validates ``activation_id`` against
    the activations table + room control epoch; a fabricated id 404s)."""
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        activation = Activation(
            id=uuid.uuid4().hex,
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=1,
            state="queued",
        )
        session.add(activation)
        await session.commit()
        return activation.id


def _patch_policy_snapshot(svc: ProposalBallotService, **sdx_fields) -> None:
    """Test seam: inject SDX ballot-policy fields into the frozen snapshot.

    Production reads ``soc.default_policy()`` (all SDX fields default off).
    This wraps the real method and merges the given fields, so the sealed
    phase / lineage guard engage exactly as an operator-approved policy would.
    """
    original = svc._policy_snapshot

    async def wrapped(session, room):
        snap = await original(session, room)
        snap["policy"] = {**snap.get("policy", {}), **sdx_fields}
        return snap

    svc._policy_snapshot = wrapped  # type: ignore[method-assign]


async def _set_sealed_closes(session_factory, ballot_id: str, offset_seconds: float) -> None:
    """Test seam: move the sealed window relative to now (DB time authoritative)."""
    now = datetime.now(UTC)
    async with session_factory() as s:
        await s.execute(
            text("UPDATE sdx_ballot_sealed_phases SET sealed_closes_at = :c WHERE ballot_id = :id"),
            {"c": now + timedelta(seconds=offset_seconds), "id": ballot_id},
        )
        await s.commit()


async def _set_ballot_deadline(session_factory, ballot_id: str, offset_seconds: float) -> None:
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


async def _event_count(session_factory, room_id: str, event_type: str) -> int:
    async with session_factory() as s:
        return (
            await s.execute(
                select(text("count(*)"))
                .select_from(Event)
                .where(Event.room_id == room_id, Event.event_type == event_type)
            )
        ).scalar_one()


async def _sealed_phase(session_factory, ballot_id: str) -> SdxBallotSealedPhase:
    async with session_factory() as s:
        return (
            await s.execute(select(SdxBallotSealedPhase).where(SdxBallotSealedPhase.ballot_id == ballot_id))
        ).scalar_one()


async def _ballot_row(session_factory, ballot_id: str) -> Ballot:
    async with session_factory() as s:
        return (await s.execute(select(Ballot).where(Ballot.id == ballot_id))).scalar_one()


# --- T2.2 + T-SDX-13: sealed phase creation + visibility ----------------------


async def test_t2_2_sealed_phase_created_and_t13_visibility(client: TestClient, session_factory) -> None:
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    agents = [
        mk_agent(client, "investigator", vid),
        mk_agent(client, "critic", vid),
        mk_agent(client, "auditor", vid),
    ]
    room = _create_room(client, _members(agents, ["investigator", "critic", "auditor"]))
    room_id = room["id"]
    run_id = await _create_forum_session(session_factory, room_id)
    author = agents[0]["id"]
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=author)

    svc = await _svc(session_factory)
    _patch_policy_snapshot(svc, sealed_first_stance=True, sealed_window_seconds=3600)
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    assert not isinstance(opened, Exception), opened
    ballot_id = opened["ballot_id"]

    # (a) the sealed phase row exists, linked to the ballot.
    phase = await _sealed_phase(session_factory, ballot_id)
    assert phase is not None
    assert phase.revealed_at is None
    assert phase.sealed_closes_at > phase.sealed_opens_at

    # (b) the ballot.sealed_phase_opened secondary event was recorded.
    assert await _event_count(session_factory, room_id, "ballot.sealed_phase_opened") == 1

    # (c) declare a stance on the proposal_version → stored SEALED + ballot-linked.
    stance_svc = StanceService(session_factory=session_factory, settings=_settings(sdx=True))
    # current proposal version id (the submitted version)
    async with session_factory() as s:
        from agora.db.models import ProposalVersion

        pv_id = (
            await s.execute(select(ProposalVersion.id).where(ProposalVersion.proposal_id == pid))
        ).scalar_one()
    act_id = await _seed_activation(session_factory, room_id, author, run_id)
    declared = await stance_svc.declare_stance(
        room_id=room_id,
        agent_id=author,
        activation_id=act_id,
        key=f"sdxs2-{runid()}",
        action=_StanceAction(target_id=pv_id, position="oppose", confidence=0.55),
    )
    assert not isinstance(declared, Exception), declared
    stance_id = declared["stance_id"]

    # the row is sealed + ballot-linked.
    async with session_factory() as s:
        row = (await s.execute(select(SdxStance).where(SdxStance.id == stance_id))).scalar_one()
        assert row.visibility == "sealed"
        assert str(row.ballot_id) == ballot_id

    # (d) T-SDX-13 visibility: invisible to the OTHER agent, visible to author + operator.
    other = agents[1]["id"]
    hidden = await stance_svc.list_stances(
        _req(client.app),
        target_kind="proposal_version",
        target_id=pv_id,
        room_id=room_id,
        requester_agent_id=other,
    )
    assert all(st["stance_id"] != stance_id for st in hidden["stances"]), "other agent saw a sealed stance"

    own = await stance_svc.list_stances(
        _req(client.app),
        target_kind="proposal_version",
        target_id=pv_id,
        room_id=room_id,
        requester_agent_id=author,
    )
    assert any(st["stance_id"] == stance_id for st in own["stances"]), "author cannot see own sealed stance"

    op = await stance_svc.list_stances(
        _req(client.app),
        target_kind="proposal_version",
        target_id=pv_id,
        room_id=room_id,
        requester_agent_id=None,
    )
    assert any(st["stance_id"] == stance_id for st in op["stances"]), "operator cannot see the sealed stance"


# --- §6.3 gate: cast_ballot denied while SEALED --------------------------------


async def test_s6_3_cast_denied_while_sealed(client: TestClient, session_factory) -> None:
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    agents = [
        mk_agent(client, "investigator", vid),
        mk_agent(client, "critic", vid),
        mk_agent(client, "auditor", vid),
    ]
    room = _create_room(client, _members(agents, ["investigator", "critic", "auditor"]))
    run_id = await _create_forum_session(session_factory, room["id"])
    author = agents[0]["id"]
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=author)

    svc = await _svc(session_factory)
    _patch_policy_snapshot(svc, sealed_first_stance=True, sealed_window_seconds=3600)
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    assert not isinstance(opened, Exception), opened
    ballot_id = opened["ballot_id"]
    # window is 3600s ahead → still SEALED now.
    await _set_sealed_closes(session_factory, ballot_id, offset_seconds=3600)

    voter = agents[1]["id"]
    res = await svc.cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=voter,
        choice="approve",
        rationale="I support this proposal strongly",
        expected_vote_revision=0,
    )
    assert isinstance(res, Exception), "cast_ballot should be denied during the sealed window"
    assert "sdx_sealed_voting_blocked" in str(res), str(res)


# --- T-SDX-14: auto-reveal on close, exactly one event ------------------------


async def test_t14_close_auto_reveals_once(client: TestClient, session_factory) -> None:
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    agents = [
        mk_agent(client, "investigator", vid),
        mk_agent(client, "critic", vid),
        mk_agent(client, "auditor", vid),
    ]
    room = _create_room(client, _members(agents, ["investigator", "critic", "auditor"]))
    room_id = room["id"]
    run_id = await _create_forum_session(session_factory, room_id)
    author = agents[0]["id"]
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=author)

    svc = await _svc(session_factory)
    _patch_policy_snapshot(svc, sealed_first_stance=True, sealed_window_seconds=3600)
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]

    # declare a sealed stance, then move the sealed window PAST so the reveal is due.
    async with session_factory() as s:
        from agora.db.models import ProposalVersion

        pv_id = (
            await s.execute(select(ProposalVersion.id).where(ProposalVersion.proposal_id == pid))
        ).scalar_one()
    stance_svc = StanceService(session_factory=session_factory, settings=_settings(sdx=True))
    act_id = await _seed_activation(session_factory, room_id, author, run_id)
    await stance_svc.declare_stance(
        room_id=room_id,
        agent_id=author,
        activation_id=act_id,
        key=f"sdxs2-{runid()}",
        action=_StanceAction(target_id=pv_id, position="oppose", confidence=0.55),
    )
    await _set_sealed_closes(session_factory, ballot_id, offset_seconds=-1)  # window past
    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)  # ballot past

    closed = await svc.close_ballot(ballot_id=ballot_id)
    assert not isinstance(closed, Exception), closed

    # the phase is revealed, the stance is now visible, exactly one reveal event.
    phase = await _sealed_phase(session_factory, ballot_id)
    assert phase.revealed_at is not None
    assert await _event_count(session_factory, room_id, "ballot.stances_revealed") == 1
    async with session_factory() as s:
        sealed_rows = (
            (await s.execute(select(SdxStance).where(SdxStance.ballot_id == ballot_id))).scalars().all()
        )
    assert len(sealed_rows) == 1
    assert sealed_rows[0].visibility == "visible"


# --- T-SDX-09: lineage guard → no_decision_lineage ----------------------------


async def test_t09_lineage_guard_single_family(client: TestClient, session_factory) -> None:
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    # All three agents share ONE profile version → ONE family.
    set_lineage(client, prof["id"], "qwen3")
    agents = [mk_agent(client, "investigator", vid) for _ in range(3)]
    room = _create_room(client, _members(agents, ["investigator", "critic", "auditor"]))
    run_id = await _create_forum_session(session_factory, room["id"])
    author = agents[0]["id"]
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=author)

    svc = await _svc(session_factory)
    _patch_policy_snapshot(svc, sealed_first_stance=False, min_distinct_families=2)
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]

    # All three approve → 3/3. Without the guard this is `recommended`.
    # (Votes first — the window is open — then the deadline moves past.)
    for a in agents:
        res = await svc.cast_ballot(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=a["id"],
            choice="approve",
            rationale="I support this proposal strongly",
            expected_vote_revision=0,
        )
        assert not isinstance(res, Exception), res

    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)
    closed = await svc.close_ballot(ballot_id=ballot_id)
    assert not isinstance(closed, Exception), closed
    assert closed.outcome == "no_decision_lineage", closed.outcome
    ballot = await _ballot_row(session_factory, ballot_id)
    assert ballot.outcome == "no_decision_lineage"


# --- T-SDX-10: lineage guard disabled → arithmetic unchanged ------------------


async def test_t10_lineage_guard_disabled(client: TestClient, session_factory) -> None:
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    set_lineage(client, prof["id"], "qwen3")  # single family, but the guard is OFF
    agents = [mk_agent(client, "investigator", vid) for _ in range(3)]
    room = _create_room(client, _members(agents, ["investigator", "critic", "auditor"]))
    run_id = await _create_forum_session(session_factory, room["id"])
    author = agents[0]["id"]
    pid = await _create_and_submit(session_factory, room=room, run_id=run_id, author=author)

    svc = await _svc(session_factory)
    _patch_policy_snapshot(svc, sealed_first_stance=False)  # min_distinct_families stays None
    opened = await svc.open_ballot(proposal_id=pid, run_id=run_id)
    ballot_id = opened["ballot_id"]

    for a in agents:
        res = await svc.cast_ballot(
            ballot_id=ballot_id,
            run_id=run_id,
            agent_id=a["id"],
            choice="approve",
            rationale="I support this proposal strongly",
            expected_vote_revision=0,
        )
        assert not isinstance(res, Exception), res

    await _set_ballot_deadline(session_factory, ballot_id, offset_seconds=-1)
    closed = await svc.close_ballot(ballot_id=ballot_id)
    assert not isinstance(closed, Exception), closed
    # SRC-1.0 arithmetic unchanged: 3/3 approve → recommended (NOT lineage-guarded).
    assert closed.outcome == "recommended", closed.outcome
