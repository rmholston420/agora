"""SOC-3 / ADR-0061 acceptance: bounded FORUM sessions + §3.3 controls.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Replaces the retired P9.4 / ADR-0039 cadence acceptance (D8 Option A: the
unbounded OPEN_FORUM phase + cadence producer are retired; forum runs are
SOC 3.1-3.3 bounded sessions). Acceptance exercised here:

  (a) mode gate (base spec §1.4 row 142): with AGORA_SOC_FORUM_ENABLED=False
      (default) open_forum room creation fails 422 ``mode_not_enabled``; a
      pre-SOC-3 open_forum row in the shared DB cannot start a run (the same
      stable machine code, not a 500).
  (b) retired run-start branch (flag on): a pre-SOC-3-shape run start still
      works on an open_forum room — no frame, phase OPEN_FORUM — and the run
      stays kind=research_protocol (the RETIRED unbounded branch, retained
      for data-compat; bounded sessions come from create_session).
  (c) bounded session lifecycle (service): create_session freezes the FORUM
      session (kind=forum_session, phase=FORUM, policy snapshot, room
      running); close_session closes it deterministically
      (FORUM -> FORUM_CLOSING -> DONE, ForumSessionSummary, **0 model
      calls** — the 0-model-call proof).
  (d) §3.3 stop: the command ``stop`` closes the session in the command
      transaction (0 model calls), emits the durable ``forum.session_closed``
      event + the ``forum.renewal_held`` secondary, and sets the persistent
      ``operator_stop`` renewal hold (the derived ``stopped`` state: paused
      + hold).
  (e) §3.3 archive -> unarchive: archive closes the session (``archived``
      reason) + archived_at + hold; unarchive never auto-resumes (the room
      returns the derived ``stopped`` state, still paused, no session).
  (f) §3.3 resume: after stop, the explicit operator resume CLEARS the
      persistent hold; after an ordinary pause it resumes the nonterminal
      session on a fresh epoch. unarchive on a non-archived room is a stable
      validation error.
  (g) scope: archive/unarchive on a research room are rejected (forum-only,
      §3.3); research/debate lifecycle is untouched.
  (h) retirement: the worker no longer wires the OpenForumScheduler producer
      (source check) — a backdated running forum room creates zero
      ``scheduled`` wakes (the scheduler only consumes wakes).
"""

from __future__ import annotations

import os
import pathlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select, text

from agora.core import social as soc
from agora.core.errors import DomainError
from agora.db.models import Room, Run, RunMember, WakeItem
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.runtime import worker as _worker_mod
from agora.runtime.scheduler import Scheduler
from agora.services.forum_sessions import FORUM_SESSION_KIND, ForumSessionService
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-9f4t7m2q5w8e1r6t3y7u0i4o8p2a5s9d4g8h1j5t9u3y7i1o5p9a3s7d"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


def runid() -> str:
    return uuid.uuid4().hex[:10]


def _settings(*, forum_enabled: bool = True) -> AgoraSettings:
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
        AGORA_SOC_FORUM_ENABLED=forum_enabled,
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    """Forum-enabled app (SOC-G2 flag on — the SOC-3 machinery is dev-DB
    testable without :8090)."""
    app = create_app(_settings(forum_enabled=True))
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def client_gate_off():
    """Default (flag off) app: the §1.4 mode gate (row 142)."""
    app = create_app(_settings(forum_enabled=False))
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
    """Shared dev DB: drain other suites' leftover in-flight state before
    each test so the scheduler's GLOBAL slot budget and per-agent cooldown
    cannot be spent on foreign rooms (the standard drain, skill 'DB drain
    before e2e')."""
    async with session_factory() as s:
        await s.execute(
            text("UPDATE activations SET state = 'cancelled' WHERE state IN ('queued','running')")
        )
        await s.execute(text("UPDATE wake_items SET state = 'consumed' WHERE state IN ('pending','claimed')"))
        await s.commit()
    yield


# --- helpers -----------------------------------------------------------------


