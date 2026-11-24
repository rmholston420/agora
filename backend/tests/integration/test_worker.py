"""T3.5 acceptance (spec §9, T3.5 rows): durable activation worker + recovery.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
Fake gateway throughout — no :8090 traffic (offline guard stays active).

Mandatory assertions exercised here:
  fake activation complete   a queued activation runs start -> context ->
                             model -> commit -> finalize; terminal state +
                             decision_counter + lifecycle events land
  recorded step order        dbos.operation_outputs shows the exact durable
                             step sequence (replay evidence, §9.3)
  model-response reuse       §9.3: a persisted ModelResponse (crash before the
                             DBOS checkpoint) is REUSED on replay — the model
                             is NOT re-dispatched for that decision
  interrupted request        §9.5: a non-ok attempt with no persisted decision
                             is marked `interrupted` + usage_uncertain on boot
  no dispatch over hold      dispatch_pending returns 0 while
                             system_state.scheduling_hold is set
"""

from __future__ import annotations

import json
import uuid

import asyncpg
import pytest
from sqlalchemy import select, text

from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    AgentNote,
    CapabilityReport,
    Event,
    ModelCall,
    ModelOutcome,
    ModelProfile,
    ModelProfileVersion,
    ModelResponse,
    Room,
    RoomMember,
    RoomStatus,
    Run,
    RunMember,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.attempts import make_db_recorder  # noqa: F401 - exercised via runner
from agora.llm.gateway import FakeGateway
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
    return base.model_copy(update={"AGORA_MAX_DECISIONS": 2, "AGORA_GLOBAL_ACTIVATION_SLOTS": 1})


def _dbos_url() -> str:
    return load_settings().DBOS_SYSTEM_DATABASE_URL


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
    """A frozen model profile version (window + knobs) for the run member."""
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


async def _seed_run(session_factory, room_id: str) -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state="active",
        phase="INDEPENDENT",
        phase_generation=1,
        config_snapshot={"topic": "t35 containment", "assignment": "investigate the design"},
        budget={"max": 1000},
        spent={},
        reserved={},
    )
    async with session_factory() as session:
        session.add(r)
        await session.commit()
    return r.id


async def _seed_member(session_factory, room_id: str, run_id: str, agent_id: str, profile_id: str) -> None:
    async with session_factory() as session:
        session.add(
            RoomMember(
                id=uid(),
                room_id=room_id,
                agent_id=agent_id,
                protocol_role="investigator",
            )
        )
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


async def _seed_activation(session_factory, room_id: str, agent_id: str, run_id: str) -> str:
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        activation = Activation(
            id=uid(),
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=1,
            state=ActivationState.queued,
        )
        session.add(activation)
        await session.commit()
        return activation.id


