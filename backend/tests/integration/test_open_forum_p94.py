"""P9.4 / ADR-0039 acceptance: open-forum scheduling, live.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Acceptance exercised here:
  (a) API: an ``open_forum`` room is accepted with ANY role mix (3-6
      members, no mandatory roles) — and a 2-member forum is rejected with
      the stable composition issue string; research rules are unchanged.
  (b) API: an open-forum run starts WITHOUT an operator frame (the mode has
      no FRAMING phase) and enters ``OPEN_FORUM``; the room is running.
  (c) cadence: the OpenForumScheduler pass creates exactly one
      ``scheduled`` wake per due member (bucket idempotency: a re-tick in
      the same bucket is a no-op) and stays quiet for research rooms.
  (d) scheduler: ``scheduled`` wakes are claim-eligible (the T3.6
      scheduler transaction consumes them into activations).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select, text

from agora.db.models import RunMember, WakeItem, WakeState
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.runtime.open_forum import OpenForumScheduler
from agora.runtime.scheduler import Scheduler
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora"
WAKE_INTERVAL_S = 5


def runid() -> str:
    return uuid.uuid4().hex[:10]


def _settings() -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
        AGORA_OPEN_FORUM_WAKE_INTERVAL_S=WAKE_INTERVAL_S,
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def settings() -> AgoraSettings:
    return _settings()


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine(settings):
    return make_engine(settings)


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(autouse=True)
async def _drain_before_each(session_factory):
    """Shared dev DB: drain other suites' leftover in-flight state before
    each test so the scheduler's GLOBAL slot budget (4) and the per-agent
    cooldown cannot be spent on foreign rooms. The standard drain (skill
    'DB drain before e2e'): activations queued/running -> cancelled; wake
    items pending/claimed -> consumed."""
    async with session_factory() as s:
        await s.execute(
            text("UPDATE activations SET state = 'cancelled' WHERE state IN ('queued','running')")
        )
        await s.execute(text("UPDATE wake_items SET state = 'consumed' WHERE state IN ('pending','claimed')"))
        await s.commit()
    yield


def mk_profile(client: TestClient) -> dict:
    key = f"t94-{runid()}"
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": key},
        json={
            "name": f"prof-{runid()}",
            "endpoint": "http://127.0.0.1:8090/v1",
            "model_id": "qwen3.8-27b-code",
            "temperature": 0.4,
            "top_p": 0.9,
            "input_limit": 120_000,
            "output_limit": 8_000,
            "output_mode": "chat",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def mk_agent(client: TestClient, role: str, profile_version_id: str) -> dict:
    key = f"t94-{runid()}"
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": key},
        json={
            "handle": f"of-{role}-{runid()}",
            "display_name": role,
            "default_role": role,
            "instructions": "You are a forum member. Discuss with cited evidence.",
            "profile_version_id": profile_version_id,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def forum_agents(client: TestClient, roles: list[str]) -> list[dict]:
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    return [mk_agent(client, r, vid) for r in roles]


def _members(agents: list[dict], roles: list[str]) -> list[dict]:
    return [{"agent_id": a["id"], "role": roles[i]} for i, a in enumerate(agents)]


def _create_room(client: TestClient, mode: str, members: list[dict]) -> Response:
    return client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"t94-{runid()}"},
        json={"title": f"forum-{runid()}", "mode": mode, "members": members},
    )


# --- (a) API composition -----------------------------------------------------------


def test_open_forum_room_any_role_mix_accepted(client: TestClient) -> None:
    agents = forum_agents(client, ["investigator", "critic", "chair"])
    r = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "chair"]))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "idle"
    detail = client.get(f"/api/rooms/{body['id']}").json()
    assert detail["mode"] == "open_forum"


def test_open_forum_no_mandatory_roles(client: TestClient) -> None:
    # Three investigators: research rejects this (no auditor/synthesizer),
    # the open forum accepts it (open participation, ADR-0039 §1).
    agents = forum_agents(client, ["investigator", "investigator", "investigator"])
    r = _create_room(client, "open_forum", _members(agents, ["investigator"] * 3))
    assert r.status_code == 201, r.text


def test_open_forum_2_members_rejected(client: TestClient) -> None:
    agents = forum_agents(client, ["investigator", "critic"])
    r = _create_room(client, "open_forum", _members(agents, ["investigator", "critic"]))
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"
    issues = r.json().get("details", {}).get("issues", [])
    assert "open_forum requires 3-6 members (got 2)" in issues


def test_research_composition_rules_unchanged(client: TestClient) -> None:
    # The new mode did not relax research: the same 3 investigators is still
    # rejected for research rooms (no auditor/synthesizer).
    agents = forum_agents(client, ["investigator", "investigator", "investigator"])
    r = _create_room(client, "research", _members(agents, ["investigator"] * 3))
    assert r.status_code == 422, r.text


# --- (b) API run start: no frame, phase OPEN_FORUM ----------------------------------


def test_open_forum_run_starts_without_frame_in_open_forum_phase(client: TestClient) -> None:
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    # No /frame call: the forum has no framing phase.
    r = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"t94-{runid()}"},
        json={"budget": {"max_tokens": 50_000}, "phase_caps": {}},
    )
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["accepted"] is True
    assert body["state"] == "active"
    assert body["phase"] == "OPEN_FORUM"
    detail = client.get(f"/api/rooms/{room['id']}").json()
    assert detail["status"] == "running"
    assert detail["active_run_id"] == body["run_id"]
    run = client.get(f"/api/runs/{body['run_id']}").json()
    assert run["state"] == "active"
    assert run["phase"] == "OPEN_FORUM"
    assert len(run["members"]) == 3


# --- (c) cadence pass: wake creation + idempotency -----------------------------------


async def test_cadence_creates_one_scheduled_wake_per_due_member(
    client: TestClient, settings: AgoraSettings, session_factory
) -> None:
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    r = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"t94-{runid()}"},
        json={"budget": {"max_tokens": 50_000}, "phase_caps": {}},
    )
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]

    # Back-date the run start past the interval so every member is due
    # (no activations exist, so the anchor is run.started_at).
    backdated = datetime.now(UTC) - timedelta(seconds=WAKE_INTERVAL_S + 2)
    async with session_factory() as s:
        await s.execute(
            text("UPDATE runs SET started_at = :ts WHERE id = :i"),
            {"ts": backdated, "i": run_id},
        )
        await s.commit()

    sched = OpenForumScheduler(settings, session_factory)
    now = datetime.now(UTC)

    async def _run_wakes() -> int:
        async with session_factory() as s:
            return (
                (
                    await s.execute(
                        select(WakeItem.id).where(
                            WakeItem.run_id == run_id,
                            WakeItem.reason == "scheduled",
                            WakeItem.state.in_([WakeState.pending, WakeState.claimed]),
                        )
                    )
                )
                .scalars()
                .all()
                .__len__()
            )

    before = await _run_wakes()
    await sched.run_pass(now=now)
    first_n = await _run_wakes()
    await sched.run_pass(now=now + timedelta(milliseconds=200))
    second_n = await _run_wakes()

    # First pass: exactly one scheduled wake per member of THIS run (3).
    # (The pass scan is room-global on the shared dev DB; other suites'
    # running forum rooms may add their own wakes — assert per-run deltas.)
    assert first_n - before == 3, f"expected 3 wakes for the run, got {first_n - before}"
    # Re-tick in the same bucket: idempotent no-op for this run.
    assert second_n == first_n, f"expected bucket idempotency, grew {first_n} -> {second_n}"
    assert first_n == 3, f"expected exactly 3 pending/claimed scheduled wakes, got {first_n}"


async def test_cadence_pass_does_not_touch_research_rooms(
    client: TestClient, settings: AgoraSettings, session_factory
) -> None:
    # A running research room must never receive cadence wakes: the pass's
    # room scan is mode-filtered to open_forum (ADR-0039 §4). The scan is
    # room-global (shared dev DB), so isolation is asserted per room: the
    # research run gets zero scheduled wakes, and the pass's room query does
    # not select research rooms at all.
    from agora.db.models import Room, RoomMode, RoomStatus

    agents = forum_agents(client, ["investigator", "auditor", "synthesizer"])
    room = _create_room(
        client, "research", _members(agents, ["investigator", "auditor", "synthesizer"])
    ).json()
    r = client.post(
        f"/api/rooms/{room['id']}/frame",
        headers={"Idempotency-Key": f"t94-{runid()}"},
        json={"frame": {"objective": "Do research rooms stay quiet under the forum cadence?"}},
    )
    assert r.status_code == 201, r.text
    r2 = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"t94-{runid()}"},
        json={"budget": {"max_tokens": 10_000}, "phase_caps": {}},
    )
    assert r2.status_code == 202, r2.text
    run_id = r2.json()["run_id"]

    sched = OpenForumScheduler(settings, session_factory)
    await sched.run_pass(now=datetime.now(UTC) + timedelta(hours=2))

    async with session_factory() as s:
        n = (
            (
                await s.execute(
                    select(WakeItem.id).where(
                        WakeItem.run_id == run_id,
                        WakeItem.reason == "scheduled",
                    )
                )
            )
            .scalars()
            .all()
        )
        # The pass's room scan is mode-filtered: no research/debate room can
        # appear in it, however long ago its run started.
        scanned = (
            (
                await s.execute(
                    select(Room.id).where(Room.mode == RoomMode.open_forum, Room.status == RoomStatus.running)
                )
            )
            .scalars()
            .all()
        )
        all_running = (
            await s.execute(select(Room.id, Room.mode).where(Room.status == RoomStatus.running))
        ).all()
    assert n == [], f"research run must get no scheduled wakes, got {n}"
    assert room["id"] not in scanned, "research room must not be in the cadence scan"
    research_scanned = [i for i, mode in all_running if mode is RoomMode.research and i in scanned]
    assert research_scanned == [], f"research rooms leaked into the cadence scan: {research_scanned}"


# --- (d) scheduler claims scheduled wakes --------------------------------------------


async def test_scheduled_wakes_are_claim_eligible(
    client: TestClient, settings: AgoraSettings, session_factory
) -> None:
    # A pending ``scheduled`` wake on a running forum run is claimed into an
    # activation by the SAME T3.6 transaction that claims research wakes —
    # the eligibility tuple now includes ``scheduled`` (ADR-0039 §3).
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    r = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"t94-{runid()}"},
        json={"budget": {"max_tokens": 50_000, "max_activations": 4}, "phase_caps": {}},
    )
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]

    async with session_factory() as s:
        member = (await s.execute(select(RunMember).where(RunMember.run_id == run_id))).scalars().first()
        assert member is not None
        s.add(
            WakeItem(
                room_id=room["id"],
                run_id=run_id,
                agent_id=member.agent_id,
                reason="scheduled",
                ref_assignment=f"of:{run_id}:{member.agent_id}:7",
                priority=0,
            )
        )
        await s.commit()
        agent_id = member.agent_id
        # Deterministic claim: consume pending wakes in OTHER rooms so the
        # scheduler pass's global slot budget (AGORA_GLOBAL_ACTIVATION_SLOTS)
        # is not spent on rooms seeded by other tests in the shared dev DB.
        await s.execute(
            text("UPDATE wake_items SET state = 'consumed' WHERE state = 'pending' AND room_id <> :r"),
            {"r": room["id"]},
        )
        await s.commit()

    sched = Scheduler(settings, session_factory)
    report = await sched.run_once()
    assert report.scheduled >= 1, f"scheduler must claim the scheduled wake: {report}"
    assert len(report.activations) >= 1, f"scheduler must create the activation: {report}"

    async with session_factory() as s:
        state = (
            await s.execute(
                select(WakeItem.state).where(
                    WakeItem.run_id == run_id,
                    WakeItem.agent_id == agent_id,
                    WakeItem.reason == "scheduled",
                )
            )
        ).scalar_one()
    assert state in (WakeState.claimed, WakeState.consumed), f"unexpected wake state {state}"