def mk_profile(client: TestClient) -> dict:
    key = f"soc3-{runid()}"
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
    key = f"soc3-{runid()}"
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": key},
        json={
            "handle": f"fm-{role}-{runid()}",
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
        headers={"Idempotency-Key": f"soc3-{runid()}"},
        json={"title": f"forum-{runid()}", "mode": mode, "members": members},
    )


def _cmd(client: TestClient, room_id: str, command: str) -> Response:
    return client.post(
        f"/api/rooms/{room_id}/commands/{command}",
        headers={"Idempotency-Key": f"soc3-{command}-{runid()}"},
        json={},
    )


async def _create_forum_session(session_factory, room_id: str) -> str:
    """SOC-3: sessions are demand-driven — created via the service (the
    operator-command path; SOC-5 schedules on top). Returns the run id."""
    svc = ForumSessionService(session_factory, _settings(forum_enabled=True))
    result = await svc.create_session(room_id=room_id)
    assert not hasattr(result, "error_code"), f"create_session failed: {result}"
    return result["run_id"]


async def _room_row(session_factory, room_id: str) -> Room:
    async with session_factory() as s:
        return (await s.execute(select(Room).where(Room.id == room_id))).scalar_one()


async def _run_row(session_factory, run_id: str) -> Run:
    async with session_factory() as s:
        return (await s.execute(select(Run).where(Run.id == run_id))).scalar_one()


async def _summary_payload(session_factory, run_id: str) -> dict:
    from agora.db.models import ForumSessionSummary

    async with session_factory() as s:
        row = (
            await s.execute(select(ForumSessionSummary).where(ForumSessionSummary.run_id == run_id))
        ).scalar_one_or_none()
    assert row is not None, f"no forum_session_summaries row for {run_id}"
    return dict(row.payload)


async def _latest_event_payload(session_factory, room_id: str, event_type: str) -> dict | None:
    async with session_factory() as s:
        row = (
            await s.execute(
                text(
                    "SELECT payload FROM events "
                    "WHERE room_id = :rid AND event_type = :et "
                    "ORDER BY room_seq DESC LIMIT 1"
                ),
                {"rid": room_id, "et": event_type},
            )
        ).one_or_none()
    return dict(row[0]) if row is not None else None


async def _model_call_count(session_factory, run_id: str) -> int:
    async with session_factory() as s:
        return (
            await s.execute(
                text(
                    "SELECT count(*) FROM model_calls mc "
                    "JOIN context_bundles cb ON cb.id = mc.context_bundle_id "
                    "JOIN activations a ON a.id = cb.activation_id "
                    "WHERE a.run_id = :rid"
                ),
                {"rid": run_id},
            )
        ).scalar_one()


# --- (a) mode gate (flag off) ---------------------------------------------------


def test_mode_gate_open_forum_room_creation_rejected(client_gate_off: TestClient) -> None:
    """§1.4 row 142: open_forum creation fails with the stable machine code
    (422 mode_not_enabled) — never silently degrades to another mode."""
    agents = forum_agents(client_gate_off, ["investigator", "critic", "auditor"])
    r = _create_room(client_gate_off, "open_forum", _members(agents, ["investigator", "critic", "auditor"]))
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "mode_not_enabled"


def test_mode_gate_deferred_mode_cannot_start_run(client: TestClient, client_gate_off: TestClient) -> None:
    """A pre-SOC-3 open_forum row (created while the flag is on) cannot start
    a run under the default (flag-off) config — the same stable machine code,
    not a 500."""
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    r = client_gate_off.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"soc3-{runid()}"},
        json={"budget": {"max_tokens": 50_000}, "phase_caps": {}},
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "mode_not_enabled"


# --- (b) retired run-start branch (flag on) -------------------------------------


async def test_retired_run_start_open_forum_phase(client: TestClient, session_factory) -> None:
    """The RETIRED ADR-0039 unbounded branch still works for data-compat:
    no frame, phase OPEN_FORUM — but the run stays kind=research_protocol
    (it is NOT a bounded session; bounded sessions come from
    create_session)."""
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    assert room["status"] == "idle"
    assert client.get(f"/api/rooms/{room['id']}").json()["mode"] == "open_forum"
    # No /frame call: the forum has no framing phase.
    r = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"soc3-{runid()}"},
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
    # The retired branch is NOT a bounded session.
    row = await _run_row(session_factory, body["run_id"])
    assert row.kind == "research_protocol", f"retired branch must not be a forum_session: {row.kind}"


