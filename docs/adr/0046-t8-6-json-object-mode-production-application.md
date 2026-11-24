# ADR-0046: T8.6 — the §21.5 probe gains a `json_object` tier and production APPLIES the selected output mode

**Status:** ACCEPTED
**Date:** 2026-11-23
**Fixes:** a §21.5 fidelity gap surfaced by the live **debate** re-run (RERUN-3,
packaged image `9a8c32351100`, `qwen3.8-27b-code @ :8090` single slot + real
SearXNG). No spec boundary lifted, no new route/tool/action added, no new table
or migration. Two coordinated defects: the probe never tested a mode the server
supports, and production never applied the mode the probe selected.

## Context

RERUN-3 closed `synthesis_complete` cleanly but carried a **19%
`invalid_output` residual** (14/74 model calls). A census of those 14 through
the production `ActionBatch` validator:

| Class | Count | Detail |
|-------|-------|--------|
| `MALFORMED_JSON` | 9 (64%) | 7× long `submit_synthesis` batches (9–11k chars) breaking late; 2× other |
| `PYDANTIC` | 4 (29%) | 3× `publish_post` missing the XOR thread field, 1× "at most one tool_request" |
| `ENVELOPE_FAIL` | 1 | noise |

All 14 had `finish_reason=stop` — none were truncated by a token cap. The
decisive fact: **every violated rule is already explicitly taught** in the system
prompt (`core/actions.py:318/320/322` — "at most one tool_request per batch",
"escape every double quote… never emit raw control characters", "publish_post
requires EXACTLY one of thread_id or new_thread_title"). This is therefore a
*constrained-decoding* gap, not an instruction gap: the model fails at **emitting**
well-formed JSON, specifically on the long `submit_synthesis` object.

### Defect 1 — the probe never tests the mode this server supports

`capability_tests.MODE_ORDER` was `("json_schema", "tool_call", "prompted")`.
On llama.cpp `0.0.120.118` (`:8090`): `json_schema` → HTTP 400 "failed to parse
grammar" (its grammar converter cannot convert our discriminated-union
ActionBatch schema — a genuine server limitation, correctly reported), so the
probe fell straight through to `prompted` (unconstrained). It **never tested
`json_object`** — JSON-mode, which forces *balanced* JSON without a field
grammar — and `json_object` was validated live to work (a 4.5k-char nested
synthesis batch returned `finish:stop`, valid JSON). The probe thus selected the
weakest mode available on a server that supports a stronger one.

### Defect 2 — production never read `selected_mode`

`grep selected_mode` across `runtime/` and `services/` returned **zero** hits.
The capability suite SELECTS a mode and stores it in `capability_reports`, but the
dispatch path (`runtime/workflow.py`) built every `ModelRequest` with only the
profile's §6.2 sampling settings — it always sent unconstrained chat
completions regardless of what the probe had validated. §21.5 requires production
to dispatch the same way it was probed; this was the lockstep break (cf.
ADR-0033, which locked the *grammar*, not the *mode*).

## Decision

Two forward-only, self-gating changes, both through a **single source** so probe
and production cannot drift.

### 1. Probe: add the `json_object` tier, production-aligned selection order

`MODE_ORDER` is now `("json_schema", "json_object", "prompted")`. `json_object`
sits between the (field-level) `json_schema` and unconstrained `prompted`. The new
`mode_response_format(mode)` is the **single source** of the mode→`response_format`
mapping: `json_schema` → grammar envelope (embeds the full `ActionBatch`
`model_json_schema`), `json_object` → `{"type": "json_object"}`, `prompted`/
`tool_call` → `None`. `build_batch_request` now derives the envelope from it, so
the probe's request and production's request use the identical mapping.

