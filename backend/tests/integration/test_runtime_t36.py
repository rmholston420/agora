"""T3.6 acceptance (spec §11): inference gate, scheduler, dispatcher.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
Fake gateway throughout — no :8090 traffic (offline guard stays active).

Mandatory assertions exercised here:
  T-SLOT-1   the §11.3 inference gate is cross-PROCESS: a second
             InferenceGate (second dedicated connection) cannot hold the
             single slot while the first does; release re-opens it;
             closing drops the lock.
  gate e2e   a full worker run executes with the gate wired into the
             dispatch path (no deadlock with 1 slot + 2 decisions).
  scheduler  a pending wake becomes a queued activation + claimed wakes +
             event + outbox intent in ONE transaction (§11.2).
  T-BUD      the frozen run budget caps run activations (stay pending).
  hold       scheduling_hold (and a stepping room with no permit) block
             the pass entirely — no unauthorized activation (§11.2/§15.5).
  T-STEP-RT  a stepping room with a live permit schedules EXACTLY ONE
             stepped activation (INV-18); the permit is consumed; the
             other agent stays pending.
  T-EPOCH-RT a global pause between queueing and dispatch fences the
             activation: rejected_epoch, ZERO model dispatch, no persisted
             ModelResponse (§7.6 restricted finalization, §9.1).
  T-REC-3    dispatcher: a scheduler outbox row is enqueued once as
             workflow ``act:<id>`` and acknowledged; a second dispatch pass
             claims nothing (no duplicate workflow row).
  exhaustion §11.4: after AGORA_OUTBOX_MAX_ATTEMPTS failed enqueues the row
             is terminally failed and the activation is finalized as failed
             with claimed wakes restored.
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select, text, update

from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    Event,
    ModelProfile,
    ModelProfileVersion,
    ModelResponse,
    Outbox,
    OutboxState,
    Room,
    RoomStatus,
    Run,
    RunMember,
    WakeItem,
    WakeState,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.gateway import FakeGateway
from agora.runtime.dispatcher import ACTIVATION_KIND, ActivationDispatcher, DispatchReport
from agora.runtime.gate import GateTimeoutError, InferenceGate
from agora.runtime.scheduler import Scheduler
from agora.runtime.worker import Worker
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.settings import AgoraSettings, load_settings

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


@pytest.fixture(scope="module")
def settings() -> AgoraSettings:
    base = load_settings()
    return base.model_copy(
        update={
            "AGORA_MAX_DECISIONS": 2,
            # The shared integration DB accumulates non-terminal activations
            # across full-suite runs (T3.5/T3.6 worker+scheduler tests leave
            # queued rows). No test in this file exercises the global-slot
            # ceiling itself (T-SLOT-1 is the INFERENCE gate; capacity is
            # exercised per-room via AGORA_ROOM_MAX_CONCURRENT=2), so this
            # headroom just has to stay above the accumulated baseline.
            "AGORA_GLOBAL_ACTIVATION_SLOTS": 1_000_000,
            "AGORA_GLOBAL_INFERENCE_SLOTS": 1,
            "AGORA_AGENT_COOLDOWN_S": 0,
            "AGORA_OUTBOX_MAX_ATTEMPTS": 3,
        }
    )


# --- seeds -------------------------------------------------------------------------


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


async def _seed_profile(session_factory) -> str:
    async with session_factory() as session:
        pid = uid()
        session.add(ModelProfile(id=pid, name=f"fake-{pid[:8]}", enabled=True))
        await session.flush()
        vid = uid()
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
        return vid


async def _seed_run(
    session_factory, room_id: str, *, state: str = "active", budget: dict | None = None
) -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state=state,
        phase="INDEPENDENT",
        phase_generation=1,
        config_snapshot={"topic": "t36 runtime", "assignment": "investigate the design"},
        budget=budget if budget is not None else {"max": 1000},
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


async def _seed_run_member(session_factory, run_id: str, agent_id: str, profile_id: str) -> None:
    async with session_factory() as session:
        session.add(
            RunMember(
                id=uid(),
                run_id=run_id,
                agent_id=agent_id,
                frozen_role="investigator",
                profile_version_id=profile_id,
            )
        )
        await session.commit()


async def _seed_wake(session_factory, room_id: str, run_id: str, agent_id: str, reason: str) -> str:
    async with session_factory() as session:
        wake = WakeItem(
            id=uid(),
            room_id=room_id,
            run_id=run_id,
            agent_id=agent_id,
            reason=reason,
            priority=0,
            state=WakeState.pending,
        )
        session.add(wake)
        await session.commit()
        return wake.id


async def _seed_full(session_factory) -> tuple[str, str, str, str]:
    """Room + agent + profile + active run + membership.
    Returns (room_id, agent_id, profile_id, run_id)."""
    room_id = await _seed_room(session_factory, f"t36-{uuid.uuid4().hex[:8]}")
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:6]}")
    profile_id = await _seed_profile(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    await _seed_run_member(session_factory, run_id, agent_id, profile_id)
    return room_id, agent_id, profile_id, run_id


async def _seed_activation(
    session_factory, room_id: str, agent_id: str, run_id: str, *, wake_ids: list[str] | None = None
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
            wake_ids=wake_ids or [],
            workflow_id=None,
            state=ActivationState.queued,
        )
        session.add(activation)
        await session.commit()
        return activation.id


def _note_batch(content: str) -> str:
    import json

    return json.dumps(
        {
            "schema_version": 1,
            "summary": "t36 batch",
            "actions": [{"type": "write_note", "content": content}],
        },
        sort_keys=True,
        separators=(",", ":"),
    )


async def _activation_state(session_factory, activation_id: str) -> ActivationState:
    async with session_factory() as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        return a.state


async def _wait_state(
    session_factory, activation_id: str, state: ActivationState, timeout_s: float = 60.0
) -> None:
    import asyncio

    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while loop.time() < deadline:
        if await _activation_state(session_factory, activation_id) is state:
            return
        await asyncio.sleep(0.25)
    raise TimeoutError(f"activation {activation_id} did not reach {state.value}")


async def _neutralize_outbox(session_factory) -> None:
    """Test hygiene: terminalize any pending/leased outbox rows left by
    earlier tests in this module (the dispatcher claims globally, so stale
    pending rows would be grabbed by the next run_pass and break
    ``claimed == 1``). Their activations are already asserted on; marking
    the rows ``failed`` keeps the outbox table consistent for later tests.
    """
    async with session_factory() as session:
        await session.execute(
            update(Outbox)
            .where(Outbox.state.in_([OutboxState.pending, OutboxState.leased]))
            .values(state=OutboxState.failed, lease_owner=None, lease_expires_at=None, next_attempt_at=None)
        )
        await session.commit()


async def _neutralize_wakes(session_factory) -> None:
    """Test hygiene: consume all pending wakes left by earlier tests (the
    scheduler pass scans rooms with pending wakes globally, so leftovers
    would be scheduled into the report and break scoped assertions)."""
    async with session_factory() as session:
        await session.execute(
            update(WakeItem)
            .where(WakeItem.state == WakeState.pending)
            .values(state=WakeState.consumed, owning_activation_id=None)
        )
        await session.commit()


# --- T-SLOT-1: cross-process inference gate ----------------------------------------


async def test_gate_slot_cross_process_exclusion(session_factory, settings) -> None:
    """T-SLOT-1: with 1 slot, a SECOND gate (second dedicated connection)
    cannot acquire while the first holds it; release re-opens the slot;
    closing a gate drops its lock."""
    a = InferenceGate(settings)
    b = InferenceGate(settings)
    try:
        slot_a = await a.acquire()
        assert a.held_slots() == [slot_a]
        with pytest.raises(GateTimeoutError):
            await b.acquire(timeout_s=0.4)
        assert b.held_slots() == []
        await a.release(slot_a)
        assert a.held_slots() == []
        slot_b = await b.acquire(timeout_s=2.0)
        assert slot_b == slot_a  # the single slot key
        await a.close()
        await b.release(slot_b)
    finally:
        await a.close()
        await b.close()
    # After b released, a fresh gate can immediately hold the slot.
    c = InferenceGate(settings)
    try:
        assert await c.acquire(timeout_s=2.0) == slot_a
    finally:
        await c.close()


# --- gate wired into the worker (e2e, 1 slot / 2 decisions) -------------------------


async def test_worker_run_with_inference_gate(session_factory, settings) -> None:
    """A full activation completes with the §11.3 gate in the dispatch path
    (default 1 slot): the two decisions serialize on the slot, no deadlock."""
    batch = _note_batch("t36 gated-run note")
    gateway = FakeGateway(default=[{"content": batch}])
    room_id, agent_id, profile_id, run_id = await _seed_full(session_factory)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t36-gate"
    )
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)
        async with session_factory() as session:
            a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
            assert a.state is ActivationState.completed
            assert a.decision_counter == 2
            assert worker._gate.held_slots() == []  # every slot released
    finally:
        await worker.stop()


# --- scheduler: wake -> activation in one transaction -------------------------------


async def test_scheduler_creates_activation_and_outbox(session_factory, settings) -> None:
    """§11.2: a pending wake becomes a queued activation + claimed wake +
    event + outbox intent in ONE atomic pass."""
    await _neutralize_wakes(session_factory)
    room_id, agent_id, profile_id, run_id = await _seed_full(session_factory)
    wake_id = await _seed_wake(session_factory, room_id, run_id, agent_id, "assignment")
    scheduler = Scheduler(settings, session_factory)
    report = await scheduler.run_once()
    assert report.held is False
    assert report.scheduled == 1
    assert report.wake_items_claimed == 1
    activation_id = report.activations[0]
    async with session_factory() as session:
        activation = (
            await session.execute(select(Activation).where(Activation.id == activation_id))
        ).scalar_one()
        assert activation.state is ActivationState.queued
        assert activation.run_id == run_id
        assert activation.room_id == room_id
        assert activation.agent_id == agent_id
        assert activation.epoch == 0
        assert activation.workflow_id == f"act:{activation_id}"
        assert activation.wake_ids == [wake_id]
        assert activation.frozen_config_refs.get("stepped") is False
        wake = (await session.execute(select(WakeItem).where(WakeItem.id == wake_id))).scalar_one()
        assert wake.state is WakeState.claimed
        assert wake.owning_activation_id == activation_id
        outbox_row = (
            await session.execute(
                select(Outbox).where(Outbox.deduplication_key == f"act-enqueue:{activation_id}")
            )
        ).scalar_one()
        assert outbox_row.kind == ACTIVATION_KIND
        assert outbox_row.payload == {"activation_id": activation_id}
        assert outbox_row.state is OutboxState.pending
        queued_events = (
            (
                await session.execute(
                    select(Event).where(
                        Event.room_id == room_id,
                        Event.activation_id == activation_id,
                        Event.event_type == "activation.queued",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(queued_events) == 1
        assert queued_events[0].payload["stepped"] is False


# --- scheduler: a paused room must not starve the scan window ------------------------


async def test_scheduler_paused_room_does_not_starve_scan(session_factory, settings) -> None:
    """Regression (2026-12-01 e2e starvation): run_once scans the first
    limit_rooms rooms that have pending wakes, ORDER BY id. A paused room's
    phase_entry wake stays pending forever, so a pile of old paused rooms
    (timed-out e2e runs) permanently filled the scan window and every
    newer room's wakes were never scheduled — the "worker not live"
    failures on the shared dev DB. Paused rooms must drop out of the scan
    so a single eligible room schedules even when older paused rooms sort
    before it (limit_rooms=1 is the starvation in its purest form)."""
    await _neutralize_wakes(session_factory)
    old_id = "00000000-0000-7000-8000-000000000001"  # sorts before any UUIDv7
    target_room, target_agent, target_profile, target_run = await _seed_full(session_factory)
    async with session_factory() as session:
        session.add(Room(id=old_id, title="t36 stale paused", mode="research"))
        await session.flush()
        old_run = Run(
            id=uid(),
            room_id=old_id,
            state="active",
            phase="INDEPENDENT",
            phase_generation=1,
            config_snapshot={"topic": "stale"},
            budget={"max": 1},
            spent={},
            reserved={},
        )
        session.add(old_run)
        room = (await session.execute(select(Room).where(Room.id == old_id))).scalar_one()
        room.status = RoomStatus.paused
        room.active_run_id = old_run.id
        await session.commit()
    await _seed_wake(session_factory, old_id, old_run.id, target_agent, "phase_entry")
    target_wake = await _seed_wake(session_factory, target_room, target_run, target_agent, "assignment")
    try:
        report = await Scheduler(settings, session_factory).run_once(limit_rooms=1)
        async with session_factory() as session:
            wake = (await session.execute(select(WakeItem).where(WakeItem.id == target_wake))).scalar_one()
            assert wake.state is WakeState.claimed, "the target room's wake was starved by a paused room"
            acts = (
                (await session.execute(select(Activation).where(Activation.run_id == target_run)))
                .scalars()
                .all()
            )
            assert len(acts) == 1 and acts[0].state is ActivationState.queued
            assert report.scheduled == 1
    finally:
        await _neutralize_wakes(session_factory)
        async with session_factory() as session:
            await session.execute(
                text("DELETE FROM rooms WHERE id IN (:a, :b)"), {"a": old_id, "b": target_room}
            )
            await session.commit()


# --- T-BUD: frozen run budget caps activations ---------------------------------------


async def test_scheduler_respects_run_budget_cap(session_factory, settings) -> None:
    """T-BUD: a run whose frozen budget allows 1 activation gets no second
    activation — the wake stays pending (no over-allocation)."""
    await _neutralize_wakes(session_factory)
    room_id, agent_id, profile_id, run_id = await _seed_full(
        session_factory,
    )
    # A previous activation for this run: the budget cap is now exhausted.
    await _seed_activation(session_factory, room_id, agent_id, run_id)
    async with session_factory() as session:
        r = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        r.budget = {"max_activations": 1}
        await session.commit()
    wake_id = await _seed_wake(session_factory, room_id, run_id, agent_id, "mention")
    report = await Scheduler(settings, session_factory).run_once()
    # Other rooms' leftovers may schedule (shared DB); the scoped contract is
    # that THIS run gets no new activation (T-BUD cap).
    async with session_factory() as session:
        this_run_activations = (
            (await session.execute(select(Activation).where(Activation.run_id == run_id))).scalars().all()
        )
    for a in this_run_activations:
        assert a.id not in report.activations
    async with session_factory() as session:
        wake = (await session.execute(select(WakeItem).where(WakeItem.id == wake_id))).scalar_one()
        assert wake.state is WakeState.pending  # stayed pending
        count = (
            (
                await session.execute(
                    select(Activation).where(
                        Activation.run_id == run_id, Activation.state == ActivationState.queued
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(count) == 1  # only the pre-seeded one


# --- hold + stepped-no-permit: no unauthorized activation ---------------------------


async def test_scheduler_holds_and_stayed_pending(session_factory, settings) -> None:
    """§15.5/§11.2: with scheduling_hold set the pass schedules nothing; a
    stepping room with NO live permit also blocks (stepped rooms run only
    the stepped activation)."""
    await _neutralize_wakes(session_factory)
    room_id, agent_id, profile_id, run_id = await _seed_full(session_factory)
    wake_id = await _seed_wake(session_factory, room_id, run_id, agent_id, "operator")
    async with session_factory() as session:
        await session.execute(
            text("UPDATE system_state SET scheduling_hold = true WHERE id = :id"), {"id": SYSTEM_STATE_ID}
        )
        await session.commit()
    try:
        report = await Scheduler(settings, session_factory).run_once()
        assert report.held is True
        assert report.scheduled == 0  # held: nothing anywhere schedules
    finally:
        async with session_factory() as session:
            await session.execute(
                text("UPDATE system_state SET scheduling_hold = false WHERE id = :id"),
                {"id": SYSTEM_STATE_ID},
            )
            await session.commit()
    async with session_factory() as session:
        wake = (await session.execute(select(WakeItem).where(WakeItem.id == wake_id))).scalar_one()
        assert wake.state is WakeState.pending

    # Stepping room, no permit: the wake must not cause an activation.
    await _neutralize_wakes(session_factory)
    room_id2, agent_id2, profile_id2, run_id2 = await _seed_full(session_factory)
    wake_id2 = await _seed_wake(session_factory, room_id2, run_id2, agent_id2, "operator")
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id2))).scalar_one()
        room.status = RoomStatus.stepping
        room.step_permit = None
        await session.commit()
    report2 = await Scheduler(settings, session_factory).run_once()
    # Only room2 has a pending wake (neutralized above); the no-permit block
    # must keep it pending.
    assert report2.scheduled == 0
    async with session_factory() as session:
        wake = (await session.execute(select(WakeItem).where(WakeItem.id == wake_id2))).scalar_one()
        assert wake.state is WakeState.pending


# --- T-STEP-RT: stepped room consumes exactly one permit -----------------------------


async def test_scheduler_stepped_room_one_activation(session_factory, settings) -> None:
    """INV-18 / T-STEP-1 (scheduler level): a stepping room with a live
    permit schedules EXACTLY one stepped activation; the permit is consumed;
    a second agent's wake stays pending for the next step."""
    await _neutralize_wakes(session_factory)
    room_id, agent1, profile_id, run_id = await _seed_full(session_factory)
    agent2 = await _seed_agent(session_factory, f"inv2-{uuid.uuid4().hex[:6]}")
    await _seed_run_member(session_factory, run_id, agent2, profile_id)
    await _seed_wake(session_factory, room_id, run_id, agent1, "assignment")
    await _seed_wake(session_factory, room_id, run_id, agent2, "assignment")
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        room.status = RoomStatus.stepping
        room.step_permit = {"id": "permit-1", "epoch": room.control_epoch, "consumed": False}
        await session.commit()
    report = await Scheduler(settings, session_factory).run_once()
    # Exactly one stepped activation: one of the two agents' wakes is
    # consumed by the permit (per-agent cooldown is 0 in this module, so the
    # winner is the first agent in sorted-id order); the OTHER stays pending.
    assert report.scheduled == 1
    assert report.wake_items_claimed == 1
    activation_id = report.activations[0]
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        assert room.step_permit == {"id": "permit-1", "epoch": 0, "consumed": True}
        assert room.step_activation == activation_id
        activation = (
            await session.execute(select(Activation).where(Activation.id == activation_id))
        ).scalar_one()
        assert activation.frozen_config_refs.get("stepped") is True
        assert activation.room_id == room_id  # the stepped room's activation
        loser = agent2 if activation.agent_id == agent1 else agent1
        loser_wake = (
            await session.execute(
                select(WakeItem).where(WakeItem.room_id == room_id, WakeItem.agent_id == loser)
            )
        ).scalar_one()
        assert loser_wake.state is WakeState.pending  # the other agent waits
    # Second pass: permit consumed -> no further stepped activation.
    report2 = await Scheduler(settings, session_factory).run_once()
    assert report2.scheduled == 0


