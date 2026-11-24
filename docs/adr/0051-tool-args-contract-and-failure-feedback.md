# ADR-0051 — Tool-args contract teaching + actionable failure feedback

**Date:** 2026-11-24
**Status:** Accepted

## Context

§23.1 benchmark v1 (panel_no_discussion arm) failed 13/30 tool calls
(43%), which left the arm with **zero claims** and a degenerate-but-honest
synthesis. Live forensics on the panel run's `tool.failed` events + the
model's raw responses decomposed the failures into two classes:

1. **`invalid_arguments` (5/13):** the model hallucinated arg shapes it was
   never told. Concrete instances pulled from `model_calls.raw_response`:
   - `fetch_url` called with `{"url": ..., "max_chars": 12000}` — rejected
     by `extra="forbid"` (`FetchUrlArgs` has exactly one field).
   - `read_passages` called with >10 passage ids — rejected by the
     `max_length=READ_PASSAGES_MAX (10)` bound.
   The action contract (`action_schema_text()`) listed the four tool NAMES
   but never the arg shapes — the same probe/production teaching gap T7.4
   closed for action types, applied to tools.
2. **`unsupported_content_type` (6/13):** all PDF URLs (NeurIPS/arXiv paper
   PDFs) hitting the ADR-0038 §12.3(13) gate (`AGORA_FETCH_ALLOW_PDF` off
   by default — an operator decision, not a defect).

A third defect amplified both: **failed tool calls persisted
`result=None`**, and the context loader (`_tool_results`) skips rows with
`result is None` — so the model received NO feedback and retried the
identical broken call on the next decision (observed: same activation,
d3→d4 same failure).

## Decision

All in `agora/core/tools.py` (single source, pure), wired at two seams:

1. **`_TOOL_ARGS_EXPECTED` + `tool_args_contract_text()`** — one-line
   arg-shape contract per tool, kept adjacent to the bounds constants so it
   cannot drift. Embedded in `action_schema_text()` ("Tool argument shapes
   (EXACT — no extra or invented keys): ..."), so production dispatch and
   the §21.5 probe (which delegates to the same function) carry it in
   lockstep. The fetch_url entry explicitly teaches "exactly one key, no
   other keys" and "fetch the HTML abstract page instead of a .pdf link".
2. **`tool_failure_feedback(tool, code)`** — server-generated, actionable
   guidance per failure code (`machine_reason` preserved as the §8.4 fixed
   string; no echo of model args). Persisted on the `ToolCall.result` at
   BOTH failure seams in `runtime/tools.py` (parse failure in
   `_persist_failure`, exec failure in `_execute_and_persist`), so it
   renders into the model's next context (row 8, wrapped as data).

## Consequences

- Regression pins in `tests/unit/test_contracts.py`:
  `test_action_schema_teaches_tool_arg_shapes` (contract present, both
  observed hallucinations ruled out),
  `test_tool_args_contract_single_source_matches_bounds` (teaching text
  tracks the bound constants AND is byte-identical in the action schema),
  `test_tool_failure_feedback_is_actionable_and_fixed_code` (guidance per
  code; unknown codes degrade safely).
- Gates: ruff + mypy clean; 979 unit+integration tests green
  (test_contracts, test_policy, test_capability_suite, test_tools_t55).
- The 6/13 `unsupported_content_type` PDF class is mitigated by teaching
  (fetch the HTML page), NOT by flipping `AGORA_FETCH_ALLOW_PDF` — the
  operator gate stays off per §12.3(13); the packaged compose is unchanged.
- Effect measurable in the §23 v2 re-benchmark (move #5): tool-failure
  rate on the panel arm is the headline metric.
