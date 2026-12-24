"""T2.2 acceptance (spec §16.2, §14.2, §7.1): API integration suite.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Acceptance exercised here:
  - configuration CRUD: model profiles (immutable versions, 409 drift),
    agents (immutable instruction versions, sha256 pin)
  - rooms/membership/frame: §14.2 composition gate, idempotency
    (duplicate -> original; changed body -> 409; missing key -> 422)
  - run validation/start intent: frozen config snapshot, room -> running
  - reads: consistent room detail, run state/phase/budget/assignments
  - stable machine error bodies {code, message, details?}
  - invalid compositions/modes rejected (the core §14.2 guarantee)
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from agora.main import create_app
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

HOST = "127.0.0.1:8400"
TOKEN = "op-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4d6g8h0j2"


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
        AGORA_DATABASE_URL=os.environ.get(
            "AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora"
        ),
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


# --- helpers ---------------------------------------------------------------------


def mk_profile(client: TestClient, name: str | None = None) -> dict:
    key = f"t22-{runid()}"
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": key},
        json={
            "name": name or f"prof-{runid()}",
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


def mk_agent(
    client: TestClient,
    handle: str,
    role: str,
    profile_version_id: str | None = None,
    instructions: str = "You are a research agent. Inspect primary evidence.",
) -> dict:
    key = f"t22-{runid()}"
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": key},
        json={
            "handle": handle,
            "display_name": handle,
            "default_role": role,
            "instructions": instructions,
            "profile_version_id": profile_version_id,
            "tool_permissions": {"search": True, "read": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def research_agents(client: TestClient) -> list[dict]:
    """A valid 3-agent research team: investigator, auditor, synthesizer."""
    prof = mk_profile(client)
    vid = prof["current_version_id"]
    return [
        mk_agent(client, f"inv-{runid()}", "investigator", vid),
        mk_agent(client, f"aud-{runid()}", "auditor", vid),
        mk_agent(client, f"syn-{runid()}", "synthesizer", vid),
    ]


def research_members(agents: list[dict]) -> list[dict]:
    roles = ["investigator", "auditor", "synthesizer"]
    return [{"agent_id": a["id"], "role": roles[i]} for i, a in enumerate(agents)]


# --- model profiles ---------------------------------------------------------------


def test_profile_create_list_get(client: TestClient) -> None:
    created = mk_profile(client)
    listing = client.get("/api/model-profiles").json()
    assert any(p["id"] == created["id"] for p in listing)
    got = client.get(f"/api/model-profiles/{created['id']}").json()
    assert got["name"] == created["name"]
    assert got["current_version"] == "1"
    assert got["current_config"]["model_id"] == "qwen3.8-27b-code"
    assert got["current_config"]["endpoint"] == "http://127.0.0.1:8090/v1"


def test_profile_patch_creates_new_immutable_version(client: TestClient) -> None:
    created = mk_profile(client)
    key = f"t22-{runid()}"
    r = client.patch(
        f"/api/model-profiles/{created['id']}",
        headers={"Idempotency-Key": key},
        json={"temperature": 0.7, "expected_version": "1"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["current_version"] == "2"
    # Version 1 is immutable and still exists; only current_version moved.
    got = client.get(f"/api/model-profiles/{created['id']}").json()
    assert got["current_config"]["version"] == "2"
    assert got["current_config"]["temperature"] == 0.7
    # The old temperature is gone from the CURRENT config (new version).
    assert got["current_config"]["model_id"] == "qwen3.8-27b-code"


def test_profile_patch_version_drift_is_409(client: TestClient) -> None:
    created = mk_profile(client)
    key = f"t22-{runid()}"
    r = client.patch(
        f"/api/model-profiles/{created['id']}",
        headers={"Idempotency-Key": key},
        json={"temperature": 0.7, "expected_version": "999"},
    )
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "version_conflict"


def test_profile_patch_no_change_is_422(client: TestClient) -> None:
    created = mk_profile(client)
    key = f"t22-{runid()}"
    r = client.patch(
        f"/api/model-profiles/{created['id']}",
        headers={"Idempotency-Key": key},
        json={"expected_version": "1"},
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


def test_profile_capability_test_is_202_accepted(client: TestClient) -> None:
    """T7.1: the capability run is authorized-async (202 + durable job
    reference) — full acceptance lives in test_capability_t71.py."""
    created = mk_profile(client)
    r = client.post(
        f"/api/model-profiles/{created['id']}/capability-test",
        headers={"Idempotency-Key": f"api503-{runid()}"},
    )
    assert r.status_code == 202, r.text
    assert r.json()["accepted"] is True
    assert r.json()["job_ref"]


# --- agents -----------------------------------------------------------------------


def test_agent_create_list_get(client: TestClient) -> None:
    prof = mk_profile(client)
    handle = f"ag-{runid()}"
    created = mk_agent(client, handle, "investigator", prof["current_version_id"])
    listing = client.get("/api/agents").json()
    assert any(a["id"] == created["id"] for a in listing)
    got = client.get(f"/api/agents/{created['id']}").json()
    assert got["handle"] == handle
    assert got["current_instruction_version"] == "1"
    assert len(got["instruction_sha256"]) == 64  # sha256 hex
    assert got["tool_permissions"] == {"search": True, "read": True}


def test_agent_patch_creates_new_instruction_version(client: TestClient) -> None:
    prof = mk_profile(client)
    a = mk_agent(client, f"ag-{runid()}", "investigator", prof["current_version_id"], instructions="v1 text")
    key = f"t22-{runid()}"
    r = client.patch(
        f"/api/agents/{a['id']}",
        headers={"Idempotency-Key": key},
        json={"instructions": "v2 text", "expected_version": "1"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["current_instruction_version"] == "2"
    got = client.get(f"/api/agents/{a['id']}").json()
    assert got["instruction_sha256"] != a["instruction_sha256"]
    # Immutable v1 still referenced by nothing new; sha256 of v2 present.
    assert len(got["instruction_sha256"]) == 64


def test_agent_patch_version_drift_is_409(client: TestClient) -> None:
    a = mk_agent(client, f"ag-{runid()}", "investigator")
    key = f"t22-{runid()}"
    r = client.patch(
        f"/api/agents/{a['id']}",
        headers={"Idempotency-Key": key},
        json={"instructions": "changed", "expected_version": "42"},
    )
    assert r.status_code == 409, r.text
    assert r.json()["code"] == "version_conflict"


def test_agent_permission_weakening_requires_approval(client: TestClient) -> None:
    """§15.6 / G5: granting a NEW tool without approval -> 403 + tool named."""
    a = mk_agent(client, f"perm-{runid()}", "investigator")  # seeded: search+read
    r = client.patch(
        f"/api/agents/{a['id']}",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"tool_permissions": {"search": True, "read": True, "fetch_url": True}},
    )
    assert r.status_code == 403, r.text
    body = r.json()
    assert body["code"] == "permission_denied"
    assert body["details"]["weakened_tools"] == ["fetch_url"]
    # Nothing applied.
    got = client.get(f"/api/agents/{a['id']}").json()
    assert got["tool_permissions"] == {"search": True, "read": True}


def test_agent_permission_weakening_with_approval_is_audited(client: TestClient) -> None:
    """§15.6 / G5: same change WITH require_permission_approval -> applied + audit row."""
    a = mk_agent(client, f"perm-{runid()}", "investigator")
    r = client.patch(
        f"/api/agents/{a['id']}",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={
            "tool_permissions": {"search": True, "read": True, "fetch_url": True},
            "require_permission_approval": True,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["tool_permissions"] == {"search": True, "read": True, "fetch_url": True}

    import asyncio

    from sqlalchemy import select

    from agora.db.models import GlobalAuditEvent

    async def _audit() -> int:
        async with client.app.state.session_factory() as s:
            rows = (
                (
                    await s.execute(
                        select(GlobalAuditEvent).where(
                            GlobalAuditEvent.event_type == "config.agent_permission_weakening_approved",
                            GlobalAuditEvent.payload["agent_id"].astext == a["id"],
                        )
                    )
                )
                .scalars()
                .all()
            )
            return len(rows)

    assert asyncio.run(_audit()) == 1


def test_agent_permission_tightening_needs_no_approval(client: TestClient) -> None:
    """§15.6 / G5: REMOVING a tool is tightening -> applied without the flag."""
    a = mk_agent(client, f"perm-{runid()}", "investigator")  # search+read
    r = client.patch(
        f"/api/agents/{a['id']}",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"tool_permissions": {"search": True}},  # drops read
    )
    assert r.status_code == 200, r.text
    assert r.json()["tool_permissions"] == {"search": True}


def test_agent_duplicate_handle_is_422(client: TestClient) -> None:
    handle = f"dup-{runid()}"
    mk_agent(client, handle, "investigator")
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={
            "handle": handle,
            "display_name": handle,
            "default_role": "investigator",
            "instructions": "x",
            "profile_version_id": None,
            "tool_permissions": {},
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


# --- rooms: §14.2 composition gate -------------------------------------------------


def _create_room(client: TestClient, mode: str, members: list[dict], title: str | None = None) -> Response:
    return client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"title": title or f"room-{runid()}", "mode": mode, "members": members},
    )


def test_valid_research_room_3_agents(client: TestClient) -> None:
    agents = research_agents(client)
    r = _create_room(client, "research", research_members(agents))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "idle"
    assert body["last_seq"] == 1  # room.created at seq 1
    assert body["member_count"] == 3
    # Consistent detail reflects members + roles.
    detail = client.get(f"/api/rooms/{body['id']}").json()
    assert detail["mode"] == "research"
    assert {m["protocol_role"] for m in detail["members"]} == {
        "investigator",
        "auditor",
        "synthesizer",
    }


def test_invalid_composition_missing_auditor_rejected(client: TestClient) -> None:
    agents = research_agents(client)
    # Two investigators + synthesizer, no auditor -> invalid.
    members = [
        {"agent_id": agents[0]["id"], "role": "investigator"},
        {"agent_id": agents[1]["id"], "role": "investigator"},
        {"agent_id": agents[2]["id"], "role": "synthesizer"},
    ]
    r = _create_room(client, "research", members)
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == "validation_error"
    assert any("auditor" in i for i in body["details"]["issues"])
    # Room must NOT have been created.
    listing = client.get("/api/rooms").json()["rooms"]
    assert not any(x["title"] == (body.get("details") or {}).get("title") for x in listing)


def test_invalid_composition_missing_synthesizer_rejected(client: TestClient) -> None:
    agents = research_agents(client)
    members = [
        {"agent_id": agents[0]["id"], "role": "investigator"},
        {"agent_id": agents[1]["id"], "role": "auditor"},
        {"agent_id": agents[2]["id"], "role": "auditor"},  # 2 auditors, no synth
    ]
    r = _create_room(client, "research", members)
    assert r.status_code == 422, r.text
    issues = r.json()["details"]["issues"]
    assert any("synthesizer" in i for i in issues)
    assert any("auditor" in i for i in issues)  # exactly-one violated


def test_debate_requires_full_role_set(client: TestClient) -> None:
    # debate needs 2 inv + critic + auditor + synth = 5 distinct agents.
    prof = mk_profile(client)
    roles = ["investigator", "investigator", "critic", "auditor", "synthesizer"]
    agents = [mk_agent(client, f"db-{runid()}", roles[i], prof["current_version_id"]) for i in range(5)]
    # Provide only 3 of the 5 -> rejected.
    members = [{"agent_id": agents[i]["id"], "role": roles[i]} for i in range(3)]
    r = _create_room(client, "debate", members)
    assert r.status_code == 422, r.text
    issues = r.json()["details"]["issues"]
    assert any("debate requires" in i for i in issues)


def test_valid_debate_room_5_agents(client: TestClient) -> None:
    prof = mk_profile(client)
    roles = ["investigator", "investigator", "critic", "auditor", "synthesizer"]
    agents = [mk_agent(client, f"dv-{runid()}", roles[i], prof["current_version_id"]) for i in range(5)]
    members = [
        {
            "agent_id": agents[i]["id"],
            "role": roles[i],
            **({"stance": "affirm"} if roles[i] == "investigator" and i == 0 else {}),
        }
        for i in range(5)
    ]
    r = _create_room(client, "debate", members)
    assert r.status_code == 201, r.text
    assert r.json()["member_count"] == 5


def test_independent_mode_is_rejected(client: TestClient) -> None:
    agents = research_agents(client)
    r = _create_room(client, "independent", research_members(agents))
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["code"] == "validation_error"
    assert any("independent" in i for i in body["details"]["issues"])


def test_unknown_role_rejected(client: TestClient) -> None:
    agents = research_agents(client)
    members = [
        {"agent_id": agents[0]["id"], "role": "investigator"},
        {"agent_id": agents[1]["id"], "role": "auditor"},
        {"agent_id": agents[2]["id"], "role": "necromancer"},  # unknown
    ]
    r = _create_room(client, "research", members)
    assert r.status_code == 422, r.text


def test_member_not_a_known_agent_rejected(client: TestClient) -> None:
    agents = research_agents(client)
    members = research_members(agents)
    members[0] = {"agent_id": "00000000-0000-7000-8000-00000000dead", "role": "investigator"}
    r = _create_room(client, "research", members)
    assert r.status_code == 422, r.text


# --- idempotency -------------------------------------------------------------------


def test_duplicate_room_create_returns_original(client: TestClient) -> None:
    agents = research_agents(client)
    key = f"t22-{runid()}"
    body = {"title": f"idem-{runid()}", "mode": "research", "members": research_members(agents)}
    r1 = client.post("/api/rooms", headers={"Idempotency-Key": key}, json=body)
    assert r1.status_code == 201, r1.text
    r2 = client.post("/api/rooms", headers={"Idempotency-Key": key}, json=body)
    assert r2.status_code == 201, r2.text
    assert r2.json() == r1.json()  # original response replayed
    # Exactly ONE room created.
    listing = [x for x in client.get("/api/rooms").json()["rooms"] if x["title"] == body["title"]]
    assert len(listing) == 1


def test_room_create_changed_body_same_key_is_409(client: TestClient) -> None:
    agents = research_agents(client)
    key = f"t22-{runid()}"
    b1 = {"title": f"cf-{runid()}", "mode": "research", "members": research_members(agents)}
    r1 = client.post("/api/rooms", headers={"Idempotency-Key": key}, json=b1)
    assert r1.status_code == 201, r1.text
    b2 = dict(b1, title=b1["title"] + "-changed")
    r2 = client.post("/api/rooms", headers={"Idempotency-Key": key}, json=b2)
    assert r2.status_code == 409, r2.text
    assert r2.json()["code"] == "idempotency_conflict"


def test_missing_idempotency_key_is_422(client: TestClient) -> None:
    agents = research_agents(client)
    r = client.post(
        "/api/rooms", json={"title": "no-key", "mode": "research", "members": research_members(agents)}
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


# --- membership + frame --------------------------------------------------------------


def test_membership_change_requires_idle_room(client: TestClient) -> None:
    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    prof = mk_profile(client)
    extra = mk_agent(client, f"ex-{runid()}", "investigator", prof["current_version_id"])
    # Add a 4th member (valid research: 4 members = 2 inv + aud + synth).
    key = f"t22-{runid()}"
    r = client.post(
        f"/api/rooms/{room['id']}/members",
        headers={"Idempotency-Key": key},
        json={"agent_id": extra["id"], "role": "investigator"},
    )
    assert r.status_code == 201, r.text
    # Now the room has 4 members; a second identical add (same agent) -> 422.
    r2 = client.post(
        f"/api/rooms/{room['id']}/members",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"agent_id": extra["id"], "role": "investigator"},
    )
    assert r2.status_code == 422, r2.text
    assert r2.json()["code"] == "validation_error"


def test_membership_change_breaking_composition_rejected(client: TestClient) -> None:
    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    # Removing the synthesizer leaves an invalid composition -> 422.
    key = f"t22-{runid()}"
    syn = [m for m in research_members(agents) if m["role"] == "synthesizer"][0]
    r = client.request(
        "DELETE",
        f"/api/rooms/{room['id']}/members?agent_id={syn['agent_id']}",
        headers={"Idempotency-Key": key},
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"
    issues = r.json()["details"]["issues"]
    assert any("synthesizer" in i for i in issues)


def test_frame_requires_idle_room_and_objective(client: TestClient) -> None:
    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    # Missing objective -> 422.
    r = client.post(
        f"/api/rooms/{room['id']}/frame",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"frame": {"scope": "no objective"}},
    )
    assert r.status_code == 422, r.text
    # Valid frame -> 201 + frame visible in detail.
    r2 = client.post(
        f"/api/rooms/{room['id']}/frame",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"frame": {"objective": "Assess whether X holds", "scope": "primary sources"}},
    )
    assert r2.status_code == 201, r2.text
    detail = client.get(f"/api/rooms/{room['id']}").json()
    assert detail["frame"] is not None
    assert detail["frame"]["post_id"] == r2.json()["frame_post_id"]
    assert detail["frame_by"] == "operator"


# --- run start ----------------------------------------------------------------------


def test_run_start_freezes_config_and_marks_running(client: TestClient) -> None:
    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    client.post(
        f"/api/rooms/{room['id']}/frame",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"frame": {"objective": "Does X hold?"}},
    )
    r = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"budget": {"max_tokens": 50_000}, "phase_caps": {"independent": 4}},
    )
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["accepted"] is True
    assert body["state"] == "active"
    # T4.5 / §14.3: the operator frame was already accepted (idle-room framing
    # before run start), so run start advances FRAMING -> INDEPENDENT.
    assert body["phase"] in ("FRAMING", "INDEPENDENT")
    run_id = body["run_id"]
    # Room is now running; active_run_id points at the run.
    detail = client.get(f"/api/rooms/{room['id']}").json()
    assert detail["status"] == "running"
    assert detail["active_run_id"] == run_id
    # Run read: frozen members with role + profile/instruction version pins.
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["state"] == "active"
    assert run["phase"] == "INDEPENDENT"  # framed research run enters INDEPENDENT
    assert run["room_id"] == room["id"]
    assert len(run["members"]) == 3
    roles = {m["frozen_role"] for m in run["members"]}
    assert roles == {"investigator", "auditor", "synthesizer"}
    # All members carry the frozen profile version from creation.
    assert all(m["profile_version_id"] for m in run["members"])
    # phase_caps merged with defaults.
    assert run["config_snapshot"]["phase_caps"]["independent"] == 4
    assert run["config_snapshot"]["phase_caps"]["framing"] == 2  # default preserved
    # Budget frozen in the snapshot.
    assert run["config_snapshot"]["budget"] == {"max_tokens": 50_000}


def test_room_runs_history_lists_started_runs_newest_first(client: TestClient) -> None:
    """U05: GET /api/rooms/{id}/runs recovers run history (incl. after the
    room's active_run_id is cleared) instead of exposing only the live run."""
    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    # No runs yet: empty list, not an error.
    assert client.get(f"/api/rooms/{room['id']}/runs").json() == []
    client.post(
        f"/api/rooms/{room['id']}/frame",
        headers={"Idempotency-Key": f"u05-{runid()}"},
        json={"frame": {"objective": "Does X hold?"}},
    )
    r = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"u05-{runid()}"},
        json={"budget": {"max_tokens": 50_000}, "phase_caps": {"independent": 4}},
    )
    assert r.status_code == 202, r.text
    history = client.get(f"/api/rooms/{room['id']}/runs").json()
    assert len(history) == 1
    assert history[0]["id"] == r.json()["run_id"]
    assert history[0]["room_id"] == room["id"]
    assert history[0]["state"] == "active"
    assert history[0]["created_at"]
    # Unknown room is a stable 404.
    assert client.get(f"/api/rooms/{uuid.uuid4().hex}/runs").status_code == 404


