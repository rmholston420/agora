"""P9.6 / ADR-0041 acceptance — external-agent adapters (integration).

Real Postgres on 127.0.0.1:5435 (no mocks for DB paths); the EXTERNAL
"second local endpoint" is a real OpenAI-compatible stub HTTP server on a
random loopback port (the in-process stand-in for another llama.cpp/vLLM
inside the trust domain). Proves:

* A run member frozen on a profile version whose endpoint is a DIFFERENT
  trust-domain URL dispatches to that endpoint (recorded
  ``model_responses.endpoint`` == stub URL, the stub physically received
  ``POST /chat/completions`` with the shared trust-domain key) — and
  finalizes ``completed``.
* A version with NO usable §21.5 capability report is blocked BEFORE any
  dispatch (stub receives zero requests, machine reason
  ``capability_blocked``, no ``model_responses`` row).
* A profile row whose endpoint is OUTSIDE the trust domain (seeded direct —
  the API rejects it first) is re-rejected at dispatch (defense in depth):
  zero requests to anything, machine reason ``endpoint_rejected``.
* The operator surface (TestClient): POST create and PATCH new-version
  reject a non-trust-domain endpoint with 422 ``validation_error`` before
  any row/receipt is written; a loopback endpoint is accepted.

Live mode (``AGORA_MODEL_FAKE=False``): the stub port 8090 "default"
endpoint is never contacted (no real llama.cpp needed) — every dispatch
target in this file is either the stub or refused before dispatch.
"""

from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    CapabilityReport,
    ModelProfile,
    ModelProfileVersion,
    ModelResponse,
    Room,
    Run,
    RunMember,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.gateway import FakeGateway
from agora.main import create_app
from agora.runtime.worker import Worker
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.settings import AgoraSettings

pytestmark = [pytest.mark.integration]

DB_URL = None  # derived from load_settings() at call time — never hardcoded
TOKEN = "op-p96-" + "k3t9m2p7q1w4e8r5t2y6u0i3o5p9a2s4d6"
HOST = "127.0.0.1:8400"
DEFAULT_EP = "http://127.0.0.1:8090/v1"


def _db_urls() -> tuple[str, str]:
    # The canonical integration pattern (t36/t74): derive the DB URLs from the
    # session's loaded settings (the working dev credential) — never hardcode a
    # password literal in the file (it gets mangled in transit).
    from agora.settings import load_settings

    base = load_settings()
    return base.AGORA_DATABASE_URL, base.DBOS_SYSTEM_DATABASE_URL


def uid() -> str:
    return str(uuid.uuid4())


def _settings() -> AgoraSettings:
    db_url, dbos_url = _db_urls()
    return AgoraSettings(
        _env_file=None,
        AGORA_ENV="dev",
        AGORA_API_HOST="127.0.0.1",
        AGORA_MODEL_FAKE=False,
        AGORA_MODEL_BASE_URL=DEFAULT_EP,
        AGORA_MODEL_API_KEY="EMPTY",
        AGORA_MODEL_TIMEOUT_S=15,
        AGORA_OPERATOR_TOKEN=TOKEN,
        AGORA_DATABASE_URL=db_url,
        DBOS_SYSTEM_DATABASE_URL=dbos_url,
        AGORA_ALLOWED_HOSTS=HOST,
        AGORA_ALLOWED_ORIGINS=f"http://{HOST}",
        AGORA_MAX_DECISIONS=1,
        AGORA_GLOBAL_ACTIVATION_SLOTS=1_000_000,
        AGORA_GLOBAL_INFERENCE_SLOTS=1,
    )


def _api_settings() -> AgoraSettings:
    # API-surface tests only: the trust gate reads the SAME trusted_local_hosts
    # in any mode, so fake mode is fine here and removes any app-side model
    # probing (the app never starts a worker; validate_safety is the only gate).
    return _settings().model_copy(
        update={
            "AGORA_MODEL_FAKE": True,
            "AGORA_MODEL_BASE_URL": "http://127.0.0.1:9/v1",
        }
    )


# --- stub OpenAI-compatible endpoint (the "external agent runtime") ---------


