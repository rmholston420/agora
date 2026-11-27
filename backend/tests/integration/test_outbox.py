"""T1.4 acceptance (spec §11.4, T1.4): durable outbox.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Acceptance:
  - outbox intent exists iff the enclosing effect commits;
  - duplicate (concurrent) lease test: one row is leased by at most one owner;
  - expired lease test: expired leases are reclaimed to pending safely;
  - ack -> dispatched (terminal); fail -> backoff then terminal failed;
  - deduplication key is unique (T-REC-3 consumer-side dedup anchor).
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import delete, select, text

from agora.core.errors import DomainError
from agora.db.models import Event, Outbox, Room
from agora.db.session import make_engine, make_session_factory
from agora.services.mutations import MutationRequest, MutationService
from agora.services.outbox import OutboxService
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def runid() -> str:
    return uuid.uuid4().hex[:10]


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module", autouse=True)
def _drain_stale_outbox(engine):
    """The shared dev DB accumulates pending/leased outbox rows from prior
    test runs. ``claim_eligible`` orders by ``created_at`` ASC, so stale rows
    are leased ahead of the rows this module seeds and the duplicate-claim and
    ack/fail tests observe zero of their own rows. Move any non-terminal rows
    to the terminal ``dispatched`` state up front (the same disposal the tests
    already apply to their own rows) so each run starts from a clean outbox."""
    import asyncio

    async def _drain():
        factory = make_session_factory(engine)
        async with factory() as session:
            await session.execute(
                text(
                    "UPDATE outbox SET state = 'dispatched', lease_owner = NULL, "
                    "lease_expires_at = NULL WHERE state IN ('pending', 'leased')"
                )
            )
            await session.commit()

    asyncio.new_event_loop().run_until_complete(_drain())
    yield


async def _seed_room(session_factory, title: str) -> str:
    async with session_factory() as session:
        from sqlalchemy import text

        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": "00000000-0000-7000-8000-000000000000"},
        )
        room = Room(id=str(uuid.uuid4()), title=title, mode="research")
        session.add(room)
        await session.commit()
        return room.id


async def _cleanup(session_factory, prefix: str) -> None:
    async with session_factory() as session:
        await session.execute(delete(Outbox).where(Outbox.deduplication_key.like(f"{prefix}%")))
        await session.commit()


def _svc(session_factory, **kw) -> OutboxService:
    return OutboxService(session_factory, **kw)


def _req(room_id: str, key: str, payload: dict, outbox: tuple[dict, ...] = ()) -> MutationRequest:
    return MutationRequest(
        room_id=room_id,
        effect_key=key,
        input=payload,
        actor_type="system",
        actor_id="protocol-coordinator",
        event_type="note.written",
        payload=payload,
        outbox=outbox,
    )


# --- outbox exists iff the effect commits ------------------------------------------


async def test_outbox_exists_iff_effect_commits(session_factory) -> None:
    room_id = await _seed_room(session_factory, "outbox-commit")
    rid = runid()
    svc = MutationService(session_factory)

    # Committing effect -> outbox row present.
    r = await svc.execute(
        _req(
            room_id,
            f"ob-{rid}",
            {"a": 1},
            outbox=({"kind": "wake.dispatch", "payload": {"room": room_id}},),
        )
    )
    assert not isinstance(r, DomainError)
    async with session_factory() as session:
        rows = (
            (await session.execute(select(Outbox).where(Outbox.deduplication_key.like(f"ob-{rid}%"))))
            .scalars()
            .all()
        )
        assert len(rows) == 1
        assert rows[0].kind == "wake.dispatch"

    # Failing effect -> NO outbox row (rolled back with the transaction).
    async def boom(session):
        raise RuntimeError("nope")

    failing = _req(
        room_id, f"obfail-{rid}", {"a": 2}, outbox=({"kind": "wake.dispatch", "payload": {"x": 1}},)
    )
    failing.apply = boom
    with pytest.raises(RuntimeError, match="nope"):
        await svc.execute(failing)
    async with session_factory() as session:
        rows = (
            (await session.execute(select(Outbox).where(Outbox.deduplication_key.like(f"obfail-{rid}%"))))
            .scalars()
            .all()
        )
        events = (await session.execute(select(Event).where(Event.room_id == room_id))).scalars().all()
        assert len(rows) == 0, "outbox row survived a rolled-back effect"
        # the failed effect produced exactly one committed event (the first one)
        assert len(events) == 1
    await _cleanup(session_factory, f"ob-{rid}")


# --- duplicate lease test -------------------------------------------------------------


async def test_concurrent_claims_never_double_lease(session_factory) -> None:
    rid = runid()
    await _seed_room(session_factory, "outbox-lease")
    # Seed 8 pending rows directly (they belong to no effect; cleanup after).
    async with session_factory() as session:
        for i in range(8):
            session.add(
                Outbox(
                    kind="wake.dispatch",
                    payload={"i": i},
                    deduplication_key=f"lease-{rid}-{i}",
                )
            )
        await session.commit()

    svc = _svc(session_factory, lease_ttl=timedelta(minutes=5))
    # Two concurrent claimers, 5 each: every row leased at most once overall.
    results = await asyncio.gather(
        svc.claim_eligible(f"owner-A-{rid}", limit=5),
        svc.claim_eligible(f"owner-B-{rid}", limit=5),
    )
    mine = [it.deduplication_key for pair in results for it in pair]
    mine = [k for k in mine if k.startswith(f"lease-{rid}-")]
    assert len(mine) == len(set(mine)), f"double lease: {sorted(mine)}"
    # Exactly 8 rows claimed in total across both owners (at most once each).
    assert len(mine) == 8
    # State check: all 8 are leased, split between the two owners, no dup.
    async with session_factory() as session:
        rows = (
            (await session.execute(select(Outbox).where(Outbox.deduplication_key.like(f"lease-{rid}%"))))
            .scalars()
            .all()
        )
    owners = {}
    for row in rows:
        owners.setdefault(row.lease_owner, set()).add(row.id)
    assert len(owners) == 2
    for _owner, ids in owners.items():
        assert len(ids) == len(set(ids))
        assert 1 <= len(ids) <= 5
    # Move everything to terminal so it never poisons other tests.
    async with session_factory() as session:
        from sqlalchemy import text

        await session.execute(
            text(
                "UPDATE outbox SET state = 'dispatched', lease_owner = NULL, "
                "lease_expires_at = NULL WHERE deduplication_key LIKE :p"
            ),
            {"p": f"lease-{rid}%"},
        )
        await session.commit()
    await _cleanup(session_factory, f"lease-{rid}")


# --- expired lease test ---------------------------------------------------------------


async def test_expired_lease_reclaimed_and_released_safely(session_factory) -> None:
    rid = runid()
    # Claim with a 1ms TTL -> lease expires immediately.
    svc = _svc(session_factory, lease_ttl=timedelta(milliseconds=1))
    await _seed_room(session_factory, "outbox-expire")
    async with session_factory() as session:
        session.add(
            Outbox(
                kind="wake.dispatch",
                payload={"e": 1},
                deduplication_key=f"exp-{rid}",
            )
        )
        await session.commit()
    items = await svc.claim_eligible(f"owner-{rid}", limit=5)
    mine = [it for it in items if it.deduplication_key == f"exp-{rid}"]
    assert len(mine) == 1

    # A live lease (60s TTL) on a second row must NOT be reclaimed.
    async with session_factory() as session:
        from sqlalchemy import text

        await session.execute(
            text(
                "INSERT INTO outbox (id, kind, payload, deduplication_key, state, "
                "attempts, lease_owner, lease_expires_at, created_at) "
                "VALUES (:id, 'wake.dispatch', '{}'::jsonb, :k, 'leased', 1, "
                ":owner, now() + interval '60 seconds', now())"
            ),
            {"id": str(uuid.uuid4()), "k": f"live-{rid}", "owner": f"keeper-{rid}"},
        )
        await session.commit()

    # Reclaim: expired -> pending; live lease untouched.
    reclaimed = await svc.reclaim_expired(f"other-{rid}", limit=50)
    assert reclaimed >= 1
    async with session_factory() as session:
        row = (
            await session.execute(select(Outbox).where(Outbox.deduplication_key == f"exp-{rid}"))
        ).scalar_one()
        live = (
            await session.execute(select(Outbox).where(Outbox.deduplication_key == f"live-{rid}"))
        ).scalar_one()
    assert row.state == "pending"
    assert row.lease_owner is None
    assert live.state == "leased"
    assert live.lease_owner == f"keeper-{rid}", "live lease was stolen"

    # Reclaimed row is claimable again.
    svc2 = _svc(session_factory, lease_ttl=timedelta(minutes=5))
    items2 = await svc2.claim_eligible(f"owner2-{rid}", limit=5)
    assert any(it.deduplication_key == f"exp-{rid}" for it in items2)
    # Ack the reclaimed one to terminal; clean up the rest.
    for it in items2:
        if it.deduplication_key.startswith(("exp-", "live-")):
            await svc2.ack(it.id, f"owner2-{rid}")
    async with session_factory() as session:
        from sqlalchemy import text

        await session.execute(
            text("UPDATE outbox SET state = 'dispatched' WHERE deduplication_key IN (:a, :b)"),
            {"a": f"exp-{rid}", "b": f"live-{rid}"},
        )
        await session.commit()
    await _cleanup(session_factory, f"exp-{rid}")
    await _cleanup(session_factory, f"live-{rid}")


# --- ack / fail lifecycle ---------------------------------------------------------------


async def test_ack_terminal_and_fail_backoff_to_failed(session_factory) -> None:
    rid = runid()
    svc = _svc(
        session_factory,
        lease_ttl=timedelta(minutes=5),
        max_attempts=3,
        base_backoff=timedelta(seconds=1),
    )
    async with session_factory() as session:
        for name in ("ack", "fail"):
            session.add(
                Outbox(
                    kind="wake.dispatch",
                    payload={"n": name},
                    deduplication_key=f"life-{rid}-{name}",
                )
            )
        await session.commit()
    items = await svc.claim_eligible(f"own-{rid}", limit=10)
    mine = {
        it.deduplication_key.split("-")[-1]: it
        for it in items
        if it.deduplication_key.startswith(f"life-{rid}-")
    }
    assert set(mine) == {"ack", "fail"}

    # ack -> dispatched (terminal).
    assert await svc.ack(mine["ack"].id, f"own-{rid}") is True
    # double ack -> False (no longer leased by this owner).
    assert await svc.ack(mine["ack"].id, f"own-{rid}") is False

    # fail x3 -> backoff, backoff, then terminal failed.
    assert await svc.fail(mine["fail"].id, f"own-{rid}", error="boom-1") is True
    async with session_factory() as session:
        row = (
            await session.execute(select(Outbox).where(Outbox.deduplication_key == f"life-{rid}-fail"))
        ).scalar_one()
    assert row.state == "pending"
    assert row.next_attempt_at is not None
    assert row.last_error == "boom-1"
    # Wait out the backoff (1s), re-claim, fail again.
    await asyncio.sleep(1.1)
    items2 = await svc.claim_eligible(f"own2-{rid}", limit=10)
    item2 = next(it for it in items2 if it.deduplication_key == f"life-{rid}-fail")
    assert await svc.fail(item2.id, f"own2-{rid}", error="boom-2") is True
    await asyncio.sleep(2.2)  # backoff doubles: 2s
    items3 = await svc.claim_eligible(f"own3-{rid}", limit=10)
    item3 = next(it for it in items3 if it.deduplication_key == f"life-{rid}-fail")
    assert await svc.fail(item3.id, f"own3-{rid}", error="boom-3") is True
    async with session_factory() as session:
        row = (
            await session.execute(select(Outbox).where(Outbox.deduplication_key == f"life-{rid}-fail"))
        ).scalar_one()
        acked = (
            await session.execute(select(Outbox).where(Outbox.deduplication_key == f"life-{rid}-ack"))
        ).scalar_one()
    assert row.state == "failed"
    assert row.attempts == 3
    assert row.last_error == "boom-3"
    assert acked.state == "dispatched"
    await _cleanup(session_factory, f"life-{rid}")


# --- dedup key uniqueness (T-REC-3 anchor) -------------------------------------------------


async def test_deduplication_key_unique(session_factory) -> None:
    rid = runid()
    key = f"dedup-{rid}"
    async with session_factory() as session:
        session.add(Outbox(kind="wake.dispatch", payload={"a": 1}, deduplication_key=key))
        await session.commit()
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError):
        async with session_factory() as session:
            session.add(Outbox(kind="wake.dispatch", payload={"a": 2}, deduplication_key=key))
            await session.commit()
    # Original intact.
    async with session_factory() as session:
        rows = (await session.execute(select(Outbox).where(Outbox.deduplication_key == key))).scalars().all()
        assert len(rows) == 1
        assert rows[0].payload == {"a": 1}
    await _cleanup(session_factory, f"dedup-{rid}")
