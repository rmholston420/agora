# ADR-0027 — Capability suite: durable job + usable-profile gate (T7.1, §21.5)

**Date:** 2026-11-22. **Status:** accepted. **Task:** T7.1.

## Context

§21.5 requires a fingerprinted capability report per model profile
version BEFORE any live inference: the suite probes the LIVE endpoint in
every supported output mode, reports unsupported modes (never inventing
configuration), and blocks live runs when no mode passes ("If none pass,
block live runs"). It also requires operator-authorized live execution
only, and a UI where failing/unknown states are visible.

## Decisions

1. **Durable job, not a workflow.** `capability_test_jobs` (DB rows,
   `pending/running/completed/failed` + lease) is processed by
   `CapabilityTestProcessor.run_pass()` in the worker tick (after the
   injection pass). Same rationale as T5.5 evidence injection: the unit
   of durability IS the job state; a DBOS checkpoint the spec doesn't
   require adds nothing. 202 command → job row + `config.capability_test_accepted`
   in the command transaction; the receipt advances to `completed` on the
   stored report (usable or not — an unusable report is the honest
   outcome that keeps live runs blocked) and to `failed` on terminal
   denial.

2. **Typed terminal denials, never exceptions.** `live_not_authorized`
   (worker lacks `AGORA_LIVE=1` + matching `AGORA_LIVE_AUTH`),
   `fake_mode` (`AGORA_MODEL_FAKE=true` — a live probe is impossible by
   definition), `suite_unusable` (no mode reached threshold). Only
   unexpected exceptions back off (`MAX_ATTEMPTS` bounded) and then
   terminal-fail. `require_live("model")` is the single authorize check.

3. **Mode selection + unsupported reporting.** Modes are probed in
   order `json_schema → tool_call → prompted`; the first mode passing the
   structural threshold (≥90% valid complete batches on the 20-scenario
   bank) is `selected_mode` (VARCHAR(32)). Failures to PARSE a grammar
   (llama.cpp 400 "failed to parse grammar") are stored as
   `unsupported:grammar_parse_error` — §21.5 "report unsupported modes,
   not failures caused by invented configuration". The report stores
   `mode_selection` with the per-mode counts/reasons.

4. **Live probe is total wall-clock.** `LiveCapabilityProbe` wraps the
   request in `asyncio.wait_for(..., timeout=req.timeout_s)` — httpx
   timeouts are per-read and a drip server defeats them; the suite's
   `timeout` scenario (drip byte per tick) proves the bound holds.
   Cancellation uses an `asyncio.Event` polled per read; the outcome is
   conservative (`server_stop: unverified` — retain safety hold until
   verified abort).

5. **Usable-profile gate in dispatch.** `workflow._profile_capability_ok`
   queries `CapabilityReport` for the profile version and requires
   `usable=true`; a dispatch for a profile without a passing report is
   rejected `rejected_capability` (zero model dispatches). `ContextStepOut`
   now carries `profile_version_id: str` (replacing the boolean
   capability flag) so the gate reads the real row.

6. **Fingerprint.** `server_fingerprint` (Server header, trimmed) +
   `runtime_fingerprint` (runtime settings: context_window/parser/
   vocabulary/chat_template via `/v1/models` + `/verv`-style discovery,
   unknowns stay `"unknown"`) + `suite_version` (`t7.1/1`) + profile
   fingerprint (endpoint/model/version hash). The context-window setting
   is the only runtime value the suite trusts for the long-context
   target (80% of `input_limit`, capped by the discovered window).

7. **UI.** `Models.tsx` (`/models`): per-profile capability card —
   usable badge, selected mode, mode-selection table (pass counts and
   `unsupported:*` reasons verbatim), per-scenario pass/fail with metrics,
   fingerprint block, tested-at; no report → explicit "never tested —
   live runs blocked" state. The 202 "Run capability test" button posts
   with an Idempotency-Key and polls the job to completion.

## Consequences

- `model_profiles` + `model_profile_versions` untouched except the
  `capability_reports.selected_mode` column type widening (VARCHAR(32),
  migration `j8e5f7a9c1d3` — a superset of the old enum values, safe
  add) and the new `capability_test_jobs` table.
- The dev stack default is fake mode, so the processor terminal-denies
  `fake_mode` there — hermetic runs are unaffected (they never dispatch
  live).
- e2e/fake gates: the gate only blocks DISPATCH on profiles; the dev
  `dev-default` profile (`:8090`, `qwen3.8-27b-code`) must carry a
  passing report before the T7.4 live soak — the soak itself produces it.
- Tests that pinned the pre-T7.1 surface were updated, not deleted:
  table count 41→42 (migration chain test + idempotency), and
  `test_api.py::test_profile_capability_test_is_503_pending` now asserts
  the real 202 + job + receipt contract.
