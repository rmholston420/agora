"""T7.3 — optional bounded OpenTelemetry / Phoenix export (spec §19.1).

§19.1 authority: "Events are authoritative product history. Stored
contexts/calls are authoritative diagnostic records. OpenTelemetry/Phoenix is
an OPTIONAL projection, not recovery state." Span hierarchy: run -> activation
-> decision -> context/model/tool/commit. Spans carry room/run/activation/
agent/decision/request IDs and usage — NEVER secrets (SEC-3). Export is
background + bounded and CANNOT fail a run; ``AGORA_OTEL_ENABLED=false``
disables export without changing behavior.

Design notes (ADR-0030):

* Durable-workflow boundary is per-activation (``run_activation``), and
  OpenTelemetry context (contextvars) does not persist across DBOS step and
  process boundaries. So each activation is a root span carrying the run/room/
  agent/activation IDs as ATTRIBUTES (the §19.1 "attach ... IDs" requirement),
  and the full ``decision -> context/model/tool/commit`` subtree nests under it
  (those steps run on the same event loop, so context propagates through the
  awaits). The run is represented by ``agora.run_id`` on each activation root
  span rather than a long-lived run span — an honest consequence of the
  durable model, not a missing feature.

* No provider installed (disabled mode) => ``tracer()`` returns the global
  no-op tracer; opening spans is then free and behavior-neutral, so a
  disabled/offline run is byte-for-byte the same as before.

* A dead OTLP endpoint never raises: the ``BatchSpanProcessor`` exports on a
  background thread and swallows export errors (batches are dropped). The
  queue is BOUNDED (``max_queue_size``) so a stalled exporter cannot grow
  unboundedly.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

log = logging.getLogger("agora.otel")

#: W3C span attribute namespace (product IDs + usage, never secrets — §19.1/SEC-3).
A_NS = "agora"

_TRACER_NAME = "agora"

#: Process-level holder. Set by :func:`start_otel` (production) or directly by
#: tests (InMemory exporter). ``None`` => disabled: :func:`tracer` falls back
#: to the global no-op tracer.
_current: TracerProvider | None = None


def build_provider(settings: Any) -> TracerProvider:
    """Build a TracerProvider with a BOUNDED OTLP gRPC exporter.

    A dead endpoint does not raise here — export happens on a background
    thread inside the processor. Only programmer error (bad construction)
    raises, and that happens at startup, not mid-run.
    """
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": A_NS}))
    # OTLP gRPC endpoint = base scheme://host:port (no /v1/traces path — that is
    # the OTLP *HTTP* route; the gRPC SDK appends its own TraceService/Export
    # service path to the base). Appending /v1/traces to a gRPC endpoint 404s.
    endpoint = str(settings.AGORA_OTLP_ENDPOINT).rstrip("/")
    # gRPC metadata keys are lowercase; a capitalized "Authorization" is an
    # INVALID metadata key (Illegal header key) and the export is silently
    # dropped. Phoenix 20+ enforces API-key auth, so send it as a Bearer token.
    headers = (
        {"authorization": f"Bearer {settings.AGORA_OTLP_API_KEY}"}
        if getattr(settings, "AGORA_OTLP_API_KEY", "")
        else None
    )
    exporter = OTLPSpanExporter(
        endpoint=endpoint,
        insecure=True,
        timeout=5,
        headers=headers,
    )
    processor = BatchSpanProcessor(
        exporter,
        max_queue_size=512,  # bounded: a stalled exporter cannot grow unboundedly
        max_export_batch_size=32,
        schedule_delay_millis=5000,
    )
    provider.add_span_processor(processor)
    return provider


def start_otel(settings: Any) -> TracerProvider | None:
    """Install the process tracer provider (no-op when disabled).

    Returns the provider (so the caller can ``stop_otel`` it) or ``None`` when
    ``AGORA_OTEL_ENABLED`` is false — in which case behavior is unchanged.
    """
    global _current
    if not settings.AGORA_OTEL_ENABLED:
        _current = None
        return None
    try:
        provider = build_provider(settings)
    except Exception:  # noqa: BLE001 — exporter construction must never kill the worker
        log.warning("otel: failed to build provider; export disabled", exc_info=True)
        _current = None
        return None
    _current = provider
    with contextlib.suppress(Exception):
        trace.set_tracer_provider(provider)
    log.info("otel: OTLP export enabled -> %s", settings.AGORA_OTLP_ENDPOINT)
    return provider


def stop_otel(provider: TracerProvider | None) -> None:
    """Flush + shut down a provider. Safe on ``None`` / already-stopped."""
    if provider is None:
        return
    with contextlib.suppress(Exception):
        provider.force_flush(timeout_millis=2000)
        provider.shutdown()


def set_provider(provider: TracerProvider | None) -> None:
    """Override the process provider (used by tests to capture spans)."""
    global _current
    _current = provider


def tracer() -> trace.Tracer:
    """The process tracer.

    Returns a NO-OP tracer when no provider is installed (disabled mode), so
    opening spans is free and behavior-neutral.
    """
    if _current is not None:
        return _current.get_tracer(_TRACER_NAME)
    return trace.get_tracer(_TRACER_NAME)


@contextmanager
def span(
    name: str, attrs: dict[str, Any] | None = None, status_error: str | None = None
) -> Iterator[trace.Span]:
    """Open a span (no-op tracer when disabled). ``status_error`` records a
    span-level error status (outcome code only — never content, SEC-3)."""
    tracer_ = tracer()
    with tracer_.start_as_current_span(name, attributes=attrs or {}) as s:
        if status_error is not None:
            s.set_status(trace.StatusCode.ERROR, status_error)
        yield s


# --- span attribute helpers (IDs + usage only — never secrets, §19.1/SEC-3) ---------


def id_attrs(
    *,
    room_id: str | None = None,
    run_id: str | None = None,
    activation_id: str | None = None,
    agent_id: str | None = None,
    decision_number: int | None = None,
    repair_number: int | None = None,
    request_id: str | None = None,
    phase: str | None = None,
) -> dict[str, Any]:
    """The §19.1 ID set as span attributes (only non-None values)."""
    attrs: dict[str, Any] = {}
    if room_id is not None:
        attrs[f"{A_NS}.room_id"] = room_id
    if run_id is not None:
        attrs[f"{A_NS}.run_id"] = run_id
    if activation_id is not None:
        attrs[f"{A_NS}.activation_id"] = activation_id
    if agent_id is not None:
        attrs[f"{A_NS}.agent_id"] = agent_id
    if decision_number is not None:
        attrs[f"{A_NS}.decision_number"] = int(decision_number)
    if repair_number is not None:
        attrs[f"{A_NS}.repair_number"] = int(repair_number)
    if request_id is not None:
        attrs[f"{A_NS}.request_id"] = request_id
    if phase is not None:
        attrs[f"{A_NS}.phase"] = phase
    return attrs


def usage_attrs(usage: dict[str, Any] | None) -> dict[str, Any]:
    """Usage as NUMERIC span attributes only (never content/secrets, SEC-3)."""
    attrs: dict[str, Any] = {}
    if not usage:
        return attrs
    for key, attr in (
        ("prompt_tokens", f"{A_NS}.usage.prompt_tokens"),
        ("completion_tokens", f"{A_NS}.usage.completion_tokens"),
        ("total_tokens", f"{A_NS}.usage.total_tokens"),
    ):
        val = usage.get(key)
        if isinstance(val, (int, float)):
            attrs[attr] = int(val)
    return attrs