# --- (c) bounded session lifecycle (service) ------------------------------------


async def test_bounded_session_create_and_close_deterministic(client: TestClient, session_factory) -> None:
    """create_session: FORUM session (kind, phase, frozen snapshot, room
    running). close_session: deterministic FORUM -> FORUM_CLOSING -> DONE with
    the committed summary and the 0-model-call proof."""
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    run_id = await _create_forum_session(session_factory, room["id"])

    run = await _run_row(session_factory, run_id)
    assert run.kind == FORUM_SESSION_KIND
    assert run.phase == soc.ForumPhase.FORUM.value
    assert run.forum_policy_snapshot is not None
    # JSONB round-trip turns the policy's tuple literals into lists — compare
    # against the JSON-normalized default (same frozen values).
    import json as _json

    expected_policy = _json.loads(_json.dumps(soc.default_policy()))
    assert run.forum_policy_snapshot["policy"] == expected_policy
    assert run.forum_policy_snapshot["source"] == "defaults"
    assert run.config_snapshot["kind"] == FORUM_SESSION_KIND
    assert len(run.config_snapshot["members"]) == 3
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.status.value == "running"
    assert room_row.active_run_id == run_id
    assert room_row.last_session_run_id == run_id
    # The durable start event.
    started = await _latest_event_payload(session_factory, room["id"], "forum.session_started")
    assert started is not None and started["run_id"] == run_id

    # create_session is once-per-room at the receipt layer (deterministic
    # effect_key): a retry replays the ORIGINAL session (idempotent) — it does
    # not open a second session.
    svc = ForumSessionService(session_factory, _settings(forum_enabled=True))
    dup = await svc.create_session(room_id=room["id"])
    assert not hasattr(dup, "error_code"), f"retry must replay, not fail: {dup}"
    async with session_factory() as s:
        open_sessions = (
            (await s.execute(select(Run.id).where(Run.room_id == room["id"], Run.kind == FORUM_SESSION_KIND)))
            .scalars()
            .all()
        )
    assert open_sessions == [run_id], f"exactly one session per room: {open_sessions}"

    # Deterministic close (system-only, NO model dispatch).
    result = await svc.close_session(run_id=run_id, reason="operator_stop")
    assert not hasattr(result, "error_code"), f"close_session failed: {result}"
    assert result.state == "completed"
    assert result.phase == soc.ForumPhase.DONE.value
    assert result.model_call_count == 0

    run = await _run_row(session_factory, run_id)
    assert run.state.value == "completed"
    assert run.phase == soc.ForumPhase.DONE.value
    assert run.stop_reason == "operator_stop"
    assert run.ended_at is not None
    payload = await _summary_payload(session_factory, run_id)
    assert payload["reason"] == "operator_stop"
    assert payload["model_call_count"] == 0
    assert payload["member_count"] == 3
    # 0-model-call proof: no model_calls rows ever linked to this session.
    assert await _model_call_count(session_factory, run_id) == 0
    # The durable close event (SOC-4 / §13.2): the committed summary id.
    summ = await _latest_event_payload(session_factory, room["id"], "forum.session_closed")
    assert summ is not None
    assert summ["run_id"] == run_id
    assert summ["summary_id"] == result.summary_id
    assert summ["model_call_count"] == 0
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.active_run_id is None
    assert room_row.last_session_run_id == run_id
    # D5 (ADR-SDX-015): a clean close returns the room to its default status —
    # NOT left "running" with no active run (the T-SDX-50 soak status-lag).
    assert room_row.status.value == "idle"

    # Idempotent close on the terminal run returns the committed summary.
    again = await svc.close_session(run_id=run_id, reason="operator_stop")
    assert not hasattr(again, "error_code")
    assert again.summary_id == result.summary_id


# --- (d) §3.3 stop: command closes the session + persistent hold ----------------


