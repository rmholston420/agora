"""T6.2 acceptance (spec §14.3/§14.6/§13.3, T6.2 row 1728-1729): review /
follow-up rounds.

Mandatory assertions exercised here:
  no-information exit        a FOLLOWUP run that added nothing qualifying
                             since the completed round exits to SYNTHESIS
                             (``phase_complete``). A plain note / agreement
                             does NOT justify a repeat.
  qualifying repeats in cap  a FOLLOWUP run that added quote-verified
                             evidence, a new claim version, or a new
                             assessment after the completed round repeats the
                             cross-examination round (``justified_followup``,
                             ``run.round`` bumped) — until the §14.6 round cap
                             dominates (``cap_reached`` -> SYNTHESIS).
  own-claim audit denied     an auditor cannot assess its OWN authored claim
                             (§13.3): the batch is rejected with the stable
                             ``ownership_denied`` machine reason and no
                             Assessment row is written.
  version-bound assignment   review-phase (CROSS_EXAM / FOLLOWUP)
                             ``PhaseAssignment`` rows bind the run's claim
                             versions at transition time (``ref_scope``), so a
                             stale review cannot satisfy a new-version
                             obligation.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
No LLM traffic: the coordinator is pure state-machine + transaction logic.
"""

from __future__ import annotations

import json
import uuid

import pytest
from sqlalchemy import select, text

from agora.core.policy import Role
from agora.db.models import (
    Agent,
    Assessment,
    Claim,
    ClaimStatus,
    ClaimVersion,
    Confidence,
    EvidenceLink,
    EvidenceRelation,
    Passage,
    PhaseAssignment,
    Post,
    PostKind,
    ProtocolRole,
    Room,
    RoomStatus,
    Run,
    RunMember,
    Source,
    SourceVersion,
)
from agora.db.session import make_engine, make_session_factory
from agora.protocol.transitions import TransitionReason
from agora.services.controller import ActionController
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.services.protocol import ProtocolCoordinator
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]

COORD_ROLES = ("chair", "investigator", "critic", "auditor", "synthesizer")


def uid() -> str:
    return str(uuid.uuid4())


# --- fixtures ----------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


def _coord(session_factory) -> ProtocolCoordinator:
    return ProtocolCoordinator(session_factory)


# --- seeds -------------------------------------------------------------------------


async def _seed_room(session_factory, title: str, *, mode: str = "debate", status: str = "running") -> str:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=uid(), title=title, mode=mode, status=RoomStatus(status))
        session.add(room)
        await session.commit()
        return room.id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_run(session_factory, room_id: str, *, phase: str = "FRAMING", generation: int = 1) -> str:
    snap = {
        "mode": "debate",
        "framing_actor": "chair",
        "phase_caps": {"framing": 2, "independent": 3, "cross_exam": 2, "followup": 2, "synthesis": 2},
        "budget": {"max_tokens": 100_000},
    }
    r = Run(
        id=uid(),
        room_id=room_id,
        state="active",
        phase=phase,
        phase_generation=generation,
        config_snapshot=snap,
        budget=snap["budget"],
        spent={},
        reserved={},
    )
    async with session_factory() as session:
        session.add(r)
        await session.flush()
        await session.execute(
            text("UPDATE rooms SET active_run_id = :rid WHERE id = :rmid"),
            {"rid": r.id, "rmid": room_id},
        )
        await session.commit()
    return r.id


async def _seed_member(session_factory, run_id: str, agent_id: str, role: ProtocolRole) -> None:
    async with session_factory() as session:
        session.add(RunMember(id=uid(), run_id=run_id, agent_id=agent_id, frozen_role=role))
        await session.commit()


async def _seed_debate_run(session_factory) -> tuple[str, str, dict[str, str]]:
    """Room (running) + 5-role debate run (FRAMING gen 1) + members.
    Returns (room_id, run_id, {role: agent_id})."""
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, title=f"t62-{tag}", mode="debate", status="running")
    run_id = await _seed_run(session_factory, room_id, phase="FRAMING", generation=1)
    members: dict[str, str] = {}
    for role in COORD_ROLES:
        agent_id = await _seed_agent(session_factory, f"{role}-{tag}")
        await _seed_member(session_factory, run_id, agent_id, ProtocolRole(role))
        members[role] = agent_id
    return room_id, run_id, members


