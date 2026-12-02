"""T9.2 / ADR-0037 (P9.2) acceptance: multiple profile families per run.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Acceptance exercised (ADR-0037):
  - a per-run ``profile_overrides`` entry pins a member to a profile version
    OTHER than the agent's current one; non-overridden members fall back to
    ``agent.current_profile_version`` (regression). The frozen value is carried
    in both the ``run_members`` row and ``run.config_snapshot`` (§6.2).
  - a run whose members are bound to distinct families / versions freezes
    each correctly (the mixed-family acceptance).
  - an override keyed on a non-member handle -> 422 ``validation_error``, no run.
  - an override referencing a non-existent profile version -> 422
    ``validation_error``, no run.
  - a repeat run start is rejected by the room-state precondition (409
    ``room_not_in_state``): run start is guarded by the room lock, not by a
    command-receipt replay (the override map is still part of the request hash).
  - the §21.5 capability gate is PER MEMBER: it consults the frozen
    ``profile_version_id`` of that member, so an overridden member is gated on
    the family it was bound to (family A has a usable report -> admitted;
    family B has none -> that member is blocked, the run still starts).
"""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
from fastapi.testclient import TestClient

from agora.main import create_app
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

TOKEN = "op-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4d6g8h0j2"
HOST = "127.0.0.1:8400"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")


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
    )  # type: ignore[arg-type]


def _live_settings() -> AgoraSettings:
    """Non-fake settings: the §21.5 gate does a real capability lookup. The
    model endpoint stays loopback so the SEC-4 check passes (test-only)."""
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=False,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


# --- setup helpers --------------------------------------------------------------


