"""T7.3 acceptance (spec §19.1): optional bounded OTLP/Phoenix export.

Acceptance: fake trace hierarchy visible; exporter outage/disabled mode
leaves tests green.

§19.1: "OpenTelemetry/Phoenix is an optional projection, not recovery
state." Span hierarchy run -> activation -> decision -> context/model/
tool/commit; IDs + usage attached, never secrets; background export is
bounded and cannot fail the run; AGORA_OTEL_ENABLED=false disables export
without changing behavior.

The durable workflow boundary is per-activation, so each completed
activation yields one ``agora.activation`` ROOT span (carrying
room/run/activation/agent IDs) whose children are the per-decision
``agora.context.build`` / ``agora.model`` / ``agora.commit`` spans. The
tests capture spans with the SDK InMemorySpanExporter (a real
TracerProvider — no mocks of the workflow) and assert on the exported
span tree.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration
marker). Fake gateway throughout — no :8090 traffic.
"""

from __future__ import annotations

import json
import uuid

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sqlalchemy import select, text

from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    ModelProfile,
    ModelProfileVersion,
    Room,
    Run,
    RunMember,
)
from agora.db.session import make_engine, make_session_factory
from agora.llm.gateway import FakeGateway
from agora.runtime.worker import Worker
from agora.services.mutations import SYSTEM_STATE_ID, MutationService
from agora.settings import AgoraSettings, load_settings
from agora.telemetry import otel

pytestmark = [pytest.mark.integration]


def uid() -> str:
    return str(uuid.uuid4())


# --- fixtures ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module")
def settings() -> AgoraSettings:
    base = load_settings()
    return base.model_copy(
        update={
            "AGORA_MAX_DECISIONS": 2,
            "AGORA_GLOBAL_ACTIVATION_SLOTS": 1_000_000,
            "AGORA_GLOBAL_INFERENCE_SLOTS": 1,
            "AGORA_AGENT_COOLDOWN_S": 0,
            # Tracing is an optional projection; these tests install their
            # OWN provider (InMemory), so the worker's production provider
            # (OTLP gRPC to Phoenix) must stay off here.
            "AGORA_OTEL_ENABLED": False,
        }
    )


# --- seeds (t36 pattern) -----------------------------------------------------------


async def _seed_room(session_factory, title: str) -> str:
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


async def _seed_agent(session_factory, handle: str) -> str:
    async with session_factory() as session:
        agent = Agent(id=uid(), handle=handle, display_name=handle, default_role="investigator")
        session.add(agent)
        await session.commit()
        return agent.id


async def _seed_profile(session_factory) -> str:
    async with session_factory() as session:
        pid = uid()
        session.add(ModelProfile(id=pid, name=f"fake-{pid[:8]}", enabled=True))
        await session.flush()
        vid = uid()
        session.add(
            ModelProfileVersion(
                id=vid,
                profile_id=pid,
                version="v1",
                endpoint="fake",
                model_id="fake-model",
                temperature=0.2,
                top_p=1.0,
                input_limit=32000,
                output_limit=2048,
                output_mode="chat",
                fingerprint="f" * 16,
            )
        )
        await session.commit()
        return vid


async def _seed_run(session_factory, room_id: str) -> str:
    r = Run(
        id=uid(),
        room_id=room_id,
        state="active",
        phase="INDEPENDENT",
        phase_generation=1,
        config_snapshot={"topic": "t73 tracing", "assignment": "investigate the design"},
        budget={"max": 1000},
        spent={},
        reserved={},
    )
    async with session_factory() as session:
        session.add(r)
        await session.flush()
        await session.execute(
            text("UPDATE rooms SET active_run_id = :rid WHERE id = :rmid"),
            {"rid": r.id, "rmid": room_id},
        )
        await session.commit()
    return r.id


