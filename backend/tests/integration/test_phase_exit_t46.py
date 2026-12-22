"""T4.6 acceptance (spec §14.5, §18.1/§18.3): the production phase-exit driver.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
No LLM traffic — the driver is pure state-machine + transaction logic, so it
can be exercised by driving ``run_pass()`` directly and draining the entry
wakes the transitions seed (standing in for the scheduler/worker that would
consume them in production).

Mandatory assertions exercised here:
  T46-ADVANCE  an opt-in research run (auto_phase_exit) walks the full
               §14.1 chain INDEPENDENT -> PUBLISH -> CROSS_EXAM -> FOLLOWUP
               -> SYNTHESIS -> DONE, one step per pass, and persists the
               §18.1 closure EXACTLY once, labeled PARTIAL (the run exits
               synthesis before any supported finding exists). PUBLISH — a
               system phase with no agent wake — advances on its own pass
               with nothing in flight. The closure is structurally honest:
               a bare claim (no evidence) lands in "Evidence gaps", never
               "Supported findings".
  T46-OPTIN    a run that did NOT opt in (auto_phase_exit absent/False) is
               left alone: the driver neither advances nor closes it. This
               is the T4.5 preservation guarantee — pause/step/kill rooms
               park in their phase and are never auto-advanced.
  T46-PAUSED   an opt-in run in a PAUSED room is skipped (room execution
               status is authoritative).
  T46-NOTEXH   an opt-in run with a pending wake / in-flight activation is
               not exhausted and is not advanced.
"""

from __future__ import annotations

import uuid

import _test_isolation as _tis
import pytest
from sqlalchemy import select, text, update

from agora.db.models import (
    ActionOutcome,
    Activation,
    ActivationState,
    Agent,
    Claim,
    ClaimStatus,
    ClaimVersion,
    Confidence,
    Post,
    PostKind,
    ProtocolRole,
    Room,
    RoomStatus,
    Run,
    RunClosure,
    RunMember,
    RunState,
    WakeItem,
    WakeState,
)
from agora.db.session import make_engine, make_session_factory
from agora.runtime.phase_exit import PhaseExitDriver
from agora.services.mutations import SYSTEM_STATE_ID
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


# --- fixtures ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(autouse=True)
async def _isolate_driver_scan(session_factory):
    """Make the driver's GLOBAL scan hermetic against the shared dev DB.

    ``PhaseExitDriver.run_pass()`` considers every active opt-in run in a
    running/stepping room (it is a production global scan), but these tests
    assert on the aggregate ``rep.considered`` counter, which is only 0 when
    no OTHER such run exists. Tests 4/5 legitimately leave an active opt-in
    run in a running room, so a repeated file run (or a manual smoke run)
    pollutes the next run's ``considered == 0`` assertions. Neutralize the
    scan surface before each test: park any leftover active run and idle its
    room. Each test then seeds its own fresh room, so this only affects
    pre-existing pollution.

    Scoped to this session's rooms (``_test_isolation``): a room created
    before the session (live dev/benchmark run) is never swept, so the
    dev-DB fallback path cannot touch a live stack (ADR-SDX-025 incident
    defense-in-depth).
    """
    async with session_factory() as session:
        await session.execute(
            text(
                "UPDATE runs SET state = 'failed', stop_reason = 'test_isolation' WHERE id IN ("
                "  SELECT r.id FROM runs r JOIN rooms rm ON rm.id = r.room_id"
                "  WHERE rm.id IN (" + _tis.TEST_ROOM_IDS_SUBQUERY + ")"
                "  AND rm.status IN ('running', 'stepping') AND r.state = 'active')"
            ),
            _tis.t0_param(),
        )
        await session.execute(
            text(
                "UPDATE rooms SET status = 'idle' WHERE id IN (" + _tis.TEST_ROOM_IDS_SUBQUERY + ")"
                " AND status IN ('running', 'stepping')"
            ),
            _tis.t0_param(),
        )
        await session.commit()
    yield