def _profile(client: TestClient, name: str) -> tuple[str, str]:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"t92p-{runid()}"},
        json={
            "name": name,
            "endpoint": "http://127.0.0.1:8090/v1",
            "model_id": "qwen3.8-27b-code",
            "temperature": 0.4,
            "top_p": 1.0,
            "input_limit": 131072,
            "output_limit": 8192,
            "output_mode": "chat",
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    return body["id"], body["current_version_id"]


def _agent(client: TestClient, role: str, handle: str, pv: str) -> dict:
    r = client.post(
        "/api/agents",
        headers={"Idempotency-Key": f"t92a-{runid()}"},
        json={
            "handle": handle,
            "display_name": "T9.2 Agent",
            "default_role": role,
            "profile_version_id": pv,
            "instructions": "You are a research agent.",
            "tool_permissions": {"read": True, "search": True},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _room(client: TestClient, members: list[tuple[dict, str]]) -> str:
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"t92r-{runid()}"},
        json={
            "title": f"room-{runid()}",
            "topic": "t92",
            "mode": "research",
            "members": [{"agent_id": a["id"], "role": role} for a, role in members],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _frame(client: TestClient, room_id: str) -> None:
    r = client.post(
        f"/api/rooms/{room_id}/frame",
        headers={"Idempotency-Key": f"t92f-{runid()}"},
        json={"frame": {"objective": f"objective-{runid()}", "scope": "primary"}},
    )
    assert r.status_code == 201, r.text


def _start(client: TestClient, room_id: str, overrides: dict[str, str] | None = None):
    body: dict = {"budget": {"max_tokens": 50_000}, "phase_caps": {}}
    if overrides is not None:
        body["profile_overrides"] = overrides
    return client.post(
        f"/api/rooms/{room_id}/runs",
        headers={"Idempotency-Key": f"t92run-{runid()}"},
        json=body,
    )


def _run_frozen(client: TestClient, run_id: str) -> tuple[dict, dict[str, str]]:
    """Return (config_snapshot, {handle: frozen profile_version_id})."""
    r = client.get(f"/api/runs/{run_id}")
    assert r.status_code == 200, r.text
    body = r.json()
    frozen = {m["handle"]: m["profile_version_id"] for m in body["members"]}
    return body["config_snapshot"], frozen


def _detail(client: TestClient, room_id: str) -> dict:
    r = client.get(f"/api/rooms/{room_id}")
    assert r.status_code == 200, r.text
    return r.json()


def _research_trio(client: TestClient, pv: str, rid: str) -> tuple[str, str, str, str]:
    """Create a research room (1 inv + 1 aud + 1 syn, all bound to ``pv``),
    framed. Returns (room_id, inv_handle, aud_handle, syn_handle)."""
    inv = _agent(client, "investigator", f"inv-{rid}", pv)
    aud = _agent(client, "auditor", f"aud-{rid}", pv)
    syn = _agent(client, "synthesizer", f"syn-{rid}", pv)
    room = _room(client, [(inv, "investigator"), (aud, "auditor"), (syn, "synthesizer")])
    _frame(client, room)
    return room, f"inv-{rid}", f"aud-{rid}", f"syn-{rid}"


# --- acceptance ------------------------------------------------------------------


def test_override_pins_member_and_others_fall_back(client: TestClient) -> None:
    _, pv_a = _profile(client, f"profA-{runid()}")
    _, pv_b = _profile(client, f"profB-{runid()}")
    rid = runid()
    room, inv_h, aud_h, syn_h = _research_trio(client, pv_a, rid)
    # Bind ONLY the synthesizer to family B; the other two fall back to A.
    r = _start(client, room, overrides={syn_h: pv_b})
    assert r.status_code == 202, r.text
    snapshot, frozen = _run_frozen(client, r.json()["run_id"])
    # The override wins over the agent's current version for that member...
    assert frozen[syn_h] == pv_b
    # ...and non-overridden members fall back to the agent's current (regression).
    assert frozen[inv_h] == pv_a
    assert frozen[aud_h] == pv_a
    # The frozen per-member family is recorded in the config snapshot (§6.2).
    snap = {m["handle"]: m["profile_version_id"] for m in snapshot["members"]}
    assert snap[syn_h] == pv_b
    assert snap[inv_h] == pv_a
    # Mixed-family: the run spans two distinct model profiles.
    assert {frozen[inv_h], frozen[syn_h]} == {pv_a, pv_b}


def test_two_overrides_to_distinct_versions_freeze_correctly(client: TestClient) -> None:
    pid_a, pv_a = _profile(client, f"profA2-{runid()}")
    _, pv_b = _profile(client, f"profB2-{runid()}")
    # A second (non-current) immutable version of family A, via PATCH.
    cur = client.get(f"/api/model-profiles/{pid_a}").json()["current_version"]
    p = client.patch(
        f"/api/model-profiles/{pid_a}",
        headers={"Idempotency-Key": f"t92pv-{runid()}"},
        json={"expected_version": cur, "temperature": 0.9},
    )
    assert p.status_code == 200, p.text
    pv_a2 = client.get(f"/api/model-profiles/{pid_a}").json()["current_version_id"]
    assert pv_a2 != pv_a, "PATCH must create a new profile version"

    rid = runid()
    room, inv_h, aud_h, syn_h = _research_trio(client, pv_a, rid)
    # Pin investigator -> family B, synthesizer -> family A's newer version;
    # auditor falls back to family A's current. Three distinct frozen versions.
    r = _start(client, room, overrides={inv_h: pv_b, syn_h: pv_a2})
    assert r.status_code == 202, r.text
    _, frozen = _run_frozen(client, r.json()["run_id"])
    assert frozen[inv_h] == pv_b
    assert frozen[aud_h] == pv_a
    assert frozen[syn_h] == pv_a2
    assert len({frozen[inv_h], frozen[aud_h], frozen[syn_h]}) == 3


def test_unknown_handle_rejected_no_run(client: TestClient) -> None:
    _, pv = _profile(client, f"profU-{runid()}")
    rid = runid()
    room, _inv, _aud, _syn = _research_trio(client, pv, rid)
    r = _start(client, room, overrides={"no-such-handle": pv})
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"
    assert "no-such-handle" in r.json()["details"]["unknown_handles"]
    d = _detail(client, room)
    assert d["status"] == "idle"
    assert d["active_run_id"] is None


def test_unknown_profile_version_rejected_no_run(client: TestClient) -> None:
    rid = runid()
    _, pv = _profile(client, f"profV-{runid()}")
    room, inv_h, _aud, _syn = _research_trio(client, pv, rid)
    ghost = "00000000-0000-0000-0000-000000000000"
    r = _start(client, room, overrides={inv_h: ghost})
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"
    assert ghost in r.json()["details"]["missing_profile_version_ids"]
    d = _detail(client, room)
    assert d["status"] == "idle"
    assert d["active_run_id"] is None


def test_repeat_start_rejected_by_room_state(client: TestClient) -> None:
    _, pv = _profile(client, f"profR-{runid()}")
    rid = runid()
    room, _inv, _aud, _syn = _research_trio(client, pv, rid)
    r1 = _start(client, room)
    assert r1.status_code == 202, r1.text
    first_run = r1.json()["run_id"]
    # A repeat start (any key / any override set): the room is running, so the
    # room-state precondition rejects it (409). Run start is guarded by the room
    # lock, not by a command-receipt replay.
    r2 = _start(client, room)
    assert r2.status_code == 409, r2.text
    assert r2.json()["code"] == "room_not_in_state"
    assert _detail(client, room)["active_run_id"] == first_run


def test_per_member_capability_gate_uses_frozen_family(client: TestClient) -> None:
    from agora.db.models import CapabilityReport
    from agora.db.session import session_scope
    from agora.runtime import workflow

    _, pv_a = _profile(client, f"profG-{runid()}")
    _, pv_b = _profile(client, f"profG2-{runid()}")
    rid = runid()
    room, inv_h, _aud_h, syn_h = _research_trio(client, pv_a, rid)
    # Override the synthesizer to family B; the investigator stays on family A.
    r = _start(client, room, overrides={syn_h: pv_b})
    assert r.status_code == 202, r.text
    _, frozen = _run_frozen(client, r.json()["run_id"])
    assert frozen[inv_h] == pv_a
    assert frozen[syn_h] == pv_b

    # The §21.5 gate is PER MEMBER: it reads THAT member's frozen
    # profile_version_id. Family A gets a usable report; family B has none.
    factory = client.app.state.session_factory
    settings = _live_settings()

    async def _gate() -> tuple[bool, bool]:
        prev = workflow._config.get("settings")
        workflow._config["settings"] = settings
        try:
            async with session_scope(factory) as session:
                session.add(
                    CapabilityReport(
                        profile_version_id=pv_a,
                        server_fingerprint="srv" + rid,
                        runtime_fingerprint="rt" + rid,
                        suite_version="t92",
                        test_results={"ok": True},
                        selected_mode="json_schema",
                        usable=True,
                    )
                )
                await session.flush()
                a_ok = await workflow._profile_capability_ok(session, frozen[inv_h])
                b_ok = await workflow._profile_capability_ok(session, frozen[syn_h])
                await session.commit()
        finally:
            if prev is None:
                workflow._config.pop("settings", None)
            else:
                workflow._config["settings"] = prev
        return a_ok, b_ok

    a_ok, b_ok = asyncio.run(_gate())
    assert a_ok is True, "family A has a usable report -> its member is admitted"
    assert b_ok is False, "family B has no report -> the OVERRIDDEN member is blocked (per-member gate)"