async def _seed_run_member(session_factory, run_id: str, agent_id: str, profile_id: str) -> None:
    async with session_factory() as session:
        session.add(
            RunMember(
                id=uid(),
                run_id=run_id,
                agent_id=agent_id,
                frozen_role="investigator",
                profile_version_id=profile_id,
            )
        )
        await session.commit()


async def _seed_full(session_factory) -> tuple[str, str, str, str]:
    room_id = await _seed_room(session_factory, f"t73-{uuid.uuid4().hex[:8]}")
    agent_id = await _seed_agent(session_factory, f"inv-{uuid.uuid4().hex[:6]}")
    profile_id = await _seed_profile(session_factory)
    run_id = await _seed_run(session_factory, room_id)
    await _seed_run_member(session_factory, run_id, agent_id, profile_id)
    return room_id, agent_id, profile_id, run_id


async def _seed_activation(session_factory, room_id: str, agent_id: str, run_id: str) -> str:
    async with session_factory() as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one()
        activation = Activation(
            id=uid(),
            run_id=run_id,
            room_id=room_id,
            agent_id=agent_id,
            epoch=room.control_epoch,
            phase_generation=1,
            wake_ids=[],
            workflow_id=None,
            state=ActivationState.queued,
        )
        session.add(activation)
        await session.commit()
        return activation.id


def _note_batch(content: str) -> str:
    return json.dumps(
        {
            "schema_version": 1,
            "summary": "t73 tracing batch",
            "actions": [{"type": "write_note", "content": content}],
        },
        sort_keys=True,
        separators=(",", ":"),
    )


async def _activation_state(session_factory, activation_id: str) -> ActivationState:
    async with session_factory() as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        return a.state


async def _wait_state(
    session_factory, activation_id: str, state: ActivationState, timeout_s: float = 60.0
) -> None:
    import asyncio

    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_s
    while loop.time() < deadline:
        if await _activation_state(session_factory, activation_id) is state:
            return
        await asyncio.sleep(0.25)
    raise TimeoutError(f"activation {activation_id} did not reach {state.value}")


# --- §19.1: fake trace hierarchy visible --------------------------------------------