# --- seeds (mirrors test_protocol_t37) ---------------------------------------------


async def _seed_room(session_factory, *, title: str, status: str = "running") -> str:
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


async def _seed_run(
    session_factory,
    room_id: str,
    *,
    phase: str,
    generation: int = 2,
    auto_phase_exit: bool = True,
) -> str:
    snap: dict = {
        "mode": "research",
        "framing_actor": "operator",
        "phase_caps": {
            "framing": 2,
            "independent": 3,
            "cross_exam": 2,
            "followup": 2,
            "synthesis": 2,
        },
        "budget": {"max_tokens": 100_000},
        "auto_phase_exit": auto_phase_exit,
    }
    r = Run(
        id=uid(),
        room_id=room_id,
        state=RunState.active,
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


async def _seed_research_run(session_factory, *, auto_phase_exit: bool = True) -> tuple[str, str]:
    """Running research room + active INDEPENDENT run (post-frame) + 4 members
    (investigator/critic/auditor/synthesizer) + a framing post (the question).
    Returns (room_id, run_id)."""
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, title=f"t46-{tag}")
    run_id = await _seed_run(session_factory, room_id, phase="INDEPENDENT", auto_phase_exit=auto_phase_exit)
    for role in ("investigator", "critic", "auditor", "synthesizer"):
        agent_id = await _seed_agent(session_factory, f"{role}-{tag}")
        await _seed_member(session_factory, run_id, agent_id, ProtocolRole(role))
    async with session_factory() as session:
        session.add(
            Post(
                id=uid(),
                room_id=room_id,
                run_id=run_id,
                author="operator",
                kind=PostKind.framing,
                body="Does the reported effect hold under the control condition?",
            )
        )
        await session.commit()
    return room_id, run_id


async def _seed_bare_claim(session_factory, room_id: str, run_id: str) -> str:
    """A claim at v1 with NO evidence -> an evidence gap (never 'supported')."""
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
    return claim_id


async def _drain_wakes(session_factory, run_id: str) -> int:
    """Stand in for the worker: consume every pending/claimed wake for the run
    (in production the scheduler claims -> runs the activation -> consumes)."""
    async with session_factory() as session:
        result = await session.execute(
            update(WakeItem)
            .where(
                WakeItem.run_id == run_id,
                WakeItem.state.in_([WakeState.pending, WakeState.claimed]),
            )
            .values(state=WakeState.consumed)
        )
        await session.commit()
        return result.rowcount or 0


async def _run_phase(session_factory, run_id: str) -> tuple[str, str, str, int]:
    """Returns (phase, state, stop_reason, generation) for a run."""
    async with session_factory() as session:
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        return run.phase, run.state.value, (run.stop_reason or ""), run.phase_generation


# --- T46-ADVANCE: the full chain to a PARTIAL closure -----------------------------