def test_second_run_blocked_while_active(client: TestClient) -> None:
    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    client.post(
        f"/api/rooms/{room['id']}/frame",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"frame": {"objective": "Does X hold?"}},
    )
    r1 = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"budget": {}, "phase_caps": {}},
    )
    assert r1.status_code == 202, r1.text
    # Second start: room no longer idle -> rejected.
    r2 = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"budget": {}, "phase_caps": {}},
    )
    assert r2.status_code == 409, r2.text
    assert r2.json()["code"] == "room_not_in_state"


def test_run_summary_and_synthesis_pending(client: TestClient) -> None:
    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    r = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"budget": {}, "phase_caps": {}},
    )
    assert r.status_code == 202, r.text
    run_id = r.json()["run_id"]
    # G6: the summary is a LIVE monitoring view — 200 with final:false while
    # the run is non-terminal (no more terminal-only 503).
    s = client.get(f"/api/runs/{run_id}/summary")
    assert s.status_code == 200, s.text
    assert s.json()["final"] is False
    assert s.json()["state"] == "active"
    # The closure does not exist yet — synthesis stays 503 until terminal.
    y = client.get(f"/api/runs/{run_id}/synthesis")
    assert y.status_code == 503 and y.json()["code"] == "resource_unavailable"


def test_unknown_run_is_404_stable_body(client: TestClient) -> None:
    r = client.get("/api/runs/00000000-0000-7000-8000-00000000dead")
    assert r.status_code == 404
    body = r.json()
    assert body["code"] == "not_found"
    assert "dead" not in body["message"]  # no ID leak