async def _seed_full(
    session_factory,
    gateway: FakeGateway,
) -> tuple[str, str]:
    """Seed a complete room/agent/run/activation. Returns (room_id, activation_id)."""
    room_id = await _seed_room(session_factory, f"t35-{uuid.uuid4().hex[:8]}")
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:6]}")
    profile_id = await _seed_profile(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    await _seed_member(session_factory, room_id, run_id, agent_id, profile_id)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    return room_id, activation_id


async def _agent_of(session_factory, activation_id: str) -> str:
    async with session_factory() as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        return a.agent_id


def _note_batch(content: str) -> str:
    return json.dumps(
        {
            "schema_version": 1,
            "summary": "t35 batch",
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


async def _step_order(wf_uuid: str) -> list[str]:
    conn = await asyncpg.connect(_dbos_url())
    try:
        rows = await conn.fetch(
            "select function_name from dbos.operation_outputs where workflow_uuid=$1 order by function_id",
            wf_uuid,
        )
    finally:
        await conn.close()
    return [r["function_name"] for r in rows]


async def _wf_status(wf_uuid: str) -> str | None:
    conn = await asyncpg.connect(_dbos_url())
    try:
        row = await conn.fetchrow("select status from dbos.workflow_status where workflow_uuid=$1", wf_uuid)
    finally:
        await conn.close()
    return row["status"] if row else None


async def _event_counts(session_factory, room_id: str, activation_id: str) -> dict[str, int]:
    async with session_factory() as session:
        rows = (
            await session.execute(
                select(Event.event_type).where(Event.room_id == room_id, Event.activation_id == activation_id)
            )
        ).all()
    counts: dict[str, int] = {}
    for (et,) in rows:
        counts[et] = counts.get(et, 0) + 1
    return counts


# --- fake activation complete + recorded step order ---------------------------------


async def test_fake_activation_complete_step_order(session_factory, settings) -> None:
    """A queued activation runs the full durable chain and completes, with the
    exact step sequence recorded in dbos.operation_outputs (§9.3 evidence)."""
    batch = _note_batch("t35 complete-run note")
    gateway = FakeGateway(default=[{"content": batch}])
    room_id, activation_id = await _seed_full(session_factory, gateway)
    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t35-a"
    )
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)

        # Terminal state + decision counter.
        async with session_factory() as session:
            a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
            assert a.state is ActivationState.completed
            assert a.decision_counter == 2  # AGORA_MAX_DECISIONS=2, no yield
            # Domain effects: one note per decision (write_note accepted).
            notes = (
                (await session.execute(select(AgentNote).where(AgentNote.owner_agent_id == a.agent_id)))
                .scalars()
                .all()
            )
            assert len(notes) == 2
            # Persisted model responses, one per decision.
            responses = (
                (await session.execute(select(ModelResponse).where(ModelResponse.activation_id == a.id)))
                .scalars()
                .all()
            )
            assert [(r.decision_number, r.repair_number) for r in responses] == [(1, 0), (2, 0)]
            # Lifecycle events, exactly once each (idempotent effect keys).
            counts = await _event_counts(session_factory, room_id, activation_id)
        assert counts.get("activation.started") == 1
        assert counts.get("activation.context_built") == 2
        assert counts.get("activation.completed") == 1

        # Recorded durable step order (§9.3: the replay trail).
        order = await _step_order(f"act:{activation_id}")
        assert order == [
            "start_activation_step",
            "build_context_step",
            "run_model_step",
            "commit_batch_step",
            "build_context_step",
            "run_model_step",
            "commit_batch_step",
            "finalize_activation_step",
        ]
        status = await _wf_status(f"act:{activation_id}")
        assert status == "SUCCESS"
    finally:
        await worker.stop()


# --- §9.3 recovery replay: persisted decision reused, no re-dispatch -----------------


async def test_recovery_reuses_persisted_model_response(session_factory, settings) -> None:
    """§9.3: a completed parsed decision persisted in the application DB is
    REUSED after replay even if its DBOS step checkpoint was not yet written.

    Deterministic construction of the exact crash state: decision 1's
    ModelResponse already exists (the first run completed the model call +
    persisted the decision, then crashed before the DBOS checkpoint). A fresh
    worker replaying the activation must NOT re-dispatch decision 1 to the
    model — it reuses the stored batch and commits it exactly once."""
    content = "t35 recovery-reuse note"
    batch = _note_batch(content)
    # Only decision 2 is ever scriptable: the gateway MUST see only d2.
    gateway = FakeGateway(default=[{"content": batch}])
    room_id, activation_id = await _seed_full(session_factory, gateway)
    agent_id = await _agent_of(session_factory, activation_id)

    # Pre-seed the crashed-run state for decision 1: a persisted parsed decision
    # (and its ok attempt) with NO DBOS checkpoint.
    key1 = f"act:{activation_id}:d1"
    async with session_factory() as session:
        mr = ModelResponse(
            id=uid(),
            activation_id=activation_id,
            decision_number=1,
            repair_number=0,
            logical_key=key1,
            content=batch,
            batch_json=batch,
            content_hash="h" * 64,
        )
        session.add(mr)
        session.add(
            ModelCall(
                logical_key=key1,
                attempt=1,
                request_id=f"req-seed-{activation_id[:12]}-a1",
                outcome=ModelOutcome.ok,
                usage={"prompt_tokens": 1, "completion_tokens": 1},
            )
        )
        await session.commit()

    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t35-r"
    )
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)

        # Decision 1 was NOT re-dispatched to the model (§9.3 reuse).
        keys = list(gateway.dispatches)
        assert all(k != key1 for k in keys), "recovered decision 1 was re-dispatched to the model"
        assert f"act:{activation_id}:d2" in keys  # decision 2 dispatched normally

        # Both notes committed exactly once (d1 from the reused batch, d2 fresh).
        async with session_factory() as session:
            notes = (
                (
                    await session.execute(
                        select(AgentNote).where(AgentNote.owner_agent_id == agent_id).order_by(AgentNote.id)
                    )
                )
                .scalars()
                .all()
            )
            assert [n.text for n in notes] == [content, content]
            counts = await _event_counts(session_factory, room_id, activation_id)
        assert counts.get("activation.started") == 1
        assert counts.get("activation.completed") == 1
        assert counts.get("activation.context_built") == 2
    finally:
        await worker.stop()


