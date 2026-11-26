"""SOC-9 (9b) integration acceptance: the reserve/settle consumers cutover
onto the hierarchical scope ledger (ADR-0061 D3).

Run against the dev PostgreSQL on 127.0.0.1:5435 (integration marker). No
:8090 traffic — the cutover is pure accounting + the dispatch-seam routing,
exercised by seeding a REAL forum_session run (frozen ``forum_policy_snapshot``
+ ``config_snapshot["budget"]``) and driving the NEW seam
``social_scope_lease`` + the SOC-6 ``ScopeLedger`` primitive through it.

The ``ScopeLedger`` primitive (reserve/settle/rollover/first-use/atomic-fail)
is proven by SOC-6 (test_budget_scopes_soc6.py). This file proves what is
NEW in SOC-9 — the cutover itself:

  ROUTING     ``social_scope_lease`` builds the §9.1 four-scope refs +
              ceilings from a forum run's FROZEN snapshot (the one source of
              the numbers); a research_protocol run returns ``None`` (the
              flat path is untouched).
  NON-ADD     after N forum attempts each crossing all 4 scopes, the ROOM
              scope row's spent == the operation-summed actual (NOT 4× — the
              nested scopes each mirror the same actual, never summed).
  TOOL-PATH   a forum tool call charges ``tool_calls:1`` on the agent-social
              + session scopes ONLY (``tool_call_scope_refs``); a default
              session (``max_tool_calls=0``) is denied; a raised ceiling
              settles at 1 and the report shows it once.
  ATOMIC-FAIL a forum attempt whose tokens exceed ANY scope ceiling is
              denied and writes NO scope projection / allocation.
  ROLLOVER    a forum attempt stamped at 23:00 day N settles charging day-N's
              scope rows (the cutover must not regress SOC-6's windowing).
  REPLAY      a re-reserve / re-settle on the same reservation key is a no-op.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.budget_scopes import (
    SCOPE_AGENT_SOCIAL,
    SCOPE_GLOBAL_SOCIAL,
    SCOPE_ROOM_SOCIAL,
    SCOPE_SESSION,
    SCOPE_TOKENS,
    SCOPE_TOOL_CALLS,
    canonical_scope_key,
    utc_day_window,
)
from agora.core.social import default_policy
from agora.db.models import (
    Agent,
    BudgetReservation,
    Event,
    ReservationAllocation,
    ResourceBudgetScope,
    Room,
    Run,
    RunState,
)
from agora.db.session import make_engine, make_session_factory
from agora.services.budgets import (
    ScopeLedger,
    scope_report,
    scope_uncertain_total,
    social_scope_lease,
    tool_call_scope_refs,
)
from agora.services.mutations import SYSTEM_STATE_ID
from agora.settings import load_settings

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


def _at(day: str, hour: int = 12) -> datetime:
    return datetime.fromisoformat(f"{day}T{hour:02d}:00:00+00:00")


def _policy(**overrides) -> dict[str, object]:
    p = default_policy()
    p.update(overrides)
    return p


def _session_budget(policy: dict[str, object]) -> dict[str, int]:
    """Mirror the §4.1 session ceilings (SOC-3 _session_budget shape)."""
    return {
        "max_wall_seconds": int(policy.get("session_max_wall_seconds", 3600)),
        "max_tokens": int(policy.get("session_max_tokens", 50_000)),
        "max_activations": int(policy.get("session_max_activations", 12)),
        "max_tool_calls": int(policy.get("session_max_tool_calls", 0)),
    }


# --- fixtures -----------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- seeds ---------------------------------------------------------------------


async def _seed_room(session_factory, *, title: str) -> str:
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


async def _seed_forum_run(session_factory, *, title: str, policy: dict[str, object]) -> tuple[str, str]:
    """A REAL forum_session run: kind=forum_session, the §4.1 policy frozen
    onto ``forum_policy_snapshot`` (the cutover's single ceiling source), and
    the session budget frozen onto ``config_snapshot["budget"]``."""
    room_id = await _seed_room(session_factory, title=title)
    run_id = uid()
    r = Run(
        id=run_id,
        room_id=room_id,
        state=RunState.active,
        phase="INDEPENDENT",
        phase_generation=2,
        kind="forum_session",
        forum_policy_snapshot={"policy": dict(policy)},
        config_snapshot={"mode": "forum", "budget": _session_budget(policy)},
        budget=_session_budget(policy),
        spent={},
        reserved={},
        uncertain={},
        started_at=datetime.now(UTC),
    )
    async with session_factory() as session:
        session.add(r)
        await session.commit()
    return room_id, run_id


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _locked_room(session: AsyncSession, room_id: str) -> Room:
    """The room FOR UPDATE inside an OPEN session (the canonical-order room
    lock the ledger's callers hold in production; event emission advances
    ``Room.last_seq``)."""
    return (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()


async def _run(session: AsyncSession, run_id: str) -> Run:
    return (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()


async def _scope_row_for(
    session_factory, room_id: str, run_id: str, agent_id: str | None, *, scope_type: str, gkey: str
) -> ResourceBudgetScope | None:
    clauses = [
        (ResourceBudgetScope.scope_type == scope_type) & (ResourceBudgetScope.scope_key == room_id),
    ]
    if scope_type == SCOPE_GLOBAL_SOCIAL:
        clauses = [
            (ResourceBudgetScope.scope_type == SCOPE_GLOBAL_SOCIAL) & (ResourceBudgetScope.scope_key == gkey)
        ]
    elif scope_type == SCOPE_SESSION:
        clauses = [
            (ResourceBudgetScope.scope_type == SCOPE_SESSION) & (ResourceBudgetScope.scope_key == run_id)
        ]
    elif scope_type == SCOPE_AGENT_SOCIAL:
        clauses = [
            (ResourceBudgetScope.scope_type == SCOPE_AGENT_SOCIAL)
            & (ResourceBudgetScope.scope_key == agent_id)
        ]
    async with session_factory() as session:
        return (await session.execute(select(ResourceBudgetScope).where(or_(*clauses)))).scalars().first()


async def _event_count(session_factory, run_id: str, event_type: str) -> int:
    async with session_factory() as session:
        return (
            await session.execute(
                select(func.count())
                .select_from(Event)
                .where(Event.run_id == run_id, Event.event_type == event_type)
            )
        ).scalar_one()


async def _reservation(session_factory, key: str) -> BudgetReservation | None:
    async with session_factory() as session:
        return (
            await session.execute(
                select(BudgetReservation).where(BudgetReservation.logical_operation == f"scope:{key}")
            )
        ).scalar_one_or_none()


async def _allocation_count(session_factory, key: str) -> int:
    async with session_factory() as session:
        return (
            await session.execute(
                select(func.count())
                .select_from(ReservationAllocation)
                .join(BudgetReservation, ReservationAllocation.reservation_id == BudgetReservation.id)
                .where(BudgetReservation.logical_operation == f"scope:{key}")
            )
        ).scalar_one()


# --- ROUTING: the seam builds refs + ceilings from the frozen snapshot ----------


async def test_forum_run_lease_uses_the_frozen_snapshot(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    policy = _policy(
        global_social_tokens_per_utc_day=123_456,
        room_social_tokens_per_utc_day=77_777,
        agent_social_tokens_per_utc_day=5_000,
        session_max_tokens=9_000,
        session_max_tool_calls=2,
    )
    room_id, run_id = await _seed_forum_run(session_factory, title=f"soc9-route-{tag}", policy=policy)
    agent_id = await _seed_agent(session_factory, f"soc9-route-{tag}")

    now = _at("2026-11-26", 9)
    async with session_factory() as session:
        run = await _run(session, run_id)
        lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=now, global_key=gkey)
    assert lease is not None
    assert lease.run_id == run_id

    # Four scopes, canonical order.
    types = [ref.scope_type for ref in lease.scope_refs]
    assert set(types) == {SCOPE_GLOBAL_SOCIAL, SCOPE_ROOM_SOCIAL, SCOPE_AGENT_SOCIAL, SCOPE_SESSION}

    # Ceilings come from the FROZEN snapshot, not the live defaults.
    ck = {ref.scope_type: canonical_scope_key(ref) for ref in lease.scope_refs}
    assert lease.ceilings[ck[SCOPE_GLOBAL_SOCIAL]] == {SCOPE_TOKENS: 123_456}
    assert lease.ceilings[ck[SCOPE_ROOM_SOCIAL]][SCOPE_TOKENS] == 77_777
    assert lease.ceilings[ck[SCOPE_AGENT_SOCIAL]][SCOPE_TOKENS] == 5_000
    assert lease.ceilings[ck[SCOPE_SESSION]][SCOPE_TOKENS] == 9_000
    assert lease.ceilings[ck[SCOPE_SESSION]][SCOPE_TOOL_CALLS] == 2


async def test_research_run_lease_is_none(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    room_id = await _seed_room(session_factory, title=f"soc9-res-{tag}")
    run_id = uid()
    async with session_factory() as session:
        session.add(
            Run(
                id=run_id,
                room_id=room_id,
                state=RunState.active,
                phase="INDEPENDENT",
                phase_generation=1,
                kind="research_protocol",  # <- the flat path
                forum_policy_snapshot=None,
                config_snapshot={"mode": "research", "budget": {}},
                budget={},
                spent={},
                reserved={},
                uncertain={},
                started_at=datetime.now(UTC),
            )
        )
        await session.commit()
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        lease = social_scope_lease(run, room_id=room_id, agent_id=None, now=_at("2026-11-26"))
    assert lease is None  # the research flat BudgetLedger is untouched


# --- NON-ADDITIVE: the room scope row is the true report ------------------------


async def test_forum_attempts_are_non_additive_in_the_report(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    policy = _policy(session_max_tokens=1_000_000, global_social_tokens_per_utc_day=10_000_000)
    room_id, run_id = await _seed_forum_run(session_factory, title=f"soc9-nadd-{tag}", policy=policy)
    agent_id = await _seed_agent(session_factory, f"soc9-nadd-{tag}")
    now = _at("2026-11-26", 10)

    # Three forum model attempts (each reserved 1000 tokens, actuals 100/200/300),
    # each crossing all four scopes.
    for i, actual in enumerate((100, 200, 300)):
        async with session_factory() as session:
            room = await _locked_room(session, room_id)
            run = await _run(session, run_id)
            lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=now, global_key=gkey)
            assert lease is not None
            d = await ScopeLedger().reserve(
                session,
                room=room,
                run=run,
                reservation_key=f"nadd-{tag}-{i}",
                quantities={SCOPE_TOKENS: 1000.0},
                scope_refs=list(lease.scope_refs),
                ceilings=lease.ceilings,
            )
            assert d.reserved is True
            await session.commit()
        async with session_factory() as session:
            room = await _locked_room(session, room_id)
            run = await _run(session, run_id)
            actual_map = await ScopeLedger().settle(
                session,
                room=room,
                run=run,
                reservation_key=f"nadd-{tag}-{i}",
                usage={"prompt_tokens": actual - actual // 3, "completion_tokens": actual // 3},
            )
            assert actual_map[SCOPE_TOKENS] == float(actual)
            await session.commit()

    # The ROOM scope row is the room's true projection: spent == 100+200+300
    # = 600, NOT 4 × 600 (the additive trap across the nested scopes).
    room_row = await _scope_row_for(
        session_factory, room_id, run_id, agent_id, scope_type=SCOPE_ROOM_SOCIAL, gkey=gkey
    )
    assert room_row is not None
    assert room_row.spent[SCOPE_TOKENS] == 600.0

    # The non-additive report over the room row == the operation-summed actual.
    res = await _reservation(session_factory, f"nadd-{tag}-0")
    assert res is not None
    # scope_uncertain_total over the run's scope reservations.
    async with session_factory() as session:
        reservations = (
            (
                await session.execute(
                    select(BudgetReservation).where(
                        BudgetReservation.run_id == run_id,
                        BudgetReservation.logical_operation.like("scope:nadd-%"),
                    )
                )
            )
            .scalars()
            .all()
        )
        unc = scope_uncertain_total(list(reservations))
    report = scope_report(room_row, uncertain=unc)
    assert report[SCOPE_TOKENS]["spent"] == 600.0
    assert report[SCOPE_TOKENS]["reserved"] == 0.0
    assert report[SCOPE_TOKENS]["uncertain"] == 0.0
    # Sanity: the additive trap would read 4×600 if someone summed the 4 rows.
    assert report[SCOPE_TOKENS]["spent"] != 2400.0


# --- TOOL PATH: agent + session scopes, ceiling-0 denies -----------------------


async def test_tool_call_charges_agent_and_session_only(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    # session_max_tool_calls=2 (raised from the default 0) so the tool is allowed.
    policy = _policy(session_max_tool_calls=2)
    room_id, run_id = await _seed_forum_run(session_factory, title=f"soc9-tool-{tag}", policy=policy)
    agent_id = await _seed_agent(session_factory, f"soc9-tool-{tag}")
    now = _at("2026-11-26", 11)

    async with session_factory() as session:
        run = await _run(session, run_id)
        lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=now, global_key=gkey)
        assert lease is not None
        # The tool path charges ONLY agent-social + session (not the room/global
        # SOCIAL token scopes).
        trefs = tool_call_scope_refs(lease)
        assert {ref.scope_type for ref in trefs} == {SCOPE_AGENT_SOCIAL, SCOPE_SESSION}
        decision = await ScopeLedger().reserve(
            session,
            room=await _locked_room(session, room_id),
            run=run,
            reservation_key=f"tool-{tag}-1",
            quantities={SCOPE_TOOL_CALLS: 1},
            scope_refs=trefs,
            ceilings=lease.ceilings,
        )
        assert decision.reserved is True
        await session.commit()

    # Only agent + session scope rows gained a tool_calls projection.
    agent_row = await _scope_row_for(
        session_factory, room_id, run_id, agent_id, scope_type=SCOPE_AGENT_SOCIAL, gkey=gkey
    )
    session_row = await _scope_row_for(
        session_factory, room_id, run_id, agent_id, scope_type=SCOPE_SESSION, gkey=gkey
    )
    assert agent_row is not None and agent_row.reserved.get(SCOPE_TOOL_CALLS) == 1.0
    assert session_row is not None and session_row.reserved.get(SCOPE_TOOL_CALLS) == 1.0

    # Settle at the reserved unit (a tool call has no token usage).
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = await _run(session, run_id)
        actual = await ScopeLedger().settle(
            session, room=room, run=run, reservation_key=f"tool-{tag}-1", usage=None
        )
        assert actual == {SCOPE_TOOL_CALLS: 1.0}
        await session.commit()

    agent_row = await _scope_row_for(
        session_factory, room_id, run_id, agent_id, scope_type=SCOPE_AGENT_SOCIAL, gkey=gkey
    )
    session_row = await _scope_row_for(
        session_factory, room_id, run_id, agent_id, scope_type=SCOPE_SESSION, gkey=gkey
    )
    assert agent_row.spent.get(SCOPE_TOOL_CALLS) == 1.0
    assert session_row.spent.get(SCOPE_TOOL_CALLS) == 1.0
    # The report over the session row shows the tool_calls spent exactly once.
    report = scope_report(session_row)
    assert report[SCOPE_TOOL_CALLS]["spent"] == 1.0


async def test_tool_call_denied_when_session_ceiling_is_zero(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    # Default: session_max_tool_calls=0 (tools disabled on a forum session).
    policy = _policy()
    assert int(policy["session_max_tool_calls"]) == 0
    room_id, run_id = await _seed_forum_run(session_factory, title=f"soc9-tool0-{tag}", policy=policy)
    agent_id = await _seed_agent(session_factory, f"soc9-tool0-{tag}")
    now = _at("2026-11-26", 12)

    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = await _run(session, run_id)
        lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=now, global_key=gkey)
        assert lease is not None
        decision = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"tool0-{tag}",
            quantities={SCOPE_TOOL_CALLS: 1},
            scope_refs=tool_call_scope_refs(lease),
            ceilings=lease.ceilings,
        )
        # The session scope's tool_calls ceiling is 0 -> a hard block.
        assert decision.reserved is False
        assert any(SCOPE_SESSION in d.scope_key for d in decision.denials)
        await session.commit()

    # Atomic denial: NO scope projection / allocation written for the tool.
    assert await _allocation_count(session_factory, f"tool0-{tag}") == 0
    assert await _reservation(session_factory, f"tool0-{tag}") is None
    assert await _event_count(session_factory, run_id, "budget.scope_exhausted") == 1


# --- ATOMIC ALL-CEILINGS-FAIL at the model seam --------------------------------


async def test_forum_model_attempt_denied_when_a_scope_is_exhausted(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    # Agent token ceiling tiny (1000); the attempt reserves 5000 -> the agent
    # social scope is crossed.
    policy = _policy(agent_social_tokens_per_utc_day=1_000)
    room_id, run_id = await _seed_forum_run(session_factory, title=f"soc9-denied-{tag}", policy=policy)
    agent_id = await _seed_agent(session_factory, f"soc9-denied-{tag}")
    now = _at("2026-11-26", 13)

    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = await _run(session, run_id)
        lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=now, global_key=gkey)
        assert lease is not None
        d = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"denied-{tag}",
            quantities={SCOPE_TOKENS: 5000.0},
            scope_refs=list(lease.scope_refs),
            ceilings=lease.ceilings,
        )
        assert d.reserved is False
        # The denying scope is the agent-social scope (the 1000-token ceiling).
        assert any(SCOPE_AGENT_SOCIAL in den.scope_key for den in d.denials)
        await session.commit()

    # No reservation row, no allocations, and the agent scope's projection is
    # untouched (spent/reserved both 0 for tokens).
    assert await _reservation(session_factory, f"denied-{tag}") is None
    assert await _allocation_count(session_factory, f"denied-{tag}") == 0
    agent_row = await _scope_row_for(
        session_factory, room_id, run_id, agent_id, scope_type=SCOPE_AGENT_SOCIAL, gkey=gkey
    )
    assert agent_row is not None
    assert _num_or_zero(agent_row.spent, SCOPE_TOKENS) == 0.0
    assert _num_or_zero(agent_row.reserved, SCOPE_TOKENS) == 0.0
    assert await _event_count(session_factory, run_id, "budget.scope_exhausted") == 1


def _num_or_zero(mapping: dict | None, key: str) -> float:
    v = (mapping or {}).get(key)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0.0


# --- ROLLOVER: day-N reservation settles on day-N rows (SOC-6 carried) ---------


async def test_forum_rollover_settles_the_reservation_day(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    policy = _policy()
    room_id, run_id = await _seed_forum_run(session_factory, title=f"soc9-roll-{tag}", policy=policy)
    agent_id = await _seed_agent(session_factory, f"soc9-roll-{tag}")

    # Reserve at 23:00 on day N.
    day_n = _at("2026-11-26", 23)
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = await _run(session, run_id)
        lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=day_n, global_key=gkey)
        assert lease is not None
        d = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"roll-{tag}",
            quantities={SCOPE_TOKENS: 800.0},
            scope_refs=list(lease.scope_refs),
            ceilings=lease.ceilings,
        )
        assert d.reserved is True
        await session.commit()

    # Settle after midnight (the settle re-locks the reservation's OWN scope
    # rows — day N's — not a fresh day-N+1 window).
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = await _run(session, run_id)
        actual = await ScopeLedger().settle(
            session,
            room=room,
            run=run,
            reservation_key=f"roll-{tag}",
            usage={"prompt_tokens": 400, "completion_tokens": 100},
        )
        assert actual == {SCOPE_TOKENS: 500.0}
        await session.commit()

    # The day-N room scope row holds the settled 500 (not a day-N+1 row). The
    # settle re-locked the reservation's OWN allocation scope rows (day N), so
    # exactly ONE room scope row exists (window = day N) and it carries 500.
    async with session_factory() as session:
        room_rows = (
            (
                await session.execute(
                    select(ResourceBudgetScope).where(
                        ResourceBudgetScope.scope_type == SCOPE_ROOM_SOCIAL,
                        ResourceBudgetScope.scope_key == room_id,
                    )
                )
            )
            .scalars()
            .all()
        )
    assert len(room_rows) == 1
    assert _num_or_zero(room_rows[0].spent, SCOPE_TOKENS) == 500.0
    # The room row's window is day N (the reservation day), not day N+1.
    assert room_rows[0].window_start == utc_day_window(day_n)[0]


# --- REPLAY: re-reserve / re-settle are no-ops ---------------------------------


async def test_replay_reserve_and_settle_are_no_ops(session_factory) -> None:
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    policy = _policy()
    room_id, run_id = await _seed_forum_run(session_factory, title=f"soc9-replay-{tag}", policy=policy)
    agent_id = await _seed_agent(session_factory, f"soc9-replay-{tag}")
    now = _at("2026-11-26", 14)

    async def _reserve() -> bool:
        async with session_factory() as session:
            room = await _locked_room(session, room_id)
            run = await _run(session, run_id)
            lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=now, global_key=gkey)
            assert lease is not None
            d = await ScopeLedger().reserve(
                session,
                room=room,
                run=run,
                reservation_key=f"replay-{tag}",
                quantities={SCOPE_TOKENS: 700.0},
                scope_refs=list(lease.scope_refs),
                ceilings=lease.ceilings,
            )
            await session.commit()
        return d.reserved

    async def _settle() -> dict:
        async with session_factory() as session:
            room = await _locked_room(session, room_id)
            run = await _run(session, run_id)
            actual = await ScopeLedger().settle(
                session,
                room=room,
                run=run,
                reservation_key=f"replay-{tag}",
                usage={"prompt_tokens": 350, "completion_tokens": 50},
            )
            await session.commit()
        return actual

    # First pass: reserve (fresh row -> reserved True) then settle with usage
    # (350+50 = 400 actual).
    assert await _reserve() is True
    first = await _settle()
    assert first == {SCOPE_TOKENS: 400.0}

    # Replay: the row already exists (reserve is a no-op — it reports the
    # existing settled state, reserved False, and does NOT re-reserve) and the
    # settle is a no-op (already settled). The projection does not
    # double-charge.
    assert await _reserve() is False  # idempotent: no re-reserve
    second = await _settle()
    assert second == {SCOPE_TOKENS: 400.0}

    room_row = await _scope_row_for(
        session_factory, room_id, run_id, agent_id, scope_type=SCOPE_ROOM_SOCIAL, gkey=gkey
    )
    assert _num_or_zero(room_row.spent, SCOPE_TOKENS) == 400.0  # not 800.0
    # Tokens-only reserve across the 4 scopes -> exactly 4 allocations (one per
    # scope); the replay added none.
    assert await _allocation_count(session_factory, f"replay-{tag}") == 4