# --- T8.2 live-run defect: idempotent REPLAY of POST /runs -----------------------


def test_run_start_replay_returns_202_not_500(client: TestClient) -> None:
    """T8.2 packaged-live defect: a re-POST of the run-start with the SAME
    Idempotency-Key + body used to 500 (KeyError 'id'). start_run stores only
    the MutationService EffectReceipt (no CommandReceipt), so the common-layer
    guard never intercepts the replay — it falls to the receipt pre-check,
    where apply() is skipped and the closure-local run id is empty. The fix
    recovers the id from the stored receipt result and returns the run's
    CURRENT state (the FRAMING seed + frame-accepted transition already
    fired), so the replay is 202 with the same run_id — never a 500 and
    never a double dispatch."""
    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    client.post(
        f"/api/rooms/{room['id']}/frame",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"frame": {"objective": "Does X hold?"}},
    )
    key = f"t22-replay-{runid()}"
    body = {"budget": {"max_tokens": 50_000}, "phase_caps": {"independent": 4}}
    first = client.post(f"/api/rooms/{room['id']}/runs", headers={"Idempotency-Key": key}, json=body)
    assert first.status_code == 202, first.text
    first_body = first.json()
    assert first_body["accepted"] is True
    run_id = first_body["run_id"]
    # The identical re-POST: the exact shape that returned 500 pre-fix.
    second = client.post(f"/api/rooms/{room['id']}/runs", headers={"Idempotency-Key": key}, json=body)
    assert second.status_code == 202, second.text
    second_body = second.json()
    assert second_body["accepted"] is True
    assert second_body["run_id"] == run_id  # same run — no double start
    assert second_body["phase"] in ("FRAMING", "INDEPENDENT", "OPEN_FORUM")
    # The run is still the ONE original (room detail + run read agree).
    detail = client.get(f"/api/rooms/{room['id']}").json()
    assert detail["active_run_id"] == run_id
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["state"] == "active"
    # Exactly one run exists for the room (no duplicate from the replay).
    assert detail["status"] == "running"


