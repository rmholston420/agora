# ADR-0032 — OTLP/gRPC export: bare-base endpoint, lowercase auth header, configurable Phoenix key

Status: accepted (2026-11-22)
Task: T7.4 (P7 live operational soak — Phoenix trace verification)
Spec: §19.1 (optional bounded OpenTelemetry/Phoenix export)

## Context

T7.3 (`157f94e`) shipped the bounded OTLP/gRPC exporter. During T7.4's live
worker boot, every batch failed with `StatusCode.UNAUTHENTICATED` and **zero
spans** ever landed in Phoenix — while the T7.3 integration tests passed
(they capture spans via an in-memory exporter and never hit the wire).

Root-cause investigation (empirical probes against the live Phoenix 22.0.0
container) found **two compounding wire bugs** in `telemetry/otel.py`:

1. **`/v1/traces` was appended to the gRPC endpoint.** That path belongs to
   the OTLP **HTTP** collector. The OTLP **gRPC** SDK appends its own
   service path (`...TraceService/Export`) to the base, so the base must be
   `scheme://host:port` with **no** path. The HTTP path on a gRPC port
   produced a route error that surfaced as the misleading
   `UNAUTHENTICATED` gRPC status.
2. **The auth header used `Authorization` (capital A).** gRPC metadata keys
   are case-sensitive and must be valid HTTP/2 header names in lowercase;
   `Authorization` is an **invalid gRPC metadata key**
   (`Illegal header key`, dropped at the client) and the whole batch is
   silently discarded. Phoenix 20+ enforces API-key auth (auth on by
   default; the auto-generated admin key is stored hashed and the admin
   password must be changed before first login), so a Bearer token is
   required and the correct metadata key is `authorization`.

## Decision

- `build_provider` sends the gRPC endpoint as the **bare base**
  (`AGORA_OTLP_ENDPOINT` with a trailing slash stripped — no path rewrite,
  no `/v1/traces` append).
- New setting `AGORA_OTLP_API_KEY` (default `""`). When set, the exporter
  sends `{"authorization": "Bearer <key>"}` (lowercase key); when empty,
  no auth header (pre-auth Phoenix builds).
- The dev Phoenix instance was brought under explicit configuration:
  admin password changed from the default via the built-in reset-token
  flow, and an API key `agora-otel` was created via `POST /v1/user/api_keys`
  (key value lives only in `.env.local`, never committed).
- Regression tests (`tests/integration/test_tracing_t73.py`, +2):
  `test_build_provider_grpc_endpoint_not_http_path` (endpoint stays the bare
  base; no path is ever added) and
  `test_build_provider_bearer_key_lowercased` (lowercase `authorization`
  Bearer header when a key is configured; no header when empty).
- **Live verification:** a span exported through `start_otel` + `span()` +
  `stop_otel` (the exact worker path) with the fixed code landed in Phoenix
  (`spans` count 1 → 2, span `t74.otel-final-check2` present) with no
  exporter errors.

## Consequences

- Phoenix spans for the T7.4 live soaks are now captured (bounded,
  non-failing, as before — a dead endpoint still only drops batches).
- `AGORA_OTLP_API_KEY` is a dev-env secret: `.env.local` only, gitignored.
- If the Phoenix volume is ever recreated, the admin reset + API-key
  creation must be repeated and the key re-pinned in `.env.local`.