async def test_forum_stop_command_closes_session_and_holds(client: TestClient, session_factory) -> None:
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    run_id = await _create_forum_session(session_factory, room["id"])
    assert (await _run_row(session_factory, run_id)).phase == soc.ForumPhase.FORUM.value

    r = _cmd(client, room["id"], "stop")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "stopped"
    assert body["renewal_hold_reason"] == "operator_stop"
    assert body["closed_session_run_id"] == run_id
    assert body["model_call_count"] == 0

    run = await _run_row(session_factory, run_id)
    assert run.state.value == "completed"
    assert run.phase == soc.ForumPhase.DONE.value
    assert run.stop_reason == "operator_stop"
    assert (await _summary_payload(session_factory, run_id))["model_call_count"] == 0
    assert await _model_call_count(session_factory, run_id) == 0

    # The durable event (SOC-4 / §13.2): the 0-model-call close proof,
    # forum.session_closed, with the closed run id.
    ev = await _latest_event_payload(session_factory, room["id"], "forum.session_closed")
    assert ev is not None
    assert ev["run_id"] == run_id
    assert ev["reason"] == "operator_stop"
    # The accompanying durable fact: the persistent renewal hold it set.
    held = await _latest_event_payload(session_factory, room["id"], "forum.renewal_held")
    assert held is not None
    assert held["reason"] == "operator_stop"
    assert held["run_id"] == run_id

    # The room is the derived ``stopped`` state: paused + the persistent hold.
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.status.value == "paused"
    assert room_row.renewal_hold_reason == "operator_stop"
    assert room_row.archived_at is None
    assert room_row.active_run_id is None


# --- (e) archive -> unarchive (never auto-resume) --------------------------------


async def test_forum_archive_then_unarchive(client: TestClient, session_factory) -> None:
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    run_id = await _create_forum_session(session_factory, room["id"])

    r = _cmd(client, room["id"], "archive")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "archived"
    assert body["renewal_hold_reason"] == "archived"
    assert body["archived_at"]
    assert body["closed_session_run_id"] == run_id
    run = await _run_row(session_factory, run_id)
    assert run.state.value == "completed"
    assert run.phase == soc.ForumPhase.DONE.value
    assert run.stop_reason == "archived"
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.archived_at is not None
    assert room_row.active_run_id is None
    arch = await _latest_event_payload(session_factory, room["id"], "forum.archived")
    assert arch is not None and arch["room_id"] == room["id"]
    # The accompanying durable fact: the archived renewal hold.
    held = await _latest_event_payload(session_factory, room["id"], "forum.renewal_held")
    assert held is not None and held["reason"] == "archived"

    # Unarchive: back to the derived ``stopped`` state with the hold as
    # operator_stop — NEVER auto-resume (the room stays paused, no session).
    r2 = _cmd(client, room["id"], "unarchive")
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["status"] == "stopped"
    assert b2["renewal_hold_reason"] == "operator_stop"
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.archived_at is None
    assert room_row.status.value == "paused"
    assert room_row.active_run_id is None
    una = await _latest_event_payload(session_factory, room["id"], "forum.unarchived")
    assert una is not None and una["room_id"] == room["id"]


async def test_unarchive_requires_archived(client: TestClient) -> None:
    """Unarchive on a non-archived room is a stable validation error."""
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    r = _cmd(client, room["id"], "unarchive")
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


# --- (f) resume: clears the hold / resumes the session ---------------------------


async def test_forum_resume_after_stop_clears_hold(client: TestClient, session_factory) -> None:
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    run_id = await _create_forum_session(session_factory, room["id"])
    r = _cmd(client, room["id"], "stop")
    assert r.status_code == 200, r.text
    assert r.json()["closed_session_run_id"] == run_id
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.status.value == "paused"
    assert room_row.renewal_hold_reason == "operator_stop"
    assert (await _run_row(session_factory, run_id)).state.value == "completed"

    # The stop CLOSED the session, so the resume only clears the hold (no
    # session to bring back; a new one is demand-driven — never auto-created).
    r2 = _cmd(client, room["id"], "resume")
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["status"] == "running"
    assert b2["hold_cleared"] is True
    assert b2["resumed_session_run_id"] is None
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.status.value == "running"
    assert room_row.renewal_hold_reason is None
    assert room_row.active_run_id is None
    # SOC-4 / §13.2: §13.2 has no forum-resume type — the stop CLEARED the
    # persistent hold, so the dominant durable fact is forum.renewal_released.
    ev = await _latest_event_payload(session_factory, room["id"], "forum.renewal_released")
    assert ev is not None
    assert ev["released_hold"] == "operator_stop"
    assert ev["run_id"] is None