async def _walk_to_followup(session_factory, room_id: str, run_id: str) -> None:
    """Drive a fresh FRAMING run to FOLLOWUP through REAL transitions so the
    ``phase.transitioned`` anchor event (entry into CROSS_EXAM) exists with a
    real room sequence + timestamp. After this: phase==FOLLOWUP, round==0."""
    coord = _coord(session_factory)
    for reason in (
        TransitionReason.frame_accepted,  # FRAMING -> INDEPENDENT
        TransitionReason.phase_complete,  # INDEPENDENT -> PUBLISH
        TransitionReason.phase_complete,  # PUBLISH -> CROSS_EXAM  (anchor)
        TransitionReason.phase_complete,  # CROSS_EXAM -> FOLLOWUP
    ):
        result = await coord.transition(room_id=room_id, run_id=run_id, reason=reason)
        assert not isinstance(result, Exception), f"transition failed: {result!r}"


async def _add_passage(session_factory, room_id: str) -> tuple[str, str, str]:
    """A minimal agent source version + one passage.
    Returns (source_version_id, passage_id, body)."""
    h = uuid.uuid4().hex
    body = f"T6.2 evidence body {h} — a verifiable, quotable assertion for the round."
    sv_id, pid = uid(), uid()
    async with session_factory() as session:
        src = Source(id=uid(), canonical_url=f"https://evidence.example/{h}", domain="evidence.example")
        session.add(src)
        await session.flush()
        session.add(
            SourceVersion(
                id=sv_id,
                source_id=src.id,
                fetch_status="ok",
                fetch_type="http",
                normalized_hash=h,
                normalization_version=1,
                extracted_text=body,
                original_length=len(body),
                normalized_length=len(body),
                raw_body_hash=h,
            )
        )
        await session.flush()
        session.add(
            Passage(
                id=pid,
                source_version_id=sv_id,
                ordinal=0,
                char_start=0,
                char_end=len(body),
                text=body,
                tsv=body,
            )
        )
        await session.commit()
    return sv_id, pid, body


async def _seed_claim(session_factory, room_id: str, run_id: str, author: str, *, version: str = "v1") -> str:
    claim_id = uid()
    async with session_factory() as session:
        session.add(
            Claim(
                id=claim_id,
                room_id=room_id,
                run_id=run_id,
                author=author,
                current_version=version,
                withdrawn=False,
            )
        )
        await session.flush()
        session.add(
            ClaimVersion(
                id=uid(),
                claim_id=claim_id,
                version=version,
                statement=f"A claim at {version} in this run.",
                confidence=Confidence.medium,
                computed_status=ClaimStatus.proposed,
            )
        )
        await session.commit()
    return claim_id


async def _add_qualifying_evidence(
    session_factory, room_id: str, claim_id: str, version: str, added_by: str
) -> None:
    """An EvidenceLink whose verification marks it quote-VERIFIED — the
    authoritative 'qualifying evidence' a §14.6 round may add."""
    _sv, pid, _body = await _add_passage(session_factory, room_id)
    async with session_factory() as session:
        session.add(
            EvidenceLink(
                id=uid(),
                claim_id=claim_id,
                claim_version=version,
                passage_id=pid,
                relation=EvidenceRelation.supports,
                quote="a verifiable, quotable assertion",
                verification={"verified": True, "mode": "normalized_match"},
                added_by=added_by,
            )
        )
        await session.commit()


async def _add_note(session_factory, room_id: str, run_id: str, agent_id: str) -> None:
    """A plain comment — NOT qualifying evidence under §14.6."""
    async with session_factory() as session:
        session.add(
            Post(
                id=uid(),
                room_id=room_id,
                run_id=run_id,
                author=agent_id,
                kind=PostKind.comment,
                body="A follow-up note: the round is fine, no new information here.",
                visibility="room",
            )
        )
        await session.commit()


async def _run_phase(session_factory, run_id: str) -> str:
    async with session_factory() as session:
        return (await session.execute(select(Run.phase).where(Run.id == run_id))).scalar_one()