async def test_fake_trace_hierarchy_visible(session_factory, settings) -> None:
    """A full fake worker run produces the §19.1 hierarchy: one activation
    root span carrying the room/run/activation/agent IDs, with per-decision
    context/model/commit children carrying decision/request IDs and usage."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    otel.set_provider(provider)
    try:
        gateway = FakeGateway(default=[{"content": _note_batch("t73 span note")}])
        room_id, agent_id, _profile_id, run_id = await _seed_full(session_factory)
        activation_id = await _seed_activation(session_factory, room_id, agent_id, run_id)
        worker = Worker(
            settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t73-trace"
        )
        try:
            await worker.start()
            await worker.enqueue_activation(activation_id)
            await _wait_state(session_factory, activation_id, ActivationState.completed)
        finally:
            await worker.stop()

        provider.force_flush()
        spans = exporter.get_finished_spans()
        by_name: dict[str, list] = {}
        for s in spans:
            by_name.setdefault(s.name, []).append(s)

        roots = by_name.get("agora.activation", [])
        assert len(roots) == 1, f"expected exactly one activation root span, got {len(roots)}"
        root = roots[0]
        rattrs = dict(root.attributes or {})
        # §19.1: the root carries the run/room/activation/agent IDs.
        assert rattrs["agora.room_id"] == room_id
        assert rattrs["agora.run_id"] == run_id
        assert rattrs["agora.activation_id"] == activation_id
        assert rattrs["agora.agent_id"] == agent_id

        root_ctx = root.context.span_id
        # 2 decisions -> 2 of each step span, all children of the root.
        for child_name in ("agora.context.build", "agora.model", "agora.commit"):
            children = by_name.get(child_name, [])
            assert len(children) == 2, f"expected 2 {child_name} spans, got {len(children)}"
            for c in children:
                assert c.context.trace_id == root.context.trace_id
                assert c.parent is not None and c.parent.span_id == root_ctx
        # The model spans carry the request ID + outcome + usage (numeric only).
        model_spans = by_name["agora.model"]
        for c in model_spans:
            cattrs = dict(c.attributes or {})
            assert cattrs["agora.decision_number"] in (1, 2)
            assert cattrs["agora.request_id"].startswith(f"act:{activation_id}:d")
            assert cattrs["agora.model.outcome"] == "ok"
        # Commit spans carry accepted/rejected counts.
        for c in by_name["agora.commit"]:
            cattrs = dict(c.attributes or {})
            assert cattrs["agora.commit.accepted"] == 1
            assert cattrs["agora.commit.rejected"] == 0
        # SEC-3: no span attribute value may contain the note content or a
        # raw batch (IDs/counts only — never content).
        for s in spans:
            for v in (s.attributes or {}).values():
                assert "t73 span note" not in str(v)
                assert "schema_version" not in str(v)
    finally:
        otel.set_provider(None)
        provider.shutdown()


async def test_disabled_mode_no_spans_and_run_completes(session_factory, settings) -> None:
    """AGORA_OTEL_ENABLED=false (no provider): opening spans is a no-op and
    the run completes exactly as before (§19.1: 'disables export without
    changing behavior')."""
    otel.set_provider(None)  # disabled
    gateway = FakeGateway(default=[{"content": _note_batch("t73 disabled note")}])
    _room_id, _agent_id, _profile_id, run_id = await _seed_full(session_factory)
    activation_id = await _seed_activation(session_factory, _room_id, _agent_id, run_id)
    worker = Worker(
        settings, session_factory, MutationService(session_factory), gateway, executor_id="ex-t73-off"
    )
    try:
        await worker.start()
        await worker.enqueue_activation(activation_id)
        await _wait_state(session_factory, activation_id, ActivationState.completed)
    finally:
        await worker.stop()
    async with session_factory() as session:
        a = (await session.execute(select(Activation).where(Activation.id == activation_id))).scalar_one()
        assert a.state is ActivationState.completed
        assert a.decision_counter == 2


# --- unit-level: substrate behavior --------------------------------------------------


def test_tracer_disabled_returns_noop() -> None:
    """No provider installed => no-op tracer; opening a span is free and
    behavior-neutral."""
    otel.set_provider(None)
    try:
        t = otel.tracer()
        span = t.start_span("agora.x")
        assert not getattr(span, "is_recording", lambda: False)() or span.is_recording() is False
        span.end()
    finally:
        otel.set_provider(None)


def test_id_attrs_and_usage_attrs_shape() -> None:
    """§19.1/SEC-3: only the ID set + numeric usage — never content."""
    attrs = otel.id_attrs(room_id="r", run_id="run", activation_id="a", agent_id="ag", decision_number=3)
    assert attrs == {
        "agora.room_id": "r",
        "agora.run_id": "run",
        "agora.activation_id": "a",
        "agora.agent_id": "ag",
        "agora.decision_number": 3,
    }
    # usage: numeric keys only; unknown/secret-ish keys dropped.
    usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "raw": "SECRET"}
    u = otel.usage_attrs(usage)
    assert u == {
        "agora.usage.prompt_tokens": 10,
        "agora.usage.completion_tokens": 5,
        "agora.usage.total_tokens": 15,
    }
    assert otel.usage_attrs(None) == {}
    assert otel.usage_attrs({"total_tokens": "lots"}) == {}


def test_build_provider_disabled_is_noop() -> None:
    """start_otel with AGORA_OTEL_ENABLED=False returns None and installs no
    provider (behavior unchanged)."""
    settings = AgoraSettings(_env_file=None, AGORA_OTEL_ENABLED=False)  # type: ignore[call-arg]
    prev = otel._current  # noqa: SLF001 - test seam
    try:
        provider = otel.start_otel(settings)
        assert provider is None
        assert otel._current is None  # noqa: SLF001
    finally:
        otel.set_provider(prev)