async def test_forum_resume_after_pause_resumes_session(client: TestClient, session_factory) -> None:
    """An ordinary pause (no hold) followed by the forum resume brings the
    nonterminal session back on a fresh epoch."""
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    run_id = await _create_forum_session(session_factory, room["id"])
    epoch_before = (await _room_row(session_factory, room["id"])).control_epoch

    rp = _cmd(client, room["id"], "pause")
    assert rp.status_code == 200, rp.text
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.status.value == "paused"
    assert room_row.renewal_hold_reason is None
    assert (await _run_row(session_factory, run_id)).phase == soc.ForumPhase.FORUM.value

    r2 = _cmd(client, room["id"], "resume")
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["status"] == "running"
    assert b2["hold_cleared"] is False
    assert b2["resumed_session_run_id"] == run_id
    room_row = await _room_row(session_factory, room["id"])
    assert room_row.status.value == "running"
    assert room_row.control_epoch > epoch_before
    assert room_row.active_run_id == run_id
    run = await _run_row(session_factory, run_id)
    assert run.state.value == "active"
    assert run.phase == soc.ForumPhase.FORUM.value  # the session was NOT closed


# --- (g) scope: forum-only controls ----------------------------------------------


async def test_archive_unarchive_rejected_for_research_room(client: TestClient) -> None:
    agents = forum_agents(client, ["investigator", "auditor", "synthesizer"])
    members = _members(agents, ["investigator", "auditor", "synthesizer"])
    room = _create_room(client, "research", members).json()
    r = _cmd(client, room["id"], "archive")
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"
    r2 = _cmd(client, room["id"], "unarchive")
    assert r2.status_code == 422, r2.text
    assert r2.json()["code"] == "validation_error"


# --- (h) retirement: no scheduled-wake producer runs -----------------------------


def test_cadence_producer_retired_from_worker() -> None:
    """The OpenForumScheduler class stays in-tree (SOC-5 repurposes it
    demand-driven), but the WORKER no longer imports, constructs, or ticks
    it — no producer pass creates ``scheduled`` wakes. (Other run_pass
    callers — injection / capability / phase-exit — are unrelated and stay.)"""
    worker_src = pathlib.Path(_worker_mod.__file__).read_text()
    assert "OpenForumScheduler(" not in worker_src, "worker must not construct the cadence producer"
    assert "from agora.runtime.open_forum import" not in worker_src, (
        "worker must not import the retired cadence producer"
    )


async def test_no_scheduled_wakes_for_backdated_forum_room(client: TestClient, session_factory) -> None:
    """Even with a backdated running forum room, the scheduler pass creates
    NO scheduled wakes (the producer is retired; the T3.6 transaction only
    CONSUMES wakes)."""
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    r = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"soc3-{runid()}"},
        json={"budget": {"max_tokens": 50_000, "max_activations": 4}, "phase_caps": {}},
    )
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]

    async with session_factory() as s:
        await s.execute(
            text("UPDATE runs SET started_at = :ts WHERE id = :i"),
            {"ts": datetime.now(UTC) - timedelta(hours=3), "i": run_id},
        )
        await s.commit()

    await Scheduler(_settings(), session_factory).run_once()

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
    assert n == [], f"retired producer must create no scheduled wakes, got {len(n)}"


# --- ADR-0080: operator tool grant for forum seats --------------------------


async def _create_forum_session_with_grant(
    session_factory, room_id: str, grant_tools: list[str]
) -> str:
    svc = ForumSessionService(session_factory, _settings(forum_enabled=True))
    result = await svc.create_session(room_id=room_id, grant_tools=grant_tools)
    assert not hasattr(result, "error_code"), f"create_session failed: {result}"
    return result["run_id"]