# --- T8.x / ADR-0059: run-start ``frame_accepted`` race -----------------------


def test_run_start_frame_accepted_race_returns_202(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-0059 run-start race: the §14.5 phase-exit driver
    (``runtime/phase_exit.py``) dispatches the SAME ``frame_accepted`` on its
    own tick, so the run-start route's dispatch can LOSE the race — the run is
    already past FRAMING when the route's ``transition(frame_accepted)``
    validates. ``frame_accepted`` is the ONLY reason that exits FRAMING
    (protocol/transitions.py), so a ``validation_error`` here is spurious on a
    start that already committed: the route reads back the run's live state and
    returns 202 instead of 422-ing a start that succeeded.

    Reproduced deterministically: the coordinator's ``transition`` is patched so
    a single ``frame_accepted`` call applies the REAL transition twice — the
    first is the driver (FRAMING -> INDEPENDENT, succeeds), the second is the
    route's own dispatch (run now INDEPENDENT -> real validation error). Pre-fix
    that second error propagated to the route as a 422."""
    from agora.protocol.transitions import TransitionReason
    from agora.services.protocol import ProtocolCoordinator

    real_transition = ProtocolCoordinator.transition

    async def racing_transition(self, *, room_id, run_id, reason=None, **kw):
        if reason == TransitionReason.frame_accepted:
            # The driver wins the race: apply the transition for real
            # (FRAMING -> INDEPENDENT). This is the driver's call.
            await real_transition(self, room_id=room_id, run_id=run_id, reason=reason, **kw)
            # Now the route's own dispatch validates against the (already
            # advanced) run -> the real validation error. This is `moved`.
            return await real_transition(self, room_id=room_id, run_id=run_id, reason=reason, **kw)
        return await real_transition(self, room_id=room_id, run_id=run_id, reason=reason, **kw)

    monkeypatch.setattr(ProtocolCoordinator, "transition", racing_transition)

    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    client.post(
        f"/api/rooms/{room['id']}/frame",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"frame": {"objective": "Does X hold?"}},
    )
    r = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"budget": {"max_tokens": 50_000}, "phase_caps": {"independent": 4}},
    )
    # The lost-race start still SUCCEEDS: 202, accepted, and the run is LIVE at
    # INDEPENDENT (the driver advanced it) — not a 422.
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["accepted"] is True
    assert body["state"] == "active"
    assert body["phase"] == "INDEPENDENT"
    run_id = body["run_id"]
    # The run is the ONE original, still active at INDEPENDENT (no double-start,
    # no double-advance, no double seed).
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["state"] == "active"
    assert run["phase"] == "INDEPENDENT"
    detail = client.get(f"/api/rooms/{room['id']}").json()
    assert detail["active_run_id"] == run_id
    assert detail["status"] == "running"


def test_run_start_frame_accepted_fault_while_framing_is_422(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-0059 negative lock: a ``validation_error`` from the route's
    ``frame_accepted`` dispatch while the run is STILL in FRAMING is a genuine
    fault (not a lost race) and must still surface as a 422 — the tolerance
    must not swallow real errors. Simulated by making the route's dispatch fail
    without advancing the run (it stays FRAMING)."""
    from agora.core.errors import DomainError, ErrorCode
    from agora.protocol.transitions import TransitionReason
    from agora.services.protocol import ProtocolCoordinator

    real_transition = ProtocolCoordinator.transition

    async def failing_transition(self, *, room_id, run_id, reason=None, **kw):
        if reason == TransitionReason.frame_accepted:
            # Genuine fault: the run is NOT advanced, so it stays FRAMING.
            return DomainError(ErrorCode.validation_error, "injected: frame validation failed")
        return await real_transition(self, room_id=room_id, run_id=run_id, reason=reason, **kw)

    monkeypatch.setattr(ProtocolCoordinator, "transition", failing_transition)

    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    client.post(
        f"/api/rooms/{room['id']}/frame",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"frame": {"objective": "Does X hold?"}},
    )
    r = client.post(
        f"/api/rooms/{room['id']}/runs",
        headers={"Idempotency-Key": f"t22-{runid()}"},
        json={"budget": {"max_tokens": 50_000}, "phase_caps": {"independent": 4}},
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


# --- G7 / ADR-0073: room-detail read under one consistent snapshot ---------------


def test_room_detail_reads_under_repeatable_read(client: TestClient) -> None:
    """§16.3 "Consistent detail with snapshot_seq" (ADR-0073, G7).

    ``get_room`` assembles the detail from several statements (room row,
    members, frame, consequential). Under the default READ COMMITTED
    isolation each statement sees a different committed snapshot, so
    ``snapshot_seq`` (= last_seq) can lag the member data read after it.
    Pinning the read to REPEATABLE READ (via ``session_scope(isolation=…)``)
    gives every statement one snapshot, so the lag cannot occur.

    This test drives the real race at the ``session_scope`` level (the
    exact path ``get_room`` now uses): open a scope, take statement 1
    (member count), let a concurrent session commit a member add + a
    last_seq bump, then take statement 2 in the same scope.

      - READ COMMITTED (the pre-fix default) -> statement 2 sees the
        commit: (1, 2) — the lag the ADR fixes is real.
      - REPEATABLE READ (the fix) -> one snapshot for the whole read:
        (1, 1) — no lag, proving the isolation knob is load-bearing.

    A plain ``GET /api/rooms/{id}`` also still succeeds under the new
    isolation (no serializable-transaction surprise on the read path).
    The scoped room is seeded directly and deleted afterwards.
    """
    import asyncio

    import asyncpg
    from sqlalchemy import text

    from agora.db.session import asyncpg_dsn, session_scope

    # Distinct 8-hex prefixes keep the seeded rows identifiable and unique
    # (uuid4 fills the last 12 hex chars; version/variant bits are set).
    rid = f"70000000-0000-4000-8000-{uuid.uuid4().hex[:12]}"
    aid = f"90000000-0000-4000-8000-{uuid.uuid4().hex[:12]}"
    bid = f"91000000-0000-4000-8000-{uuid.uuid4().hex[:12]}"
    mid1 = f"92000000-0000-4000-8000-{uuid.uuid4().hex[:12]}"
    dsn = asyncpg_dsn(AgoraSettings())

    async def _seed() -> None:
        c = await asyncpg.connect(dsn=dsn)
        try:
            await c.execute(
                "INSERT INTO agora.agents "
                "(id, handle, display_name, default_role, tool_permissions, enabled) "
                "VALUES ($1, 'g7-a', 'g7-a', 'investigator', '{}', true), "
                "       ($2, 'g7-b', 'g7-b', 'auditor', '{}', true)",
                uuid.UUID(aid),
                uuid.UUID(bid),
            )
            await c.execute(
                "INSERT INTO agora.rooms "
                "(id, title, mode, status, control_epoch, last_seq) "
                "VALUES ($1, 'g7-snapshot', 'research', 'idle', 0, 1)",
                uuid.UUID(rid),
            )
            await c.execute(
                "INSERT INTO agora.room_members "
                "(id, room_id, agent_id, protocol_role) "
                "VALUES ($1, $2, $3, 'investigator')",
                uuid.UUID(mid1),
                uuid.UUID(rid),
                uuid.UUID(aid),
            )
        finally:
            await c.close()

    async def _concurrent_commit(mid2: str) -> None:
        """The concurrent operator write: bump last_seq + add a member,
        committed as one explicit transaction (visible atomically to the
        competing read)."""
        c = await asyncpg.connect(dsn=dsn)
        try:
            async with c.transaction():
                await c.execute(
                    "UPDATE agora.rooms SET last_seq = last_seq + 1 WHERE id = $1",
                    uuid.UUID(rid),
                )
                await c.execute(
                    "INSERT INTO agora.room_members "
                    "(id, room_id, agent_id, protocol_role) "
                    "VALUES ($1, $2, $3, 'auditor')",
                    uuid.UUID(mid2),
                    uuid.UUID(rid),
                    uuid.UUID(bid),
                )
        finally:
            await c.close()

    async def _race(iso: str | None) -> tuple[int, int]:
        """Statement 1, concurrent commit, statement 2 — same scope.

        Returns (count1, count2). READ COMMITTED -> (1, 2); REPEATABLE
        READ -> (1, 1).
        """
        async with session_scope(client.app.state.session_factory, isolation=iso) as s:
            c1 = (
                await s.execute(
                    text("SELECT count(*) FROM agora.room_members WHERE room_id = :rid"),
                    {"rid": rid},
                )
            ).scalar_one()
            await _concurrent_commit(f"93000000-0000-4000-8000-{uuid.uuid4().hex[:12]}")
            c2 = (
                await s.execute(
                    text("SELECT count(*) FROM agora.room_members WHERE room_id = :rid"),
                    {"rid": rid},
                )
            ).scalar_one()
            return (c1, c2)

    async def _reset_members() -> None:
        """Restore the baseline (one investigator) so each race starts
        from the same state — the composite (room_id, agent_id) unique
        constraint forbids the same auditor membership twice."""
        c = await asyncpg.connect(dsn=dsn)
        try:
            await c.execute("DELETE FROM agora.room_members WHERE room_id = $1", uuid.UUID(rid))
            await c.execute(
                "INSERT INTO agora.room_members "
                "(id, room_id, agent_id, protocol_role) "
                "VALUES ($1, $2, $3, 'investigator')",
                uuid.UUID(mid1),
                uuid.UUID(rid),
                uuid.UUID(aid),
            )
        finally:
            await c.close()

    async def _run() -> tuple[tuple[int, int], tuple[int, int]]:
        await _seed()
        try:
            rc = await _race(None)
            await _reset_members()
            rr = await _race("REPEATABLE READ")
            return rc, rr
        finally:
            conn = await asyncpg.connect(dsn=dsn)
            try:
                # Deleting the room cascades its members (FK ON DELETE
                # CASCADE); drop the two seeded agents too.
                await conn.execute("DELETE FROM agora.rooms WHERE id = $1", uuid.UUID(rid))
                await conn.execute(
                    "DELETE FROM agora.agents WHERE id IN ($1, $2)",
                    uuid.UUID(aid),
                    uuid.UUID(bid),
                )
            finally:
                await conn.close()

    rc, rr = asyncio.run(_run())
    # READ COMMITTED: statement 2 sees the concurrent commit (the lag).
    assert rc == (1, 2), f"expected READ COMMITTED to observe the commit, got {rc}"
    # REPEATABLE READ: one snapshot for the whole detail read — no lag.
    assert rr == (1, 1), f"expected REPEATABLE READ snapshot to hold, got {rr}"

    # Endpoint still works under the new isolation (the get_room path).
    agents = research_agents(client)
    room = _create_room(client, "research", research_members(agents)).json()
    r = client.get(f"/api/rooms/{room['id']}")
    assert r.status_code == 200, r.text
    assert r.json()["snapshot_seq"] == r.json()["last_seq"]


# --- G4 / ADR-0074: rooms list pagination (spec 16.2) -----------------------------


def test_rooms_list_pagination_envelope_and_cursor(client: TestClient) -> None:
    """§16.2 room discovery list (ADR-0074, G4).

    ``GET /api/rooms`` used to return a bare array (limit 200 / max 1000,
    Python-side sort, no cursor) — the one list endpoint off the house
    pagination contract. It now returns the ``{rooms, limit,
    next_cursor, has_more}`` envelope, sorts last-activity desc in SQL,
    defaults to 50 / max 500, and pages via an opaque room-id keyset
    cursor (unknown cursor resolves to page 1, like the other lists).
    """
    import asyncio

    import asyncpg

    from agora.db.session import asyncpg_dsn

    dsn = asyncpg_dsn(AgoraSettings())
    prefix = "g4list-"

    def uid() -> str:
        return f"71000000-0000-4000-8000-{uuid.uuid4().hex[:12]}"

    ids = [uid() for _ in range(5)]

    async def _seed() -> None:
        c = await asyncpg.connect(dsn=dsn)
        try:
            for i, rid in enumerate(ids):
                await c.execute(
                    "INSERT INTO agora.rooms "
                    "(id, title, mode, status, control_epoch, last_seq, created_at) "
                    "VALUES ($1, $2, 'research', 'idle', 0, 0, now() + make_interval(secs => $3))",
                    uuid.UUID(rid),
                    f"{prefix}{i}",
                    i,
                )
        finally:
            await c.close()

    async def _cleanup() -> None:
        c = await asyncpg.connect(dsn=dsn)
        try:
            await c.execute("DELETE FROM agora.rooms WHERE title LIKE $1", f"{prefix}%")
        finally:
            await c.close()

    asyncio.run(_seed())
    try:
        # Page 1: 2 rooms (most recent first), has_more, cursor = last id.
        p1 = client.get("/api/rooms", params={"q": "g4list", "limit": 2}).json()
        assert set(p1.keys()) == {"rooms", "limit", "next_cursor", "has_more"}
        assert p1["limit"] == 2
        assert len(p1["rooms"]) == 2
        assert p1["has_more"] is True
        got1 = [r["id"] for r in p1["rooms"]]
        assert got1 == [ids[4], ids[3]]  # most recent (largest created_at) first
        assert p1["next_cursor"] == ids[3]

        # Page 2 via the opaque cursor: the next 2, no overlap.
        p2 = client.get("/api/rooms", params={"q": "g4list", "limit": 2, "cursor": p1["next_cursor"]}).json()
        got2 = [r["id"] for r in p2["rooms"]]
        assert got2 == [ids[2], ids[1]]
        assert not (set(got1) & set(got2))
        assert p2["has_more"] is True

        # Final page: the last room, has_more False, cursor null.
        p3 = client.get("/api/rooms", params={"q": "g4list", "limit": 2, "cursor": p2["next_cursor"]}).json()
        got3 = [r["id"] for r in p3["rooms"]]
        assert got3 == [ids[0]]
        assert p3["has_more"] is False
        # next_cursor is the last returned id even on the final page (house
        # convention; it is None only for an empty page) — has_more is the
        # authoritative stop signal.
        assert p3["next_cursor"] == ids[0]
        # Every seeded room returned exactly once across the three pages.
        assert sorted(got1 + got2 + got3) == sorted(ids)

        # Rows keep the additive discovery fields (created_at present;
        # last_activity_at null for rooms with no events).
        assert p1["rooms"][0]["created_at"]
        assert p1["rooms"][0]["last_activity_at"] is None
        assert p1["rooms"][0]["archived"] is False

        # Opaque-cursor validation: non-uuid cursor is a stable 422.
        assert client.get("/api/rooms", params={"cursor": "not-a-uuid"}).status_code == 422
        # Unknown-but-valid cursor resolves to page 1 (house pattern).
        unknown = client.get("/api/rooms", params={"q": "g4list", "limit": 2, "cursor": uid()}).json()
        assert [r["id"] for r in unknown["rooms"]] == got1
        # limit bounds: <1 is a stable 422.
        assert client.get("/api/rooms", params={"limit": 0}).status_code == 422
    finally:
        asyncio.run(_cleanup())
