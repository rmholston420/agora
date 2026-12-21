"""T3.4 acceptance (spec §8.3/§8.4, T3.4 row 1650-1652): action controller.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Mandatory assertions exercised here:
  per-action success/failure   each action in a valid batch leaves its own
                               outcome row + catalog event, accepted or rejected
  no partial schema-invalid    a structurally invalid batch (bad action, bad
                               batch constraints) commits NOTHING — no outcome
                               rows, no events, no domain rows (T-ACT-1)
  later rejection preserves    in a valid batch, an early accepted action is
                               not rolled back when a later action fails a
                               reference/ownership/version check
  ownership                     revise/withdraw on another agent's claim ->
                               ownership_denied
  version conflict              stale expected_version -> version_conflict
  uniform not_found             missing vs other-run claim indistinguishable
  machine reasons               rejection reasons are fixed policy strings —
                               no IDs, no record contents
  yield / tool_request          config-scoped: accepted, outcome row, no
                               room_seq event; tool reported for workflow
"""

from __future__ import annotations

import hashlib
import uuid

import pytest
from sqlalchemy import select, text

from agora.core.policy import Role
from agora.db.models import (
    Activation,
    Agent,
    AgentNote,
    Claim,
    ClaimVersion,
    Event,
    EvidenceLink,
    Objection,
    Passage,
    Post,
    Room,
    Run,
    RunMember,
    Source,
    SourceAccessGrant,
    SourceVersion,
    SynthesisArtifact,
    Thread,
)
from agora.db.session import make_engine, make_session_factory
from agora.services.controller import ActionController
from agora.services.mutations import MutationService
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


# --- seeds -----------------------------------------------------------------------


async def _seed_room(session_factory, title: str) -> str:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=uid(), title=title, mode="research")
        session.add(room)
        await session.commit()
        return room.id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_run(session_factory, room_id: str, phase: str, *, state: str = "active") -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state=state,
        phase=phase,
        phase_generation=1,
        config_snapshot={"mode": "research"},
        budget={"max": 1000},
        spent={},
        reserved={},
    )
    async with session_factory() as session:
        session.add(r)
        await session.commit()
    return r.id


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


async def _seed_member(session_factory, run_id: str, agent_id: str, role: str = "investigator") -> None:
    async with session_factory() as session:
        session.add(RunMember(id=uid(), run_id=run_id, agent_id=agent_id, frozen_role=role))
        await session.commit()


