"""T6.4 §18.3 — SYNTHESIS activation cap (MAX_SYNTHESIS_ACTIVATIONS = 2).

The cap counts CREATED synthesis activations (any state) — a failed
synthesis still consumed its allowance, so the run cannot loop synthesis
forever. Past the cap the synthesis wakes stay PENDING (the phase-exit
driver owns the partial-closure transition). Integration: live scheduler
pass against the compose Postgres, no mocks.
"""

import uuid

import pytest
from sqlalchemy import func, select, text

from agora.db.models import Activation, Agent, Room, Run, RunMember, RunState, WakeItem
from agora.db.session import make_engine, make_session_factory
from agora.runtime.scheduler import MAX_SYNTHESIS_ACTIVATIONS, Scheduler
from agora.services.mutations import SYSTEM_STATE_ID
from agora.settings import AgoraSettings, load_settings

pytestmark = [pytest.mark.integration]


def _settings() -> AgoraSettings:
    # Hermetic against shared-DB pollution: the dev DB accumulates queued
    # activations from other integration tests (they enqueue and never
    # dispatch), so the default AGORA_GLOBAL_ACTIVATION_SLOTS=4 would block
    # the scheduler at the GLOBAL gate — before the §18.3 cap is even
    # reached — making the negative test vacuous. High slot ceilings mean
    # ONLY the synthesis cap can be what blocks.
    return AgoraSettings(  # type: ignore[call-arg]
        _env_file=None,
        AGORA_AGENT_COOLDOWN_S=0,
        AGORA_GLOBAL_ACTIVATION_SLOTS=10_000,
        AGORA_ROOM_MAX_CONCURRENT=10,
    )


def uid() -> str:
    return str(uuid.uuid4())


@pytest.fixture(scope="module")
def _engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(_engine):
    return make_session_factory(_engine)


@pytest.fixture(autouse=True)
async def _cleanup_my_rooms(session_factory):
    """Remove any rooms this module created (cascade: activations/wakes/runs)."""
    yield
    async with session_factory() as session:
        # effect_receipts / action_outcomes / wake_items point at this room's
        # events via plain (NO ACTION) FKs — delete them first, then the room
        # (its events/activations/wakes cascade from there).
        for stmt in (
            "DELETE FROM effect_receipts WHERE primary_event_id IN "
            "(SELECT e.id FROM events e JOIN rooms r ON r.id = e.room_id "
            "WHERE r.title LIKE 't64-syn-cap-%')",
            "DELETE FROM action_outcomes WHERE primary_event_id IN "
            "(SELECT e.id FROM events e JOIN rooms r ON r.id = e.room_id "
            "WHERE r.title LIKE 't64-syn-cap-%')",
            "DELETE FROM wake_items WHERE ref_event_id IN "
            "(SELECT e.id FROM events e JOIN rooms r ON r.id = e.room_id "
            "WHERE r.title LIKE 't64-syn-cap-%')",
            "DELETE FROM rooms WHERE title LIKE 't64-syn-cap-%'",
        ):
            await session.execute(text(stmt))
        await session.commit()


async def _seed_room(session_factory, tag: str) -> str:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=uid(), title=f"t64-syn-cap-{tag}", mode="research", status="running")
        session.add(room)
        await session.commit()
        return room.id


async def _seed_run(session_factory, room_id: str, tag: str) -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state=RunState.active,
        phase="SYNTHESIS",
        phase_generation=4,
        config_snapshot={
            "mode": "research",
            "budget": {"max_tokens": 100_000, "max_activations": 200},
            "auto_phase_exit": True,
        },
        budget={"max_tokens": 100_000, "max_activations": 200},
        spent={},
        reserved={},
        uncertain={},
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


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_member(session_factory, run_id: str, agent_id: str, role: str) -> None:
    async with session_factory() as session:
        session.add(RunMember(id=uid(), run_id=run_id, agent_id=agent_id, frozen_role=role))
        await session.commit()


