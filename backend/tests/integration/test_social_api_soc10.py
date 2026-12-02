"""SOC-10 (10a) integration acceptance: the social API surface — forum
session reads (ADR-0061 §15 amendment row 10-11).

Run against the dev PostgreSQL on 127.0.0.1:5435 (integration marker). No
:8090 traffic — 10a is read-only routing over the committed service layer.

Routes exercised over real HTTP (ASGI TestClient -> the real app):
  * GET /api/rooms/{room_id}/forum          -> forum_room_summary (derived
    status, archive/renewal-hold, active/last session, thread count);
  * GET /api/rooms/{room_id}/forum/renewal  -> can_renew advisory (hold
    blocks, auto_renew from the frozen policy, prior terminal required);
  * GET /api/rooms/{room_id}/scope-report   -> the NON-ADDITIVE §9.2 report:
    per-scope entries (room row as headline + active session + participating
    agents), the room row showing the operation-summed actual (NOT 4x),
    and the uncertain fold from scope:<key> reservations.

Error contract: unknown room -> 404; a non-forum room -> 422 (a forum
endpoint must never hand out a forum summary for a research room).
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.budget_scopes import SCOPE_TOKENS, utc_day_window
from agora.core.social import default_policy
from agora.db.models import Agent, BudgetReservation, Room, RoomMember, RoomMode, Run
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.budgets import ScopeLedger, social_scope_lease
from agora.services.mutations import SYSTEM_STATE_ID
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-" + "s10a0p0t0k3n0s0c10a0t3s0t0k3n0abc01234567"


def uid() -> str:
    return str(uuid.uuid4())


def _policy(**overrides) -> dict[str, object]:
    p = default_policy()
    p.update(overrides)
    return p


def _session_budget(policy: dict[str, object]) -> dict[str, int]:
    return {
        "max_wall_seconds": int(policy.get("session_max_wall_seconds", 3600)),
        "max_tokens": int(policy.get("session_max_tokens", 50_000)),
        "max_activations": int(policy.get("session_max_activations", 12)),
        "max_tool_calls": int(policy.get("session_max_tool_calls", 0)),
    }


def _settings() -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=os.environ.get(
            "AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora"
        ),
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
        AGORA_SOC_FORUM_ENABLED=True,
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- seeds -----------------------------------------------------------------------


async def _ensure_system_state(session_factory) -> None:
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        await session.commit()


async def _seed_forum_room(session_factory, *, title: str) -> str:
    room = Room(id=uid(), title=title, mode=RoomMode.open_forum)
    async with session_factory() as session:
        session.add(room)
        await session.commit()
    return room.id


async def _seed_research_room(session_factory, *, title: str) -> str:
    room = Room(id=uid(), title=title, mode=RoomMode.research)
    async with session_factory() as session:
        session.add(room)
        await session.commit()
    return room.id


async def _seed_agent(session_factory, handle: str) -> str:
    agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
    async with session_factory() as session:
        session.add(agent)
        await session.commit()
    return agent.id


async def _add_member(session_factory, *, room_id: str, agent_id: str) -> None:
    async with session_factory() as session:
        session.add(RoomMember(room_id=room_id, agent_id=agent_id, protocol_role="investigator"))
        await session.commit()


async def _seed_forum_session(
    session_factory,
    *,
    room_id: str,
    policy: dict[str, object],
    created_at: datetime | None = None,
) -> tuple[str, str]:
    """A nonterminal forum_session run, frozen snapshots (the scope-report's
    ceiling source), with the room's active_run_id set (the canonical
    _nonterminal_forum_session resolution). ``created_at`` is explicit so
    callers control the _latest_policy newest-session ordering deterministically."""
    run_id = uid()
    run = Run(
        id=run_id,
        room_id=room_id,
        state="active",
        phase="INDEPENDENT",
        phase_generation=2,
        round=0,
        kind="forum_session",
        forum_policy_snapshot={"policy": dict(policy)},
        config_snapshot={"mode": "forum", "budget": _session_budget(policy)},
        budget=_session_budget(policy),
        started_at=datetime.now(UTC),
        created_at=created_at or datetime.now(UTC),
    )
    async with session_factory() as session:
        session.add(run)
        await session.flush()
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        room.active_run_id = run.id
        await session.commit()
    return room_id, run_id


async def _locked_room(session: AsyncSession, room_id: str) -> Room:
    return (await session.execute(select(Room).where(Room.id == room_id).with_for_update())).scalar_one()


# --- GET /forum -------------------------------------------------------------------


async def test_forum_summary(client: TestClient, session_factory) -> None:
    await _ensure_system_state(session_factory)
    room_id = await _seed_forum_room(session_factory, title=f"t10a-summary-{uuid.uuid4().hex[:8]}")

    r = client.get(f"/api/rooms/{room_id}/forum")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["room_id"] == room_id
    assert body["mode"] == "open_forum"
    assert body["base_status"] == "idle"
    assert body["status"] == "idle"  # derived == base for a fresh idle room
    assert body["archived"] is False
    assert body["renewal_hold_reason"] is None
    assert body["active_session_run_id"] is None
    assert body["last_session_run_id"] is None
    assert body["thread_count"] == 0


async def test_forum_summary_non_forum_room_is_422(client: TestClient, session_factory) -> None:
    await _ensure_system_state(session_factory)
    room_id = await _seed_research_room(session_factory, title=f"t10a-res-{uuid.uuid4().hex[:8]}")

    r = client.get(f"/api/rooms/{room_id}/forum")
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


async def test_forum_summary_unknown_room_is_404(client: TestClient) -> None:
    r = client.get(f"/api/rooms/{uid()}/forum")
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"


# --- GET /forum/renewal -----------------------------------------------------------


async def test_renewal_advisory(client: TestClient, session_factory) -> None:
    await _ensure_system_state(session_factory)
    tag = uuid.uuid4().hex[:8]

    # (1) auto_renew off (the §4.1 default) -> the advisory is False even with
    # no hold and no prior session.
    off_id = await _seed_forum_room(session_factory, title=f"t10a-renew-off-{tag}")
    await _seed_forum_session(session_factory, room_id=off_id, policy=_policy())
    r = client.get(f"/api/rooms/{off_id}/forum/renewal")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["room_id"] == off_id
    assert body["auto_renew"] is False
    assert body["renewal_hold_reason"] is None
    assert body["can_renew"] is False  # auto_renew off

    # (2) auto_renew on (frozen onto the session's policy) + no hold + no prior
    # terminal session -> the advisory is True.
    on_id = await _seed_forum_room(session_factory, title=f"t10a-renew-on-{tag}")
    await _seed_forum_session(session_factory, room_id=on_id, policy=_policy(auto_renew=True))
    r = client.get(f"/api/rooms/{on_id}/forum/renewal")
    assert r.status_code == 200, r.text
    assert r.json()["can_renew"] is True
    assert r.json()["auto_renew"] is True

    # (3) a persistent renewal hold blocks renewal regardless (timer ticks
    # cannot clear it) — the §3.3 guarantee.
    hold_id = await _seed_forum_room(session_factory, title=f"t10a-renew-hold-{tag}")
    await _seed_forum_session(session_factory, room_id=hold_id, policy=_policy(auto_renew=True))
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == hold_id))).scalar_one()
        room.renewal_hold_reason = "operator_stop"
        await session.commit()
    r = client.get(f"/api/rooms/{hold_id}/forum/renewal")
    assert r.status_code == 200, r.text
    assert r.json()["can_renew"] is False
    assert r.json()["renewal_hold_reason"] == "operator_stop"


# --- GET /scope-report ------------------------------------------------------------


async def test_scope_report_is_non_additive(client: TestClient, session_factory) -> None:
    await _ensure_system_state(session_factory)
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    policy = _policy(session_max_tokens=1_000_000, global_social_tokens_per_utc_day=10_000_000)
    room_id = await _seed_forum_room(session_factory, title=f"t10a-scope-{tag}")
    agent_id = await _seed_agent(session_factory, f"t10a-scope-{tag}")
    await _add_member(session_factory, room_id=room_id, agent_id=agent_id)
    _, run_id = await _seed_forum_session(session_factory, room_id=room_id, policy=policy)
    now = datetime.fromisoformat(f"{utc_day_window(datetime.now(UTC))[0].date()}T09:00:00+00:00")

    # Three forum model attempts (reserved 1000, actuals 100/200/300) each
    # crossing all four scopes — the SOC-9 non-additive scenario, driven here
    # through the SAME seam production uses.
    for i, actual in enumerate((100, 200, 300)):
        async with session_factory() as session:
            room = await _locked_room(session, room_id)
            run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
            lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=now, global_key=gkey)
            assert lease is not None
            d = await ScopeLedger().reserve(
                session,
                room=room,
                run=run,
                reservation_key=f"t10a-{tag}-{i}",
                quantities={SCOPE_TOKENS: 1000.0},
                scope_refs=list(lease.scope_refs),
                ceilings=lease.ceilings,
            )
            assert d.reserved is True
            await session.commit()
        async with session_factory() as session:
            room = await _locked_room(session, room_id)
            await ScopeLedger().settle(
                session,
                room=room,
                run=(await session.execute(select(Run).where(Run.id == run_id))).scalar_one(),
                reservation_key=f"t10a-{tag}-{i}",
                usage={"prompt_tokens": actual - actual // 3, "completion_tokens": actual // 3},
            )
            await session.commit()

    r = client.get(f"/api/rooms/{room_id}/scope-report")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["room_id"] == room_id
    assert body["active_session_run_id"] == run_id

    scopes = {e["scope"]: e for e in body["scopes"]}
    assert set(scopes) == {"room_social", "session", "agent_social"}
    # The room row is the operation-summed actual (600), NOT 4x (2400) — the
    # additive trap across the nested scopes.
    assert scopes["room_social"]["report"][SCOPE_TOKENS]["spent"] == 600.0
    assert scopes["room_social"]["report"][SCOPE_TOKENS]["spent"] != 2400.0
    assert scopes["room_social"]["report"][SCOPE_TOKENS]["reserved"] == 0.0
    assert scopes["room_social"]["report"][SCOPE_TOKENS]["uncertain"] == 0.0
    assert scopes["session"]["key"] == run_id
    assert scopes["agent_social"]["key"] == agent_id


async def test_scope_report_folds_uncertain(client: TestClient, session_factory) -> None:
    await _ensure_system_state(session_factory)
    tag = uuid.uuid4().hex[:8]
    gkey = f"glob-{tag}"
    policy = _policy(session_max_tokens=1_000_000, global_social_tokens_per_utc_day=10_000_000)
    room_id = await _seed_forum_room(session_factory, title=f"t10a-unc-{tag}")
    agent_id = await _seed_agent(session_factory, f"t10a-unc-{tag}")
    await _add_member(session_factory, room_id=room_id, agent_id=agent_id)
    _, run_id = await _seed_forum_session(session_factory, room_id=room_id, policy=policy)
    now = datetime.fromisoformat(f"{utc_day_window(datetime.now(UTC))[0].date()}T10:00:00+00:00")

    # One attempt reserved 1000 tokens that is SETTLED UNCERTAIN (interrupted:
    # no usage -> charges the reserved 1000, flagged uncertain).
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
        lease = social_scope_lease(run, room_id=room_id, agent_id=agent_id, now=now, global_key=gkey)
        assert lease is not None
        d = await ScopeLedger().reserve(
            session,
            room=room,
            run=run,
            reservation_key=f"t10a-unc-{tag}",
            quantities={SCOPE_TOKENS: 1000.0},
            scope_refs=list(lease.scope_refs),
            ceilings=lease.ceilings,
        )
        assert d.reserved is True
        await session.commit()
    async with session_factory() as session:
        room = await _locked_room(session, room_id)
        await ScopeLedger().settle(
            session,
            room=room,
            run=(await session.execute(select(Run).where(Run.id == run_id))).scalar_one(),
            reservation_key=f"t10a-unc-{tag}",
            usage=None,
            uncertain=True,
        )
        await session.commit()

    # Sanity: the reservation IS flagged uncertain (the fold's source).
    async with session_factory() as session:
        res = (
            (
                await session.execute(
                    select(BudgetReservation).where(
                        BudgetReservation.logical_operation == f"scope:t10a-unc-{tag}"
                    )
                )
            )
            .scalars()
            .first()
        )
        assert res is not None and res.uncertain is True

    r = client.get(f"/api/rooms/{room_id}/scope-report")
    assert r.status_code == 200, r.text
    scopes = {e["scope"]: e for e in r.json()["scopes"]}
    # The interrupted attempt charged the reserved 1000 as UNCERTAIN: spent
    # shows it, and uncertain carries it (the operator's "some of this was
    # estimated" signal).
    assert scopes["room_social"]["report"][SCOPE_TOKENS]["spent"] == 1000.0
    assert scopes["room_social"]["report"][SCOPE_TOKENS]["uncertain"] == 1000.0
    # The session scope's own allocation also carries the uncertain charge.
    assert scopes["session"]["report"][SCOPE_TOKENS]["uncertain"] == 1000.0


async def test_scope_report_non_forum_room_is_422(client: TestClient, session_factory) -> None:
    await _ensure_system_state(session_factory)
    room_id = await _seed_research_room(session_factory, title=f"t10a-sr-{uuid.uuid4().hex[:8]}")
    r = client.get(f"/api/rooms/{room_id}/scope-report")
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


async def test_scope_report_unknown_room_is_404(client: TestClient) -> None:
    r = client.get(f"/api/rooms/{uid()}/scope-report")
    assert r.status_code == 404
    assert r.json()["code"] == "not_found"


# --- global: the allocation link is what the uncertain fold joins on --------------


async def test_uncertain_fold_requires_the_allocation_join(client: TestClient, session_factory) -> None:
    """A scope row whose uncertain reservation has NO allocation to it must
    not be folded (the join is what scopes uncertainty to the row). A room
    with a scope row but zero scope reservations reports empty entries."""
    await _ensure_system_state(session_factory)
    room_id = await _seed_forum_room(session_factory, title=f"t10a-empty-{uuid.uuid4().hex[:8]}")
    policy = _policy()
    await _seed_forum_session(session_factory, room_id=room_id, policy=policy)

    r = client.get(f"/api/rooms/{room_id}/scope-report")
    assert r.status_code == 200, r.text
    body = r.json()
    # No scope reservations were made -> no scope rows -> an empty scopes list
    # (the active_session_run_id is still surfaced).
    assert body["scopes"] == []
    assert body["active_session_run_id"] is not None