async def _run_round(session_factory, run_id: str) -> int:
    async with session_factory() as session:
        return (await session.execute(select(Run.round).where(Run.id == run_id))).scalar_one()


async def _assignment_ref_scopes(session_factory, run_id: str, phase: str) -> list[str | None]:
    async with session_factory() as session:
        return list(
            (
                await session.execute(
                    select(PhaseAssignment.ref_scope).where(
                        PhaseAssignment.run_id == run_id, PhaseAssignment.phase == phase
                    )
                )
            ).scalars()
        )


# --- no-information exit ------------------------------------------------------------


async def test_t62_no_information_exits_to_synthesis(session_factory):
    room_id, run_id, _members = await _seed_debate_run(session_factory)
    await _walk_to_followup(session_factory, room_id, run_id)
    assert await _run_phase(session_factory, run_id) == "FOLLOWUP"
    assert await _run_round(session_factory, run_id) == 0

    # A plain note (agreement, no information) is added after the completed round.
    await _add_note(session_factory, room_id, run_id, _members["investigator"])

    result = await _coord(session_factory).classify_round_for(room_id, run_id)
    assert not isinstance(result, Exception), f"classify failed: {result!r}"
    # No qualifying evidence / new claim version / new assessment -> exit.
    assert await _run_phase(session_factory, run_id) == "SYNTHESIS"


# --- qualifying new evidence repeats within cap -------------------------------------


async def test_t62_qualifying_evidence_repeats_round(session_factory):
    room_id, run_id, members = await _seed_debate_run(session_factory)
    await _walk_to_followup(session_factory, room_id, run_id)

    # A claim exists at the completed round; a NEW quote-verified evidence link
    # is added during FOLLOWUP (after the anchor).
    claim_id = await _seed_claim(session_factory, room_id, run_id, members["investigator"])
    await _add_qualifying_evidence(session_factory, room_id, claim_id, "v1", members["critic"])

    result = await _coord(session_factory).classify_round_for(room_id, run_id)
    assert not isinstance(result, Exception), f"classify failed: {result!r}"
    # §14.6: qualifying evidence with rounds remaining -> repeat the round.
    assert await _run_phase(session_factory, run_id) == "CROSS_EXAM"
    assert await _run_round(session_factory, run_id) == 1


async def test_t62_new_claim_version_repeats_round(session_factory):
    room_id, run_id, members = await _seed_debate_run(session_factory)
    await _walk_to_followup(session_factory, room_id, run_id)
    claim_id = await _seed_claim(session_factory, room_id, run_id, members["investigator"], version="v1")

    # A v2 claim version is added during FOLLOWUP (after the anchor).
    async with session_factory() as session:
        claim = (await session.execute(select(Claim).where(Claim.id == claim_id))).scalar_one()
        claim.current_version = "v2"
        session.add(
            ClaimVersion(
                id=uid(),
                claim_id=claim_id,
                version="v2",
                statement="A revised claim: the revised assertion at v2.",
                confidence=Confidence.high,
                computed_status=ClaimStatus.proposed,
            )
        )
        await session.commit()

    result = await _coord(session_factory).classify_round_for(room_id, run_id)
    assert not isinstance(result, Exception), f"classify failed: {result!r}"
    assert await _run_phase(session_factory, run_id) == "CROSS_EXAM"
    assert await _run_round(session_factory, run_id) == 1


async def test_t62_cap_dominates_qualifying_evidence(session_factory):
    room_id, run_id, members = await _seed_debate_run(session_factory)
    await _walk_to_followup(session_factory, room_id, run_id)
    # Simulate that the round already repeated once (round 0 -> 1).
    async with session_factory() as session:
        await session.execute(text("UPDATE runs SET round = 1 WHERE id = :rid"), {"rid": run_id})
        await session.commit()

    claim_id = await _seed_claim(session_factory, room_id, run_id, members["investigator"])
    await _add_qualifying_evidence(session_factory, room_id, claim_id, "v1", members["critic"])

    result = await _coord(session_factory).classify_round_for(room_id, run_id)
    assert not isinstance(result, Exception), f"classify failed: {result!r}"
    # Round cap (MAX_CROSS_EXAM_ROUNDS=2) dominates: no third round.
    assert await _run_phase(session_factory, run_id) == "SYNTHESIS"
    assert await _run_round(session_factory, run_id) == 1  # not bumped past the cap


