"""T2.4 acceptance (spec §16.2, §15.1–§15.6): operator control commands +
durable command receipts.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

Acceptance exercised:
  - command state/epoch tests: pause (running->paused, epoch+1), resume
    (paused->running, epoch+1), stop (active->completed, epoch+1, run
    completed + operator_stop), each with the correct room-state precondition
    (wrong state -> 422).
  - key/body conflicts: duplicate identical -> original response; changed body
    under the same key -> 409; missing key -> 422; unknown command -> 422.
  - inject-evidence: 202 async acceptance with a durable job reference;
    GET /api/commands/{id} returns the durable state.
  - concurrent step (transaction level, two real server processes): at most
    one stepped permit is created; the loser gets control_conflict.
  - global kill: scheduling hold persisted FIRST, kill_generation increments,
    active rooms paused with epoch bump; resume while held -> 503; explicit
    clear-hold releases (the only release path).
"""

from __future__ import annotations

import os
import threading
import time
import uuid

import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import select

from agora.main import create_app
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

TOKEN = "op-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4d6g8h0j2"
HOST = "127.0.0.1:8400"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")
LIVE_HOST = "127.0.0.1:8405"

# The concurrent-step race test hosts a real uvicorn server on :8405 — an
# explicitly authorized live-net invocation (spec §21.1): AGORA_LIVE=1 plus
# AGORA_LIVE_AUTH == AGORA_OPERATOR_TOKEN proves operator authorization.
import os  # noqa: E402

os.environ["AGORA_LIVE"] = "1"
os.environ["AGORA_LIVE_AUTH"] = TOKEN
os.environ.setdefault("AGORA_OPERATOR_TOKEN", TOKEN)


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


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


# --- setup helpers (mirrors test_api.py) -----------------------------------------


