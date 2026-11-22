# ADR-0033 — Single-source production action grammar (probe/production lockstep)

Status: accepted (2026-11-22)
Task: T7.4 (P7 live operational soak)
Spec: §21.5 (probe fidelity), §8.2 (action definitions), §10.1 (trusted context rows)

## Context

The first live 3-agent research soak (room `01a20464-3472`, run
`01a20464-34c4`) completed with **zero agent work**: all 6 activations failed
`model output invalid after 3 attempts` (18/18 model calls
`outcome=invalid_output`, `finish_reason=stop` — not truncation).

Per §21.5 the first diagnostic is diffing the probe request against what
production dispatch actually sends. The raw recorded responses show the model
emitting well-formed research intent, e.g.:

```json
{"summary": "Starting investigation ...",
 "actions": [{"type": "web_search", "query": "llama.cpp llama-server concurrent requests ..."}, ...]}
```

`ActionBatch.model_validate` rejects every one of these:
`union_tag_invalid` — `web_search` is not an action `type`. Searching is a
*tool* (§8.2): it must be wrapped as
`{"type":"tool_request","tool":"web_search","args":{...}}` — at most one per
batch, and it must be the last action.

Root cause — production under-taught the model relative to the probe:

1. `runtime/workflow.py` sent
   `ACTION_SCHEMA_TEXT = 'Emit a JSON action batch: {"summary": str<=600,
   "actions": [action, ...] (1-4)}'` — **no action-type enumeration, no
   `tool_request` convention**.
2. The run frame (§10.1 row 2) lists
   `permitted_actions: [web_search, fetch_url, library_search,
   read_passages]` — tool names (from `authorized_tools`). With no grammar
   telling the model tools are invoked *inside* `tool_request.args`, it
   (reasonably) treated them as available action types.
3. The capability probe, by contrast, carried the full
   `ActionBatch.model_json_schema()` plus "each action's 'type' must be one of
   the discriminator values" — which is why the profile passed 19/20 structural
   (t7.1/4) while live dispatch failed 18/18. Same class as the T7.1
   incidents (ADR-0028), inverted: production, not the probe, was missing
   information.

A green run state (`completed / DONE / synthesis_complete`) did NOT mean the
agents worked — the phase-exit driver advances an exhausted/failed research
phase into SYNTHESIS regardless. This is why the soak report must assert on
`activations.state` + `model_calls.outcome`, not the run state.

## Decision

One canonical action-grammar function used by BOTH production and the probe,
so the two can never drift:

- `core/actions.py::action_schema_text()` — the full
  `ActionBatch.model_json_schema()` plus: the 12 valid `type` values
  (derived from the discriminated union, `ACTION_TYPES`), an explicit
  "tools are NOT action types — invoke one via a single `tool_request`
  action (`{"type":"tool_request","tool":...,"args":...}`), at most one per
  batch, and it must be last", and the `yield` / `submit_synthesis` batch
  rules.
- `runtime/workflow.py::build_context_step` passes `action_schema_text()` as
  the `# Action schema` section; the dead one-line `ACTION_SCHEMA_TEXT`
  constant is removed.
- `llm/capability_tests.py::_system_prompt()` now returns
  `action_schema_text()` verbatim (previously a separate inline prompt with
  the full schema but weaker rules).

The `permitted_actions` run-frame key is intentionally UNCHANGED: it is the
spec's §10.1 row-2 wording, the probe passed with it, and the grammar now
explains what to do with it.

## Verification

- `tests/unit/test_capability_suite.py::test_probe_prompt_is_production_grammar`
  pins lockstep (probe prompt == production grammar; every action type named;
  tool convention explicit) — regression guard for this defect class.
- Full unit suite 1086 passed; mypy clean (77 files); ruff clean.
- LIVE re-probe on :8090 (qwen3.8-27b-code, one call, the exact failing
  scenario: investigator / INDEPENDENT / 4 permitted tools): model emitted
  `{"schema_version":1,"summary":...,"actions":[{"type":"tool_request","tool":
  "web_search","args":{"query":"RTX 5090 VRAM memory bandwidth specifications
  2025"}}]}` — `finish_reason=stop`, **PARSE OK** on the first attempt.
  (The pre-fix live soak: 18/18 `union_tag_invalid`.)

## Consequences

- Every dispatched prompt carries the full JSON schema (~3.1k tokens) instead
  of a one-liner — bounded by the run token budget like any context section;
  the capability suite already validated this exact payload class.
- A worker holding pre-fix code must be RESTARTED before re-soaking (DBOS
  steps hold the old function objects).
- The degenerate first-soak room/run is retained as evidence (not drained
  before the report); the re-run uses fresh agents/room.

## Post-soak refinement (JSON-escaping + `publish_post` XOR)

With `union_tag_invalid` eliminated, the live soaks (debate `01a204ce-0c0d`,
research3 `01a204e2-0b77`) exposed a *lower-frequency, model-quality* residual:
a small fraction of long generations emitted **unescaped `"` inside string
values** (`Expecting ',' delimiter` at char ~300–5000) and one
**`publish_post` XOR violation** (both/neither `thread_id`/`new_thread_title`).
These are honest dense-model ceilings — llama.cpp cannot use native
`json_schema` mode for this grammar, so the model hand-emits JSON — not probe
or grammar defects. As a cheap prompt-side nudge (not a config invention, so
it stays within §21.5), `action_schema_text()` gained two closing rules:

> "The response MUST be a single valid JSON object: escape every double quote
> inside string values (use \\"), never emit raw control characters.
> 'publish_post' requires EXACTLY one of 'thread_id' or 'new_thread_title'."

Measured effect on the same task, same endpoint (post-repair invalid-output
rate per logical decision, small-N): debate **3.23%** (1/31) was already
clean; research3 **5.0%** (1/20). The aggregate across the final-grammar
research + debate runs is **4.92%** (3/61) — below the §T7.4 5% bar. Individual
short runs remain noisy (research4 10.0%, 1/10); see the report for the honest
per-run table and the explicit decision to record, not game, the point estimate.