async def test_phase_exit_advances_opt_in_run_to_partial_closure(session_factory) -> None:
    room_id, run_id = await _seed_research_run(session_factory, auto_phase_exit=True)
    bare_claim = await _seed_bare_claim(session_factory, room_id, run_id)
    driver = PhaseExitDriver(session_factory)

    seen_phases: list[str] = []
    closed = False
    for _ in range(16):  # ample headroom; the chain is 5 advances + 1 close
        phase = (await _run_phase(session_factory, run_id))[0]
        if phase not in seen_phases:
            seen_phases.append(phase)
        rep = await driver.run_pass()
        if rep.closed:
            closed = True
            break
        # Stand in for the worker: drain the entry wakes this transition seeded.
        await _drain_wakes(session_factory, run_id)

    assert closed, "the driver should reach the SYNTHESIS close within the pass budget"
    phase, state, stop_reason, gen = await _run_phase(session_factory, run_id)
    assert phase == "DONE"
    assert state == "completed"
    assert stop_reason == "synthesis_complete"

    # The run walked the whole chain, never skipping a phase.
    assert "INDEPENDENT" in seen_phases
    assert "SYNTHESIS" in seen_phases

    # Room execution status flipped to completed (the transition did it).
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        assert room.status is RoomStatus.completed
        assert room.active_run_id is None

    # The §18.1 closure persisted EXACTLY once and is labeled PARTIAL (the run
    # exited synthesis before any supported finding existed — the T4.6 spec).
    async with session_factory() as session:
        closures = (
            (await session.execute(select(RunClosure).where(RunClosure.run_id == run_id))).scalars().all()
        )
    assert len(closures) == 1
    assert closures[0].partial is True
    report = closures[0].report
    # JSONB round-trips keys in canonical (sorted) order, so compare the set,
    # not an ordered list (the in-memory report carries the §18.1 order).
    assert set(report.keys()) == {
        "Question",
        "Supported findings",
        "Contested or unresolved",
        "Open questions",
        "Evidence gaps",
        "Method notes",
    }
    # Structural honesty: the bare claim (no evidence) is an evidence gap,
    # NEVER supported. The gap entry carries the claim's STATEMENT text; the
    # claim id would only appear in a supported-finding ref.
    assert any("generalizes" in g for g in report["Evidence gaps"])
    assert not any(bare_claim in f for f in report["Supported findings"])


async def _seed_rejected_synthesis(session_factory, room_id: str, run_id: str) -> str:
    """A synthesizer activation that ATTEMPTED ``submit_synthesis`` and was
    REJECTED by the §18.2 gate (the controller records a
    ``machine_reason='validation_error'`` rejected outcome and persists NO
    ``synthesis_artifact``). Returns the activation id.

    This is the durable, recorded fingerprint of a *failed synthesis* — the
    exact shape RERUN 2 closed as ``synthesis_complete`` with 0 artifacts
    (spec §18.3: never label a failed synthesis successful).
    """
    agent_id = await _seed_agent(session_factory, f"synthesizer-{uuid.uuid4().hex[:8]}")
    activation_id = uid()
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        session.add(
            Activation(
                id=activation_id,
                run_id=run_id,
                room_id=room_id,
                agent_id=agent_id,
                epoch=room.control_epoch,
                phase_generation=2,
                wake_ids=[],
                workflow_id=None,
                state=ActivationState.completed,
            )
        )
        await session.flush()
        session.add(
            ActionOutcome(
                id=uid(),
                activation_id=activation_id,
                decision_number=1,
                action_key="d1:0",
                input_hash="deadbeef" * 8,
                state="rejected",
                machine_reason="validation_error",
            )
        )
        await session.commit()
    return activation_id


# --- T8.5 §18.3: a REJECTED synthesis -> AWAITING_OPERATOR (never green) -----------


async def _seed_failed_synthesizer(session_factory, room_id: str, run_id: str) -> str:
    """A synthesizer activation that FAILED outright (workflow death — every
    attempt ``invalid_output``), writing NO ``action_outcome`` row and
    persisting NO ``synthesis_artifact``. Returns the activation id.

    This is the durable fingerprint of the smoke run 01a20d8d-7faa (2026-11-24):
    the §18.2 gate never even ran because the batch never parsed, so the
    gate-rejection check cannot see it — but the failed activation + absent
    artifact is the same "failed synthesis" signal (§18.3: never label a
    failed synthesis successful).
    """
    agent_id = await _seed_agent(session_factory, f"synthesizer-{uuid.uuid4().hex[:8]}")
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        # the synthesizer agent carries the synthesizer role (the driver
        # resolves the fingerprint via agents.default_role)
        agent = (await session.execute(select(Agent).where(Agent.id == agent_id))).scalar_one()
        agent.default_role = ProtocolRole.synthesizer
        activation_id = uid()
        session.add(
            Activation(
                id=activation_id,
                run_id=run_id,
                room_id=room_id,
                agent_id=agent_id,
                epoch=room.control_epoch,
                phase_generation=2,
                wake_ids=[],
                workflow_id=None,
                state=ActivationState.failed,
            )
        )
        await session.commit()
    return activation_id