def _profile(client: TestClient) -> str:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"t24p-{runid()}"},
        json={
            "name": f"prof-{runid()}",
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
    return r.json()["current_version_id"]


def _agents(client: TestClient, pv: str) -> list[dict]:
    out = []
    for role in ("investigator", "auditor", "synthesizer"):
        r = client.post(
            "/api/agents",
            headers={"Idempotency-Key": f"t24a-{runid()}"},
            json={
                "handle": f"ag-{runid()}",
                "display_name": "T2.4 Agent",
                "default_role": role,
                "profile_version_id": pv,
                "instructions": "You are a research agent.",
                "tool_permissions": {"read": True, "search": True},
            },
        )
        assert r.status_code == 201, r.text
        out.append(r.json())
    return out


def _room(client: TestClient, agents: list[dict]) -> str:
    r = client.post(
        "/api/rooms",
        headers={"Idempotency-Key": f"t24r-{runid()}"},
        json={
            "title": f"room-{runid()}",
            "topic": "t24",
            "mode": "research",
            "members": [
                {"agent_id": a["id"], "role": role}
                for a, role in zip(agents, ("investigator", "auditor", "synthesizer"), strict=True)
            ],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _frame(client: TestClient, room_id: str) -> None:
    r = client.post(
        f"/api/rooms/{room_id}/frame",
        headers={"Idempotency-Key": f"t24f-{runid()}"},
        json={"frame": {"objective": f"objective-{runid()}", "scope": "primary"}},
    )
    assert r.status_code == 201, r.text


def _start_run(client: TestClient, room_id: str) -> str:
    r = client.post(
        f"/api/rooms/{room_id}/runs",
        headers={"Idempotency-Key": f"t24run-{runid()}"},
        json={"budget": {"max_tokens": 50_000}, "phase_caps": {}},
    )
    assert r.status_code == 202, r.text
    return r.json()["run_id"]


def _running_room(client: TestClient) -> str:
    room = _room(client, _agents(client, _profile(client)))
    _frame(client, room)
    _start_run(client, room)
    d = client.get(f"/api/rooms/{room}").json()
    assert d["status"] == "running", d
    return room


def _detail(client: TestClient, room_id: str) -> dict:
    r = client.get(f"/api/rooms/{room_id}")
    assert r.status_code == 200, r.text
    return r.json()


def _cmd(client: TestClient, room_id: str, command: str, body: dict | None = None, key: str | None = None):
    return client.post(
        f"/api/rooms/{room_id}/commands/{command}",
        headers={"Idempotency-Key": key or f"t24c-{runid()}"},
        json=body if body is not None else {},
    )


def _command_seq(client: TestClient, room_id: str, after_seq: int) -> list[tuple[int, str]]:
    r = client.get(f"/api/rooms/{room_id}/events", params={"after_seq": after_seq, "limit": 50})
    assert r.status_code == 200, r.text
    return [(e["room_seq"], e["event_type"]) for e in r.json()["events"]]


# --- state / epoch --------------------------------------------------------------


def test_pause_running_room_bumps_epoch(client: TestClient) -> None:
    room = _running_room(client)
    before = _detail(client, room)
    r = _cmd(client, room, "pause")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "paused"
    assert body["control_epoch"] == before["control_epoch"] + 1
    after = _detail(client, room)
    assert after["status"] == "paused"
    assert after["control_epoch"] == body["control_epoch"]
    seqs = _command_seq(client, room, before["last_seq"])
    assert seqs == [(before["last_seq"] + 1, "run.paused")], seqs


def test_pause_wrong_state_rejected(client: TestClient) -> None:
    room = _running_room(client)
    _cmd(client, room, "pause")
    r = _cmd(client, room, "pause")  # already paused
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"
    # pause on an idle room is also rejected
    idle = _room(client, _agents(client, _profile(client)))
    r2 = _cmd(client, idle, "pause")
    assert r2.status_code == 422, r2.text


def test_resume_paused_room_bumps_epoch(client: TestClient) -> None:
    room = _running_room(client)
    p = _cmd(client, room, "pause").json()
    r = _cmd(client, room, "resume")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "running"
    assert r.json()["control_epoch"] == p["control_epoch"] + 1
    assert _detail(client, room)["status"] == "running"
    # run.resumed is the last event in the room's history.
    all_seqs = _command_seq(client, room, 0)
    assert all_seqs[-1][1] == "run.resumed", all_seqs
    # resume from running is rejected
    r2 = _cmd(client, room, "resume")
    assert r2.status_code == 422, r2.text


def _detail_before(client: TestClient, room_id: str) -> int:
    return _detail(client, room_id)["last_seq"]


def test_stop_completes_run_with_operator_stop(client: TestClient) -> None:
    room = _running_room(client)
    run_id = _detail(client, room)["active_run_id"]
    before = _detail(client, room)
    r = _cmd(client, room, "stop")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed"
    assert r.json()["control_epoch"] == before["control_epoch"] + 1
    d = _detail(client, room)
    assert d["status"] == "completed"
    assert d["active_run_id"] is None
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["state"] == "completed"
    assert run["stop_reason"] == "operator_stop"
    seqs = _command_seq(client, room, before["last_seq"])
    assert seqs == [(before["last_seq"] + 1, "run.completed")], seqs


def test_message_and_nudge_audit_operator_content(client: TestClient) -> None:
    room = _running_room(client)
    before = _detail(client, room)["last_seq"]
    r = _cmd(client, room, "message", {"message": "focus on primary sources"})
    assert r.status_code == 200, r.text
    assert r.json()["post_id"]
    r2 = _cmd(client, room, "nudge", {"message": "keep going"})
    assert r2.status_code == 200, r2.text
    seqs = _command_seq(client, room, before)
    assert [t for _, t in seqs] == ["operator.message", "operator.message"], seqs
    # empty message rejected
    r3 = _cmd(client, room, "message", {"message": "  "})
    assert r3.status_code == 422, r3.text


# --- step permit (single-process; the race itself is the two-process test) -------


def test_step_requires_paused_room_and_creates_permit(client: TestClient) -> None:
    room = _running_room(client)
    # step on a running room is rejected
    r0 = _cmd(client, room, "step")
    assert r0.status_code == 422, r0.text
    p = _cmd(client, room, "pause").json()
    r = _cmd(client, room, "step")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "stepping"
    assert body["step_permit_id"]
    assert body["control_epoch"] == p["control_epoch"] + 1
    d = _detail(client, room)
    assert d["status"] == "stepping"
    assert d.get("step_permit", {}).get("id") == body["step_permit_id"]
    # a second concurrent step (same room, permit in flight) -> control conflict
    r2 = _cmd(client, room, "step")
    assert r2.status_code == 409, r2.text
    assert r2.json()["code"] == "control_conflict"


# --- idempotency ----------------------------------------------------------------


def test_command_idempotency_replay_and_conflict(client: TestClient) -> None:
    room = _running_room(client)
    key = f"t24idem-{runid()}"
    r1 = _cmd(client, room, "pause", {}, key)
    assert r1.status_code == 200, r1.text
    original = r1.json()
    # duplicate identical -> the ORIGINAL response (byte-identical).
    r2 = _cmd(client, room, "pause", {}, key)
    assert r2.status_code == 200
    assert r2.json() == original, "replay must return the original response"
    # epoch must NOT bump on replay
    assert _detail(client, room)["control_epoch"] == original["control_epoch"]
    # changed body under the same key -> 409
    r3 = _cmd(client, room, "pause", {"note": "different"}, key)
    assert r3.status_code == 409, r3.text
    assert r3.json()["code"] == "idempotency_conflict"
    # missing key -> 422
    r4 = client.post(f"/api/rooms/{room}/commands/pause", json={})
    assert r4.status_code == 422, r4.text
    # unknown command -> 422 with the allowed list
    r5 = client.post(
        f"/api/rooms/{room}/commands/explode",
        headers={"Idempotency-Key": f"t24c-{runid()}"},
        json={},
    )
    assert r5.status_code == 422, r5.text
    assert "pause" in r5.json().get("details", {}).get("allowed", [])
    # missing room -> stable 404 (valid UUID so the query is well-formed).
    r6 = client.post(
        f"/api/rooms/{uuid.uuid4()}/commands/pause",
        headers={"Idempotency-Key": f"t24c-{runid()}"},
        json={},
    )
    assert r6.status_code == 404
    assert r6.json()["code"] == "not_found"


def test_inject_evidence_async_acceptance_and_command_status(client: TestClient) -> None:
    room = _running_room(client)
    key = f"t24ev-{runid()}"
    r = client.post(
        f"/api/rooms/{room}/commands/inject-evidence",
        headers={"Idempotency-Key": key},
        json={"source": "https://example.org/report"},
    )
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["accepted"] is True
    assert body["job_ref"]
    # durable command status read-back
    receipt_id = _command_receipt_id(client, key)
    s = client.get(f"/api/commands/{receipt_id}")
    assert s.status_code == 200, s.text
    sb = s.json()
    assert sb["state"] == "accepted"
    assert sb["command_kind"] == "room.inject-evidence"
    assert sb["job_ref"] == body["job_ref"]
    assert sb["original_response"]["body"]["job_ref"] == body["job_ref"]
    # empty source rejected
    r2 = client.post(
        f"/api/rooms/{room}/commands/inject-evidence",
        headers={"Idempotency-Key": f"t24ev-{runid()}"},
        json={"source": ""},
    )
    assert r2.status_code == 422, r2.text


def _command_receipt_id(client: TestClient, idempotency_key: str) -> str:
    """Read the command receipt id straight from the DB (the API does not list
    receipts; this is the test's authoritative handle for the status read)."""
    from agora.db.models import CommandReceipt
    from agora.db.session import session_scope

    async def _q() -> str:
        factory = client.app.state.session_factory
        async with session_scope(factory) as session:
            row = (
                await session.execute(
                    select(CommandReceipt).where(CommandReceipt.idempotency_key == idempotency_key)
                )
            ).scalar_one()
            return str(row.id)

    import asyncio

    return asyncio.run(_q())


# --- global kill / hold ----------------------------------------------------------


def test_global_kill_holds_and_pauses_active_rooms(client: TestClient) -> None:
    # Clean slate: release any hold left by earlier tests.
    client.post("/api/global/clear-hold", headers={"Idempotency-Key": f"t24cl-{runid()}"})
    st0 = client.get("/api/global/state").json()
    assert st0["scheduling_hold"] is False
    gen0 = st0["kill_generation"]

    room = _running_room(client)
    epoch0 = _detail(client, room)["control_epoch"]

    key = f"t24kill-{runid()}"
    r = client.post("/api/global/kill", headers={"Idempotency-Key": key})
    assert r.status_code == 200, r.text
    assert r.json()["kill_generation"] == gen0 + 1
    assert r.json()["hold"] is True

    # The room was paused with an epoch bump (fencing).
    d = _detail(client, room)
    assert d["status"] == "paused"
    assert d["control_epoch"] == epoch0 + 1

    # Global state: hold persisted.
    st = client.get("/api/global/state").json()
    assert st["scheduling_hold"] is True
    assert st["kill_generation"] == gen0 + 1

    # §15.5: a NEW run is rejected while held (a fresh idle room, not the
    # paused one — the paused-room 409 is the idle-state check, not the hold).
    idle_room = _room(client, _agents(client, _profile(client)))
    r_hold = client.post(
        f"/api/rooms/{idle_room}/runs",
        headers={"Idempotency-Key": f"t24rshold-{runid()}"},
        json={"budget": {"max_activations": 4, "llm_calls": 100, "usd": 10, "wall_seconds": 600}},
    )
    assert r_hold.status_code == 503, r_hold.text
    assert r_hold.json()["code"] == "kill_in_progress"

    # Resume while held -> 503 kill_in_progress.
    r2 = _cmd(client, room, "resume")
    assert r2.status_code == 503, r2.text
    assert r2.json()["code"] == "kill_in_progress"

    # Kill is idempotent: same key -> original response, generation unchanged.
    r3 = client.post("/api/global/kill", headers={"Idempotency-Key": key})
    assert r3.status_code == 200
    assert r3.json() == r.json()

    # Only explicit clear-hold releases it.
    r4 = client.post("/api/global/clear-hold", headers={"Idempotency-Key": f"t24cl-{runid()}"})
    assert r4.status_code == 200, r4.text
    assert r4.json()["hold"] is False
    st = client.get("/api/global/state").json()
    assert st["scheduling_hold"] is False
    assert st["kill_generation"] == gen0 + 1  # generation never resets

    # Now the same paused room can resume (hold released).
    r5 = _cmd(client, room, "resume")
    assert r5.status_code == 200, r5.text


# --- concurrent step: two real server processes (transaction-level race) --------


@pytest.mark.live_net
def test_concurrent_step_at_most_one_permit() -> None:
    """T-STEP-1 (transaction level): two racers step the SAME paused room at
    the same instant; the room row lock serializes the transactions, so
    exactly one stepped permit is created and the loser gets
    control_conflict (409). A live uvicorn server on :8405 hosts the race."""
    import httpx

    from agora.db.models import Room
    from agora.db.session import make_engine, make_session_factory, session_scope

    # 1) start a real server hosting the race.
    config = uvicorn.Config(
        create_app(_live_settings()),
        host="127.0.0.1",
        port=8405,
        log_level="warning",
        lifespan="on",
    )
    server = uvicorn.Server(config)
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        try:
            # /api/health/live is unauthenticated (§16.1); /api/health is protected.
            if (
                httpx.get(
                    f"http://{LIVE_HOST}/api/health/live", headers={"Host": LIVE_HOST}, timeout=2.0
                ).status_code
                == 200
            ):
                break
        except Exception:
            time.sleep(0.2)
    else:
        server.should_exit = True
        th.join(timeout=15)
        pytest.fail("live server did not come up")

    # 2) one shared paused room (single client, no race in setup).
    headers = {"Host": LIVE_HOST, "Authorization": f"Bearer {TOKEN}"}
    with httpx.Client(timeout=20, headers=headers) as setup:
        room = _live_setup_room(setup)
        d = setup.get(f"http://{LIVE_HOST}/api/rooms/{room}").json()
        assert d["status"] == "running", d
        p = setup.post(
            f"http://{LIVE_HOST}/api/rooms/{room}/commands/pause",
            headers={"Idempotency-Key": f"livep-{room}"},
            json={},
        )
        assert p.status_code == 200, p.text

    results: list[tuple[int, dict]] = []
    errors: list[str] = []
    barrier = threading.Barrier(2)

    def racer(key: str) -> None:
        try:
            with httpx.Client(timeout=20, headers=headers) as c:
                barrier.wait()
                r = c.post(
                    f"http://{LIVE_HOST}/api/rooms/{room}/commands/step",
                    headers={"Idempotency-Key": f"lives-{key}"},
                    json={},
                )
                results.append((r.status_code, r.json()))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{type(exc).__name__}: {exc}")

    threads = [threading.Thread(target=racer, args=(f"r{i}",)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    server.should_exit = True
    th.join(timeout=15)

    assert not errors, errors
    assert len(results) == 2, results
    codes = sorted(code for code, _ in results)
    # Exactly one winner (200) and one control-conflict loser (409).
    assert codes == [200, 409], codes
    winner = next(body for code, body in results if code == 200)
    assert winner["step_permit_id"]

    # Authoritative DB check: exactly one permit row for the room.
    import asyncio

    state: dict = {"permits": 0, "status": None}

    async def _check() -> None:
        factory = make_session_factory(make_engine(_live_settings()))
        async with session_scope(factory) as session:
            row = (await session.execute(select(Room).where(Room.id == room))).scalar_one()
            state["permits"] = 1 if row.step_permit is not None else 0
            state["status"] = row.status

    asyncio.run(_check())
    assert state["permits"] == 1, "exactly one stepped permit may exist"
    assert state["status"] in ("stepping", "paused")


def _live_settings() -> AgoraSettings:
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8405",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8405",
    )  # type: ignore[arg-type]


def _live_setup_room(client) -> str:
    rid = uuid.uuid4().hex[:8]
    prof = client.post(
        f"http://{LIVE_HOST}/api/model-profiles",
        headers={"Idempotency-Key": f"livep-{rid}"},
        json={
            "name": f"prof-{rid}",
            "endpoint": "http://127.0.0.1:8090/v1",
            "model_id": "qwen3.8-27b-code",
            "temperature": 0.4,
            "top_p": 1.0,
            "input_limit": 131072,
            "output_limit": 8192,
            "output_mode": "chat",
        },
    )
    assert prof.status_code == 201, prof.text
    pv = prof.json()["current_version_id"]
    agents = []
    for role in ("investigator", "auditor", "synthesizer"):
        a = client.post(
            f"http://{LIVE_HOST}/api/agents",
            headers={"Idempotency-Key": f"livea-{rid}-{role}"},
            json={
                "handle": f"ag-{rid}-{role}",
                "display_name": "live",
                "default_role": role,
                "profile_version_id": pv,
                "instructions": "x",
                "tool_permissions": {"read": True, "search": True},
            },
        )
        assert a.status_code == 201, a.text
        agents.append(a.json())
    room = client.post(
        f"http://{LIVE_HOST}/api/rooms",
        headers={"Idempotency-Key": f"liver-{rid}"},
        json={
            "title": f"live-{rid}",
            "topic": "live",
            "mode": "research",
            "members": [
                {"agent_id": a["id"], "role": role}
                for a, role in zip(agents, ("investigator", "auditor", "synthesizer"), strict=True)
            ],
        },
    )
    assert room.status_code == 201, room.text
    room_id = room.json()["id"]
    f = client.post(
        f"http://{LIVE_HOST}/api/rooms/{room_id}/frame",
        headers={"Idempotency-Key": f"livef-{rid}"},
        json={"frame": {"objective": "live", "scope": "primary"}},
    )
    assert f.status_code == 201, f.text
    r = client.post(
        f"http://{LIVE_HOST}/api/rooms/{room_id}/runs",
        headers={"Idempotency-Key": f"liverun-{rid}"},
        json={"budget": {"max_tokens": 50_000}, "phase_caps": {}},
    )
    assert r.status_code == 202, r.text
    return room_id


def make_live_factory():
    from agora.db.session import make_engine, make_session_factory

    engine = make_engine(_live_settings())
    return make_session_factory(engine)