async def _seed_failed_synthesis_activation(
    session_factory, run_id: str, room_id: str, agent_id: str, tag: str
) -> None:
    """A TERMINAL synthesis activation: it counts against the §18.3 cap
    (created count, any state) but is not 'active' for the capacity gate."""
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO activations (id, run_id, room_id, agent_id, epoch, "
                "phase_generation, frozen_config_refs, wake_ids, workflow_id, "
                "state, decision_counter, ended_at) VALUES "
                "(:id, :run_id, :room_id, :agent_id, 0, 4, "
                '\'{"phase": "SYNTHESIS", "stepped": false}\', \'[]\', '
                ":wf, 'failed', 1, now())"
            ),
            {
                "id": uid(),
                "run_id": run_id,
                "room_id": room_id,
                "agent_id": agent_id,
                "wf": f"act-failed-{tag}",
            },
        )
        await session.commit()


async def _seed_wake(session_factory, room_id: str, run_id: str, agent_id: str) -> str:
    wake_id = uid()
    async with session_factory() as session:
        session.add(
            WakeItem(
                id=wake_id,
                room_id=room_id,
                run_id=run_id,
                agent_id=agent_id,
                reason="phase_entry",
                priority=0,
            )
        )
        await session.commit()
    return wake_id


async def _wake_state(session_factory, wake_id: str) -> str:
    async with session_factory() as session:
        row = (await session.execute(select(WakeItem.state).where(WakeItem.id == wake_id))).scalar_one()
    return row.value if hasattr(row, "value") else str(row)


async def _new_activations(session_factory, run_id: str, room_id: str, agent_id: str) -> int:
    async with session_factory() as session:
        return (
            await session.execute(
                select(func.count())
                .select_from(Activation)
                .where(Activation.room_id == room_id, Activation.agent_id == agent_id)
            )
        ).scalar_one()


# --- negative: cap reached -> wake stays pending ---------------------------------


async def test_synthesis_cap_blocks_third_activation(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, tag)
    run_id = await _seed_run(session_factory, room_id, tag)
    # Two FAILED synthesis activations (distinct agents; terminal state so
    # the one-active-per-room-agent partial index is satisfied).
    for i in range(2):
        agent_id = await _seed_agent(session_factory, f"syn-{i}-{tag}")
        await _seed_member(session_factory, run_id, agent_id, "synthesizer")
        await _seed_failed_synthesis_activation(session_factory, run_id, room_id, agent_id, tag)
    # A third agent with a pending synthesis wake + a run membership.
    pending_agent = await _seed_agent(session_factory, f"syn-pending-{tag}")
    await _seed_member(session_factory, run_id, pending_agent, "synthesizer")
    wake_id = await _seed_wake(session_factory, room_id, run_id, pending_agent)

    assert MAX_SYNTHESIS_ACTIVATIONS == 2  # the guard's constant
    await Scheduler(_settings(), session_factory).run_once(limit_rooms=50)

    # The cap held: no third activation was created and the wake is still
    # PENDING (the phase-exit driver will close the run with the partial
    # ledger report — the scheduler must not schedule another synthesis).
    assert await _new_activations(session_factory, run_id, room_id, pending_agent) == 0
    assert await _wake_state(session_factory, wake_id) == "pending"


# --- positive control: one used -> the second is still scheduled -------------------


async def test_synthesis_cap_allows_second_activation(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, tag)
    run_id = await _seed_run(session_factory, room_id, tag)
    used_agent = await _seed_agent(session_factory, f"syn-used-{tag}")
    await _seed_member(session_factory, run_id, used_agent, "synthesizer")
    await _seed_failed_synthesis_activation(session_factory, run_id, room_id, used_agent, tag)
    pending_agent = await _seed_agent(session_factory, f"syn-second-{tag}")
    await _seed_member(session_factory, run_id, pending_agent, "synthesizer")
    wake_id = await _seed_wake(session_factory, room_id, run_id, pending_agent)

    await Scheduler(_settings(), session_factory).run_once(limit_rooms=50)

    # Under the cap: the second synthesis activation schedules normally.
    assert await _new_activations(session_factory, run_id, room_id, pending_agent) == 1
    assert await _wake_state(session_factory, wake_id) == "claimed"