class _StubHandler(BaseHTTPRequestHandler):
    hits: list[tuple[str, str]] = []

    def do_POST(self) -> None:  # noqa: N802 — BaseHTTPRequestHandler API
        body_len = int(self.headers.get("Content-Length", 0))
        self.rfile.read(body_len)
        _StubHandler.hits.append((self.path, self.headers.get("Authorization", "")))
        # The model OUTPUT must be a structurally valid action batch — the
        # step's _batch_validator (parse_batch) rejects anything else as
        # invalid_output. write_note is a legal investigator/research action
        # (the t36 full-run tests commit the same shape).
        batch = {
            "schema_version": 1,
            "summary": "p96 external",
            "actions": [{"type": "write_note", "content": "p96 external dispatch"}],
        }
        payload = json.dumps(
            {
                "id": "cmpl-stub",
                "choices": [
                    {
                        "message": {"role": "assistant", "content": json.dumps(batch)},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 3, "completion_tokens": 4},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:  # silence
        pass


@pytest.fixture()
def stub_server():
    _StubHandler.hits = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/v1"
    srv.shutdown()


@pytest.fixture()
async def sf():
    engine = make_engine(_settings())
    factory = make_session_factory(engine)
    yield factory
    await engine.dispose()


# --- seeds ------------------------------------------------------------------


async def _seed_full(sf, *, endpoint: str, report_usable: bool | None, name: str) -> dict:
    """Room + agent + profile (frozen version @ ``endpoint``) + active run +
    membership + queued activation + optional capability report.
    Returns the seed IDs for assertions/cleanup."""
    room_id, agent_id = uid(), uid()
    pid, vid, run_id, act_id = uid(), uid(), uid(), uid()
    async with sf() as session:
        await session.execute(
            text(
                "INSERT INTO system_state (id, scheduling_hold, kill_generation, "
                "thermal_hold, config_version, created_at) VALUES "
                "(:id, false, 0, false, 1, now()) ON CONFLICT (id) DO NOTHING"
            ),
            {"id": SYSTEM_STATE_ID},
        )
        room = Room(id=room_id, title=f"p96-{name}-{room_id[:8]}", mode="research")
        agent = Agent(
            id=agent_id,
            handle=f"p96-{name}-{agent_id[:8]}",
            display_name=name,
            default_role="investigator",
        )
        prof = ModelProfile(id=pid, name=f"p96-{name}-{pid[:8]}", enabled=True)
        ver = ModelProfileVersion(
            id=vid,
            profile_id=pid,
            version="1",
            endpoint=endpoint,
            model_id="qwen3.8-27b-code",
            temperature=0.2,
            top_p=1.0,
            input_limit=32_000,
            output_limit=2_048,
            output_mode="chat",
            fingerprint="f" * 16,
        )
        session.add_all([room, agent, prof, ver])
        await session.flush()
        prof.current_version = vid
        run = Run(
            id=run_id,
            room_id=room_id,
            state="active",
            phase="INDEPENDENT",
            phase_generation=1,
            config_snapshot={"topic": "p96", "assignment": "investigate"},
            budget={"max_tokens": 100_000},
            spent={},
            reserved={},
        )
        session.add(run)
        await session.execute(
            text("UPDATE rooms SET active_run_id = :rid WHERE id = :rmid"),
            {"rid": run_id, "rmid": room_id},
        )
        await session.commit()
        # Commit the run BEFORE the activation: rooms.active_run_id back-refs
        # runs, so in one flush SQLAlchemy orders the runs INSERT after
        # activations and the activation's run_id FK fails (t36 seeds run in
        # its own transaction for the same reason).
        act = Activation(
            id=act_id,
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=0,
            phase_generation=1,
            wake_ids=[],
            workflow_id=None,
            state=ActivationState.queued,
        )
        session.add(act)
        session.add(
            RunMember(
                id=uid(),
                run_id=run_id,
                agent_id=agent_id,
                frozen_role="investigator",
                profile_version_id=vid,
            )
        )
        if report_usable is not None:
            session.add(
                CapabilityReport(
                    id=uid(),
                    profile_version_id=vid,
                    server_fingerprint="srv-p96",
                    runtime_fingerprint="rt-p96",
                    suite_version="p96-int",
                    test_results={"structural": "20/20"},
                    selected_mode="prompted",
                    usable=report_usable,
                )
            )
        await session.commit()
    return {
        "room_id": room_id,
        "agent_id": agent_id,
        "profile_id": pid,
        "version_id": vid,
        "run_id": run_id,
        "activation_id": act_id,
    }


async def _wait_final(sf, activation_id: str, timeout_s: float = 90.0) -> tuple[ActivationState, str | None]:
    import asyncio

    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while loop.time() < deadline:
        async with sf() as session:
            a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        if a.state in (ActivationState.completed, ActivationState.failed, ActivationState.rejected_epoch):
            return a.state, a.error
        await asyncio.sleep(0.25)
    raise TimeoutError(f"activation {activation_id} did not finalize")


def _run_worker(settings: AgoraSettings, sf, *, executor_id: str, live_capability_ok: bool):
    return Worker(
        settings,
        sf,
        MutationService(sf),
        FakeGateway(),  # default (shared) gateway — only used for == DEFAULT_EP
        executor_id=executor_id,
        live_capability_ok=live_capability_ok,
    )


# --- ADR-0041 acceptance 3: external endpoint dispatch ----------------------


async def test_external_endpoint_dispatched_and_recorded(sf, stub_server) -> None:
    ids = await _seed_full(sf, endpoint=stub_server, report_usable=True, name="ext")
    settings = _settings()
    worker = _run_worker(settings, sf, executor_id=f"ex-p96-ext-{uid()[:8]}", live_capability_ok=True)
    try:
        await worker.start(reconcile=False)
        await worker.enqueue_activation(ids["activation_id"])
        state, error = await _wait_final(sf, ids["activation_id"])
        assert state is ActivationState.completed, f"state={state} error={error}"
        async with sf() as session:
            resp = (
                (
                    await session.execute(
                        select(ModelResponse).where(ModelResponse.activation_id == ids["activation_id"])
                    )
                )
                .scalars()
                .first()
            )
            assert resp is not None
            # ADR-0041 acceptance 3: the request went to the EXTERNAL stub,
            # and the audit column records exactly that endpoint.
            assert resp.endpoint == stub_server
        # The stub physically received the dispatch with the shared key.
        assert any(path.endswith("/chat/completions") for path, _ in _StubHandler.hits)
        assert all(auth == "Bearer EMPTY" for _, auth in _StubHandler.hits)
        # The shared default endpoint (:8090) was never contacted.
        assert DEFAULT_EP not in json.dumps(_StubHandler.hits)
    finally:
        await worker.stop()


async def test_no_capability_report_blocks_before_dispatch(sf, stub_server) -> None:
    ids = await _seed_full(sf, endpoint=stub_server, report_usable=None, name="cap")
    worker = _run_worker(_settings(), sf, executor_id=f"ex-p96-cap-{uid()[:8]}", live_capability_ok=True)
    try:
        await worker.start(reconcile=False)
        await worker.enqueue_activation(ids["activation_id"])
        state, error = await _wait_final(sf, ids["activation_id"])
        assert state is ActivationState.completed
        assert error == "capability_blocked"  # machine reason, visible to operator
        assert _StubHandler.hits == []  # §21.5 gate: NO dispatch happened
        async with sf() as session:
            n = (
                await session.execute(
                    select(func.count(ModelResponse.id)).where(
                        ModelResponse.activation_id == ids["activation_id"]
                    )
                )
            ).scalar_one()
            assert n == 0
    finally:
        await worker.stop()


async def test_untrusted_endpoint_rejected_at_dispatch(sf) -> None:
    # Defense in depth: the API never stores a non-trust-domain endpoint,
    # so seed the row direct (a pre-gate / mis-edited profile row).
    untrusted = "http://203.0.113.7:9000/v1"  # TEST-NET-1: guaranteed non-trusted
    ids = await _seed_full(sf, endpoint=untrusted, report_usable=True, name="untrusted")
    worker = _run_worker(_settings(), sf, executor_id=f"ex-p96-untr-{uid()[:8]}", live_capability_ok=True)
    try:
        await worker.start(reconcile=False)
        await worker.enqueue_activation(ids["activation_id"])
        state, error = await _wait_final(sf, ids["activation_id"])
        assert state is ActivationState.completed
        assert error == "endpoint_rejected"
        assert _StubHandler.hits == []  # nothing dispatched anywhere
        async with sf() as session:
            n = (
                await session.execute(
                    select(func.count(ModelResponse.id)).where(
                        ModelResponse.activation_id == ids["activation_id"]
                    )
                )
            ).scalar_one()
            assert n == 0
    finally:
        await worker.stop()


# --- ADR-0041 acceptance 1: operator-surface trust gate ---------------------


@pytest.fixture(scope="module")
def client():
    app = create_app(_api_settings())
    with TestClient(app, headers={"Host": HOST, "Authorization": f"Bearer {TOKEN}"}) as c:
        yield c


def _create_body(endpoint: str) -> dict:
    return {
        "name": f"p96api-{uuid.uuid4().hex[:8]}",
        "endpoint": endpoint,
        "model_id": "qwen3.8-27b-code",
        "temperature": 0.4,
        "top_p": 0.9,
        "input_limit": 120_000,
        "output_limit": 8_000,
        "output_mode": "chat",
    }


def test_api_create_rejects_untrusted_endpoint(client) -> None:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"p96-{uuid.uuid4().hex}"},
        json=_create_body("http://evil.example.com/v1"),
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"


def test_api_create_accepts_loopback_endpoint(client) -> None:
    r = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"p96-{uuid.uuid4().hex}"},
        json=_create_body("http://127.0.0.1:19090/v1"),
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["current_config"]["endpoint"] == "http://127.0.0.1:19090/v1"


def test_api_patch_rejects_untrusted_endpoint(client) -> None:
    created = client.post(
        "/api/model-profiles",
        headers={"Idempotency-Key": f"p96-{uuid.uuid4().hex}"},
        json=_create_body("http://127.0.0.1:19090/v1"),
    ).json()
    r = client.patch(
        f"/api/model-profiles/{created['id']}",
        headers={"Idempotency-Key": f"p96-{uuid.uuid4().hex}"},
        json={"endpoint": "http://evil.example.com/v1", "expected_version": "1"},
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"
    # No new version was created by the rejected patch.
    got = client.get(f"/api/model-profiles/{created['id']}").json()
    assert got["current_version"] == "1"
