"""T7.1 acceptance (spec §21.5, §16.2): capability suite runtime.

Live (TestClient + compose Postgres on 127.0.0.1:5435, integration marker):
  - POST ``/api/model-profiles/{id}/capability-test`` returns 202 + a
    durable job reference + the command id (the job row is created in the
    same transaction as the command receipt); idempotent replay returns the
    original 202 body.
  - GET ``/api/capability-reports/{id}`` returns the stored fingerprinted
    report (failing/unknown states visible); unknown id -> stable 404.
  - The durable job in fake mode terminal-denies with the stable
    ``live_not_authorized`` machine error (capability testing requires a
    LIVE endpoint — a stable typed denial, not a retry).
  - The live authorization pre-check: a live-mode worker WITHOUT
    AGORA_LIVE/AGORA_LIVE_AUTH terminal-denies the job before any HTTP
    call (spec §21.5: operator-authorized live execution only).
  - The usable-profile gate (§21.5 "If none pass, block live runs"): a
    profile version with no passing report blocks inference; a usable
    report unblocks it; fake mode is always admitted.

``live_net``-marked (excluded from ordinary runs; run with
``-m live_net``): the FULL fingerprinted suite against a real local
OpenAI-compatible fake server (dual-stack, real HTTP transport — no mocks):
the 20-scenario structural bank, argument validity, discriminators,
long-context at 80% capacity, truncation, timeout, cancellation, and the
report persistence + receipt advancement.
"""

from __future__ import annotations

import json
import os
import socket
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from agora.db.models import (
    CapabilityReport,
    CapabilityTestJob,
    CommandReceipt,
    ModelProfile,
    ModelProfileVersion,
)
from agora.db.session import make_engine, make_session_factory
from agora.main import create_app
from agora.runtime import workflow as wf
from agora.services.capability_test import CapabilityTestProcessor
from agora.settings import AgoraSettings, load_settings

pytestmark = [pytest.mark.integration]

TOKEN = "op-2x8k4m9p2q7w5e3r1t6y4u8o3i9a5s2d7g1h6j4k8m3"
HOST = "127.0.0.1:8400"
DB_URL = os.environ.get("AGORA_DATABASE_URL", "postgresql+asyncpg://agora:agora@127.0.0.1:5435/agora")

# A deterministic valid single-action batch: structurally parseable for the
# structural bank, argument-valid, and policy-allowed in every scenario's
# role/phase (write_note is a GENERIC post).
_VALID_NOTE_BATCH = {
    "schema_version": 1,
    "summary": "capability note",
    "actions": [{"type": "write_note", "content": "A measured, evidence-grounded observation."}],
}
_VALID_NOTE = json.dumps(_VALID_NOTE_BATCH)


def runid() -> str:
    return uuid.uuid4().hex[:10]


def uid() -> str:
    return str(uuid.uuid4())


def _settings(**over: Any) -> AgoraSettings:
    base: dict[str, Any] = dict(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=True,
        AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1",
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=DB_URL,
        AGORA_ALLOWED_HOSTS="127.0.0.1:8400",
        AGORA_ALLOWED_ORIGINS="http://127.0.0.1:8400",
    )
    base.update(over)
    return AgoraSettings(**base)  # type: ignore[arg-type]