async def _seed_passage_granted(session_factory, room_id: str, run_id: str, agent_id: str) -> str:
    """Source + version + passage + run-scoped grant for the agent.

    Returns the PASSAGE id (the reference target for evidence/citations)."""
    body = "The reactor design uses a double-walled containment vessel."
    h = hashlib.sha256(body.encode()).hexdigest()
    async with session_factory() as session:
        src = Source(
            id=uid(),
            canonical_url=f"https://example.org/{h}/{uuid.uuid4().hex[:8]}",
            domain="example.org",
        )
        session.add(src)
        await session.flush()
        sv = SourceVersion(
            id=uid(),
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
        pid = uid()
        session.add(
            Passage(
                id=pid,
                source_version_id=sv.id,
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
                source_version_id=sv.id,
                room_id=room_id,
                run_id=run_id,
                scope="run",
                owner_agent_id=agent_id,
                granted_by="operator",
            )
        )
        await session.commit()
    return pid


async def _seed_claim(session_factory, room_id: str, run_id: str, author: str) -> tuple[str, str]:
    """A claim at v1 owned by ``author``. Returns (claim_id, "v1")."""
    cid = uid()
    async with session_factory() as session:
        session.add(Claim(id=cid, room_id=room_id, run_id=run_id, author=author, current_version="v1"))
        session.add(
            ClaimVersion(
                id=uid(),
                claim_id=cid,
                version="v1",
                statement="The double-wall design reduces failure risk.",
                confidence="medium",
                computed_status="proposed",
            )
        )
        await session.commit()
    return cid, "v1"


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


def _batch(*actions: dict) -> dict:
    return {"schema_version": 1, "summary": "t34 test batch", "actions": list(actions)}


def _post(kind: str = "comment", passage_id: str | None = None) -> dict:
    post = {
        "type": "publish_post",
        "new_thread_title": "t34 thread",
        "kind": kind,
        "body": "A substantive research comment about the containment design.",
    }
    if kind == "finding":
        assert passage_id is not None, "finding posts require a granted passage citation"
        post["citations"] = [{"passage_id": passage_id, "relation": "supports"}]
    return post


def _propose(passage_id: str | None = None) -> dict:
    return {
        "type": "propose_claim",
        "statement": "The double-wall design materially reduces failure risk.",
        "confidence": "medium",
        "evidence": [{"passage_id": passage_id, "relation": "supports", "quote": "double-walled"}]
        if passage_id
        else [],
    }


def _note(content: str = "t34 private note") -> dict:
    return {"type": "write_note", "content": content}


# --- per-action success/failure ----------------------------------------------------


async def test_per_action_outcomes_mixed(session_factory) -> None:
    """Valid batch of 3: accepted post + accepted note + rejected (role-forbidden
    submit_frame for investigator) -> per-action rows, no cross-rollback."""
    room_id = await _seed_room(session_factory, "t34-mixed")
    agent_id = await _seed_agent(session_factory, f"inv-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "INDEPENDENT")
    act_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    await _seed_member(session_factory, run_id, agent_id)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=agent_id,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    batch = _batch(_post(), _note(), {"type": "submit_frame", "scope": "s"})
    ex = await ctrl.execute_batch(batch)
    assert ex.verdict.structural
    assert [o.state for o in ex.outcomes] == ["accepted", "accepted", "rejected"]
    assert ex.outcomes[2].machine_reason == "this action family is not valid in the current phase"

    # Domain rows exist for BOTH accepted actions.
    async with session_factory() as session:
        posts = (
            (
                await session.execute(
                    select(Post).where(
                        Post.run_id == run_id,
                        Post.activation_id == act_id,
                        Post.kind == "comment",
                    )
                )
            )
            .scalars()
            .all()
        )
        notes = (
            (
                await session.execute(
                    select(AgentNote).where(
                        AgentNote.owner_agent_id == agent_id, AgentNote.activation_id == act_id
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(posts) == 1
        assert len(notes) == 1
        # No frame post (the rejected action) was created.
        frames = (
            (await session.execute(select(Post).where(Post.run_id == run_id, Post.kind == "framing")))
            .scalars()
            .all()
        )
        assert frames == []


# --- no partial schema-invalid batch -----------------------------------------------


async def test_invalid_batch_zero_effects(session_factory) -> None:
    """Structurally invalid batch (5 actions > max 4) -> NOTHING committed."""
    room_id = await _seed_room(session_factory, "t34-invalid")
    agent_id = await _seed_agent(session_factory, f"inv-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "INDEPENDENT")
    act_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    await _seed_member(session_factory, run_id, agent_id)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=agent_id,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    # 5 valid actions — individually fine, structurally invalid as a batch.
    ex = await ctrl.execute_batch(_batch(*[_post() for _ in range(5)]))
    assert ex.verdict.structural is False
    assert ex.verdict.reason == "structural_rejection"
    assert ex.outcomes == []

    async with session_factory() as session:
        n_posts = (await session.execute(select(Post).where(Post.run_id == run_id))).scalars().all()
        n_notes = (
            (await session.execute(select(AgentNote).where(AgentNote.owner_agent_id == agent_id)))
            .scalars()
            .all()
        )
        assert n_posts == []
        assert n_notes == []


async def test_malformed_action_zero_effects(session_factory) -> None:
    """A batch where one action fails schema validation -> nothing commits,
    even if a preceding action would have been accepted."""
    room_id = await _seed_room(session_factory, "t34-malformed")
    agent_id = await _seed_agent(session_factory, f"inv-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "INDEPENDENT")
    act_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    await _seed_member(session_factory, run_id, agent_id)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=agent_id,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    bad = _batch(_note(), {"type": "publish_post", "body": "too short"})  # body < min 1
    ex = await ctrl.execute_batch(bad)
    assert ex.verdict.structural is False
    async with session_factory() as session:
        n_notes = (
            (await session.execute(select(AgentNote).where(AgentNote.owner_agent_id == agent_id)))
            .scalars()
            .all()
        )
        assert n_notes == []


# --- later rejection preserves earlier effects -------------------------------------


async def test_later_rejection_preserves_earlier(session_factory) -> None:
    """Accepted propose_claim (action 0) + stale-version revise (action 1,
    reference check fails) -> the claim from action 0 survives."""
    room_id = await _seed_room(session_factory, "t34-preserve")
    author = await _seed_agent(session_factory, f"inv-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "INDEPENDENT")
    act_id = await _seed_activation(session_factory, room_id, author, run_id)
    await _seed_member(session_factory, run_id, author)
    pid = await _seed_passage_granted(session_factory, room_id, run_id, author)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=author,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    batch = _batch(
        _propose(pid),
        {
            "type": "revise_claim",
            "claim_id": uid(),  # unknown claim -> not_found rejection
            "expected_version": "v1",
            "statement": "A revised statement of the claim that is longer.",
            "confidence": "medium",
            "rationale": "New evidence shows the effect is smaller.",
        },
    )
    ex = await ctrl.execute_batch(batch)
    assert [o.state for o in ex.outcomes] == ["accepted", "rejected"]
    assert ex.outcomes[1].machine_reason == "not_found"
    first_claim_id = ex.outcomes[0].result["claim_id"]
    async with session_factory() as session:
        claim = (await session.execute(select(Claim).where(Claim.id == first_claim_id))).scalar_one()
        assert claim.current_version == "v1"
        links = (
            (await session.execute(select(EvidenceLink).where(EvidenceLink.claim_id == first_claim_id)))
            .scalars()
            .all()
        )
        assert len(links) == 1
        # The rejected action created no claim version.
        v2 = (
            (await session.execute(select(ClaimVersion).where(ClaimVersion.claim_id == first_claim_id)))
            .scalars()
            .all()
        )
        assert [v.version for v in v2] == ["v1"]


# --- ownership ----------------------------------------------------------------------


async def test_revise_foreign_claim_ownership_denied(session_factory) -> None:
    room_id = await _seed_room(session_factory, "t34-ownership")
    owner = await _seed_agent(session_factory, f"own-{runid()}")
    stranger = await _seed_agent(session_factory, f"str-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "INDEPENDENT")
    await _seed_member(session_factory, run_id, owner)
    await _seed_member(session_factory, run_id, stranger)
    act_id = await _seed_activation(session_factory, room_id, stranger, run_id)
    cid, _ = await _seed_claim(session_factory, room_id, run_id, owner)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=stranger,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    ex = await ctrl.execute_batch(
        _batch(
            {
                "type": "revise_claim",
                "claim_id": cid,
                "expected_version": "v1",
                "statement": "A revised statement written by a stranger.",
                "confidence": "medium",
                "rationale": "I believe the effect is actually larger.",
            }
        )
    )
    assert [o.state for o in ex.outcomes] == ["rejected"]
    assert ex.outcomes[0].machine_reason == "ownership_denied"
    async with session_factory() as session:
        claim = (await session.execute(select(Claim).where(Claim.id == cid))).scalar_one()
        assert claim.current_version == "v1"


# --- version conflict -----------------------------------------------------------------


async def test_stale_version_conflict(session_factory) -> None:
    room_id = await _seed_room(session_factory, "t34-version")
    owner = await _seed_agent(session_factory, f"own-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "CROSS_EXAM")
    await _seed_member(session_factory, run_id, owner)
    act_id = await _seed_activation(session_factory, room_id, owner, run_id)
    cid, _ = await _seed_claim(session_factory, room_id, run_id, owner)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=owner,
        role=Role.investigator,
        phase="CROSS_EXAM",
    )
    ex = await ctrl.execute_batch(
        _batch(
            {
                "type": "withdraw_claim",
                "claim_id": cid,
                "expected_version": "v9",  # stale
                "rationale": "Withdrawn for accuracy.",
            }
        )
    )
    assert [o.state for o in ex.outcomes] == ["rejected"]
    assert ex.outcomes[0].machine_reason == "version_conflict"
    async with session_factory() as session:
        claim = (await session.execute(select(Claim).where(Claim.id == cid))).scalar_one()
        assert claim.withdrawn is False


# --- uniform not_found -----------------------------------------------------------------


async def test_not_found_uniform_missing_vs_other_run(session_factory) -> None:
    """Missing claim and other-run claim both -> the same rejection reason."""
    room_id = await _seed_room(session_factory, "t34-uniform")
    owner = await _seed_agent(session_factory, f"own-{runid()}")
    run_a = await _seed_run(session_factory, room_id, "CROSS_EXAM")
    # One non-terminal run per room (uq_runs_one_nonterminal_per_room): the
    # foreign-run claim lives in a TERMINAL run.
    run_b = await _seed_run(session_factory, room_id, "CROSS_EXAM", state="completed")
    await _seed_member(session_factory, run_a, owner)
    act_id = await _seed_activation(session_factory, room_id, owner, run_a)
    other_cid, _ = await _seed_claim(session_factory, room_id, run_b, owner)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_a,
        activation_id=act_id,
        agent_id=owner,
        role=Role.investigator,
        phase="CROSS_EXAM",
    )
    missing = await ctrl.execute_batch(
        _batch(
            {
                "type": "withdraw_claim",
                "claim_id": uid(),
                "expected_version": "v1",
                "rationale": "Withdrawn.",
            }
        )
    )
    foreign = await ctrl.execute_batch(
        _batch(
            {
                "type": "withdraw_claim",
                "claim_id": other_cid,
                "expected_version": "v1",
                "rationale": "Withdrawn.",
            }
        )
    )
    assert missing.outcomes[0].machine_reason == foreign.outcomes[0].machine_reason == "not_found"


# --- yield / tool_request (config-scoped) ---------------------------------------------


async def test_yield_config_scoped(session_factory) -> None:
    room_id = await _seed_room(session_factory, "t34-yield")
    agent_id = await _seed_agent(session_factory, f"inv-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "INDEPENDENT")
    act_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    await _seed_member(session_factory, run_id, agent_id)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=agent_id,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    ex = await ctrl.execute_batch(_batch({"type": "yield", "reason": "budget spent"}))
    assert [o.state for o in ex.outcomes] == ["accepted"]
    assert ex.yield_reason == "budget spent"
    assert ex.outcomes[0].event_id is None  # config-scoped: no room_seq event


async def test_tool_request_accepted_for_workflow(session_factory) -> None:
    room_id = await _seed_room(session_factory, "t34-tool")
    agent_id = await _seed_agent(session_factory, f"inv-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "INDEPENDENT")
    act_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    await _seed_member(session_factory, run_id, agent_id)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=agent_id,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    ex = await ctrl.execute_batch(
        _batch(
            _note(), {"type": "tool_request", "tool": "web_search", "args": {"query": "reactor containment"}}
        )
    )
    assert [o.state for o in ex.outcomes] == ["accepted", "accepted"]
    assert ex.tool_request is not None
    assert ex.tool_request.tool == "web_search"


# --- synthesis ------------------------------------------------------------------------


async def _set_claim_status(session_factory, claim_id: str, version: str, status: str) -> None:
    """Promote a seeded claim's current version to ``status`` (test helper)."""
    async with session_factory() as session:
        cv = (
            await session.execute(
                select(ClaimVersion).where(ClaimVersion.claim_id == claim_id, ClaimVersion.version == version)
            )
        ).scalar_one()
        cv.computed_status = status
        await session.commit()


async def test_submit_synthesis_sole_action(session_factory) -> None:
    room_id = await _seed_room(session_factory, "t34-synth")
    synth = await _seed_agent(session_factory, f"syn-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "SYNTHESIS")
    await _seed_member(session_factory, run_id, synth, "synthesizer")
    act_id = await _seed_activation(session_factory, room_id, synth, run_id)
    cid, v1 = await _seed_claim(session_factory, room_id, run_id, synth)
    # T6.4 §18.2: a supported finding must rest on a SUPPORTED claim —
    # promote the seeded (proposed) claim as a real run's debate would.
    await _set_claim_status(session_factory, cid, v1, "supported")

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=synth,
        role=Role.synthesizer,
        phase="SYNTHESIS",
    )
    ex = await ctrl.execute_batch(
        _batch(
            {
                "type": "submit_synthesis",
                "synthesis": {
                    "question": "Does the double-wall design reduce failure risk?",
                    "supported_findings": [
                        {
                            "statement": "The double-wall design reduces failure risk.",
                            "claim_refs": [{"claim_id": cid}],
                        }
                    ],
                    "contested_or_unresolved": [],
                    "open_questions": [],
                    "evidence_gaps": [],
                    "method_notes": [],
                },
            }
        )
    )
    assert [o.state for o in ex.outcomes] == ["accepted"]
    artifact_id = ex.outcomes[0].result["artifact_id"]
    async with session_factory() as session:
        art = (
            await session.execute(select(SynthesisArtifact).where(SynthesisArtifact.id == artifact_id))
        ).scalar_one()
        assert art.state == "complete"
        assert art.referenced_seq >= 1
        # The persisted synthesis.completed event must carry the real
        # result fields (finding_count/artifact_id), not the pre-apply
        # skeleton defaults — MutationService reads req.payload after apply.
        ev = (
            await session.execute(
                select(Event).where(Event.activation_id == act_id, Event.event_type == "synthesis.completed")
            )
        ).scalar_one()
        assert ev.payload["artifact_id"] == artifact_id
        assert ev.payload["finding_count"] == 1


async def test_synthesis_rejects_unsupported_claim(session_factory) -> None:
    """T6.4 §18.2 T-SYN-1 (live path): a supported finding grounded in a
    non-supported claim (here: the seeded claim is still ``proposed``) is
    rejected with a stable machine reason — no artifact persists."""
    room_id = await _seed_room(session_factory, "t34-synth-reject")
    synth = await _seed_agent(session_factory, f"syn-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "SYNTHESIS")
    await _seed_member(session_factory, run_id, synth, "synthesizer")
    act_id = await _seed_activation(session_factory, room_id, synth, run_id)
    cid, _ = await _seed_claim(session_factory, room_id, run_id, synth)  # stays proposed

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=synth,
        role=Role.synthesizer,
        phase="SYNTHESIS",
    )
    ex = await ctrl.execute_batch(
        _batch(
            {
                "type": "submit_synthesis",
                "synthesis": {
                    "question": "Does the double-wall design reduce failure risk?",
                    "supported_findings": [
                        {"statement": "The design reduces failure risk.", "claim_refs": [{"claim_id": cid}]}
                    ],
                    "contested_or_unresolved": [],
                    "open_questions": [],
                    "evidence_gaps": [],
                    "method_notes": [],
                },
            }
        )
    )
    assert [o.state for o in ex.outcomes] == ["rejected"]
    # Stable machine reason + no artifact committed.
    assert ex.outcomes[0].machine_reason is not None
    async with session_factory() as session:
        n = (
            (await session.execute(select(SynthesisArtifact).where(SynthesisArtifact.run_id == run_id)))
            .scalars()
            .all()
        )
        assert n == []


async def test_synthesis_rejects_missing_claim_ref(session_factory) -> None:
    """T6.4 §18.2: a supported finding citing a claim id that does not
    exist is rejected (reference integrity)."""
    room_id = await _seed_room(session_factory, "t34-synth-missing")
    synth = await _seed_agent(session_factory, f"syn-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "SYNTHESIS")
    await _seed_member(session_factory, run_id, synth, "synthesizer")
    act_id = await _seed_activation(session_factory, room_id, synth, run_id)
    bogus = uid()

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=synth,
        role=Role.synthesizer,
        phase="SYNTHESIS",
    )
    ex = await ctrl.execute_batch(
        _batch(
            {
                "type": "submit_synthesis",
                "synthesis": {
                    "question": "Does the double-wall design reduce failure risk?",
                    "supported_findings": [
                        {"statement": "The design reduces failure risk.", "claim_refs": [{"claim_id": bogus}]}
                    ],
                    "contested_or_unresolved": [],
                    "open_questions": [],
                    "evidence_gaps": [],
                    "method_notes": [],
                },
            }
        )
    )
    assert [o.state for o in ex.outcomes] == ["rejected"]
    async with session_factory() as session:
        n = (
            (await session.execute(select(SynthesisArtifact).where(SynthesisArtifact.run_id == run_id)))
            .scalars()
            .all()
        )
        assert n == []


# --- T8.5: §18.2 rejection reasons persisted + surfaced as repair feedback -----


async def test_rejected_synthesis_persists_reasons_as_repair_feedback(session_factory) -> None:
    """T8.5 / §18.3: a §18.2-rejected ``submit_synthesis`` persists its stable
    reason codes on the rejected outcome (``result_ref``, server-side detail —
    the wire still carries the fixed machine reason) so the context loader can
    render them as trusted repair feedback in the synthesizer's NEXT decision.
    Without this the model re-emits blind (RERUN 2: 4 identical rejections,
    0 artifacts)."""
    from agora.db.models import ActionOutcome, ModelProfile, ModelProfileVersion
    from agora.runtime.context_loader import load_context_inputs

    room_id = await _seed_room(session_factory, "t85-synth-repair")
    synth = await _seed_agent(session_factory, f"syn-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "SYNTHESIS")
    # load_context_inputs requires a frozen profile version on the member.
    vid = uid()
    async with session_factory() as session:
        pid = uid()
        session.add(ModelProfile(id=pid, name=f"fake-{pid[:8]}", enabled=True))
        await session.flush()
        session.add(
            ModelProfileVersion(
                id=vid,
                profile_id=pid,
                version="v1",
                endpoint="fake",
                model_id="fake-model",
                temperature=0.2,
                top_p=1.0,
                input_limit=32000,
                output_limit=2048,
                output_mode="chat",
                fingerprint="f" * 16,
            )
        )
        await session.commit()
    await _seed_member(session_factory, run_id, synth, "synthesizer")
    async with session_factory() as session:
        await session.execute(
            text("UPDATE run_members SET profile_version_id = :vid WHERE run_id = :rid"),
            {"vid": vid, "rid": run_id},
        )
        await session.commit()
    act_id = await _seed_activation(session_factory, room_id, synth, run_id)
    cid, _ = await _seed_claim(session_factory, room_id, run_id, synth)  # stays proposed

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=synth,
        role=Role.synthesizer,
        phase="SYNTHESIS",
    )
    ex = await ctrl.execute_batch(
        _batch(
            {
                "type": "submit_synthesis",
                "synthesis": {
                    "question": "Does the double-wall design reduce failure risk?",
                    "supported_findings": [
                        {"statement": "The design reduces failure risk.", "claim_refs": [{"claim_id": cid}]}
                    ],
                    "contested_or_unresolved": [],
                    "open_questions": [],
                    "evidence_gaps": [],
                    "method_notes": [],
                },
            }
        )
    )
    assert [o.state for o in ex.outcomes] == ["rejected"]
    # The wire machine reason is still the FIXED code (never the details).
    assert ex.outcomes[0].machine_reason == "validation_error"

    # The rejected outcome row persists the §18.2 reason codes (server-side).
    import json

    async with session_factory() as session:
        row = (
            await session.execute(
                select(ActionOutcome).where(
                    ActionOutcome.activation_id == act_id,
                    ActionOutcome.state == "rejected",
                    ActionOutcome.machine_reason == "validation_error",
                )
            )
        ).scalar_one()
    assert row.result_ref is not None
    reasons = json.loads(row.result_ref)
    assert isinstance(reasons, list)
    assert "contested_in_supported" in reasons

    # The context loader surfaces them as trusted repair feedback for the
    # synthesizer's next decision (so the model re-emits informed).
    async with session_factory() as session:
        inputs, _profile = await load_context_inputs(
            session,
            room_id=room_id,
            run_id=run_id,
            activation_id=act_id,
            agent_id=synth,
            role=Role.synthesizer,
            platform_instructions="PLATFORM",
            action_schema="SCHEMA",
        )
    assert inputs.repair_feedback is not None
    assert "REJECTED" in inputs.repair_feedback
    assert "contested_in_supported" in inputs.repair_feedback


# --- challenge / assess (auditor) ------------------------------------------------------


async def test_challenge_then_assess(session_factory) -> None:
    room_id = await _seed_room(session_factory, "t34-challenge")
    author = await _seed_agent(session_factory, f"own-{runid()}")
    auditor = await _seed_agent(session_factory, f"aud-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "CROSS_EXAM")
    await _seed_member(session_factory, run_id, author, "investigator")
    await _seed_member(session_factory, run_id, auditor, "auditor")
    cid, v1 = await _seed_claim(session_factory, room_id, run_id, author)

    # Critic raises an objection.
    act_critic = await _seed_activation(session_factory, room_id, auditor, run_id, state="completed")
    critic = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_critic,
        agent_id=auditor,
        role=Role.critic,
        phase="CROSS_EXAM",
    )
    ex = await critic.execute_batch(
        _batch(
            {
                "type": "challenge_claim",
                "claim_id": cid,
                "claim_version": v1,
                "objection_type": "unsupported",
                "rationale": "No cited evidence supports this specific claim.",
            }
        )
    )
    assert [o.state for o in ex.outcomes] == ["accepted"]
    objection_id = ex.outcomes[0].result["objection_id"]

    async with session_factory() as session:
        obj = (await session.execute(select(Objection).where(Objection.id == objection_id))).scalar_one()
        assert obj.disposition == "open"
        cv = (await session.execute(select(ClaimVersion).where(ClaimVersion.claim_id == cid))).scalar_one()
        assert cv.computed_status == "contested"

    # Auditor assesses (upholds) the objection.
    act_aud = await _seed_activation(session_factory, room_id, auditor, run_id)
    auditor_ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_aud,
        agent_id=auditor,
        role=Role.auditor,
        phase="CROSS_EXAM",
    )
    ex2 = await auditor_ctrl.execute_batch(
        _batch(
            {
                "type": "assess",
                "target_type": "objection",
                "target_id": objection_id,
                "verdict": "upheld",
                "rationale": "The objection is well-founded on the record.",
            }
        )
    )
    assert [o.state for o in ex2.outcomes] == ["accepted"]
    assert ex2.outcomes[0].result["assessment_id"]


# --- thread creation -------------------------------------------------------------------


async def test_new_thread_created(session_factory) -> None:
    room_id = await _seed_room(session_factory, "t34-thread")
    agent_id = await _seed_agent(session_factory, f"inv-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "INDEPENDENT")
    act_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    await _seed_member(session_factory, run_id, agent_id)
    passage_id = await _seed_passage_granted(session_factory, room_id, run_id, agent_id)

    ctrl = _controller(
        session_factory,
        room_id=room_id,
        run_id=run_id,
        activation_id=act_id,
        agent_id=agent_id,
        role=Role.investigator,
        phase="INDEPENDENT",
    )
    ex = await ctrl.execute_batch(_batch(_post(kind="finding", passage_id=passage_id)))
    assert [o.state for o in ex.outcomes] == ["accepted"]
    thread_id = ex.outcomes[0].result["thread_id"]
    async with session_factory() as session:
        thr = (await session.execute(select(Thread).where(Thread.id == thread_id))).scalar_one()
        assert thr.title == "t34 thread"
        post = (
            await session.execute(select(Post).where(Post.id == ex.outcomes[0].result["post_id"]))
        ).scalar_one()
        assert post.thread_id == thread_id


async def test_research_investigator_prompt_carries_evidence_duty(session_factory) -> None:
    """Evidence-backed finding harness: the research investigator's role
    instructions carry the fetch→cite duty by default (not frame-dependent).
    Other research roles keep the bare role value."""
    from agora.db.models import ModelProfile, ModelProfileVersion
    from agora.runtime.context_loader import load_context_inputs

    room_id = await _seed_room(session_factory, "t-evidence-duty")
    inv = await _seed_agent(session_factory, f"inv-{runid()}")
    run_id = await _seed_run(session_factory, room_id, "INDEPENDENT")
    vid = uid()
    async with session_factory() as session:
        pid = uid()
        session.add(ModelProfile(id=pid, name=f"fake-{pid[:8]}", enabled=True))
        await session.flush()
        session.add(
            ModelProfileVersion(
                id=vid,
                profile_id=pid,
                version="v1",
                endpoint="fake",
                model_id="fake-model",
                temperature=0.2,
                top_p=1.0,
                input_limit=32000,
                output_limit=2048,
                output_mode="chat",
                fingerprint="f" * 16,
            )
        )
        await session.commit()
    await _seed_member(session_factory, run_id, inv, "investigator")
    async with session_factory() as session:
        await session.execute(
            text("UPDATE run_members SET profile_version_id = :vid WHERE run_id = :rid"),
            {"vid": vid, "rid": run_id},
        )
        await session.commit()
    act_id = await _seed_activation(session_factory, room_id, inv, run_id)

    async with session_factory() as session:
        inputs, _profile = await load_context_inputs(
            session,
            room_id=room_id,
            run_id=run_id,
            activation_id=act_id,
            agent_id=inv,
            role=Role.investigator,
            platform_instructions="platform",
            action_schema="schema",
        )
    assert inputs.role_instructions.startswith("investigator")
    assert "fetch_url" in inputs.role_instructions
    assert "citation" in inputs.role_instructions.lower()
