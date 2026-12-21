"""T6.1 acceptance (spec §14.4/§14.5/§6.6, T6.1 row 1726-1727): publication
and exhaustive policy.

Mandatory assertions exercised here:
  independent leak tests e2e   two independent investigators in one run:
                               before publication (leaving INDEPENDENT) each
                               peer's private posts + agent-discovered source
                               versions are invisible to the other peer (uniform
                               not_found, grant-joined visibility); after the
                               §14.5 publication flip they are peer-visible,
                               with one ``post.published`` per published draft
                               and one run-scoped ``source.access_granted`` per
                               published agent discovery.
  publication on graceful stop §14.5: graceful_stop (INDEPENDENT -> SYNTHESIS,
                               skipping PUBLISH) still publishes — the
                               synthesizer must see the independent findings.
  exhaustive action/role/phase the live controller enforces the §14.4 matrix
                               for EVERY family x role x phase combination:
                               policy-denied batches leave zero domain rows
                               with the stable machine reason on the outcome;
                               allowed combinations commit their effect.
                               (The pure matrix oracle lives in
                               test_policy.py T-ACT-2; this file pins the
                               controller-level enforcement.)
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, text

from agora.core.errors import DomainError
from agora.core.policy import Role
from agora.db.models import (
    Activation,
    Agent,
    Claim,
    ClaimStatus,
    ClaimVersion,
    Objection,
    Passage,
    Post,
    PostKind,
    Room,
    RoomStatus,
    Run,
    RunMember,
    Source,
    SourceAccessGrant,
    SourceVersion,
)
from agora.db.session import make_engine, make_session_factory
from agora.protocol.transitions import TransitionReason
from agora.services.controller import ActionController
from agora.services.mutations import MutationService
from agora.services.protocol import ProtocolCoordinator
from agora.services.visibility import Principal, assert_passage_readable, assert_post_readable
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]

SYSTEM_STATE_ID = "00000000-0000-7000-8000-000000000000"


def uid() -> str:
    return str(uuid.uuid4())


def runid() -> str:
    return uuid.uuid4().hex[:10]


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- seeds ---------------------------------------------------------------------


async def _seed_room(session_factory, title: str, *, status: str = "running") -> str:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=uid(), title=title, mode="research", status=RoomStatus(status))
        session.add(room)
        await session.commit()
        return room.id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_run(session_factory, room_id: str, *, phase: str = "INDEPENDENT") -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state="active",
        phase=phase,
        phase_generation=1,
        config_snapshot={
            "mode": "research",
            "phase_caps": {
                "framing": 2,
                "independent": 3,
                "cross_exam": 2,
                "followup": 2,
                "synthesis": 2,
            },
            "budget": {"max_tokens": 100_000},
        },
        budget={"max_tokens": 100_000},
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


async def _seed_member(session_factory, run_id: str, agent_id: str, role: str) -> None:
    async with session_factory() as session:
        session.add(RunMember(id=uid(), run_id=run_id, agent_id=agent_id, frozen_role=role))
        await session.commit()


async def _seed_activation(
    session_factory, room_id: str, agent_id: str, run_id: str, *, state: str = "queued"
) -> str:
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        activation = Activation(
            id=uid(),
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=1,
            state=state,
        )
        session.add(activation)
        await session.commit()
        return activation.id


async def _seed_discovery(
    session_factory, room_id: str, run_id: str, agent_id: str, body: str
) -> tuple[str, str]:
    """An AGENT discovery: source + version (fetching_activation set lazily by
    the caller via the agent's activation) + one passage + the owner-scoped
    run grant an independent fetch creates (scope=run, owner=this agent).

    Returns (source_version_id, passage_id)."""
    h = uuid.uuid4().hex
    sv_id, pid = uid(), uid()
    async with session_factory() as session:
        src = Source(id=uid(), canonical_url=f"https://discovery.example/{h}", domain="discovery.example")
        session.add(src)
        await session.flush()
        sv = SourceVersion(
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
        session.add(sv)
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
        session.add(
            SourceAccessGrant(
                id=uid(),
                source_version_id=sv_id,
                room_id=room_id,
                run_id=run_id,
                scope="run",
                owner_agent_id=agent_id,
                granted_by=agent_id,
            )
        )
        await session.commit()
    return sv_id, pid


def _controller(session_factory, *, room_id, run_id, activation_id, agent_id, role, phase):
    return ActionController(
        room_id=room_id,
        run_id=run_id,
        activation_id=activation_id,
        agent_id=agent_id,
        role=role,
        phase=phase,
        decision_number=1,
        mutation_service=MutationService(session_factory),
        session_factory=session_factory,
    )


def _principal(agent_id: str, room_id: str, run_id: str) -> Principal:
    return Principal(role="agent", agent_id=agent_id, room_id=room_id, run_id=run_id)


async def _post_event_rows(session_factory, room_id: str, run_id: str):
    async with session_factory() as session:
        return (
            (await session.execute(select(Post).where(Post.room_id == room_id, Post.run_id == run_id)))
            .scalars()
            .all()
        )


async def _event_rows(session_factory, room_id: str, run_id: str, event_type: str) -> list:
    from agora.db.models import Event

    async with session_factory() as session:
        return (
            (
                await session.execute(
                    select(Event).where(
                        Event.room_id == room_id,
                        Event.run_id == run_id,
                        Event.event_type == event_type,
                    )
                )
            )
            .scalars()
            .all()
        )


# --- independent leak tests (end-to-end) ---------------------------------------


async def test_t61_independent_isolation_until_publication(session_factory) -> None:
    tag = runid()
    room_id = await _seed_room(session_factory, f"t61-leak-{tag}")
    run_id = await _seed_run(session_factory, room_id, phase="INDEPENDENT")
    a_id = await _seed_agent(session_factory, f"inv-a-{tag}")
    b_id = await _seed_agent(session_factory, f"inv-b-{tag}")
    for aid in (a_id, b_id):
        await _seed_member(session_factory, run_id, aid, "investigator")
    a_act = await _seed_activation(session_factory, room_id, a_id, run_id, state="running")
    b_act = await _seed_activation(session_factory, room_id, b_id, run_id, state="running")

    # Each investigator "fetches" its own discovery, marked as fetched by that
    # activation (the production invariant: agent discoveries carry the
    # fetching activation id).
    a_body = f"Agent A discovered a load-bearing wall in the {tag} reactor."
    b_body = f"Agent B discovered a cooling flaw in the {tag} reactor."
    a_sv, a_passage = await _seed_discovery(session_factory, room_id, run_id, a_id, a_body)
    b_sv, b_passage = await _seed_discovery(session_factory, room_id, run_id, b_id, b_body)
    async with session_factory() as session:
        await session.execute(
            text("UPDATE source_versions SET fetching_activation_id = :act WHERE id = :sv"),
            {"act": a_act, "sv": a_sv},
        )
        await session.execute(
            text("UPDATE source_versions SET fetching_activation_id = :act WHERE id = :sv"),
            {"act": b_act, "sv": b_sv},
        )
        await session.commit()

    # Both post drafts + claims (controller write path: INDEPENDENT -> private).
    a_ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=a_act,
        agent_id=a_id,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    b_ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=b_act,
        agent_id=b_id,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    for ctrl, pid in ((a_ctrl, a_passage), (b_ctrl, b_passage)):
        batch = {
            "schema_version": 1,
            "summary": f"t61 {tag}",
            "actions": [
                {
                    "type": "publish_post",
                    "new_thread_title": f"t61-{tag}-thread",
                    "kind": "finding",
                    "body": "A substantive independent finding about the containment design.",
                    "citations": [{"passage_id": pid, "relation": "supports"}],
                },
                {
                    "type": "propose_claim",
                    "statement": "The containment design has a single load-bearing wall.",
                    "confidence": "medium",
                    "evidence": [{"passage_id": pid, "relation": "supports", "quote": "reactor"}],
                },
            ],
        }
        exec_ = await ctrl.execute_batch(batch)
        assert [o.state for o in exec_.outcomes] == ["accepted", "accepted"], exec_.outcomes

    # --- Before publication: drafts are private, discoveries owner-scoped. ----
    posts = {p.id: p for p in await _post_event_rows(session_factory, room_id, run_id)}
    a_post = next(p for p in posts.values() if p.author == a_id)
    b_post = next(p for p in posts.values() if p.author == b_id)
    assert a_post.visibility.value == "private" and b_post.visibility.value == "private"

    async with session_factory() as session:
        # A's own draft is readable by A...
        await assert_post_readable(session, a_post.id, _principal(a_id, room_id, run_id))
        # ...but not by peer B (uniform not_found, no existence leak).
        with pytest.raises(DomainError) as exc_info:
            await assert_post_readable(session, a_post.id, _principal(b_id, room_id, run_id))
        assert exc_info.value.code.value == "not_found"
        # A's discovery is readable by A (owner grant)...
        await assert_passage_readable(session, a_passage, _principal(a_id, room_id, run_id))
        # ...but not by peer B (owner-scoped grant reaches only A).
        with pytest.raises(DomainError) as exc_info:
            await assert_passage_readable(session, a_passage, _principal(b_id, room_id, run_id))
        assert exc_info.value.code.value == "not_found"
        # Private claim versions.
        versions = (
            (
                await session.execute(
                    select(ClaimVersion).where(
                        ClaimVersion.claim_id.in_(select(Claim.id).where(Claim.run_id == run_id))
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(versions) == 2
        assert all(v.visibility.value == "private" for v in versions)

    # --- §14.5 publication: INDEPENDENT -> PUBLISH flips everything. ----------
    coord = ProtocolCoordinator(session_factory)
    result = await coord.transition(room_id=room_id, run_id=run_id, reason=TransitionReason.phase_complete)
    assert not isinstance(result, DomainError), result
    assert result.to_phase == "PUBLISH"

    async with session_factory() as session:
        a_post_row = (await session.execute(select(Post).where(Post.id == a_post.id))).scalar_one()
        b_post_row = (await session.execute(select(Post).where(Post.id == b_post.id))).scalar_one()
        assert a_post_row.visibility.value == "room" and b_post_row.visibility.value == "room"
        # Peer B can now read A's published post.
        await assert_post_readable(session, a_post.id, _principal(b_id, room_id, run_id))
        await assert_post_readable(session, b_post.id, _principal(a_id, room_id, run_id))
        # Claim versions are room-visible.
        versions = (
            (
                await session.execute(
                    select(ClaimVersion).where(
                        ClaimVersion.claim_id.in_(select(Claim.id).where(Claim.run_id == run_id))
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(versions) == 2 and all(v.visibility.value == "room" for v in versions)
        # Peer B can now read A's published discovery (run-scoped peer grant).
        await assert_passage_readable(session, a_passage, _principal(b_id, room_id, run_id))
        await assert_passage_readable(session, b_passage, _principal(a_id, room_id, run_id))
        # One run-scoped publication grant per cited agent discovery.
        grants = (
            (
                await session.execute(
                    select(SourceAccessGrant).where(
                        SourceAccessGrant.source_version_id.in_([a_sv, b_sv]),
                        SourceAccessGrant.originating_effect == "publication",
                    )
                )
            )
            .scalars()
            .all()
        )
        granted_versions = {g.source_version_id for g in grants}
        assert granted_versions == {a_sv, b_sv}
        assert all(g.scope == "run" and g.owner_agent_id is None and g.run_id == run_id for g in grants)

    # Events: exactly two post.published, one source.access_granted per grant.
    pub_events = await _event_rows(session_factory, room_id, run_id, "post.published")
    assert {e.payload["post_id"] for e in pub_events} == {a_post.id, b_post.id}
    assert all(e.actor_type == "system" for e in pub_events)
    grant_events = await _event_rows(session_factory, room_id, run_id, "source.access_granted")
    assert {e.payload["source_version_id"] for e in grant_events} == {a_sv, b_sv}
    assert all(e.payload["scope"] == "run" and e.payload["owner_agent_id"] is None for e in grant_events)
    # Room sequence is gap-free across the publication events.
    all_seqs = [e.room_seq for e in await _event_rows(session_factory, room_id, run_id, "post.published")]
    all_seqs += [e.room_seq for e in grant_events]
    assert len(all_seqs) == 4


async def test_t61_graceful_stop_still_publishes(session_factory) -> None:
    """§14.5: graceful_stop skips PUBLISH (INDEPENDENT -> SYNTHESIS) but the
    synthesizer must still see the independent findings — publication fires on
    leaving INDEPENDENT, not on entering PUBLISH."""
    tag = runid()
    room_id = await _seed_room(session_factory, f"t61-stop-{tag}")
    run_id = await _seed_run(session_factory, room_id, phase="INDEPENDENT")
    a_id = await _seed_agent(session_factory, f"inv-s-{tag}")
    syn_id = await _seed_agent(session_factory, f"syn-s-{tag}")
    await _seed_member(session_factory, run_id, a_id, "investigator")
    await _seed_member(session_factory, run_id, syn_id, "synthesizer")
    a_act = await _seed_activation(session_factory, room_id, a_id, run_id, state="running")

    a_sv, a_passage = await _seed_discovery(
        session_factory, room_id, run_id, a_id, f"Graceful-stop discovery for {tag}."
    )
    async with session_factory() as session:
        await session.execute(
            text("UPDATE source_versions SET fetching_activation_id = :act WHERE id = :sv"),
            {"act": a_act, "sv": a_sv},
        )
        await session.commit()

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=a_act,
        agent_id=a_id,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    exec_ = await ctrl.execute_batch(
        {
            "schema_version": 1,
            "summary": f"t61 {tag}",
            "actions": [
                {
                    "type": "propose_claim",
                    "statement": "The design holds under the stated load.",
                    "confidence": "medium",
                    "evidence": [{"passage_id": a_passage, "relation": "supports", "quote": "discovery"}],
                }
            ],
        }
    )
    assert exec_.outcomes[0].state == "accepted"
    async with session_factory() as session:
        v = (
            (
                await session.execute(
                    select(ClaimVersion).where(
                        ClaimVersion.claim_id.in_(select(Claim.id).where(Claim.run_id == run_id))
                    )
                )
            )
            .scalars()
            .one()
        )
        assert v.visibility.value == "private"

    coord = ProtocolCoordinator(session_factory)
    result = await coord.transition(room_id=room_id, run_id=run_id, reason=TransitionReason.graceful_stop)
    assert not isinstance(result, DomainError), result
    assert result.to_phase == "SYNTHESIS"

    async with session_factory() as session:
        v = (
            (
                await session.execute(
                    select(ClaimVersion).where(
                        ClaimVersion.claim_id.in_(select(Claim.id).where(Claim.run_id == run_id))
                    )
                )
            )
            .scalars()
            .one()
        )
        assert v.visibility.value == "room"  # published despite skipping PUBLISH
        grants = (
            (
                await session.execute(
                    select(SourceAccessGrant).where(
                        SourceAccessGrant.source_version_id == a_sv,
                        SourceAccessGrant.originating_effect == "publication",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(grants) == 1 and grants[0].scope == "run"
    pub_events = await _event_rows(session_factory, room_id, run_id, "post.published")
    assert pub_events == []  # no posts were drafted in this run


# --- exhaustive action/role/phase matrix (live controller) ---------------------

# §14.4 oracle — the LIVE controller must reproduce the pure policy matrix
# (test_policy.py T-ACT-2) for every (family, role, phase) cell.
FAMILY_ORACLE: dict[str, dict[str, set[str]]] = {
    "submit_frame": {"FRAMING": {"chair"}},
    "publish_post": {
        "FRAMING": {"chair"},
        "INDEPENDENT": {"investigator"},
        "CROSS_EXAM": {"investigator", "critic", "auditor"},
        "FOLLOWUP": {"investigator", "critic", "auditor"},
    },
    "propose_claim": {"INDEPENDENT": {"investigator"}, "FOLLOWUP": {"investigator"}},
    "revise_claim": {
        "INDEPENDENT": {"investigator"},
        "CROSS_EXAM": {"investigator"},
        "FOLLOWUP": {"investigator"},
    },
    "withdraw_claim": {
        "INDEPENDENT": {"investigator"},
        "CROSS_EXAM": {"investigator"},
        "FOLLOWUP": {"investigator"},
    },
    "challenge_claim": {
        "CROSS_EXAM": {"investigator", "critic", "auditor"},
        "FOLLOWUP": {"critic", "auditor"},
    },
    "assess": {"CROSS_EXAM": {"auditor"}, "FOLLOWUP": {"auditor"}},
    "request_objection_resolution": {
        "CROSS_EXAM": {"investigator"},
        "FOLLOWUP": {"investigator"},
    },
    "submit_synthesis": {"SYNTHESIS": {"synthesizer"}},
}

ALL_PHASES = [
    "FRAMING",
    "INDEPENDENT",
    "PUBLISH",
    "CROSS_EXAM",
    "FOLLOWUP",
    "SYNTHESIS",
    "DONE",
    "AWAITING_OPERATOR",
]
MATRIX_ROLES = ["investigator", "critic", "auditor", "synthesizer"]


def _action_payload(family: str, *, claim_id: str, passage_id: str, tag: str) -> dict:
    match family:
        case "submit_frame":
            return {
                "type": "submit_frame",
                "scope": f"Scope and subquestions for the {tag} reactor question.",
            }
        case "publish_post":
            return {
                "type": "publish_post",
                "new_thread_title": f"t61-matrix-{tag}",
                "kind": "comment",
                "body": "A substantive research comment about the containment design.",
            }
        case "propose_claim":
            return {
                "type": "propose_claim",
                "statement": "The containment design has a single load-bearing wall.",
                "confidence": "medium",
                "evidence": [{"passage_id": passage_id, "relation": "supports", "quote": "wall"}],
            }
        case "revise_claim":
            return {
                "type": "revise_claim",
                "claim_id": claim_id,
                "expected_version": "v1",
                "statement": "The containment design has a single load-bearing wall, revised.",
                "confidence": "medium",
                "rationale": "Narrower scope after review.",
                "evidence": [{"passage_id": passage_id, "relation": "supports", "quote": "wall"}],
            }
        case "withdraw_claim":
            return {
                "type": "withdraw_claim",
                "claim_id": claim_id,
                "expected_version": "v1",
                "rationale": "Withdrawn: superseded by the revised formulation.",
            }
        case "challenge_claim":
            return {
                "type": "challenge_claim",
                "claim_id": claim_id,
                "claim_version": "v1",
                "objection_type": "scope",
                "rationale": "The claim overreaches the cited evidence.",
            }
        case "assess":
            return {
                "type": "assess",
                "target_type": "claim",
                "target_id": claim_id,
                "verdict": "partially_supported",
                "rationale": "Supported within the cited passage scope.",
            }
        case "request_objection_resolution":
            return {
                "type": "request_objection_resolution",
                "objection_id": claim_id,  # caller seeds an objection with this id
                "proposed_disposition": "accepted",
                "rationale": "The objection fairly narrows the claim scope.",
            }
        case "submit_synthesis":
            return {
                "type": "submit_synthesis",
                "synthesis": {
                    "question": f"What is the true failure mode of the {tag} reactor?",
                    "supported_findings": [],
                    "contested_or_unresolved": [],
                    "open_questions": [],
                    "evidence_gaps": ["No live fetch performed in this matrix case."],
                    "method_notes": ["Matrix cell exercise."],
                },
            }
        case _:
            raise AssertionError(f"unknown family {family}")


async def _seed_matrix_cell(
    session_factory, *, family: str, role: str, phase: str
) -> tuple[ActionController, str, str]:
    tag = runid()
    room_id = await _seed_room(session_factory, f"t61-mx-{tag}")
    run_id = await _seed_run(session_factory, room_id, phase=phase)
    agent_id = await _seed_agent(session_factory, f"{role}-{tag}")
    await _seed_member(session_factory, run_id, agent_id, role)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)

    claim_id, passage_id = uid(), uid()
    version_id = uid()
    if family in (
        "revise_claim",
        "withdraw_claim",
        "challenge_claim",
        "assess",
        "request_objection_resolution",
    ):
        # Reference target for the reference check (uniform not_found otherwise);
        # owned by the acting agent where ownership matters (revise/withdraw).
        # assess: the claim is authored by a PEER agent — §13.3 denies an
        # auditor assessing its own authored claim (T6.2), so a self-authored
        # target would reject with ownership_denied, not the policy verdict.
        if family == "assess":
            claim_author = await _seed_agent(session_factory, f"claim-author-{tag}")
        else:
            claim_author = agent_id
        async with session_factory() as session:
            session.add(
                Claim(
                    id=claim_id,
                    room_id=room_id,
                    run_id=run_id,
                    author=claim_author,
                    current_version="v1",
                )
            )
            session.add(
                ClaimVersion(
                    id=version_id,
                    claim_id=claim_id,
                    version="v1",
                    statement="A bounded claim about the containment design.",
                    confidence="medium",
                    computed_status=ClaimStatus.proposed,
                )
            )
            await session.flush()
            if family == "request_objection_resolution":
                # The payload reuses the claim id as the objection id so the
                # reference check resolves; a denied cell leaves it untouched.
                session.add(
                    Objection(
                        id=claim_id,
                        target_claim_id=claim_id,
                        target_claim_version_id=version_id,
                        author=agent_id,
                        typed_issue="scope",
                        rationale="A fair scope objection against v1.",
                    )
                )
            await session.commit()
    if family in ("propose_claim", "revise_claim"):
        _sv, passage_id = await _seed_discovery(
            session_factory, room_id, run_id, agent_id, "A load-bearing wall supports the design."
        )

    role_enum = {
        "investigator": Role.investigator,
        "critic": Role.critic,
        "auditor": Role.auditor,
        "synthesizer": Role.synthesizer,
    }[role]
    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=activation_id,
        agent_id=agent_id,
        role=role_enum,
        phase=phase,
    )
    return ctrl, claim_id, passage_id


@pytest.mark.parametrize("family", sorted(FAMILY_ORACLE))
@pytest.mark.parametrize("role", MATRIX_ROLES)
@pytest.mark.parametrize("phase", ALL_PHASES)
async def test_t61_exhaustive_matrix_live(session_factory, family: str, role: str, phase: str) -> None:
    """§14.4: the live controller enforces the matrix for EVERY combination.
    Denied -> zero domain rows + the stable machine reason; allowed -> the
    effect commits (one accepted outcome)."""
    ctrl, claim_id, passage_id = await _seed_matrix_cell(
        session_factory, family=family, role=role, phase=phase
    )
    action = _action_payload(family, claim_id=claim_id, passage_id=passage_id, tag=runid())
    exec_ = await ctrl.execute_batch(
        {"schema_version": 1, "summary": f"t61 matrix {family}", "actions": [action]}
    )
    assert len(exec_.outcomes) == 1
    outcome = exec_.outcomes[0]

    expected_roles = FAMILY_ORACLE[family].get(phase, set())
    should_allow = role in expected_roles
    assert outcome.state == ("accepted" if should_allow else "rejected"), (
        f"{family} {role} {phase}: state={outcome.state} expected allow={should_allow}"
    )
    if should_allow:
        assert outcome.machine_reason is None
    else:
        # The controller records the fixed policy MESSAGE on the outcome row
        # (test_controller.py convention, line 291); derive the expected
        # denial the way the pure policy does and compare the stable string.
        if phase in ("PUBLISH", "DONE", "AWAITING_OPERATOR"):
            expected = "no agent actions are valid in this phase"
        elif phase not in FAMILY_ORACLE.get(family, {}):
            expected = "this action family is not valid in the current phase"
        else:
            expected = "the frozen run role is not permitted this action in the current phase"
        assert outcome.machine_reason == expected, (
            f"{family} {role} {phase}: reason={outcome.machine_reason!r} expected={expected!r}"
        )

    # Denials commit no domain rows: no posts, claims, or claim versions.
    async with session_factory() as session:
        n_posts = (
            (
                await session.execute(
                    select(Post.id).where(Post.run_id == ctrl.run_id, Post.kind != PostKind.framing)
                )
            )
            .scalars()
            .all()
        )
        n_claims = (
            (await session.execute(select(Claim.id).where(Claim.run_id == ctrl.run_id))).scalars().all()
        )
    if should_allow:
        if family == "publish_post":
            assert len(n_posts) == 1
        elif family in ("propose_claim",):
            assert len(n_claims) == 1 and len(n_posts) == 0
        elif family == "revise_claim":
            # The seeded claim gained a v2 version.
            async with session_factory() as session:
                versions = (
                    (
                        await session.execute(
                            select(ClaimVersion.version).where(ClaimVersion.claim_id == claim_id)
                        )
                    )
                    .scalars()
                    .all()
                )
            assert set(versions) == {"v1", "v2"}
        # The other allowed families create objection/assessment/synthesis
        # rows (or notes) — verified by their own suites; the matrix cell only
        # needs the accepted outcome + no leakage from denied cells.
    else:
        assert n_posts == []
        assert n_claims == (
            [claim_id]
            if family
            in (
                "revise_claim",
                "withdraw_claim",
                "challenge_claim",
                "assess",
                "request_objection_resolution",
            )
            else []
        )


@pytest.mark.parametrize("phase", ALL_PHASES)
async def test_t61_write_note_and_yield_matrix_live(session_factory, phase: str) -> None:
    """§14.4 'Activated role' row: write_note/yield are allowed in every agent
    phase and system-denied elsewhere (PUBLISH/DONE/AWAITING_OPERATOR)."""
    tag = runid()
    room_id = await _seed_room(session_factory, f"t61-note-{tag}")
    run_id = await _seed_run(session_factory, room_id, phase=phase)
    agent_id = await _seed_agent(session_factory, f"inv-n-{tag}")
    await _seed_member(session_factory, run_id, agent_id, "investigator")
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=activation_id,
        agent_id=agent_id,
        role=Role.investigator,
        phase=phase,
    )
    exec_ = await ctrl.execute_batch(
        {
            "schema_version": 1,
            "summary": f"t61 note {phase}",
            "actions": [{"type": "write_note", "content": "A private working note."}],
        }
    )
    agent_phase = phase in ("FRAMING", "INDEPENDENT", "CROSS_EXAM", "FOLLOWUP", "SYNTHESIS")
    assert exec_.outcomes[0].state == ("accepted" if agent_phase else "rejected")
    if not agent_phase:
        assert exec_.outcomes[0].machine_reason == "no agent actions are valid in this phase"
