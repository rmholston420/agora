"""T1.3 acceptance (spec §7.1/§7.2/§7.3, §21.3): transactional mutation service.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Mandatory assertions exercised here:
  T-SEQ-1   Fifty concurrent logical effects -> committed sequences exactly 1-50
  T-IDEM-1  Duplicate effect key -> one logical effect + original result
  T-IDEM-2  Changed payload under same key -> idempotency_conflict
  T-EPOCH-1 Pause (epoch bump) between inference and commit prevents the write
  T-EPOCH-2 Finalization after pause occurs without publishing research
  Rollback  A failed mutation leaves no orphan receipt/event/domain row
"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import select, text

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import (
    Activation,
    Agent,
    EffectReceipt,
    Event,
    Outbox,
    Post,
    Room,
    Run,
    Visibility,
)
from agora.db.session import make_engine, make_session_factory
from agora.services.mutations import (
    MutationRequest,
    MutationService,
    activation_action_key,
    stable_input_hash,
)
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]

SYSTEM_STATE_ID = "00000000-0000-7000-8000-000000000000"


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


async def _seed_room(session_factory, title: str) -> str:
    """Seed one fresh room (+ system_state row) and return its id."""
    async with session_factory() as session:
        # Idempotent: the singleton may already exist (shared compose DB).
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=str(uuid.uuid4()), title=title, mode="research")
        session.add(room)
        await session.commit()
        return room.id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=str(uuid.uuid4()), handle=handle, display_name=handle, default_role="critic")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_run(session_factory, room_id: str) -> str:
    async with session_factory() as session:
        run = Run(
            id=str(uuid.uuid4()),
            room_id=room_id,
            phase="research",
            phase_generation=1,
            config_snapshot={"mode": "research"},
            budget={"max": 1000},
            spent={},
            reserved={},
        )
        session.add(run)
        await session.commit()
        return run.id


async def _seed_activation(session_factory, room_id: str, agent_id: str, run_id: str) -> str:
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        activation = Activation(
            id=str(uuid.uuid4()),
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=1,
        )
        session.add(activation)
        await session.commit()
        return activation.id


def runid() -> str:
    """Fresh per-run identifier: effect keys must be unique across re-runs
    (the compose DB persists receipts)."""
    return uuid.uuid4().hex[:10]


def _req(
    room_id: str,
    key: str,
    payload: dict,
    *,
    activation_id: str | None = None,
    run_id: str | None = None,
    event_type: str = "note.written",
    apply=None,
    outbox=(),
):
    return MutationRequest(
        room_id=room_id,
        effect_key=key,
        input=payload,
        actor_type="system",
        actor_id="protocol-coordinator",
        event_type=event_type,
        payload=payload,
        apply=apply,
        run_id=run_id,
        activation_id=activation_id,
        outbox=outbox,
    )


# --- T-SEQ-1 --------------------------------------------------------------------


async def test_t_seq_1_fifty_concurrent_effects_no_gaps(engine, session_factory) -> None:
    """Fifty concurrent logical effects yield committed sequences exactly 1-50."""
    room_id = await _seed_room(session_factory, "t-seq-1")
    svc = MutationService(session_factory)

    async def effect(i: int):
        r = await svc.execute(_req(room_id, f"seq-test-{runid()}-{i}", {"n": i}, event_type="note.written"))
        assert not isinstance(r, DomainError), r
        assert r.replayed is False
        return r.room_seq

    seqs = await asyncio.gather(*(effect(i) for i in range(50)))
    assert sorted(seqs) == list(range(1, 51)), f"committed sequences not exactly 1-50: {sorted(seqs)}"
    # Room projection agrees, and no gap-free sequence was used.
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        assert room.last_seq == 50
        event_seqs = [
            r[0]
            for r in (
                await session.execute(
                    select(Event.room_seq).where(Event.room_id == room_id).order_by(Event.room_seq)
                )
            ).all()
        ]
        assert event_seqs == list(range(1, 51))


# --- T-IDEM-1 / T-IDEM-2 ----------------------------------------------------------


async def test_t_idem_1_duplicate_key_returns_original_result(engine, session_factory) -> None:
    room_id = await _seed_room(session_factory, "t-idem-1")
    svc = MutationService(session_factory)
    payload = {"note": "first"}
    reqkey = f"idem-1-{runid()}"
    r1 = await svc.execute(_req(room_id, reqkey, payload))
    r2 = await svc.execute(_req(room_id, reqkey, payload))
    assert not isinstance(r1, DomainError)
    assert not isinstance(r2, DomainError)
    assert r2.replayed is True
    assert r2.room_seq == r1.room_seq
    assert r2.primary_event_id == r1.primary_event_id
    assert r2.result == r1.result
    # Exactly ONE logical application: one event, one receipt.
    async with session_factory() as session:
        events = (await session.execute(select(Event).where(Event.room_id == room_id))).scalars().all()
        receipts = (
            (await session.execute(select(EffectReceipt).where(EffectReceipt.effect_key == reqkey)))
            .scalars()
            .all()
        )
        assert len(events) == 1
        assert len(receipts) == 1


async def test_t_idem_2_changed_payload_is_conflict(engine, session_factory) -> None:
    room_id = await _seed_room(session_factory, "t-idem-2")
    svc = MutationService(session_factory)
    key = f"idem-2-{runid()}"
    r1 = await svc.execute(_req(room_id, key, {"v": 1}))
    assert not isinstance(r1, DomainError)
    r2 = await svc.execute(_req(room_id, key, {"v": 2}))  # changed input, same key
    assert isinstance(r2, DomainError)
    assert r2.code is ErrorCode.idempotency_conflict
    # No second event, no second receipt, original result intact.
    async with session_factory() as session:
        events = (await session.execute(select(Event).where(Event.room_id == room_id))).scalars().all()
        assert len(events) == 1
        receipt = (
            await session.execute(select(EffectReceipt).where(EffectReceipt.effect_key == key))
        ).scalar_one()
        assert receipt.result == {"v": 1}


# --- T-EPOCH-1 ---------------------------------------------------------------------


async def test_t_epoch_1_epoch_bump_prevents_research_write(engine, session_factory) -> None:
    """Pause (control_epoch bump) between inference and commit: the stale-epoch
    activation's research write is rejected (INV-6) and rolls back fully."""
    room_id = await _seed_room(session_factory, "t-epoch-1")
    agent_id = await _seed_agent(session_factory, f"e1-{uuid.uuid4().hex[:8]}")
    run_id = await _seed_run(session_factory, room_id)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    svc = MutationService(session_factory)

    # The "inference" completes; meanwhile the operator pauses (epoch bump).
    async with session_factory() as session:
        await session.execute(
            text("UPDATE rooms SET control_epoch = control_epoch + 1 WHERE id = :id"),
            {"id": room_id},
        )
        await session.commit()

    # The commit of the research write now fails epoch validation.
    effect_key = activation_action_key(activation_id, 1, 0)
    r = await svc.execute(
        _req(
            room_id,
            effect_key,
            {"claim": "stale"},
            activation_id=activation_id,
            run_id=run_id,
            event_type="claim.proposed",
        )
    )
    assert isinstance(r, DomainError)
    assert r.code is ErrorCode.epoch_mismatch
    # Fully rolled back: no event, no receipt for this key, no room_seq advance.
    async with session_factory() as session:
        events = (await session.execute(select(Event).where(Event.room_id == room_id))).scalars().all()
        assert len(events) == 0
        receipts = (
            (await session.execute(select(EffectReceipt).where(EffectReceipt.effect_key == effect_key)))
            .scalars()
            .all()
        )
        assert not receipts
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        assert room.last_seq == 0