**`tool_call` is deliberately removed from the SELECTABLE order** (it remains a
request-builder mode for capability reporting). The reason is load-bearing and
verified: `LiveGateway` parses the batch from `result.content` **only**
(`gateway.py:317/341`; zero `tool_calls`/`tool_args` reads). Production can only
*apply* a mode whose batch arrives in `content` — `json_schema`/`json_object`/
`prompted` — not `tool_call`. Selecting `tool_call` would violate §21.5 (validate a
mode the dispatch path cannot apply) and silently fall back to unconstrained
`prompted`, gaining nothing. Selection order therefore prefers the strongest
*content-path* mode: `json_schema` → `json_object` → `prompted`.

Suite version bumped `t7.1/4` → `t7.1/5`.

### 2. Production: apply the validated mode to the request settings

The dispatch path in `run_model_step` (`runtime/workflow.py`) reads the
probe-selected mode via `_profile_selected_mode(session, profile_version_id)`
(the same latest-usable report `_profile_capability_ok` gates on), **after**
the capability gate passes, and builds the request through
`_model_settings_with_mode(context.settings, selected_mode)` — which starts
from the profile's §6.2 sampling settings and adds **exactly** the
`response_format` envelope `mode_response_format` validated for that profile
version. This is the only `ModelRequest` build site: the research-exhausted
path returns `rejected_budget` before any request is constructed (nothing to
apply). `LiveGateway` already forwards `**dict(req.settings)` verbatim (and
preserves it across repair attempts), so no gateway change is needed.

## Consequences

- **Forward-only / self-gating:** a constrained mode reaches a production request
  **only if** the live probe passed its structural round against *this* server for
  *this* profile version. If `json_object` ever fails the suite, the probe selects
  `prompted` and production sends `response_format=None` — **exactly today's
  behavior.** The change can only reduce the residual, never add a new failure
  class.
- **Version-agnostic gate:** the §21.5 gate reads the latest *usable* report with
  no `suite_version` pin, so the current packaged report (`prompted | t7.1/4`)
  keeps production at today's behavior until a fresh report is generated under the
  new code. Deploy chain: rebuild image → regenerate the capability report (probe
  selects `json_object`) → restart worker → re-run to measure the delta.
- **Behavioral, not structural:** no new route, tool, action type, table, or
  migration; `selected_mode` is an existing `String(32)` column (no `Literal`/enum
  boundary, so `json_object` passes it). §16.2 `test_no_off_table_routes`
  untouched.
- **Residual, accepted:** the 1× `publish_post` XOR field and 1× residual
  malformed case are not `json_object`-fixable (the field rule is a cross-field
  constraint the decoder cannot express; `json_object` only forces *balanced*
  JSON). A controlled replay of RERUN-3's 8 distinct failing contexts under
  `json_object` flipped **6/8** to VALID (including the 31k-token context and both
  ~10.5k synthesis batches) — the expected ≈75% cut in the residual.

## Tests (targeted, no mocks where a real seam exists)

- `tests/unit/test_production_mode_application.py` (10, new): pins both seams —
  `mode_response_format` for all three selectable modes (grammar envelope carries
  the embedded `ActionBatch` discriminated-union schema; `json_object` →
  `{"type":"json_object"}`; `prompted` → `None`), the production-aligned
  `MODE_ORDER` (with the `tool_call`-exclusion rationale asserted), and
  `_model_settings_with_mode` (adds the envelope preserving §6.2 sampling;
  no-op for `prompted`/`None`; does not mutate the base dict).
- `tests/unit/test_capability_suite.py` (existing, updated): the new
  `test_json_object_selection` (fake defaults supported → selects `json_object`);
  the four "fall to `prompted`" tests now mark `json_object` unsupported so their
  fallback assertions hold; the two unsupported-mode tests assert on the actual
  selectable set (`json_schema`/`json_object`) instead of `tool_call`.
- Regression net: `test_capability_suite.py` 16/16, workflow + context_loader
  tests green, **full unit suite 1401 passed / 1 deselected**.
- GATE: ruff check + format clean (4 touched files), mypy clean (2 source files).