# --- §9.5 recovery: abandoned physical request marked interrupted -------------------


async def test_recovery_marks_abandoned_request_interrupted(session_factory, settings) -> None:
    """§9.5: a crash between the attempt record and the response commit leaves a
    non-ok attempt with no persisted decision; on startup that physical request
    is marked `interrupted` with an uncertainty note (usage unknown)."""
    gateway = FakeGateway(default=[{"content": _note_batch("t35 interrupted")}])
    room_id, activation_id = await _seed_full(session_factory, gateway)

    # Construct the crashed state: activation mid-run, one non-ok attempt for
    # decision 1, and NO ModelResponse for it.
    key1 = f"act:{activation_id}:d1"
    async with session_factory() as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        a.state = ActivationState.running  # crashed while running
        session.add(
            ModelCall(
                logical_key=key1,
                attempt=1,
                request_id=f"req-abandon-{activation_id[:12]}-a1",
                outcome=ModelOutcome.http_error,
            )
        )
        await session.commit()

    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t35-i"
    )
    try:
        report = await worker.start()  # reconcile_on_startup runs the marking
        # >= 1: reconcile marks every abandoned request on this shared DB
        # (leftover in-flight states from other integration tests are
        # correctly abandoned too); the scoped assertion below is the contract.
        assert report.interrupted_requests >= 1
        async with session_factory() as session:
            call = (
                await session.execute(select(ModelCall).where(ModelCall.logical_key == key1))
            ).scalar_one()
            assert call.outcome is ModelOutcome.interrupted
            assert (call.uncertainty or {}).get("usage_uncertain") is True
            assert (call.uncertainty or {}).get("reason") == "interrupted_at_restart"
    finally:
        await worker.stop()


# --- no dispatch over a scheduling hold ---------------------------------------------


async def test_dispatch_blocked_by_scheduling_hold(session_factory, settings) -> None:
    """While system_state.scheduling_hold is set, dispatch_pending enqueues
    nothing (§9.5: never dispatch over a hold)."""
    gateway = FakeGateway(default=[{"content": _note_batch("t35 hold note")}])
    room_id, activation_id = await _seed_full(session_factory, gateway)
    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t35-hold"
    )
    try:
        await worker.start()
        async with session_factory() as session:
            await session.execute(
                text("UPDATE system_state SET scheduling_hold = true WHERE id = :id"), {"id": SYSTEM_STATE_ID}
            )
            await session.commit()
        try:
            assert await worker.dispatch_pending() == 0
            # Still queued, no workflow row created.
            assert await _activation_state(session_factory, activation_id) is ActivationState.queued
            assert await _wf_status(f"act:{activation_id}") is None
        finally:
            async with session_factory() as session:
                await session.execute(
                    text("UPDATE system_state SET scheduling_hold = false WHERE id = :id"),
                    {"id": SYSTEM_STATE_ID},
                )
                await session.commit()
    finally:
        await worker.stop()


# --- T-STEP-COMPLETE (T4.5): stepped activation completion returns room to paused --


