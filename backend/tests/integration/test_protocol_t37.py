"""T3.7 acceptance (spec §14.5, §18.1, §7.2): the protocol coordinator.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
No LLM traffic (the coordinator is pure state-machine + transaction logic).

Mandatory assertions exercised here:
  T-PHASE-1   a RUNNING prior-phase activation is fenced at COMMIT: after a
              transition bumps the generation, its research write (carrying
              the stale-generation activation_id) is rejected with
              ``phase_mismatch`` by the generation gate in
              ``MutationService._validate_defaults`` (the §7.6 restricted
              finalization stays the only allowed path). Meanwhile a QUEUED
              prior-phase activation is cancelled by the fence and never
              dispatches.
  transition  FRAMING -> INDEPENDENT -> PUBLISH -> CROSS_EXAM walks the
              state machine: each transition bumps ``phase_generation``,
              emits exactly one ``phase.transitioned`` event, and creates the
              new generation's ``PhaseAssignment`` rows + ``phase_entry``
              wakes for the §14.3/§14.4 entry actors. PUBLISH (a system
              phase) creates no agent assignments.
  T-IDEM      the transition is ONE logical effect with the §7.2 stable key
              ``run:<id>:phase:<gen>:transition``: re-executing the identical
              effect is a dedup replay (replayed=True), one event, one
              assignment, one wake.
  dispatch    run-start dispatch (debate) seeds FRAMING gen 1 for the chair
              and is idempotent (a retried dispatch cannot double-seed).
  T-GAP       a full fake run to DONE builds the §18.1 gap report from
              AUTHORITATIVE state with STRUCTURAL support: a finding is
              "supported" only with a claim AND evidence; a material
              objection moves a finding to "Contested or unresolved"; a
              finding with neither claim nor evidence is an evidence gap,
              never "supported". The closure snapshot persists exactly once
              (idempotent by run).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    Claim,
    ClaimStatus,
    ClaimVersion,
    Confidence,
    Event,
    EvidenceLink,
    EvidenceRelation,
    Objection,
    ObjectionDisposition,
    Passage,
    PhaseAssignment,
    Post,
    PostKind,
    ProtocolRole,
    Room,
    RoomStatus,
    Run,
    RunClosure,
    RunMember,
    RunState,
    Source,
    SourceVersion,
    WakeItem,
)
from agora.db.session import make_engine, make_session_factory
from agora.protocol.transitions import TransitionReason
from agora.services.mutations import SYSTEM_STATE_ID, MutationRequest, MutationService
from agora.services.protocol import ProtocolCoordinator
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


# --- fixtures --------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- seeds -------------------------------------------------------------------------


async def _seed_room(session_factory, *, title: str, mode: str = "debate", status: str = "running") -> str:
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


async def _seed_run(
    session_factory,
    room_id: str,
    *,
    phase: str = "FRAMING",
    generation: int = 1,
    state: str = "active",
    config: dict | None = None,
) -> str:
    snap = (
        config
        if config is not None
        else {
            "mode": "debate",
            "framing_actor": "chair",
            "phase_caps": {"framing": 2, "independent": 3, "cross_exam": 2, "followup": 2, "synthesis": 2},
            "budget": {"max_tokens": 100_000},
        }
    )
    r = Run(
        id=uid(),
        room_id=room_id,
        state=RunState(state),
        phase=phase,
        phase_generation=generation,
        config_snapshot=snap,
        budget=snap.get("budget", {"max_tokens": 100_000}),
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
        session.add(
            RunMember(
                id=uid(),
                run_id=run_id,
                agent_id=agent_id,
                frozen_role=role,
            )
        )
        await session.commit()


async def _seed_activation(
    session_factory, room_id: str, agent_id: str, run_id: str, *, generation: int = 1
) -> str:
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        a = Activation(
            id=uid(),
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=generation,
            wake_ids=[],
            workflow_id=None,
            state=ActivationState.queued,
        )
        session.add(a)
        await session.commit()
        return a.id


async def _seed_debate_run(session_factory) -> tuple[str, str, dict[str, str], str]:
    """Room (running) + 5-agent debate run (FRAMING gen 1) + members.
    Returns (room_id, run_id, {role: agent_id}, chair_agent_id)."""
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, title=f"t37-{tag}", mode="debate", status="running")
    run_id = await _seed_run(session_factory, room_id, phase="FRAMING", generation=1)
    members: dict[str, str] = {}
    for role in ("chair", "investigator", "critic", "auditor", "synthesizer"):
        agent_id = await _seed_agent(session_factory, f"{role}-{tag}")
        await _seed_member(session_factory, run_id, agent_id, ProtocolRole(role))
        members[role] = agent_id
    return room_id, run_id, members, members["chair"]


# --- T-PHASE-1: a running prior-phase activation is fenced at commit --------------


async def test_running_prior_phase_activation_is_fenced(session_factory) -> None:
    """T-PHASE-1: after a transition bumps the generation, a RUNNING
    prior-phase activation is fenced — its research write is rejected with
    ``phase_mismatch`` (nothing commits) — while a QUEUED prior-phase
    activation is cancelled by the fence and never dispatches."""
    room_id = await _seed_room(
        session_factory, title=f"t37-fence-{uuid.uuid4().hex[:8]}", mode="research", status="running"
    )
    run_id = await _seed_run(session_factory, room_id, phase="INDEPENDENT", generation=1)
    writer_agent = await _seed_agent(session_factory, f"writer-{uuid.uuid4().hex[:6]}")
    queued_agent = await _seed_agent(session_factory, f"queued-{uuid.uuid4().hex[:6]}")
    await _seed_member(session_factory, run_id, writer_agent, ProtocolRole.investigator)
    await _seed_member(session_factory, run_id, queued_agent, ProtocolRole.investigator)

    writer_act = await _seed_activation(session_factory, room_id, writer_agent, run_id, generation=1)
    queued_act = await _seed_activation(session_factory, room_id, queued_agent, run_id, generation=1)
    # Legitimately move the writer activation to RUNNING (queued -> running).
    svc = MutationService(session_factory)
    await svc.start_activation(room_id=room_id, activation_id=writer_act)
    async with session_factory() as session:
        w = (await session.execute(select(Activation).where(Activation.id == writer_act))).scalar_one()
        assert w.state is ActivationState.running

    # The transition bumps gen 1 -> 2 and fences the prior generation.
    coord = ProtocolCoordinator(session_factory)
    result = await coord.transition(room_id=room_id, run_id=run_id, reason=TransitionReason.phase_complete)
    assert not isinstance(result, DomainError), result
    assert result.to_phase == "PUBLISH"
    assert result.phase_generation == 2

    # The QUEUED prior-phase activation is cancelled (fence).
    async with session_factory() as session:
        q = (await session.execute(select(Activation).where(Activation.id == queued_act))).scalar_one()
        assert q.state is ActivationState.cancelled
        w2 = (await session.execute(select(Activation).where(Activation.id == writer_act))).scalar_one()
        assert w2.state is ActivationState.running  # fenced, NOT cancelled

    # The RUNNING stale activation's research write is fenced at the gate.
    post_written: dict[str, str] = {}

    async def research_write(session) -> None:
        post = Post(
            id=uid(),
            room_id=room_id,
            run_id=run_id,
            activation_id=writer_act,
            author="writer",
            kind=PostKind.finding,
            body="stale-generation finding that must not commit",
        )
        session.add(post)
        post_written["id"] = post.id

    fence_req = MutationRequest(
        room_id=room_id,
        effect_key=f"act:{writer_act}:stale-write",
        input={"body": "stale-generation finding"},
        actor_type="agent",
        actor_id=writer_agent,
        event_type="post.created",
        payload={"activation_id": writer_act},
        apply=research_write,
        run_id=run_id,
        activation_id=writer_act,
    )
    outcome = await svc.execute(fence_req)
    assert isinstance(outcome, DomainError), f"expected phase_mismatch, got {outcome!r}"
    assert outcome.code == ErrorCode.phase_mismatch
    # Nothing committed: the stale post does not exist.
    async with session_factory() as session:
        n_posts = (
            await session.execute(
                select(func.count(Post.id)).where(
                    Post.activation_id == writer_act, Post.kind == PostKind.finding
                )
            )
        ).scalar_one()
    assert n_posts == 0


# --- transition: forward walk bumps generation + seeds entry actors ---------------


async def test_forward_transitions_bump_generation_and_seed_entries(session_factory) -> None:
    """§14.1/§14.3/§14.5: FRAMING -> INDEPENDENT -> PUBLISH -> CROSS_EXAM.
    Each transition bumps the generation, emits one event, and seeds the
    entry actors; PUBLISH (a system phase) seeds no agent assignments."""
    room_id, run_id, members, _ = await _seed_debate_run(session_factory)
    coord = ProtocolCoordinator(session_factory)

    # 1) FRAMING -> INDEPENDENT (frame accepted): investigators wake.
    r1 = await coord.transition(room_id=room_id, run_id=run_id, reason=TransitionReason.frame_accepted)
    assert not isinstance(r1, DomainError), r1
    assert r1.from_phase == "FRAMING" and r1.to_phase == "INDEPENDENT"
    assert r1.phase_generation == 2

    # 2) INDEPENDENT -> PUBLISH (phase complete): system phase, no entry agents.
    r2 = await coord.transition(room_id=room_id, run_id=run_id, reason=TransitionReason.phase_complete)
    assert not isinstance(r2, DomainError), r2
    assert r2.to_phase == "PUBLISH" and r2.phase_generation == 3
    assert r2.assignments == 0 and r2.wakes == 0

    # 3) PUBLISH -> CROSS_EXAM (phase complete): the reviewer set wakes.
    r3 = await coord.transition(room_id=room_id, run_id=run_id, reason=TransitionReason.phase_complete)
    assert not isinstance(r3, DomainError), r3
    assert r3.to_phase == "CROSS_EXAM" and r3.phase_generation == 4
    # investigator + critic + auditor = 3 entry actors.
    assert r3.assignments == 3 and r3.wakes == 3

    async with session_factory() as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        assert run.phase == "CROSS_EXAM" and run.phase_generation == 4

        # Exactly one phase.transitioned event per completed generation.
        events = (
            (
                await session.execute(
                    select(Event).where(
                        Event.room_id == room_id,
                        Event.run_id == run_id,
                        Event.event_type == "phase.transitioned",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(events) == 3
        assert [e.payload["to_phase"] for e in sorted(events, key=lambda e: e.room_seq)] == [
            "INDEPENDENT",
            "PUBLISH",
            "CROSS_EXAM",
        ]

        # INDEPENDENT gen-2 assignment for the sole investigator.
        ind = (
            (
                await session.execute(
                    select(PhaseAssignment).where(
                        PhaseAssignment.run_id == run_id,
                        PhaseAssignment.phase == "INDEPENDENT",
                        PhaseAssignment.phase_generation == 2,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(ind) == 1
        assert ind[0].agent_id == members["investigator"]
        assert ind[0].role is ProtocolRole.investigator

        # PUBLISH seeds no agent assignment (system phase).
        pub = (
            (
                await session.execute(
                    select(PhaseAssignment).where(
                        PhaseAssignment.run_id == run_id, PhaseAssignment.phase == "PUBLISH"
                    )
                )
            )
            .scalars()
            .all()
        )
        assert pub == []

        # CROSS_EXAM gen-4 assignments for the reviewer set.
        ce = (
            (
                await session.execute(
                    select(PhaseAssignment).where(
                        PhaseAssignment.run_id == run_id,
                        PhaseAssignment.phase == "CROSS_EXAM",
                        PhaseAssignment.phase_generation == 4,
                    )
                )
            )
            .scalars()
            .all()
        )
        ce_agents = {a.agent_id for a in ce}
        assert ce_agents == {members["investigator"], members["critic"], members["auditor"]}
        assert len(ce) == 3

        # Entry wakes mirror the assignments (reason phase_entry).
        ce_wakes = (
            (
                await session.execute(
                    select(WakeItem).where(
                        WakeItem.room_id == room_id,
                        WakeItem.run_id == run_id,
                        WakeItem.reason == "phase_entry",
                        WakeItem.ref_assignment.like(f"phase:{run_id}:4:%"),
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(ce_wakes) == 3
        assert {w.agent_id for w in ce_wakes} == ce_agents


# --- T-IDEM: one §7.2 stable-key effect, dedup replay -----------------------------


async def test_transition_is_idempotent_by_stable_key(session_factory) -> None:
    """T-IDEM / §7.2: the transition is ONE effect keyed
    ``run:<id>:phase:<gen>:transition``. Re-executing the identical effect is
    a dedup replay (replayed=True); exactly one event/assignment/wake."""
    room_id = await _seed_room(
        session_factory, title=f"t37-idem-{uuid.uuid4().hex[:8]}", mode="research", status="running"
    )
    run_id = await _seed_run(session_factory, room_id, phase="INDEPENDENT", generation=1)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:6]}")
    await _seed_member(session_factory, run_id, agent_id, ProtocolRole.investigator)

    effect_key = ProtocolCoordinator.transition_effect_key(run_id, 2)
    assert effect_key == f"run:{run_id}:phase:2:transition"
    svc = MutationService(session_factory)

    async def apply_transition(session) -> None:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        run.phase_generation = 2
        run.phase = "PUBLISH"
        session.add(
            PhaseAssignment(
                id=uid(),
                run_id=run_id,
                room_id=room_id,
                agent_id=agent_id,
                phase="PUBLISH",
                phase_generation=2,
                role=ProtocolRole.investigator,
                cap=3,
            )
        )
        session.add(
            WakeItem(
                id=uid(),
                room_id=room_id,
                run_id=run_id,
                agent_id=agent_id,
                reason="phase_entry",
                ref_assignment=f"phase:{run_id}:2:{agent_id}",
                priority=0,
            )
        )

    def build_req() -> MutationRequest:
        return MutationRequest(
            room_id=room_id,
            effect_key=effect_key,
            input={"reason": "phase_complete", "snapshot": {}},
            actor_type="system",
            actor_id="protocol-coordinator",
            event_type="phase.transitioned",
            payload={"run_id": run_id, "to_phase": "PUBLISH", "phase_generation": 2},
            apply=apply_transition,
            run_id=run_id,
        )

    first = await svc.execute(build_req())
    assert not isinstance(first, DomainError), first
    assert first.replayed is False
    first_seq = first.room_seq

    second = await svc.execute(build_req())
    assert not isinstance(second, DomainError), second
    assert second.replayed is True
    assert second.room_seq == first_seq  # same event, no duplicate

    async with session_factory() as session:
        n_events = (
            await session.execute(
                select(func.count(Event.id)).where(
                    Event.room_id == room_id,
                    Event.run_id == run_id,
                    Event.event_type == "phase.transitioned",
                )
            )
        ).scalar_one()
        assert n_events == 1
        n_assign = (
            await session.execute(
                select(func.count(PhaseAssignment.id)).where(
                    PhaseAssignment.run_id == run_id, PhaseAssignment.phase_generation == 2
                )
            )
        ).scalar_one()
        assert n_assign == 1
        n_wakes = (
            await session.execute(
                select(func.count(WakeItem.id)).where(
                    WakeItem.run_id == run_id, WakeItem.ref_assignment == f"phase:{run_id}:2:{agent_id}"
                )
            )
        ).scalar_one()
        assert n_wakes == 1


# --- dispatch: run-start seeds FRAMING (debate) idempotently ----------------------


async def test_dispatch_run_start_debate_seeds_framing_idempotently(session_factory) -> None:
    """Run-start dispatch (debate): the FRAMING chair assignment (gen 1) + one
    phase_entry wake are seeded, and a retried dispatch cannot double-seed."""
    room_id, run_id, members, chair = await _seed_debate_run(session_factory)
    coord = ProtocolCoordinator(session_factory)

    first = await coord.dispatch_run_start(room_id=room_id, run_id=run_id)
    assert not isinstance(first, DomainError), first
    assert first["phase"] == "FRAMING"
    assert first["framing_wakes"] == 1  # debate: the chair frames

    second = await coord.dispatch_run_start(room_id=room_id, run_id=run_id)
    assert not isinstance(second, DomainError), second
    assert second["framing_wakes"] == 1

    async with session_factory() as session:
        assignments = (
            (
                await session.execute(
                    select(PhaseAssignment).where(
                        PhaseAssignment.run_id == run_id,
                        PhaseAssignment.phase == "FRAMING",
                        PhaseAssignment.phase_generation == 1,
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(assignments) == 1  # idempotent: no double-seed
        assert assignments[0].agent_id == chair
        assert assignments[0].role is ProtocolRole.chair
        n_wakes = (
            await session.execute(
                select(func.count(WakeItem.id)).where(
                    WakeItem.run_id == run_id,
                    WakeItem.reason == "phase_entry",
                    WakeItem.ref_assignment == f"phase:{run_id}:1:{chair}",
                )
            )
        ).scalar_one()
        # The receipt dedups the EFFECT: a retried dispatch replays the stored
        # result WITHOUT re-running the apply body, so the wake is created
        # exactly once (no double-seed).
        assert n_wakes == 1


# --- T-GAP: a full fake run to DONE builds a structurally-supported gap report ----


async def _seed_supported_claim(session_factory, room_id: str, run_id: str) -> tuple[str, str]:
    """A claim at v1 with a passage-backed evidence link (a 'supported'
    finding). Returns (claim_id, version)."""
    source_id = uid()
    sv_id = uid()
    passage_id = uid()
    claim_id = uid()
    cv_id = uid()
    async with session_factory() as session:
        session.add(Source(id=source_id, canonical_url=f"https://ex.org/{source_id[:8]}", domain="ex.org"))
        await session.flush()
        session.add(
            SourceVersion(
                id=sv_id,
                source_id=source_id,
                fetch_status="ok",
                normalized_hash="h" * 64,
                normalization_version=1,
                extracted_text="The measured effect was 3.2x over baseline.",
                original_length=40,
                normalized_length=40,
            )
        )
        await session.flush()
        session.add(
            Passage(
                id=passage_id,
                source_version_id=sv_id,
                ordinal=0,
                char_start=0,
                char_end=40,
                text="The measured effect was 3.2x over baseline.",
                tsv="measure | effect | baseline",
            )
        )
        await session.flush()
        session.add(
            Claim(
                id=claim_id,
                room_id=room_id,
                run_id=run_id,
                author="inv",
                current_version="1",
                withdrawn=False,
            )
        )
        await session.flush()
        session.add(
            ClaimVersion(
                id=cv_id,
                claim_id=claim_id,
                version="1",
                statement="The treatment produces a 3.2x effect.",
                confidence=Confidence.medium,
                computed_status=ClaimStatus.proposed,
            )
        )
        await session.flush()
        session.add(
            EvidenceLink(
                id=uid(),
                claim_id=claim_id,
                claim_version="1",
                passage_id=passage_id,
                relation=EvidenceRelation.supports,
                quote="The measured effect was 3.2x over baseline.",
                added_by="inv",
            )
        )
        await session.commit()
    return claim_id, "1"


async def _seed_contested_claim(session_factory, room_id: str, run_id: str) -> tuple[str, str]:
    """A claim at v1 WITH evidence AND a material (open) objection ->
    'Contested or unresolved'. Returns (claim_id, version)."""
    claim_id, version = await _seed_supported_claim(session_factory, room_id, run_id)
    async with session_factory() as session:
        cv = (
            await session.execute(
                select(ClaimVersion).where(ClaimVersion.claim_id == claim_id, ClaimVersion.version == version)
            )
        ).scalar_one()
        session.add(
            Objection(
                id=uid(),
                target_claim_id=claim_id,
                target_claim_version_id=cv.id,
                author="critic",
                typed_issue="overreach",
                rationale="The 3.2x claim exceeds what the single passage supports.",
                disposition=ObjectionDisposition.open,
            )
        )
        await session.commit()
    return claim_id, version


async def _seed_bare_claim(session_factory, room_id: str, run_id: str) -> tuple[str, str]:
    """A claim at v1 with NO evidence -> an evidence gap (never 'supported').
    Returns (claim_id, version)."""
    claim_id = uid()
    async with session_factory() as session:
        session.add(
            Claim(
                id=claim_id,
                room_id=room_id,
                run_id=run_id,
                author="inv",
                current_version="1",
                withdrawn=False,
            )
        )
        session.add(
            ClaimVersion(
                id=uid(),
                claim_id=claim_id,
                version="1",
                statement="The effect generalizes to unseen domains.",
                confidence=Confidence.low,
                computed_status=ClaimStatus.proposed,
            )
        )
        await session.commit()
    return claim_id, "1"


async def test_gap_report_live_run_structural_support(session_factory) -> None:
    """§18.1/§18.2: walk a debate run to DONE, then build the gap report from
    authoritative state. Support is STRUCTURAL — never a false 'supported'."""
    room_id, run_id, members, _ = await _seed_debate_run(session_factory)
    # Framing post = the question; a question post = an open question.
    async with session_factory() as session:
        session.add(
            Post(
                id=uid(),
                room_id=room_id,
                run_id=run_id,
                author="chair",
                kind=PostKind.framing,
                body="Does the treatment effect hold across domains?",
            )
        )
        session.add(
            Post(
                id=uid(),
                room_id=room_id,
                run_id=run_id,
                author="inv",
                kind=PostKind.question,
                body="Is the 3.2x effect stable under the control condition?",
            )
        )
        await session.commit()

    supported_claim, _ = await _seed_supported_claim(session_factory, room_id, run_id)
    contested_claim, _ = await _seed_contested_claim(session_factory, room_id, run_id)
    bare_claim, _ = await _seed_bare_claim(session_factory, room_id, run_id)

    # Walk the state machine to DONE (6 transitions, gen 1 -> 7).
    coord = ProtocolCoordinator(session_factory)
    chain = [
        TransitionReason.frame_accepted,  # FRAMING -> INDEPENDENT
        TransitionReason.phase_complete,  # INDEPENDENT -> PUBLISH
        TransitionReason.phase_complete,  # PUBLISH -> CROSS_EXAM
        TransitionReason.phase_complete,  # CROSS_EXAM -> FOLLOWUP
        TransitionReason.phase_complete,  # FOLLOWUP -> SYNTHESIS
        TransitionReason.synthesis_complete,  # SYNTHESIS -> DONE
    ]
    for reason in chain:
        result = await coord.transition(room_id=room_id, run_id=run_id, reason=reason)
        assert not isinstance(result, DomainError), (reason, result)

    async with session_factory() as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        assert run.phase == "DONE" and run.phase_generation == 7
        assert run.state is RunState.completed
        assert run.stop_reason == "synthesis_complete"

    # Build the report from authoritative state.
    inp = await coord.gap_report_input(room_id=room_id, run_id=run_id)
    assert not isinstance(inp, DomainError), inp
    assert inp.question == "Does the treatment effect hold across domains?"
    assert inp.partial is False  # DONE + synthesis_complete -> complete report

    # Persist the closure exactly once.
    report = await coord.persist_closure(room_id=room_id, run_id=run_id, report_input=inp)
    assert not isinstance(report, DomainError), report
    assert list(report.keys()) == list(
        (
            "Question",
            "Supported findings",
            "Contested or unresolved",
            "Open questions",
            "Evidence gaps",
            "Method notes",
        )
    )

    # Structural support assertions.
    supported_texts = report["Supported findings"]
    assert any("3.2x effect" in t and supported_claim in t for t in supported_texts)
    # The contested claim (has evidence + open objection) is NOT supported.
    assert not any(contested_claim in t for t in supported_texts)
    assert any("exceeds" in t or "3.2x" in t for t in report["Contested or unresolved"])
    # The bare claim (no evidence) is an evidence gap, never supported.
    assert not any(bare_claim in t for t in supported_texts)
    assert any("generalizes" in t for t in report["Evidence gaps"])
    # The open question is carried through.
    assert any("control condition" in q for q in report["Open questions"])
    # Method notes record the completed phases (no free prose).
    assert any("phases completed" in n for n in report["Method notes"])

    # The closure persisted exactly once (idempotent by run).
    again = await coord.persist_closure(room_id=room_id, run_id=run_id, report_input=inp)
    assert not isinstance(again, DomainError), again
    async with session_factory() as session:
        closures = (
            (await session.execute(select(RunClosure).where(RunClosure.run_id == run_id))).scalars().all()
        )
    assert len(closures) == 1
    assert closures[0].partial is False
    assert closures[0].report == report
    # No double closure event.
    async with session_factory() as session:
        n_closure_events = (
            await session.execute(
                select(func.count(Event.id)).where(
                    Event.room_id == room_id, Event.run_id == run_id, Event.event_type == "run.closure"
                )
            )
        ).scalar_one()
    assert n_closure_events == 1


async def test_natural_completion_records_wall_elapsed(session_factory) -> None:
    """§11.6 / ADR-0049: a run that completes via the NATURAL path (synthesis
    complete → DONE, not operator stop) must record ``wall_elapsed_seconds``.
    Before the fix only ``apply_stop`` wrote this column, so every
    synthesis-completed run persisted 0 despite taking real time."""
    room_id, run_id, members, _ = await _seed_debate_run(session_factory)
    # Backdate started_at so active_wall() yields a non-trivial value.
    async with session_factory() as session:
        await session.execute(
            text("UPDATE runs SET started_at = :s WHERE id = :r"),
            {"s": datetime.now(UTC) - timedelta(seconds=42), "r": run_id},
        )
        await session.commit()

    coord = ProtocolCoordinator(session_factory)
    chain = [
        TransitionReason.frame_accepted,  # FRAMING -> INDEPENDENT
        TransitionReason.phase_complete,
        TransitionReason.phase_complete,
        TransitionReason.phase_complete,
        TransitionReason.phase_complete,
        TransitionReason.synthesis_complete,  # SYNTHESIS -> DONE
    ]
    for reason in chain:
        result = await coord.transition(room_id=room_id, run_id=run_id, reason=reason)
        assert not isinstance(result, DomainError), (reason, result)

    async with session_factory() as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        assert run.state is RunState.completed
        assert run.stop_reason == "synthesis_complete"
        assert run.wall_elapsed_seconds is not None
        assert run.wall_elapsed_seconds >= 40.0  # ~42s of active wall time
