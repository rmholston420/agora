# ADR-0052 — Action-batch salvage for 27B JSON corruption

**Date:** 2026-11-24
**Status:** Accepted

## Context

Measured against the 135 live `invalid_output` payloads in the packaged DB
(2026-11-24 census):

- **77/135 (57%) = structurally broken JSON**, of which **69 are tail
  closer-run fumbles**: the model completes every string and value, then
  fumbles the FINAL run of closers — transposing them (the smoke run's
  `"]}}]}"` emitted as `"}]}}"`), mistyping a list-close (`}` for `]`),
  and/or omitting one. 130/135 are `finish=stop` — the model ended
  voluntarily; this is corruption, not token-truncation.
- **58/135 (43%) = valid JSON, schema rejection** (missing/over-bound
  fields, cross-field rules). These are content violations, not
  corruption.

The smoke run's synthesis (run `01a20d8d-7faa`) is the tail class: 3
identical `invalid_output` attempts, run closed `partial: true` with
0 synthesis artifacts.

The two production seams (`workflow.py` step dispatch, `controller.py`
`execute_batch`) both did `json.loads(batch_json)` *before*
`parse_batch` — a structurally corrupted batch crashed/rejected at the
`json.loads` and never reached any recovery.

## Decision

- **`parse_batch` (core/policy.py) accepts the RAW model string.** String
  input is JSON-decoded inside `parse_batch`; on decode failure a best-
  effort salvage runs once. Dict input validates directly (all
  capability-test call sites are unaffected).
- **`salvage_action_batch` (core/actions.py)** composes two
  string-aware, conservative repairs:
  - `_tail_closer_run` + `_balance_brackets`: locate the tail closer run
    (after the last string terminator, only closers/whitespace may follow),
    refuse mid-document breaks and extra closers, and re-emit the closers
    in correct order for the still-open containers.
  - `_salvage_unescaped_quotes`: escape unescaped quotes inside string
    values (structural-delimiter lookahead).
  - **The FULL `ActionBatch` schema is the arbiter**: a candidate is
    accepted only if schema-valid. The repair NEVER fabricates content —
    valid-JSON-but-schema-invalid input still rejects with the normal
    `structural_rejection` (the T8.2 repair loop gets its Pydantic
    feedback).
- `workflow.py` step dispatch now passes the raw string to
  `controller.execute_batch` (no pre-`json.loads`), so a corrupted batch
  reaches the salvage instead of crashing the step.
- The capability probe is deliberately NOT salvage-enabled: the §21.5
  mode-selection taxonomy must measure raw model behavior.

## Evidence

- **135-payload census**: salvage recovers **26/135 (19.3%)** —
  `submit_synthesis` ×21, `tool_request` ×4, `submit_frame` ×1 — all
  schema-validated, 0 fabricated. (Upper bound for the 69-payload tail
  class minus the ones that are ALSO content-invalid.)
- Smoke-run payload: salvaged end-to-end through `parse_batch`
  (`submit_synthesis`, 5 method notes, all findings intact).
- 6 regression pins in `test_contracts.py` (recover tail fumble / recover
  transposed run / never touch a valid batch / refuse unterminated
  string / refuse mid-document extra close / never fabricate content).
- 985 tests green (contracts+policy+capability+tools), ruff + mypy clean.

## Consequences

- An `invalid_output` that is a pure tail fumble now yields a
  **schema-valid batch** on the first attempt — no repair round-trip, no
  lost synthesis. Expected to convert a large share of the 69-payload
  tail class from run-level partial closure into completed synthesis.
- §23.1 v2 re-benchmark (#5) measures the invalid_output rate delta
  (baseline 135/(135+490+5) ≈ 21.3% over the packaged DB's lifetime).
- T-ACT-1 preserved: an unrepairable batch still has no research effects;
  salvage only rescues a batch the model actually intended.