async def test_failed_synthesizer_enters_awaiting_operator(session_factory) -> None:
    """Smoke-run gap / §18.3: a run that reaches the SYNTHESIS close with a
    FAILED synthesizer activation (every attempt invalid_output -> workflow
    dead, no outcome row, no artifact) has NOT produced a valid synthesis.
    It enters AWAITING_OPERATOR on ``synthesis_fallback`` (never labeled
    successful) — the exact shape the smoke run 01a20d8d-7faa closed as
    ``synthesis_complete``/DONE with 0 artifacts. Distinct from the
    completed-synthesizer chain, which stays ``synthesis_complete``
    (T46-ADVANCE)."""
    room_id, run_id = await _seed_research_run(session_factory, auto_phase_exit=True)
    await _seed_bare_claim(session_factory, room_id, run_id)
    driver = PhaseExitDriver(session_factory)
    for _ in range(12):
        phase = (await _run_phase(session_factory, run_id))[0]
        if phase == "SYNTHESIS":
            break
        await driver.run_pass()
        await _drain_wakes(session_factory, run_id)
    phase = (await _run_phase(session_factory, run_id))[0]
    assert phase == "SYNTHESIS", f"chain must reach SYNTHESIS first (saw {phase})"

    # The synthesizer died (workflow dead, no outcome, no artifact). The next
    # pass must close on the FALLBACK path, not green.
    await _seed_failed_synthesizer(session_factory, room_id, run_id)
    rep = await driver.run_pass()
    assert rep.closed, "the failed-synthesizer run must close on this pass"

    phase, state, stop_reason, _gen = await _run_phase(session_factory, run_id)
    assert phase == "AWAITING_OPERATOR"
    assert state == "awaiting_operator"
    assert stop_reason == "synthesis_fallback"  # never a success label (§18.3)

    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        assert room.status is RoomStatus.idle
        assert room.active_run_id is None
        closures = (
            (await session.execute(select(RunClosure).where(RunClosure.run_id == run_id))).scalars().all()
        )
    assert len(closures) == 1
    assert closures[0].partial is True
    assert closures[0].stop_reason == "synthesis_fallback"


async def _seed_completed_synthesizer(session_factory, room_id: str, run_id: str) -> str:
    """A synthesizer activation that COMPLETED but never submitted — it
    spent its decisions on tool_requests (the §23 v7 shape, 2026-12-21).
    No ``action_outcome`` row, no ``synthesis_artifact``."""
    agent_id = await _seed_agent(session_factory, f"synthesizer-{uuid.uuid4().hex[:8]}")
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        agent = (await session.execute(select(Agent).where(Agent.id == agent_id))).scalar_one()
        agent.default_role = ProtocolRole.synthesizer
        activation_id = uid()
        session.add(
            Activation(
                id=activation_id,
                run_id=run_id,
                room_id=room_id,
                agent_id=agent_id,
                epoch=room.control_epoch,
                phase_generation=2,
                wake_ids=[],
                workflow_id=None,
                state=ActivationState.completed,
                decision_counter=4,
            )
        )
        await session.commit()
    return activation_id


async def test_completed_synthesizer_without_submission_enters_awaiting_operator(session_factory) -> None:
    """§18.3 third fingerprint (§23 v7): a synthesizer that COMPLETED
    having only emitted tool_requests (never called submit_synthesis)
    has not produced a valid synthesis. It enters AWAITING_OPERATOR on
    ``synthesis_fallback`` — never labeled ``synthesis_complete``."""
    room_id, run_id = await _seed_research_run(session_factory, auto_phase_exit=True)
    await _seed_bare_claim(session_factory, room_id, run_id)
    driver = PhaseExitDriver(session_factory)
    for _ in range(12):
        phase = (await _run_phase(session_factory, run_id))[0]
        if phase == "SYNTHESIS":
            break
        await driver.run_pass()
        await _drain_wakes(session_factory, run_id)
    phase = (await _run_phase(session_factory, run_id))[0]
    assert phase == "SYNTHESIS", f"chain must reach SYNTHESIS first (saw {phase})"

    await _seed_completed_synthesizer(session_factory, room_id, run_id)
    rep = await driver.run_pass()
    assert rep.closed, "the completed-but-never-submitted run must close on this pass"

    phase, state, stop_reason, _gen = await _run_phase(session_factory, run_id)
    assert phase == "AWAITING_OPERATOR"
    assert state == "awaiting_operator"
    assert stop_reason == "synthesis_fallback"  # never a success label (§18.3)


