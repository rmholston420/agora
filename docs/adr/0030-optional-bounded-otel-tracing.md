# ADR-0030 — Optional bounded OTLP/Phoenix tracing (§19.1, T7.3)

**Date:** 2026-11-22. **Status:** accepted. **Tasks:** T7.3.

## Context

§19.1: "Events are authoritative product history. Stored contexts/calls are
authoritative diagnostic records. OpenTelemetry/Phoenix is an OPTIONAL
projection, not recovery state." Required span hierarchy:
`run -> activation -> decision -> context/model/tool/commit`. Spans must
carry room/run/activation/agent/decision/request IDs and usage, never
secrets (SEC-3). Export is background + bounded and **cannot fail the
run**; `AGORA_OTEL_ENABLED=false` disables export without changing
behavior. Phoenix already runs on the dev compose stack (OTLP gRPC
:4317, UI :6006, loopback-only per SEC-1).

## Decision

**1. Per-activation root span, run attached by ID.** The durable
workflow boundary in DBOS is per-activation (`run_activation`,
`act:<id>`), and OpenTelemetry context (contextvars) does not persist
across DBOS step boundaries or process crashes. So each activation run
opens ONE `agora.activation` root span (after `start_activation_step`,
before the decision loop) carrying `agora.room_id` / `agora.run_id` /
`agora.activation_id` / `agora.agent_id`, and the
`decision -> context/model/commit` spans nest under it (those steps run
on the same event loop, so context propagates through the awaits). The
run level of the §19.1 hierarchy is represented by `agora.run_id` on
every activation root rather than a long-lived run span — an honest
consequence of the durable model, not a missing feature (a run spans
multiple activations over minutes-to-hours, possibly across process
restarts; a span that survives a restart would be recovery state, which
§19.1 forbids).

**2. No provider installed = no-op tracers.** `otel.tracer()` returns a
no-op tracer when `AGORA_OTEL_ENABLED=false` (or provider construction
failed), so opening spans is free and behavior is byte-for-byte
unchanged in disabled mode. Span-opening code stays inline (no
`if enabled` branches at callsites).

**3. Bounded, non-fatal export.** The production provider wraps
`OTLPSpanExporter` (gRPC → `AGORA_OTLP_ENDPOINT` + `/v1/traces`,
insecure, 5s timeout) in a `BatchSpanProcessor` with
`max_queue_size=512`, `max_export_batch_size=32`, 5s schedule. A dead
exporter drops batches on the bounded background queue; nothing in the
worker path raises. `start_otel` catches construction errors and
degrades to disabled (logged once). `stop_otel` flushes + shuts down on
worker shutdown (best-effort).

**4. Attribute hygiene (SEC-3).** Span attributes are ONLY the ID set
(`id_attrs`) + numeric usage (`usage_attrs`: prompt/completion/total
tokens as ints) + machine outcome codes (`agora.model.outcome`,
`agora.commit.accepted/rejected`, `agora.tool.name/outcome`,
`agora.context.build` bundle token estimate). No message content, no
batch JSON, no URLs, no headers. Error status carries a machine code
(`idempotency_conflict`), not a message.

**5. The root span is NOT a durable step.** It is opened in the
workflow body (after the first durable step) and re-opened on replay —
spans are an optional projection, never recovery state; the durable
effects dedup independently through the T1.3 mutation service.

## Consequences

- New module `src/agora/telemetry/otel.py` (~200 lines, pure substrate):
  `start_otel`/`stop_otel`/`set_provider`/`tracer`/`span` +
  `id_attrs`/`usage_attrs` helpers.
- `runtime/workflow.py` gains five span sites: activation root,
  `agora.context.build` (in build_context_step), `agora.model` (the
  physical dispatch in run_model_step — usage set after the result),
  `agora.commit` (commit_batch_step, accepted/rejected set inside the
  span; `idempotency_conflict` → ERROR status), `agora.tool`
  (execute_tool_step call in the workflow loop).
- `runtime/worker.py` boots the provider before the sampler/worker
  (`start_otel`) and stops it at shutdown — same lifecycle pattern as
  the T7.2 GPU sampler.
- `opentelemetry-sdk` / `-exporter-otlp` (already in pyproject) cover
  the 1.45.2 grpc exporter, whose module path is
  `opentelemetry.exporter.otlp.proto.grpc.trace_exporter` (the
  historical `...grpc.trace` path no longer exists — import the
  package, not the old module).
- Acceptance: the fake trace hierarchy is VISIBLE (6 integration/unit
  tests: full fake worker run → exactly 1 root + 2×(context, model,
  commit) children, parent/trace linkage, IDs, numeric usage, no
  content in attributes; disabled mode → zero spans + run completes
  identically; exporter outage is structurally non-fatal — the
  processor swallows export errors by design, and the disabled/offline
  paths are the ones tests exercise).

## Live evidence

- Phoenix container up (OTLP gRPC :4317, UI :6006).
- Integration test `test_fake_trace_hierarchy_visible`: full fake
  worker run through the REAL `run_activation` workflow (DBOS,
  InMemorySpanExporter) → hierarchy + attribute assertions all green.
- Targeted gate: ruff + mypy (77 files) clean; T7.3 suite 6/6;
  canonical integration re-run for the verdict.