async def test_step_completion_returns_room_to_paused(session_factory, settings) -> None:
    """§15.3: a stepped room runs exactly one bounded activation; on COMPLETION
    the room returns to `paused`, the permit is finalized (cleared), and a
    `run.step_finished` event is appended. Deterministic: the seeded activation
    is frozen at the current epoch, the room is put in `stepping` with a live
    unconsumed permit bound to it, the fake gateway returns one valid
    write_note batch -> the workflow completes -> finalize_activation
    finalizes the step in the same transaction."""
    gateway = FakeGateway(default=[{"content": _note_batch("t35 step note")}])
    room_id, activation_id = await _seed_full(session_factory, gateway)
    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t35-step"
    )
    try:
        await worker.start()
        # Put the room in `stepping` with a live consumed permit bound to the
        # seeded activation (AFTER worker.start(): startup reconciliation
        # finalizes pre-existing orphaned permits, which is the other half of
        # the §15.3 guarantee this test isolates).
        async with session_factory() as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
            room.status = RoomStatus.stepping
            room.step_permit = {"id": "permit-t35", "epoch": room.control_epoch, "consumed": True}
            room.step_activation = activation_id
            await session.commit()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)

        async with session_factory() as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
            assert room.status is RoomStatus.paused  # §15.3: back to paused
            assert room.step_permit is None  # permit finalized
            assert room.step_activation is None

        counts = await _event_counts(session_factory, room_id, activation_id)
        assert counts.get("run.step_finished") == 1  # step finalize event appended
        assert counts.get("activation.completed") == 1
    finally:
        await worker.stop()


# --- ADR-0046 wiring: the probe's SELECTED mode must reach the dispatched request ----


class _CapturingGateway(FakeGateway):
    """A FakeGateway that records the ACTUAL ``ModelRequest.settings`` each
    dispatch carries — the seam ADR-0046's fix lives at. A unit test of
    ``_model_settings_with_mode`` proves the helper; only THIS proves the
    production dispatch path CALLS it (the exact T8.6 defect class: helper
    defined, never invoked → mode silently dropped before the request)."""

    def __init__(self, default: list[dict]) -> None:
        super().__init__(default=default)
        self.seen_settings: list[dict] = []

    async def complete(self, req, *, cancel=None):  # type: ignore[override]
        self.seen_settings.append(dict(req.settings))
        return await super().complete(req, cancel=cancel)


async def _profile_version_of(session_factory, activation_id: str) -> str:
    async with session_factory() as session:
        act = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        rm = (await session.execute(select(RunMember).where(RunMember.run_id == act.run_id))).scalar_one()
        return str(rm.profile_version_id)


async def _seed_report(session_factory, version_id: str, *, selected_mode: str, usable: bool) -> None:
    async with session_factory() as session:
        session.add(
            CapabilityReport(
                id=uid(),
                profile_version_id=version_id,
                server_fingerprint="srv-t86",
                runtime_fingerprint="rt-t86",
                suite_version="t7.1/5",
                test_results={"selected_mode": selected_mode, "structural": "19/20"},
                selected_mode=selected_mode,
                usable=usable,
            )
        )
        await session.commit()


async def test_selected_mode_reaches_dispatched_request_settings(session_factory, settings) -> None:
    """ADR-0046 / §21.5: when the capability probe SELECTED ``json_object``
    for the run member's frozen profile version, the dispatched request's
    settings must carry exactly that mode's ``response_format`` envelope —
    production dispatches the SAME way it was probed."""
    batch = _note_batch("t86 wiring note")
    gateway = _CapturingGateway(default=[{"content": batch}])
    room_id, activation_id = await _seed_full(session_factory, gateway)
    vid = await _profile_version_of(session_factory, activation_id)
    await _seed_report(session_factory, vid, selected_mode="json_object", usable=True)

    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t86-w"
    )
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)
        # The dispatched request(s) carried the probe-selected envelope.
        assert gateway.seen_settings, "no model request was dispatched"
        for s in gateway.seen_settings:
            assert s.get("response_format") == {"type": "json_object"}, s
    finally:
        await worker.stop()


async def test_no_usable_report_dispatches_unconstrained(session_factory, settings) -> None:
    """ADR-0046 guard: with NO usable capability report, the dispatch must
    carry NO ``response_format`` (today's unconstrained behavior) — the mode
    read returns None and ``_model_settings_with_mode`` is a no-op."""
    batch = _note_batch("t86 unconstrained note")
    gateway = _CapturingGateway(default=[{"content": batch}])
    room_id, activation_id = await _seed_full(session_factory, gateway)
    # No capability report seeded for the run member's profile version.

    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t86-n"
    )
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)
        assert gateway.seen_settings, "no model request was dispatched"
        for s in gateway.seen_settings:
            assert "response_format" not in s, s
    finally:
        await worker.stop()