class _DummyExporter:
    """Stand-in exporter with the no-op lifecycle the SDK expects."""

    def export(self, *a: object, **k: object) -> object:
        return object()

    def force_flush(self, *a: object, **k: object) -> bool:
        return True

    def shutdown(self) -> None:
        return None


class _ExporterCapture:
    """Records OTLPSpanExporter constructor args (endpoint + headers)."""

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def __call__(self, **kwargs: object) -> _DummyExporter:  # type: ignore[no-untyped-def]
        self.calls.append(kwargs)
        return _DummyExporter()


def test_build_provider_grpc_endpoint_not_http_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression (T7.4): the OTLP gRPC endpoint must stay the bare base
    (scheme://host:port). The old code appended /v1/traces — the OTLP *HTTP*
    route — which 404s on the gRPC collector and silently dropped every batch."""
    import opentelemetry.exporter.otlp.proto.grpc.trace_exporter as grpc_mod

    capture = _ExporterCapture()
    monkeypatch.setattr(grpc_mod, "OTLPSpanExporter", capture)
    settings = AgoraSettings(
        _env_file=None, AGORA_OTEL_ENABLED=True, AGORA_OTLP_ENDPOINT="http://127.0.0.1:4317"
    )  # type: ignore[call-arg]
    provider = otel.build_provider(settings)
    try:
        assert len(capture.calls) == 1
        assert capture.calls[0]["endpoint"] == "http://127.0.0.1:4317"
        # A base with a trailing slash is normalized; no path is ever added.
        capture.calls.clear()
        settings2 = AgoraSettings(
            _env_file=None,
            AGORA_OTEL_ENABLED=True,
            AGORA_OTLP_ENDPOINT="http://127.0.0.1:4317/",
        )  # type: ignore[call-arg]
        otel.build_provider(settings2)
        assert capture.calls[0]["endpoint"] == "http://127.0.0.1:4317"
    finally:
        provider.shutdown()


def test_build_provider_bearer_key_lowercased(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression (T7.4): the API key must ride as a lowercase `authorization`
    gRPC metadata header. A capitalized `Authorization` is an INVALID gRPC
    metadata key (Illegal header key) and the export is silently dropped."""
    import opentelemetry.exporter.otlp.proto.grpc.trace_exporter as grpc_mod

    capture = _ExporterCapture()
    monkeypatch.setattr(grpc_mod, "OTLPSpanExporter", capture)
    key = "phx-test-key"
    settings = AgoraSettings(
        _env_file=None,
        AGORA_OTEL_ENABLED=True,
        AGORA_OTLP_ENDPOINT="http://127.0.0.1:4317",
        AGORA_OTLP_API_KEY=key,
    )  # type: ignore[call-arg]
    provider = otel.build_provider(settings)
    try:
        assert len(capture.calls) == 1
        assert capture.calls[0]["headers"] == {"authorization": f"Bearer {key}"}

        # No key configured -> no auth header at all (pre-auth Phoenix).
        capture.calls.clear()
        settings2 = AgoraSettings(
            _env_file=None,
            AGORA_OTEL_ENABLED=True,
            AGORA_OTLP_ENDPOINT="http://127.0.0.1:4317",
            AGORA_OTLP_API_KEY="",
        )  # type: ignore[call-arg]
        otel.build_provider(settings2)
        assert capture.calls[0]["headers"] is None
    finally:
        provider.shutdown()


def test_span_error_status_sets_error() -> None:
    """The span() helper records a span-level error status (outcome code
    only)."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    otel.set_provider(provider)
    try:
        with otel.span("agora.x", {"k": "v"}, status_error="idempotency_conflict"):
            pass
        provider.force_flush()
        spans = exporter.get_finished_spans()
        assert len(spans) == 1
        assert spans[0].status.status_code == trace.StatusCode.ERROR
        assert spans[0].status.description == "idempotency_conflict"
    finally:
        otel.set_provider(None)
        provider.shutdown()