# --- version-bound review assignments -----------------------------------------------


async def test_t62_review_assignments_bind_claim_versions(session_factory):
    room_id, run_id, members = await _seed_debate_run(session_factory)
    # Seed a claim BEFORE the review entry so the baseline captures it.
    claim_id = await _seed_claim(session_factory, room_id, run_id, members["investigator"], version="v1")
    await _walk_to_followup(session_factory, room_id, run_id)

    # The CROSS_EXAM entry assignments (the review phase) bind the run's claim
    # versions at transition time.
    scopes = await _assignment_ref_scopes(session_factory, run_id, "CROSS_EXAM")
    # Review-phase entry wakes investigator + critic + auditor -> 3 assignments.
    assert len(scopes) == 3, f"expected 3 CROSS_EXAM assignments, got {len(scopes)}"
    bound = [s for s in scopes if s is not None]
    assert bound, "CROSS_EXAM review assignments carry no ref_scope version binding"
    parsed = json.loads(bound[0])
    assert parsed["round"] == 0
    assert parsed["claim_versions"] == {claim_id: "v1"}, "version binding must capture claim->version"


# --- own-claim audit denied ----------------------------------------------------------


async def _seed_activation(session_factory, room_id: str, agent_id: str, run_id: str) -> str:
    from agora.db.models import Activation

    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        gen = (await session.execute(select(Run.phase_generation).where(Run.id == run_id))).scalar_one()
        a = Activation(
            id=uid(),
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=gen,
            state="queued",
        )
        session.add(a)
        await session.commit()
        return a.id


async def test_t62_own_claim_audit_denied(session_factory):
    room_id, run_id, members = await _seed_debate_run(session_factory)
    await _walk_to_followup(session_factory, room_id, run_id)

    auditor_id = members["auditor"]
    # The AUDITOR authored this claim — it must not be able to assess it.
    own_claim_id = await _seed_claim(session_factory, room_id, run_id, auditor_id)
    investigator_claim_id = await _seed_claim(session_factory, room_id, run_id, members["investigator"])

    def _controller(agent_id: str, role: Role, activation_id: str) -> ActionController:
        return ActionController(
            room_id=room_id,
            run_id=run_id,
            activation_id=activation_id,
            agent_id=agent_id,
            role=role,
            phase="FOLLOWUP",
            decision_number=1,
            mutation_service=MutationService(session_factory),
            session_factory=session_factory,
        )

    batch_own = {
        "actions": [
            {
                "type": "assess",
                "target_type": "claim",
                "target_id": own_claim_id,
                "verdict": "supported",
                "rationale": "I support my own claim here.",
            }
        ]
    }
    batch_peer = {
        "actions": [
            {
                "type": "assess",
                "target_type": "claim",
                "target_id": investigator_claim_id,
                "verdict": "supported",
                "rationale": "This peer claim is supported.",
            }
        ]
    }

    auditor_activation = await _seed_activation(session_factory, room_id, auditor_id, run_id)

    # Own claim -> rejected with the stable ownership_denied machine reason.
    audit_role: Role = Role.auditor
    own = await _controller(auditor_id, audit_role, auditor_activation).execute_batch(batch_own)
    assert own.outcomes[0].state == "rejected"
    assert own.outcomes[0].machine_reason == "ownership_denied"

    # A peer claim by the same auditor -> accepted (the denial is ownership-,
    # not role-, specific).
    peer = await _controller(auditor_id, audit_role, auditor_activation).execute_batch(batch_peer)
    assert peer.outcomes[0].state == "accepted", f"peer assess should be accepted: {peer.outcomes[0]!r}"

    # No Assessment row was written for the self-assessment; exactly one for the
    # peer assessment.
    async with session_factory() as session:
        own_assessments = (
            (await session.execute(select(Assessment).where(Assessment.target_id == own_claim_id)))
            .scalars()
            .all()
        )
        peer_assessments = (
            (await session.execute(select(Assessment).where(Assessment.target_id == investigator_claim_id)))
            .scalars()
            .all()
        )
    assert own_assessments == [], "a self-assessment must NOT persist an Assessment row"
    assert len(peer_assessments) == 1