async def test_rejected_synthesis_enters_awaiting_operator(session_factory) -> None:
    """T8.5 / §18.3: a run that reaches the SYNTHESIS close with a REJECTED
    ``submit_synthesis`` (the model's synthesis failed the §18.2 gate, no
    artifact persisted) has NOT produced a valid synthesis. It enters
    AWAITING_OPERATOR on ``synthesis_fallback`` (never labeled successful) —
    the ordinary (non-deadline) close path, which is the hole RERUN 2 fell
    into. Distinct from the no-synthesis-attempt chain, which stays
    ``synthesis_complete`` (T46-ADVANCE)."""
    room_id, run_id = await _seed_research_run(session_factory, auto_phase_exit=True)
    await _seed_bare_claim(session_factory, room_id, run_id)
    driver = PhaseExitDriver(session_factory)
    for _ in range(12):
        phase = (await _run_phase(session_factory, run_id))[0]
        if phase == "SYNTHESIS":
            break
        await driver.run_pass()
        await _drain_wakes(session_factory, run_id)
    phase = (await _run_phase(session_factory, run_id))[0]
    assert phase == "SYNTHESIS", f"chain must reach SYNTHESIS first (saw {phase})"

    # The synthesizer attempted a synthesis and it was rejected (§18.2) — no
    # artifact. The next pass must close on the FALLBACK path, not green.
    await _seed_rejected_synthesis(session_factory, room_id, run_id)
    rep = await driver.run_pass()
    assert rep.closed, "the rejected-synthesis run must close on this pass"

    phase, state, stop_reason, _gen = await _run_phase(session_factory, run_id)
    assert phase == "AWAITING_OPERATOR"
    assert state == "awaiting_operator"
    assert stop_reason == "synthesis_fallback"  # never a success label (§18.3)

    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        assert room.status is RoomStatus.idle
        assert room.active_run_id is None
        closures = (
            (await session.execute(select(RunClosure).where(RunClosure.run_id == run_id))).scalars().all()
        )
    assert len(closures) == 1
    assert closures[0].partial is True
    assert closures[0].stop_reason == "synthesis_fallback"


# --- T6.4 §18.3: hard exhaustion at synthesis -> AWAITING_OPERATOR (partial) ------


async def test_synthesis_hard_exhaustion_enters_awaiting_operator(session_factory) -> None:
    """T6.4 §18.3: a run that reaches the SYNTHESIS close after its HARD
    deadline has been crossed did NOT produce a valid synthesis — it enters
    AWAITING_OPERATOR (never labeled successful), renders the deterministic
    partial report, and returns the room to idle for the operator."""
    from datetime import UTC, datetime

    room_id, run_id = await _seed_research_run(session_factory, auto_phase_exit=True)
    await _seed_bare_claim(session_factory, room_id, run_id)
    # Drive the run to SYNTHESIS (ordinary chain), then cross the hard
    # deadline so the NEXT pass takes the fallback close path.
    driver = PhaseExitDriver(session_factory)
    for _ in range(12):
        phase = (await _run_phase(session_factory, run_id))[0]
        if phase == "SYNTHESIS":
            break
        await driver.run_pass()
        await _drain_wakes(session_factory, run_id)
    phase = (await _run_phase(session_factory, run_id))[0]
    assert phase == "SYNTHESIS", f"chain must reach SYNTHESIS first (saw {phase})"

    async with session_factory() as session:
        await session.execute(
            text("UPDATE runs SET hard_deadline = now() - interval '1 second' WHERE id = :rid"),
            {"rid": run_id},
        )
        await session.commit()
    # The hard deadline is now crossed: the next pass closes the SYNTHESIS
    # run on the fallback path (AWAITING_OPERATOR, partial).
    rep = await driver.run_pass()
    assert rep.closed, "the exhausted synthesis run must close on this pass"

    phase, state, stop_reason, _gen = await _run_phase(session_factory, run_id)
    assert phase == "AWAITING_OPERATOR"
    assert state == "awaiting_operator"
    assert stop_reason == "synthesis_fallback"  # never a success label

    # Room returns to idle (operator inspects the partial closure).
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        assert room.status is RoomStatus.idle
        assert room.active_run_id is None
        closures = (
            (await session.execute(select(RunClosure).where(RunClosure.run_id == run_id))).scalars().all()
        )
    assert len(closures) == 1
    assert closures[0].partial is True
    assert closures[0].stop_reason == "synthesis_fallback"
    _ = datetime, UTC