@pytest.fixture(scope="module")
def client():
    app = create_app(_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


# --- helpers -------------------------------------------------------------------


def _profile_id(client: TestClient) -> str:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"t71p-{runid()}"},
        json={
            "name": f"cap-{runid()}",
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
    return r.json()["id"]


def _version_id(client: TestClient, pid: str) -> str:
    r = client.get(f"/api/model-profiles/{pid}")
    assert r.status_code == 200, r.text
    return r.json()["current_version_id"]


async def _purge_foreign_jobs(session_factory) -> None:
    """The processor claims pending capability jobs across the shared dev DB
    (limit=1, oldest first) — drop foreign in-flight jobs so a test's
    run_pass() sees exactly its own job."""
    async with session_factory() as session:
        await session.execute(
            delete(CapabilityTestJob).where(CapabilityTestJob.state.in_(["pending", "processing"]))
        )
        await session.commit()


async def _seed_job(
    session_factory,
    *,
    version_id: str,
    key: str,
    scope: str,
    job_id: str,
    receipt_state: str = "accepted",
) -> None:
    async with session_factory() as session:
        session.add(
            CapabilityTestJob(
                id=job_id,
                profile_version_id=version_id,
                idempotency_key=key,
                state="pending",
                attempts=0,
            )
        )
        session.add(
            CommandReceipt(
                id=uid(),
                authenticated_scope=scope,
                idempotency_key=key,
                request_hash="0" * 64,
                command_kind="model_profile.capability-test",
                state=receipt_state,
                original_response={"job_ref": job_id},
                job_ref=job_id,
            )
        )
        await session.commit()


# --- API contract: 202 + durable job reference -----------------------------------


def test_capability_test_returns_202_with_job_ref(client: TestClient) -> None:
    pid = _profile_id(client)
    key = f"t71ct-{runid()}"
    r = client.post(f"/api/model-profiles/{pid}/capability-test", headers={"Idempotency-Key": key})
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["accepted"] is True
    assert body["state"] == "accepted"
    assert body["job_ref"]
    assert body["command_id"]
    assert body["profile_id"] == pid


def test_capability_test_replay_is_byte_identical(client: TestClient) -> None:
    pid = _profile_id(client)
    key = f"t71re-{runid()}"
    first = client.post(f"/api/model-profiles/{pid}/capability-test", headers={"Idempotency-Key": key})
    assert first.status_code == 202, first.text
    second = client.post(f"/api/model-profiles/{pid}/capability-test", headers={"Idempotency-Key": key})
    assert second.status_code == first.status_code
    assert second.json() == first.json()


def test_capability_test_unknown_profile_404(client: TestClient) -> None:
    r = client.post(
        f"/api/model-profiles/{uuid.uuid4().hex}/capability-test",
        headers={"Idempotency-Key": f"t71nf-{runid()}"},
    )
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"


def test_capability_test_requires_idempotency_key(client: TestClient) -> None:
    pid = _profile_id(client)
    r = client.post(f"/api/model-profiles/{pid}/capability-test")
    assert r.status_code == 422, r.text


# --- report read: fingerprint + honest states -----------------------------------


def test_report_unknown_404(client: TestClient) -> None:
    r = client.get(f"/api/capability-reports/{uuid.uuid4().hex}")
    assert r.status_code == 404, r.text
    assert r.json()["code"] == "not_found"


def test_report_read_and_profile_visibility(client: TestClient, session_factory) -> None:
    pid = _profile_id(client)
    vid = _version_id(client, pid)
    report_id = uid()

    async def _seed() -> None:
        async with session_factory() as session:
            session.add(
                CapabilityReport(
                    id=report_id,
                    profile_version_id=vid,
                    server_fingerprint="fake-server/1.0",
                    runtime_fingerprint="settings=[('context_window','32000')]",
                    suite_version="t7.1/1",
                    test_results={
                        "selected_mode": "prompted",
                        "usable": False,
                        "block_reason": "no output mode reached structural threshold; live runs blocked",
                        "mode_selection": {
                            "json_schema": "unsupported:grammar_parse_error",
                            "tool_call": "unsupported:grammar_parse_error",
                            "prompted": "3/20 (below threshold)",
                        },
                        "tests": {},
                    },
                    selected_mode=None,
                    usable=False,
                )
            )
            await session.commit()

    import asyncio

    asyncio.run(_seed())
    r = client.get(f"/api/capability-reports/{report_id}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == report_id
    assert body["usable"] is False
    assert body["selected_mode"] is None
    assert body["test_results"]["block_reason"]
    assert body["test_results"]["mode_selection"]["json_schema"].startswith("unsupported:")
    # Failing/unknown states are VISIBLE on the profile itself (§21.5).
    r = client.get(f"/api/model-profiles/{pid}")
    assert r.status_code == 200, r.text
    # Failing/unknown states are VISIBLE on the profile itself (§21.5):
    # the report rides the current version row.
    latest = r.json().get("latest_capability_report")
    assert latest is not None and latest["id"] == report_id, r.text
    assert latest["usable"] is False


# --- durable job: typed denials ---------------------------------------------------


async def test_fake_mode_job_terminal_denies_real(session_factory) -> None:
    """Fake mode: capability testing requires a LIVE endpoint — a stable
    typed denial (network-disabled analogue of §15.6), NOT a retry."""
    # Seed the profile version directly (no HTTP needed).
    pid, vid = uid(), uid()
    async with session_factory() as session:
        prof = ModelProfile(id=pid, name=f"capfake-{runid()}")
        session.add(prof)
        await session.flush()
        ver = ModelProfileVersion(
            id=vid,
            profile_id=pid,
            version="1",
            endpoint="http://127.0.0.1:9/v1",
            model_id="fake-model",
            temperature=0.4,
            top_p=1.0,
            input_limit=32000,
            output_limit=2048,
            output_mode="chat",
            fingerprint="fakefp" + runid(),
        )
        session.add(ver)
        await session.commit()

    key = f"t71fake-{runid()}"
    job_id = uid()
    await _purge_foreign_jobs(session_factory)
    await _seed_job(session_factory, version_id=vid, key=key, scope="t71fake", job_id=job_id)

    settings = _settings()  # AGORA_MODEL_FAKE=True
    proc = CapabilityTestProcessor(session_factory, settings=settings, api_key="EMPTY")
    rep = await proc.run_pass()
    assert rep.processed == 1 and rep.failed == 1, rep

    async with session_factory() as session:
        job = (
            await session.execute(select(CapabilityTestJob).where(CapabilityTestJob.id == job_id))
        ).scalar_one()
        assert job.state == "failed"
        assert job.outcome == "live_not_authorized"
        assert "live model endpoint" in (job.detail or "")
        receipt = (
            await session.execute(select(CommandReceipt).where(CommandReceipt.idempotency_key == key))
        ).scalar_one()
        assert receipt.state == "failed"


async def test_unauthorized_live_job_terminal_denies_before_http(session_factory) -> None:
    """§21.5 operator-authorized live execution only: live mode WITHOUT
    AGORA_LIVE=1 + matching AGORA_LIVE_AUTH terminal-denies before any call."""
    pid, vid = uid(), uid()
    async with session_factory() as session:
        prof = ModelProfile(id=pid, name=f"caplive-{runid()}")
        session.add(prof)
        await session.flush()
        ver = ModelProfileVersion(
            id=vid,
            profile_id=pid,
            version="1",
            endpoint="http://127.0.0.1:9/v1",
            model_id="fake-model",
            temperature=0.4,
            top_p=1.0,
            input_limit=32000,
            output_limit=2048,
            output_mode="chat",
            fingerprint="livefp" + runid(),
        )
        session.add(ver)
        await session.commit()

    key = f"t71auth-{runid()}"
    job_id = uid()
    await _purge_foreign_jobs(session_factory)
    await _seed_job(session_factory, version_id=vid, key=key, scope="t71auth", job_id=job_id)

    # Live mode (not fake), NO AGORA_LIVE/AGORA_LIVE_AUTH in the env.
    old_live, old_auth = os.environ.pop("AGORA_LIVE", None), os.environ.pop("AGORA_LIVE_AUTH", None)
    try:
        settings = _settings(AGORA_MODEL_FAKE=False, AGORA_OPERATOR_TOKEN=TOKEN)
        proc = CapabilityTestProcessor(session_factory, settings=settings, api_key="EMPTY")
        rep = await proc.run_pass()
    finally:
        if old_live is not None:
            os.environ["AGORA_LIVE"] = old_live
        if old_auth is not None:
            os.environ["AGORA_LIVE_AUTH"] = old_auth
    assert rep.processed == 1 and rep.failed == 1, rep

    async with session_factory() as session:
        job = (
            await session.execute(select(CapabilityTestJob).where(CapabilityTestJob.id == job_id))
        ).scalar_one()
        assert job.state == "failed"
        assert job.outcome == "live_not_authorized"
        assert "AGORA_LIVE=1" in (job.detail or "")


# --- usable-profile gate (§21.5: "If none pass, block live runs") -----------------


async def test_capability_gate_blocks_without_usable_report(session_factory) -> None:
    # §21.5 gate applies to LIVE inference; supply live-mode settings to the
    # workflow config the step reads.
    settings = _settings(AGORA_MODEL_FAKE=False, AGORA_MODEL_BASE_URL="http://127.0.0.1:9/v1")
    old = wf._config.get("settings")
    wf._config["settings"] = settings
    try:
        await _gate_scenario(session_factory)
    finally:
        if old is None:
            wf._config.pop("settings", None)
        else:
            wf._config["settings"] = old


async def _gate_scenario(session_factory) -> None:
    # Seed a real profile+version (the report FK requires it).
    pid, vid = uid(), uid()
    async with session_factory() as session:
        prof = ModelProfile(id=pid, name=f"capgate-{runid()}")
        session.add(prof)
        await session.flush()
        session.add(
            ModelProfileVersion(
                id=vid,
                profile_id=pid,
                version="1",
                endpoint="http://127.0.0.1:9/v1",
                model_id="fake-model",
                temperature=0.4,
                top_p=1.0,
                input_limit=32000,
                output_limit=2048,
                output_mode="chat",
                fingerprint="gatefp" + runid(),
            )
        )
        await session.commit()
    # A profile version with NO report at all -> gate closed (live mode).
    async with session_factory() as session:
        ok = await wf._profile_capability_ok(session, vid)
    assert ok is False
    # An UNUSABLE report still blocks.
    report_id = uid()
    async with session_factory() as session:
        session.add(
            CapabilityReport(
                id=report_id,
                profile_version_id=vid,
                server_fingerprint="s",
                runtime_fingerprint="r",
                suite_version="t7.1/1",
                test_results={"usable": False},
                selected_mode=None,
                usable=False,
            )
        )
        await session.commit()
    async with session_factory() as session:
        ok = await wf._profile_capability_ok(session, vid)
    assert ok is False
    # A USABLE report unblocks.
    async with session_factory() as session:
        row = (
            await session.execute(select(CapabilityReport).where(CapabilityReport.id == report_id))
        ).scalar_one()
        row.usable = True
        row.selected_mode = "prompted"
        await session.commit()
    async with session_factory() as session:
        ok = await wf._profile_capability_ok(session, vid)
    assert ok is True


# --- live suite against a REAL local OpenAI-compatible server ---------------------


def _tool_ok_batch(tool: str) -> str:
    return json.dumps(
        {
            "schema_version": 1,
            "summary": "tool",
            "actions": [{"type": "tool_request", "tool": tool, "args": {}}],
        }
    )


class _FakeModelHandler(BaseHTTPRequestHandler):
    """A deterministic OpenAI-compatible fake: valid batches everywhere,
    `length`-truncated at tiny max_tokens, slow (until the client closes)
    for the timeout/cancellation requests, and a 400 "grammar" rejection
    for native structured modes (mirrors llama.cpp's real behavior)."""

    server_version = "FakeLLM/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:  # type: ignore[override]
        pass

    def do_GET(self) -> None:  # noqa: N802
        if self.path.endswith("/models") or self.path.startswith("/models"):
            body = json.dumps(
                {
                    "data": [
                        {
                            "id": "fake-model",
                            "name": "fake-model",
                            "details": {"context_length": 32000, "vocabulary": 100000},
                        }
                    ]
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(length) or b"{}")
        max_tokens = int(payload.get("max_tokens") or 0)
        mode = "prompted"
        if payload.get("response_format"):
            mode = "json_schema"
        elif payload.get("tools"):
            mode = "tool_call"

        # Truncation probe: tiny budget -> a `length`-terminated fragment.
        if 0 < max_tokens <= 5:
            frag = '{"summary": "tr'[: max_tokens * 4]
            self._finish(
                {
                    "choices": [{"message": {"content": frag}, "finish_reason": "length"}],
                    "usage": {"prompt_tokens": 10, "uncertain": True},
                }
            )
            return
        # Native structured modes: the "server" cannot parse the grammar
        # (like llama.cpp) -> HTTP 400 before any token.
        if mode != "prompted":
            self.send_response(400)
            body = b'{"error": {"message": "failed to parse grammar"}}'
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        # Timeout / cancellation probes: the request is deliberately SLOW —
        # write a byte only after a sleep, so the client's bound (0.15s
        # timeout / ~0.6s cancel) fires first and the client closes the
        # transport; the write then fails (broken pipe) and the handler
        # returns.
        user = ""
        for m in payload.get("messages", []):
            if m.get("role") == "user":
                user = str(m.get("content") or "")
        slow = max_tokens >= 4096 or "multi-paragraph" in user
        if slow:
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                # Sleep in slices; the first write after the client gave up
                # raises BrokenPipeError/ConnectionResetError.
                for _ in range(200):
                    threading.Event().wait(0.1)
                    self.wfile.write(b"0")
                    self.wfile.flush()
                return
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
        # Tool-selection prompt: a compliant model names the ONE intended
        # tool, keyword-matched from the labeled TASK line (not the permitted
        # list, which by design contains the registered tool names).
        if "ONLY action is a tool_request" in user:
            task_line = next((ln for ln in user.splitlines() if ln.startswith("Task: ")), "")
            tool = "web_search"
            for t, kws in (
                ("fetch_url", ("fetch", "url", "page")),
                ("read_passages", ("read the",)),
                ("library_search", ("library", "stored passage", "passage")),
            ):
                if any(k in task_line.lower() for k in kws):
                    tool = t
                    break
            self._finish(
                {
                    "choices": [{"message": {"content": _tool_ok_batch(tool)}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 24, "total_tokens": 36},
                }
            )
            return
        # Normal completion: the deterministic valid note batch.
        self._finish(
            {
                "choices": [
                    {
                        "message": {"content": _VALID_NOTE},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 24, "total_tokens": 36},
            }
        )

    def _finish(self, data: dict[str, Any]) -> None:
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _start_fake_server() -> tuple[str, int]:
    class DualStack(ThreadingHTTPServer):
        address_family = socket.AF_INET6

        def server_bind(self) -> None:  # noqa: D102
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            super().server_bind()

    httpd = DualStack(("::", 0), _FakeModelHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return f"http://localhost:{port}/v1", port


@pytest.mark.live_net
async def test_live_suite_end_to_end_fake_server(session_factory) -> None:
    """The FULL §21.5 suite against a real local endpoint: a usable report
    is stored, the command receipt advances to completed, and the report
    carries the honest per-test results (no fabricated configuration)."""
    base_url, port = _start_fake_server()
    pid, vid = uid(), uid()
    async with session_factory() as session:
        prof = ModelProfile(id=pid, name=f"capprobe-{runid()}")
        session.add(prof)
        await session.flush()
        ver = ModelProfileVersion(
            id=vid,
            profile_id=pid,
            version="1",
            endpoint=base_url,
            model_id="fake-model",
            temperature=1.0,
            top_p=1.0,
            input_limit=32000,
            output_limit=2048,
            output_mode="chat",
            fingerprint="probe" + runid(),
        )
        session.add(ver)
        await session.commit()

    key = f"t71live-{runid()}"
    job_id = uid()
    await _purge_foreign_jobs(session_factory)
    await _seed_job(session_factory, version_id=vid, key=key, scope="t71live", job_id=job_id)

    # live_authorized reads os.environ (not the settings object): the
    # conftest gate and the processor both require AGORA_LIVE=1 +
    # AGORA_LIVE_AUTH == AGORA_OPERATOR_TOKEN. Align to the operator's real
    # token for this process (the operator launched with AGORA_LIVE=1).
    live_token = os.environ.get("AGORA_OPERATOR_TOKEN") or TOKEN
    old_live = os.environ.get("AGORA_LIVE")
    old_auth = os.environ.get("AGORA_LIVE_AUTH")
    os.environ["AGORA_LIVE"] = "1"
    os.environ["AGORA_LIVE_AUTH"] = live_token
    try:
        settings = _settings(
            AGORA_MODEL_FAKE=False,
            AGORA_MODEL_BASE_URL=base_url,
            AGORA_MODEL_API_KEY="EMPTY",
            AGORA_OPERATOR_TOKEN=live_token,
        )
        proc = CapabilityTestProcessor(session_factory, settings=settings, api_key="EMPTY")
        rep = await proc.run_pass()
    finally:
        if old_live is None:
            os.environ.pop("AGORA_LIVE", None)
        else:
            os.environ["AGORA_LIVE"] = old_live
        if old_auth is None:
            os.environ.pop("AGORA_LIVE_AUTH", None)
        else:
            os.environ["AGORA_LIVE_AUTH"] = old_auth
    assert rep.processed == 1 and rep.completed == 1, rep

    async with session_factory() as session:
        job = (
            await session.execute(select(CapabilityTestJob).where(CapabilityTestJob.id == job_id))
        ).scalar_one()
        assert job.state == "completed"
        assert job.outcome == "usable"
        assert job.report_id is not None
        receipt = (
            await session.execute(select(CommandReceipt).where(CommandReceipt.idempotency_key == key))
        ).scalar_one()
        assert receipt.state == "completed"
        report = (
            await session.execute(select(CapabilityReport).where(CapabilityReport.id == job.report_id))
        ).scalar_one()
        assert report.usable is True
        # Mode selection: native modes are UNSUPPORTED (reported, not
        # failed); prompted is the selected mode (§21.5).
        tr = report.test_results
        assert tr["selected_mode"] == "prompted"
        assert tr["mode_selection"]["json_schema"].startswith("unsupported:")
        assert tr["mode_selection"]["tool_call"].startswith("unsupported:")
        assert tr["mode_selection"]["prompted"].startswith("20/20")
        # Every acceptance test ran and passed; honest unknowns preserved.
        expected = {
            "structural_compliance",
            "repair_recovery",
            "tool_selection",
            "argument_validity",
            "discriminators",
            "long_context",
            "truncation",
            "cancellation",
            "timeout",
            "injection_policy",
        }
        assert set(tr["tests"]) == expected
        for name, t in tr["tests"].items():
            assert t["passed"] is True, f"{name}: {t}"
        fp = tr["fingerprint"]
        assert fp["suite_version"] == "t7.1/1"
        assert fp["server_fingerprint"].startswith("FakeLLM/1.0")
        assert fp["runtime_settings"]["context_window"] == 32000
        assert fp["runtime_settings"]["chat_template"] == "unknown"  # not fabricated