# --- T-EPOCH-2 ---------------------------------------------------------------------


async def test_t_epoch_2_finalize_after_pause_without_publishing(engine, session_factory) -> None:
    """The restricted finalization transaction (spec §7.6) may run after the
    pause: it records accounting/finalization ONLY — no research published."""
    room_id = await _seed_room(session_factory, "t-epoch-2")
    agent_id = await _seed_agent(session_factory, f"e2-{uuid.uuid4().hex[:8]}")
    run_id = await _seed_run(session_factory, room_id)
    activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
    # Pause: bump epoch (as in T-EPOCH-1).
    async with session_factory() as session:
        await session.execute(
            text("UPDATE rooms SET control_epoch = control_epoch + 1 WHERE id = :id"),
            {"id": room_id},
        )
        await session.commit()

    svc = MutationService(session_factory)
    r = await svc.finalize_rejected_activation(
        room_id=room_id, activation_id=activation_id, error="epoch_mismatch"
    )
    assert r.replayed is False
    assert r.result == {"activation_id": activation_id, "state": "rejected_epoch"}
    async with session_factory() as session:
        events = (await session.execute(select(Event).where(Event.room_id == room_id))).scalars().all()
        # Exactly the finalization event; nothing published.
        assert len(events) == 1
        assert events[0].event_type == "activation.rejected_epoch"
        assert events[0].actor_type == "system"
        posts = (await session.execute(select(Post).where(Post.room_id == room_id))).scalars().all()
        assert len(posts) == 0
        activation = (
            await session.execute(select(Activation).where(Activation.id == activation_id))
        ).scalar_one()
        assert activation.state == "rejected_epoch"


# --- Rollback: no orphan rows --------------------------------------------------------


async def test_rollback_leaves_no_orphan_rows(engine, session_factory) -> None:
    """A failed domain apply (after receipt-less state) rolls back everything:
    no orphan receipt/event/domain row, room_seq unchanged."""
    room_id = await _seed_room(session_factory, "rollback")
    svc = MutationService(session_factory)
    key = f"rollback-{runid()}"

    async def boom(session):
        session.add(
            Post(
                room_id=room_id,
                author="system",
                kind="finding",
                body="orphan attempt",
                visibility=Visibility.room,
            )
        )
        raise RuntimeError("simulated mid-transaction failure")

    with pytest.raises(RuntimeError, match="simulated mid-transaction failure"):
        await svc.execute(_req(room_id, key, {"x": 1}, apply=boom))
    async with session_factory() as session:
        posts = (await session.execute(select(Post).where(Post.room_id == room_id))).scalars().all()
        events = (await session.execute(select(Event).where(Event.room_id == room_id))).scalars().all()
        receipts = (
            (await session.execute(select(EffectReceipt).where(EffectReceipt.effect_key == key)))
            .scalars()
            .all()
        )
        outbox = (await session.execute(select(Outbox))).scalars().all()
        # The outbox table has no room column; scope to this test's effect key.
        # (A global `len(outbox) == 0` is wrong on the shared compose DB once
        # other tests write legitimate `activation.enqueue` rows.)
        orphans = [o for o in outbox if key in o.deduplication_key]
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        assert len(posts) == 0, "orphan domain row survived rollback"
        assert len(events) == 0
        assert len(receipts) == 0
        assert len(orphans) == 0
        assert room.last_seq == 0


# --- §7.2 stable keys -----------------------------------------------------------------


def test_stable_key_formats() -> None:
    a = "a1"
    assert activation_action_key(a, 2, 3) == "act:a1:decision:2:action:3"
    assert stable_input_hash({"b": 1, "a": 2}) == stable_input_hash({"a": 2, "b": 1})
    assert stable_input_hash({"a": 1}) != stable_input_hash({"a": 2})