## RERUN-4 measurement (2026-11-24) — the measured delta, and a correction

RERUN-4 (packaged image `63abf0b96c24`), the faithful replay of RERUN-3's
typed-decision debate — same 5 agents on profile `01a2077f` carrying the
`json_object` report `01a20bfe`, same budget / phase_caps / auto_phase_exit —
closed `awaiting_operator` / `synthesis_fallback` / partial / **0
synthesis_artifacts**, the same terminal shape as R3 (the synthesis step is a
shared residual, not a regression: R4's `submit_synthesis` invalids were
`claim_refs`/`evidence_link_ids` shape errors).

**Outcome census (run-scoped via the `activations` join):**

| Run | image (mode) | calls | invalid | rate | ok | http_error |
|-----|--------------|-------|---------|------|----|----|
| R3 | `9a8c32351100` (unconstrained) | 74 | 14 | 19% | 60 | 0 |
| R4 | `63abf0b96c24` (json_object wired) | 40 | 8 | **20%** | 29 | 3 |

**The "≈75% cut" predicted above did NOT materialize — the rate is flat
(20% vs 19%).** The honest reasons, in order of weight:

1. **The residual is now pydantic-SEMANTICS-dominated, not syntax.** Class
   shift: R3 was 10/14 (71%) *syntactically* malformed JSON; R4 is 3/8 (37%)
   malformed. `json_object` fixed the class it targets (balanced JSON) but is
   blind to the cross-field / shape constraints that now make up most of R4's
   invalids: `tool_request`-mid-batch (must be last), `publish_post` XOR
   thread field, `summary` > 600 chars, `submit_synthesis.claim_refs` wrong
   shape (string vs dict), `evidence_link_ids` not a 36-char uuid. These are
   exactly the failures `json_object` cannot express — it forces *balanced*
   JSON, not *schema-valid* JSON.

2. **`json_object` is a *soft* mode on this llama.cpp build.** llama.cpp
   `0.0.120.118` cannot grammar-convert our discriminated-union `ActionBatch`
   (`json_schema` → HTTP 400), so the strongest *available* mode is
   `json_object`, which steers toward JSON but does not *guarantee* balanced
   output. A clean A/B on `:8090` (n=5, correct parser) shows a real but
   modest gain — baseline 3/5 well-formed vs `json_object` 5/5 — and R4 still
   produced 3 malformed batches, one of them a `finish_reason=length`
   truncation at 8000 tokens that no output-format can prevent. The "6/8
   replay" above was a best-case over R3's *specific* failing contexts in
   isolation; a fresh run draws a different (and in part harder) context set.

3. **The comparison is confounded.** R4 did 45% less work (40 vs 74 calls, 11
   vs 19 activations, 7 vs 17 completed) and hit 3 `http_error` ReadTimeouts
   (activation completion 64% vs 89%). The reduced volume is a mix of faster
   convergence (fewer repair rounds — the intended benefit) and activation
   failures (single-`:8090`-slot timeouts — infra, not the fix). Not a clean
   matched A/B.

**Wire proof (the fix is real, not inert):** run the exact production chain
inside the worker container against the real packaged DB:
`_profile_selected_mode(01a2077f) = 'json_object'` →
`_model_settings_with_mode(...)["response_format"] = {"type":"json_object"}` →
`LiveGateway` forwards it to the wire. The dispatch is genuinely applying the
probe-selected mode.

**Bottom line:** the code change is correct, verified, and at its format
ceiling (`json_schema` unavailable on this build). It reduced the
syntactic-malformed class as predicted. The residual it left is a *different*
problem — pydantic schema/semantic violations — which `json_object` cannot
reach and which a constrained-grammar decoder (unavailable here) could. The
next lever is a **semantic repair/normalization** (feed the specific Pydantic
path back into the repair prompt — ADR-0043 already established this pattern
for §18.2) or a **schema simplification** (auto-derive `claim_refs`, clamp
`summary`) — NOT further output-format work.