# --- T-EPOCH-RT: pause between queueing and dispatch fences the activation -----------


async def test_pause_between_enqueue_and_dispatch_rejects_epoch(session_factory, settings) -> None:
    """T-EPOCH-1/2 (workflow level): a pause that bumps the room epoch BEFORE
    the activation is dispatched leaves the activation stale; the workflow's
    pre-dispatch epoch guard rejects it (rejected_epoch, §7.6 restricted
    finalization) with ZERO model dispatch and no persisted response.

    Deterministic construction: seed the activation at epoch 0, run a global
    kill (bumps room.control_epoch 0 -> 1, commits), THEN enqueue — so the
    queued workflow always sees a mismatched epoch before any dispatch.
    """
    gateway = FakeGateway(default=[{"content": _note_batch("t36 never-dispatched")}])
    room_id, agent_id, profile_id, run_id = await _seed_full(session_factory)
    # Activation frozen at the room's CURRENT epoch (0) — this is the "old".
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        room.status = RoomStatus.running  # a room with an active run
        await session.commit()
    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t36-epoch"
    )
    try:
        await worker.start()
        # The pause (global kill) commits the epoch bump BEFORE the enqueue,
        # so the queued workflow deterministically hits the guard at dispatch.
        mutation = MutationService(session_factory)
        await mutation.apply_global_kill(idempotency_key=f"kill-{activation_id[:12]}", request_hash="h" * 64)
        async with session_factory() as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
            assert room.control_epoch == 1  # the pause bumped the epoch
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.rejected_epoch)
        assert gateway.dispatches == []  # NO inference dispatched
        async with session_factory() as session:
            responses = (
                (
                    await session.execute(
                        select(ModelResponse).where(ModelResponse.activation_id == activation_id)
                    )
                )
                .scalars()
                .all()
            )
            assert responses == []
            rejected_events = (
                (
                    await session.execute(
                        select(Event).where(
                            Event.room_id == room_id,
                            Event.activation_id == activation_id,
                            Event.event_type == "activation.rejected_epoch",
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert len(rejected_events) == 1
            completed = (
                (
                    await session.execute(
                        select(Event).where(
                            Event.room_id == room_id,
                            Event.activation_id == activation_id,
                            Event.event_type == "activation.completed",
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert completed == []
    finally:
        async with session_factory() as session:
            await session.execute(
                text("UPDATE system_state SET scheduling_hold = false WHERE id = :id"),
                {"id": SYSTEM_STATE_ID},
            )
            await session.commit()
        await worker.stop()


# --- T-REC-3: outbox dispatch — enqueued once, acked, no duplicate --------------------


async def test_dispatcher_outbox_enqueues_once(session_factory, settings) -> None:
    """T-REC-3: a scheduler-produced outbox row is claimed, enqueued as
    workflow ``act:<id>`` (executes once), and acknowledged; a second
    dispatch pass claims nothing and no duplicate workflow row exists."""
    import asyncpg

    batch = _note_batch("t36 outbox note")
    gateway = FakeGateway(default=[{"content": batch}])
    await _neutralize_outbox(session_factory)
    await _neutralize_wakes(session_factory)
    room_id, agent_id, profile_id, run_id = await _seed_full(session_factory)
    await _seed_wake(session_factory, room_id, run_id, agent_id, "assignment")
    report = await Scheduler(settings, session_factory).run_once()
    assert report.scheduled == 1
    activation_id = report.activations[0]

    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t36-disp"
    )
    try:
        await worker.start()
        dreport = await worker.dispatch_outbox()
        assert dreport.claimed == 1
        assert dreport.enqueued == 1
        assert dreport.acked == 1
        assert dreport.failed == 0
        await _wait_state(session_factory, activation_id, ActivationState.completed)
        # Second pass: the row is dispatched; nothing to claim.
        dreport2 = await worker.dispatch_outbox()
        assert dreport2.claimed == 0
        assert dreport2.enqueued == 0
        async with session_factory() as session:
            row = (
                await session.execute(
                    select(Outbox).where(Outbox.deduplication_key == f"act-enqueue:{activation_id}")
                )
            ).scalar_one()
            assert row.state is OutboxState.dispatched
        # Exactly one DBOS workflow row for the stable ID.
        conn = await asyncpg.connect(load_settings().DBOS_SYSTEM_DATABASE_URL)
        try:
            n = await conn.fetchval(
                "select count(*) from dbos.workflow_status where workflow_uuid=$1", f"act:{activation_id}"
            )
        finally:
            await conn.close()
        assert n == 1
    finally:
        await worker.stop()


# --- §11.4 exhaustion: failed activation + wake restore -------------------------------


async def test_dispatcher_exhaustion_finalizes_activation(session_factory, settings) -> None:
    """§11.4: when every enqueue fails, after AGORA_OUTBOX_MAX_ATTEMPTS the
    row is terminally failed and the exhaustion protocol runs: claimed wakes
    restored, activation finalized as failed (event-bearing)."""
    await _neutralize_outbox(session_factory)
    room_id, agent_id, profile_id, run_id = await _seed_full(session_factory)
    wake_id = await _seed_wake(session_factory, room_id, run_id, agent_id, "assignment")
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id, wake_ids=[wake_id])
    async with session_factory() as session:
        wake = (await session.execute(select(WakeItem).where(WakeItem.id == wake_id))).scalar_one()
        wake.state = WakeState.claimed
        wake.owning_activation_id = activation_id
        session.add(
            Outbox(
                kind=ACTIVATION_KIND,
                payload={"activation_id": activation_id},
                deduplication_key=f"act-enqueue:{activation_id}",
            )
        )
        await session.commit()

    async def failing_enqueue(activation_id: str) -> None:
        raise RuntimeError("synthetic enqueue failure (queue down)")

    dispatcher = ActivationDispatcher(
        settings, session_factory, MutationService(session_factory), failing_enqueue, owner="t36-exhaust"
    )
    # AGORA_OUTBOX_MAX_ATTEMPTS=3: fail, fail, fail -> terminal on the 3rd.
    report: DispatchReport | None = None
    for _attempt in range(3):
        async with session_factory() as session:
            # Force the backoff to lapse between attempts.
            await session.execute(
                text("UPDATE outbox SET next_attempt_at = null WHERE deduplication_key = :k"),
                {"k": f"act-enqueue:{activation_id}"},
            )
            await session.commit()
        report = await dispatcher.run_pass()
        assert report.claimed == 1
        assert report.failed == 1
    assert report is not None
    assert report.exhausted == [activation_id]
    async with session_factory() as session:
        row = (
            await session.execute(
                select(Outbox).where(Outbox.deduplication_key == f"act-enqueue:{activation_id}")
            )
        ).scalar_one()
        assert row.state is OutboxState.failed
        assert row.attempts == 3
        assert "synthetic enqueue failure" in (row.last_error or "")
        wake = (await session.execute(select(WakeItem).where(WakeItem.id == wake_id))).scalar_one()
        assert wake.state is WakeState.pending  # restored by the exhaustion protocol
        assert wake.owning_activation_id is None
        activation = (
            await session.execute(select(Activation).where(Activation.id == activation_id))
        ).scalar_one()
        assert activation.state is ActivationState.failed
        assert "dispatch_exhausted" in (activation.error or "")
        failed_events = (
            (
                await session.execute(
                    select(Event).where(
                        Event.room_id == room_id,
                        Event.activation_id == activation_id,
                        Event.event_type == "activation.failed",
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(failed_events) == 1