async def _seat_permissions(session_factory, run_id: str) -> list[list[str]]:
    async with session_factory() as s:
        rows = (
            (
                await s.execute(
                    select(RunMember.forum_participation).where(RunMember.run_id == run_id)
                )
            )
            .scalars()
            .all()
        )
    return [r.get("permissions", []) for r in rows]


async def test_grant_web_search_lands_on_every_seat_and_is_audited(
    client: TestClient, session_factory
) -> None:
    """ADR-0080: a web_search grant adds use_web to EVERY seat's frozen
    permissions and is recorded in run.config_snapshot["granted_tools"]."""
    from agora.core.social import PARTICIPANT_DEFAULT_PERMISSIONS, PermissionFlag

    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    run_id = await _create_forum_session_with_grant(session_factory, room["id"], ["web_search"])

    perms = await _seat_permissions(session_factory, run_id)
    default = {f.value for f in PARTICIPANT_DEFAULT_PERMISSIONS}
    assert perms, "no seats frozen"
    for p in perms:
        assert PermissionFlag.USE_WEB.value in p, f"use_web missing: {p}"
        assert set(p) == default | {PermissionFlag.USE_WEB.value}, f"unexpected set: {set(p)}"

    run = await _run_row(session_factory, run_id)
    assert run.config_snapshot.get("granted_tools") == ["web_search"]
    # ADR-0080 companion: the grant must ALSO open the social-scope
    # tool_calls budget (the second independent gate — a permission flag
    # with a 0 tool budget is a no-op, the I-2 budget_exhausted field run).
    from agora.services.forum_sessions import _GRANT_TOOL_CALLS_CAP

    assert run.config_snapshot.get("granted_tool_calls") == _GRANT_TOOL_CALLS_CAP
    assert run.budget.get("max_tool_calls") == _GRANT_TOOL_CALLS_CAP
    snap_policy = (run.forum_policy_snapshot or {}).get("policy", {})
    assert snap_policy.get("session_max_tool_calls") == _GRANT_TOOL_CALLS_CAP


async def test_no_grant_session_is_byte_identical_to_default(
    client: TestClient, session_factory
) -> None:
    """ADR-0080: without a grant the seat list is exactly the default (no
    use_web) and the audit key is absent — pre-ADR-0080 behavior."""
    from agora.core.social import PARTICIPANT_DEFAULT_PERMISSIONS, PermissionFlag

    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    run_id = await _create_forum_session(session_factory, room["id"])

    perms = await _seat_permissions(session_factory, run_id)
    default = sorted(f.value for f in PARTICIPANT_DEFAULT_PERMISSIONS)
    for p in perms:
        assert p == default, f"changed default: {p}"
        assert PermissionFlag.USE_WEB.value not in p

    run = await _run_row(session_factory, run_id)
    assert "granted_tools" not in run.config_snapshot
    # Companion: no grant -> the tool budget stays CLOSED (the default-0
    # ADR-0066 D3 block is preserved, byte-identical to pre-ADR-0080).
    assert "granted_tool_calls" not in run.config_snapshot
    assert int(run.budget.get("max_tool_calls", 0)) == 0
    snap_policy = (run.forum_policy_snapshot or {}).get("policy", {})
    assert int(snap_policy.get("session_max_tool_calls", 0)) == 0


async def test_grant_unknown_tool_fails_whole_command(
    client: TestClient, session_factory
) -> None:
    """ADR-0080: an unknown tool name rejects the command atomically (no
    silent partial grant) — no run is created."""
    agents = forum_agents(client, ["investigator", "critic", "auditor"])
    room = _create_room(client, "open_forum", _members(agents, ["investigator", "critic", "auditor"])).json()
    svc = ForumSessionService(session_factory, _settings(forum_enabled=True))
    result = await svc.create_session(room_id=room["id"], grant_tools=["web_search", "teleport"])
    assert isinstance(result, DomainError), f"expected rejection, got {result}"
    assert result.details.get("unknown_tools") == ["teleport"]
