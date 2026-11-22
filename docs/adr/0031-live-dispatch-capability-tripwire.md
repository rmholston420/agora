# ADR-0031 — Wire the P7 live-dispatch capability tripwire

Status: accepted (2026-11-22)
Task: T7.4 (P7 live operational soak)
Spec: §21.5 (live capability acceptance), §10.7 (explicit live adapter)

## Context

The live inference path has **two** capability gates:

1. **Authoritative per-profile-version gate** —
   `workflow._profile_capability_ok(session, profile_version_id)`
   (T7.1, §21.5). Reads the latest fingerprinted `CapabilityReport` for the
   activation's exact profile version and admits inference only if
   `usable=true`. This runs on **every** activation, regardless of mode.
2. **Gateway tripwire** — `LiveGateway.complete()` refuses to dispatch unless
   its injected zero-arg `capability_ok` callable returns True
   (spec §10.7: "Live calls remain opt-in and capability-blocked").

Before this ADR, the tripwire was wired in `runtime/worker.py::_make_gateway`
as `capability_ok=lambda: False`, with an explicit deferral comment:

> "Capability reports are pending T7.x, so the live gate is honestly closed
> until then (a refusing gate dispatches zero live calls)."

`LiveGateway`'s contract likewise says: "The gate is a zero-arg callable
returning a bool (**P7 wires the capability-report check**; tests pass a
stub)."

T7.1 delivered the fingerprinted capability suite (durable job, report
persistence, the `usable` verdict). The `dev-default` profile
(`qwen3.8-27b-code` @ `http://127.0.0.1:8090/v1`, 150k/8k) now carries a
`usable=true` report (suite `t7.1/4`, selected mode `prompted`). With the
tripwire still hardcoded to `False`, a live-mode worker raises
`model_error("live model is capability-blocked")` for **every** dispatch, so
the T7.4 live soak would produce **zero** live calls — the soak is impossible
until P7 wires the tripwire, exactly the step the code defers to P7.

## Decision

Wire the gateway tripwire to a **deployment-level** capability check, opened
at worker boot and held for the worker's lifetime:

1. New setting `AGORA_LIVE_DISPATCH` (default `False`). When live
   (`AGORA_MODEL_FAKE=False`), the worker resolves the tripwire **only** if
   this flag is set:
   ```
   live_capability_ok = False
   if not settings.model_is_fake and settings.AGORA_LIVE_DISPATCH:
       live_capability_ok = await _endpoint_capability_demonstrated(sf, settings)
   ```
   Both conditions must hold (explicit operator opt-in **and** demonstrated
   capability). The worker logs the resolved state at boot.
2. New helper `worker._endpoint_capability_demonstrated(session_factory,
   settings)`: True iff **some** `ModelProfileVersion` whose
   `rtrim(endpoint,'/') == rtrim(AGORA_MODEL_BASE_URL,'/')` has a `usable=true`
   `CapabilityReport` — an **existence** check, not a latest-report check.
   Endpoint-scoped: a usable report for a different endpoint does not open
   this endpoint's tripwire.

   Boot incident (why existence, not latest): the first implementation
   selected the single most-recent report across *all* versions on the
   endpoint (`order by tested_at desc limit 1`). The dev endpoint carries
   probe history from multiple profile versions; a newer failing probe on a
   *sibling* version (suite `t7.1/1`, `usable=false`) masked `dev-default`'s
   usable report and the worker booted with the tripwire **closed**. Since the
   tripwire answers the deployment-level question "has this endpoint
   demonstrated capability?", existence of any usable report is the faithful
   semantics — a newer failing probe on another version is that other
   version's problem, handled by the precise per-version gate on every
   activation. Regression test:
   `test_endpoint_capability_newer_failed_probe_does_not_close`.
3. `_make_gateway(settings, *, live_capability_ok: bool)` now takes the
   resolved bool and passes `capability_ok=lambda: live_capability_ok`.

The two-layer design is preserved deliberately:

- The tripwire is **coarse by contract** — `ModelRequest` carries
  `profile_model` but not the profile version id (spec §10.2: the request
  must never carry per-profile dispatch context), so the gateway cannot
  re-check the per-version report itself. It answers "has this deployment
  demonstrated capability for its live endpoint?" — a deployment-level
  switch.
- The **precise gate stays in `run_model_step`** and re-reads the live report
  on every activation, so a report that later goes stale still blocks its own
  version even if the tripwire was opened at boot. Defense in depth, not
  duplication: the tripwire is the last line (the HTTP boundary), the
  workflow gate is the authoritative policy check.

The call graph confirms the tripwire is safe to open: the **only** path to
`LiveGateway.complete()` is `run_model_step` → `AttemptRunner.run` →
`gateway.complete`, and `run_model_step` enforces the per-version gate
(`rejected_capability`) before building the request.

## Alternatives considered

- **Open the tripwire unconditionally when live.** Rejected: removes the
  opt-in axis the spec's "opt-in and capability-blocked" language requires,
  and would make "set `AGORA_MODEL_FAKE=0`" alone start live inference.
- **Add the profile version id to `ModelRequest` and re-check per call.**
  Rejected: expands the request surface (and its test contract) to duplicate
  what `run_model_step` already checks one layer up; the per-call cost of a
  second DB read for a property the workflow layer just verified buys no
  safety (the workflow gate is authoritative).
- **Poll the capability report each tick and flip the tripwire at runtime.**
  Rejected: the precise gate already observes report staleness per activation;
  a boot-time switch keeps the gateway (a hot path) free of DB access.

## Consequences

- `AGORA_LIVE_DISPATCH` defaults `False`: a live-mode worker **still refuses
  every call** until the operator sets both `AGORA_MODEL_FAKE=0` and
  `AGORA_LIVE_DISPATCH=1` and a usable report exists for the endpoint. The
  P6 fake-inference path is untouched.
- The T7.4 soak runs the worker with `AGORA_MODEL_FAKE=0
  AGORA_LIVE_DISPATCH=1` (plus `AGORA_OTEL_ENABLED=true`, already in
  `.env.local`), against the existing `usable=true` `dev-default` report.
- New integration tests (`tests/integration/test_live_dispatch_t74.py`,
  8 tests): tripwire blocks by default; open tripwire reaches the dispatch
  path (http_error on closed loopback, not a capability raise); fake mode
  ignores the tripwire; `_endpoint_capability_demonstrated` returns
  True/False for usable/unusable/absent reports, a newer failing sibling
  probe does not close the deployment, and the check is endpoint-scoped.
- mypy (77 files) + ruff clean; existing gateway/capability suites (21 tests)
  unchanged and passing.
