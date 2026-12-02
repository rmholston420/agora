"""SOC-8 (8c) / ADR-0061 §15 acceptance: the §11.2 cross-room atomic launch
(consume a PENDING authorization -> child research/debate room + run in ONE
transaction).

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).
NO :8090 — the launch is operator + deterministic composition work (no model
dispatch; the child FRAMING seed is protocol-runtime, best-effort). Acceptance:

  (a) mode gate: with AGORA_SOC_HYBRID_ENABLED=False (default until SOC-G4)
      launch raises mode_not_enabled and writes NOTHING.
  (b) happy path: PENDING authorization -> ONE atomic two-room transaction
      creates the child room + run + 3 room_members + 3 run_members + 3 known-
      forum exposures + the budget envelope, emits the 3 correlated events
      (research.launched on origin; room.created + run.started on child, both
      catalog-valid), consumes the authorization, and persists the launch row
      (status launched, preallocated ids == child ids).
  (c) §7.2 idempotency: a replayed launch returns the SAME child ids (from the
      stored receipt) and writes NO second room/run/launch/events.
  (d) §11.5 failure: launching an authorization already in a terminal state
      (revoked) is a RETURNED machine-code denial, records a `failed` launch +
      research.launch_failed on the origin room, and leaves the authorization
      UNCONSUMED (terminal states are not consumed).

The child's FRAMING seed + frame-accepted transition are post-commit and
best-effort (they mirror start_run; a failure must not fail the committed
launch), so the child phase is asserted as FRAMING-or-INDEPENDENT.
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from agora.core.errors import DomainError, ErrorCode
from agora.core.events import validate_event_type_payload
from agora.db.models import Event, ResearchAuthorization, ResearchLaunch, Room, Run
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.services.research_launch import (
    AUTHORIZATION_TERMINAL,
    ResearchLaunchService,
)

# Reuse the (8b) seed recipe (room -> RECOMMENDED proposal -> challenge) + the
# authorization service so a launch test drives a real PENDING authorization.
from integration.test_research_authorizations_soc8 import (  # noqa: E402
    _auth_svc,
    _challenge,
    _recommended_proposal,
    _settings,
    _three_member_room,
)

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def runid() -> str:
    return uuid.uuid4().hex[:10]


def _research_spec(handles: list[str]) -> dict:
    """A launch spec whose role mix is a VALID research composition (§14.2):
    3 members = 1 investigator + 1 auditor + 1 synthesizer (research has no
    critic/chair role, so the (8b) critic spec would be composition-invalid at
    launch time)."""
    return {
        "members": [
            {"agent_handle": handles[0], "role": "investigator"},
            {"agent_handle": handles[1], "role": "synthesizer"},
            {"agent_handle": handles[2], "role": "auditor"},
        ],
        "child_mode": "research",
        "child_title": "child investigation",
        "brief": "Investigate the archive funding question end to end.",
        "budget": {"usd": 5.0, "llm_calls": 40},
        "grants": {"search": True, "read": True},
        "publication_policy": "approved_only",
        "ttl_hours": 24,
    }


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings(hybrid_enabled=True))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(autouse=True)
async def _drain_before_each(session_factory):
    async with session_factory() as s:
        await s.execute(
            text("UPDATE activations SET state = 'cancelled' WHERE state IN ('queued','running')")
        )
        await s.execute(text("UPDATE wake_items SET state = 'consumed' WHERE state IN ('pending','claimed')"))
        await s.commit()
    yield


# --- helpers -------------------------------------------------------------------


async def _launch_svc(session_factory, *, hybrid_enabled: bool = True) -> ResearchLaunchService:
    return ResearchLaunchService(session_factory, _settings(hybrid_enabled=hybrid_enabled))


async def _pending_authorization(
    client: TestClient, session_factory, room: dict, agents: list[dict]
) -> tuple[str, str]:
    """Drive a real PENDING authorization: room -> RECOMMENDED proposal ->
    challenge -> confirm. Returns (authorization_id, origin_room_id)."""
    pid, _ = await _recommended_proposal(client, session_factory, room, agents)
    handles = [a["handle"] for a in agents]
    challenged = await _challenge(session_factory, pid, spec=_research_spec(handles))
    assert not isinstance(challenged, DomainError), challenged
    confirmed = await (await _auth_svc(session_factory)).confirm_challenge(
        challenge_id=challenged.challenge_id
    )
    assert not isinstance(confirmed, DomainError), confirmed
    return confirmed.authorization_id, room["id"]


def _error(result) -> DomainError:
    assert isinstance(result, DomainError), f"expected DomainError, got {result!r}"
    return result


async def _events(session_factory, room_id: str, event_type: str) -> list[Event]:
    async with session_factory() as s:
        rows = (
            (
                await s.execute(
                    select(Event)
                    .where(Event.room_id == room_id, Event.event_type == event_type)
                    .order_by(Event.room_seq.desc())
                )
            )
            .scalars()
            .all()
        )
    return list(rows)


async def _launch_rows(session_factory, authorization_id: str) -> list[ResearchLaunch]:
    async with session_factory() as s:
        rows = (
            (
                await s.execute(
                    select(ResearchLaunch).where(ResearchLaunch.authorization_id == authorization_id)
                )
            )
            .scalars()
            .all()
        )
    return list(rows)


# --- (a) mode gate --------------------------------------------------------------


async def test_mode_gate_denies_when_hybrid_disabled(session_factory) -> None:
    svc = await _launch_svc(session_factory, hybrid_enabled=False)
    with pytest.raises(DomainError) as exc:
        await svc.launch(authorization_id="00000000-0000-7000-8000-000000000001")
    assert exc.value.code is ErrorCode.mode_not_enabled


# --- (b) happy path --------------------------------------------------------------


async def test_launch_creates_child_room_in_one_transaction(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    auth_id, origin_room = await _pending_authorization(client, session_factory, room, agents)

    # origin room seq before the launch (confirm already advanced it).
    async with session_factory() as s:
        origin_seq_before = (
            await s.execute(text("SELECT last_seq FROM rooms WHERE id = :id"), {"id": origin_room})
        ).scalar_one()

    svc = await _launch_svc(session_factory)
    result = await svc.launch(authorization_id=auth_id)
    assert not isinstance(result, DomainError), result
    assert not result.replayed
    launch_id = result.launch_id

    # child room: running + active_run set + the preallocated id is the real id.
    async with session_factory() as s:
        child_room = (await s.execute(select(Room).where(Room.id == result.child_room_id))).scalar_one()
        child_run = (await s.execute(select(Run).where(Run.id == result.child_run_id))).scalar_one()
    assert child_room.status.value == "running"
    assert child_room.active_run_id == result.child_run_id
    assert child_room.mode.value == "research"
    assert child_run.state.value == "active"
    assert child_run.phase in ("FRAMING", "INDEPENDENT")
    assert child_run.budget == {"usd": 5.0, "llm_calls": 40}
    # config snapshot carries the launch + publication policy (the envelope).
    assert child_run.config_snapshot["launch_id"] == launch_id
    assert child_run.config_snapshot["publication_policy"] == "approved_only"

    # 3 room members + 3 run members (the child composition).
    async with session_factory() as s:
        room_member_count = (
            await s.execute(
                text("SELECT count(*) FROM room_members WHERE room_id = :id"),
                {"id": result.child_room_id},
            )
        ).scalar_one()
        run_member_count = (
            await s.execute(
                text("SELECT count(*) FROM run_members WHERE run_id = :id"),
                {"id": result.child_run_id},
            )
        ).scalar_one()
    assert room_member_count == 3
    assert run_member_count == 3

    # 3 known-forum exposures per (launch, agent), each non-empty.
    async with session_factory() as s:
        exposures = (
            (
                await s.execute(
                    text("SELECT known_exposures FROM research_launch_exposures WHERE launch_id = :id"),
                    {"id": launch_id},
                )
            )
            .scalars()
            .all()
        )
    assert len(exposures) == 3
    assert all(e and len(e) == 1 and e[0].startswith(f"room:{origin_room}@seq") for e in exposures)

    # authorization CONSUMED, back-referencing the launch.
    async with session_factory() as s:
        auth = (
            await s.execute(select(ResearchAuthorization).where(ResearchAuthorization.id == auth_id))
        ).scalar_one()
    assert auth.state == "consumed"
    assert auth.consumed_launch_id == launch_id

    # launch row: status launched, FK ids + preallocated ids all match.
    async with session_factory() as s:
        launch = (await s.execute(select(ResearchLaunch).where(ResearchLaunch.id == launch_id))).scalar_one()
    assert launch.status == "launched"
    assert launch.child_room_id == result.child_room_id
    assert launch.child_room_id_preallocated == result.child_room_id
    assert launch.child_run_id == result.child_run_id
    assert launch.child_run_id_preallocated == result.child_run_id

    # the 3 correlated events.
    origin_launched = await _events(session_factory, origin_room, "research.launched")
    assert len(origin_launched) == 1
    validate_event_type_payload("research.launched", origin_launched[0].payload)
    assert origin_launched[0].payload["launch_id"] == launch_id
    assert origin_launched[0].payload["child_room_id"] == result.child_room_id
    assert origin_launched[0].payload["child_run_id"] == result.child_run_id

    child_created = await _events(session_factory, result.child_room_id, "room.created")
    assert len(child_created) == 1
    assert child_created[0].room_seq == 1
    validate_event_type_payload("room.created", child_created[0].payload)
    assert child_created[0].payload["mode"] == "research"

    child_started = await _events(session_factory, result.child_room_id, "run.started")
    assert len(child_started) == 1
    assert child_started[0].room_seq == 2
    validate_event_type_payload("run.started", child_started[0].payload)
    assert child_started[0].payload["run_id"] == result.child_run_id
    assert child_started[0].payload["agent_count"] == 3

    # origin room advanced by exactly 1 (the launch is ONE event on origin).
    async with session_factory() as s:
        origin_seq_after = (
            await s.execute(text("SELECT last_seq FROM rooms WHERE id = :id"), {"id": origin_room})
        ).scalar_one()
    assert origin_seq_after == origin_seq_before + 1


# --- (c) §7.2 idempotency ---------------------------------------------------------


async def test_launch_replay_is_idempotent(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    auth_id, _ = await _pending_authorization(client, session_factory, room, agents)
    svc = await _launch_svc(session_factory)

    first = await svc.launch(authorization_id=auth_id)
    assert not isinstance(first, DomainError), first

    # Replay: same authorization_id -> same effect key + input -> stored result.
    again = await svc.launch(authorization_id=auth_id)
    assert not isinstance(again, DomainError), again
    assert again.replayed
    assert again.launch_id == first.launch_id
    assert again.child_room_id == first.child_room_id
    assert again.child_run_id == first.child_run_id

    # No second room/run/launch/events (the txn rolled the replay back; only the
    # stored receipt is returned).
    launches = await _launch_rows(session_factory, auth_id)
    assert len(launches) == 1 and launches[0].status == "launched"
    async with session_factory() as s:
        n_rooms = (
            await s.execute(text("SELECT count(*) FROM rooms WHERE id = :id"), {"id": first.child_room_id})
        ).scalar_one()
    assert n_rooms == 1


# --- (d) §11.5 failure -----------------------------------------------------------


async def test_launch_terminal_authorization_is_machine_code_failure(client, session_factory) -> None:
    room, agents = _three_member_room(client)
    auth_id, origin_room = await _pending_authorization(client, session_factory, room, agents)

    # Drive the authorization to a terminal state (revoked) BEFORE the launch.
    revoked = await (await _auth_svc(session_factory)).revoke_authorization(authorization_id=auth_id)
    assert not isinstance(revoked, DomainError), revoked
    assert revoked.state == "revoked"

    # Launching a revoked authorization: a RETURNED machine-code denial (§11.5).
    svc = await _launch_svc(session_factory)
    err = _error(await svc.launch(authorization_id=auth_id))
    assert (err.details or {}).get("error_code") == AUTHORIZATION_TERMINAL

    # The authorization is NOT consumed (it stays revoked — terminal is not
    # consumed); a `failed` launch row + research.launch_failed were recorded.
    async with session_factory() as s:
        auth = (
            await s.execute(select(ResearchAuthorization).where(ResearchAuthorization.id == auth_id))
        ).scalar_one()
    assert auth.state == "revoked"
    assert auth.consumed_launch_id is None

    failures = [row for row in await _launch_rows(session_factory, auth_id) if row.status == "failed"]
    assert len(failures) == 1
    assert failures[0].errors["error_code"] == AUTHORIZATION_TERMINAL
    assert failures[0].child_room_id is None

    origin_failed = await _events(session_factory, origin_room, "research.launch_failed")
    assert len(origin_failed) == 1
    validate_event_type_payload("research.launch_failed", origin_failed[0].payload)
    assert origin_failed[0].payload["launch_id"] == failures[0].id
    assert origin_failed[0].payload["error_code"] == AUTHORIZATION_TERMINAL