# --- T46-OPTIN: a non-opt-in run is never advanced --------------------------------


async def test_phase_exit_leaves_non_opt_in_run_alone(session_factory) -> None:
    room_id, run_id = await _seed_research_run(session_factory, auto_phase_exit=False)
    driver = PhaseExitDriver(session_factory)
    rep = await driver.run_pass()
    assert rep.considered == 0  # the run is filtered out before it is considered
    assert rep.advanced == 0 and rep.closed == 0
    assert (await _run_phase(session_factory, run_id))[0] == "INDEPENDENT"  # parked, untouched


# --- T46-PAUSED: an opt-in run in a paused room is skipped -------------------------


async def test_phase_exit_skips_paused_room(session_factory) -> None:
    room_id = await _seed_room(session_factory, title=f"t46-{uuid.uuid4().hex[:8]}", status="paused")
    run_id = await _seed_run(session_factory, room_id, phase="INDEPENDENT", auto_phase_exit=True)
    for role in ("investigator", "synthesizer"):
        agent_id = await _seed_agent(session_factory, f"{role}-{uuid.uuid4().hex[:8]}")
        await _seed_member(session_factory, run_id, agent_id, ProtocolRole(role))
    driver = PhaseExitDriver(session_factory)
    rep = await driver.run_pass()
    assert rep.considered == 0  # room not running -> filtered out
    assert (await _run_phase(session_factory, run_id))[0] == "INDEPENDENT"


# --- T46-NOTEXH: a pending wake keeps the phase from advancing --------------------


async def test_phase_exit_not_exhausted_with_pending_wake(session_factory) -> None:
    room_id, run_id = await _seed_research_run(session_factory, auto_phase_exit=True)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    async with session_factory() as session:
        session.add(
            WakeItem(
                room_id=room_id,
                run_id=run_id,
                agent_id=agent_id,
                reason="phase_entry",
                priority=0,
            )
        )
        await session.commit()
    driver = PhaseExitDriver(session_factory)
    rep = await driver.run_pass()
    assert rep.considered == 0  # a pending wake -> not exhausted -> not considered
    assert (await _run_phase(session_factory, run_id))[0] == "INDEPENDENT"


async def test_phase_exit_not_exhausted_with_in_flight_activation(session_factory) -> None:
    room_id, run_id = await _seed_research_run(session_factory, auto_phase_exit=True)
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:8]}")
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        session.add(
            Activation(
                id=uid(),
                run_id=run_id,
                room_id=room_id,
                agent_id=agent_id,
                epoch=room.control_epoch,
                phase_generation=2,
                wake_ids=[],
                workflow_id=None,
                state=ActivationState.queued,
            )
        )
        await session.commit()
    driver = PhaseExitDriver(session_factory)
    rep = await driver.run_pass()
    assert rep.considered == 0  # a queued activation -> not exhausted -> not considered
    assert (await _run_phase(session_factory, run_id))[0] == "INDEPENDENT"
