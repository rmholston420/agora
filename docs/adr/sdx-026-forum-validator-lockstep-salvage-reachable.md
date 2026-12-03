# ADR-SDX-026 — forum validator lockstep: salvage must be reachable at attempt 1

**Status:** Accepted
**Date:** 2026-12-02
**Applies to:** `backend/src/agora/runtime/workflow.py` (`_forum_batch_validator`)

## Context

ADR-SDX-024 added `_salvage_trailing_closers` inside `salvage_batch`
(flag-gated `allow_trailing_closers`, forum path only) — reached by
`parse_forum_batch` when a **string** input fails `json.loads`. Its evidence
(16/17 of attempt-5's genuine forum corruptions rescued) was measured by
replaying the stored raws through `parse_forum_batch` **directly**.

While monitoring attempt-7, its live solo arm showed 5 invalids — and every
one was `attempt=1: invalid_output → attempt=2: ok` (recovered by the
**repair** loop, not salvaged). Classifying them revealed 2 were exactly the
stray-closer / missing-final-`}` shape `parse_forum_batch` rescues. The
discrepancy traced to a lockstep defect:

```python
def _forum_batch_validator(batch_json, *, sdx=False):
    try:
        raw = json.loads(batch_json)   # ← outer gate
    except (TypeError, ValueError):
        return False                    # ← malformed → invalid, salvage NEVER reached
    batch, _err = parse_forum_batch(raw, sdx=sdx)
    return batch is not None
```

The live retry loop (`LiveGateway.run`, gateway.py:332) calls this validator
with the raw content string. A malformed string fails the outer `json.loads`
gate and is marked `invalid_output` **before** `parse_forum_batch` (and its
salvage) is ever called. So in production the ADR-SDX-024 salvage was **dead
code**: every complete-batch-plus-stray-closer paid a full repair
round-trip (extra model call + repair-feedback context) for a shape the
parser could have accepted at attempt 1.

Note the asymmetry the old code "enforced" was accidental, not design:
`parse_forum_batch` already owns JSON decode + salvage + the Pydantic final
arbiter for string inputs (SOC 6.1 docstring, forum_actions.py:632). The
research validator keeps its own pre-salvage `json.loads` gate because the
research contract (`test_salvage_refuses_mid_document_extra_close`) is
deliberately conservative and must stay byte-for-byte untouched.

## Decision

`_forum_batch_validator` passes the string **straight** to
`parse_forum_batch(batch_json, sdx=sdx)` — no outer `json.loads` gate.
The forum family's decode + salvage + validation is single-sourced in
`parse_forum_batch`, so the validator and the execution path
(`forum_controller.execute_batch`) can never drift.

- **Forum only.** `_batch_validator` (research) is unchanged — the
  research contract's conservatism is preserved exactly.
- **No behavior change for well-formed input:** `json.loads` inside
  `parse_forum_batch` succeeds identically.
- **No behavior change for genuinely malformed input:** the salvage is
  conservative (trailing data must be a pure bracket-closer run, and the
  candidate still passes the FULL Pydantic model); everything else rejects
  exactly as before — it just now goes through the one path the execution
  side uses.

## Evidence

- attempt-7 live solo arm (`01a23988-3347`): 53 calls, 5 invalids
  (**9.4%** vs attempt-5 solo 20.0%) — a clean caps+raw-cap measurement,
  since the salvage was unreachable this round (no confound, no benefit).
  All 5 invalids were attempt-1 → attempt-2 `ok` repair recoveries; 2 of
  the 5 are shapes `parse_forum_batch` rescues directly.
- Pins (`test_forum_execution_soc66.py`): `_forum_batch_validator(
  _forum_read_json() + "}") is True` (the live shape now accepts at attempt
  1); second-document tail and mid-string truncation still `False`;
  `test_research_validator_unchanged` still green (family asymmetry intact).
- File suite: 38 passed; ruff clean.

## Consequence

Lands in **attempt-8**, NOT attempt-7 (the running round keeps its image).
Expected effect: a class of `invalid_output` attempts disappears from
attempt 1 — each was previously costing a second full model call via repair.
Attempt-8 A/B vs attempt-7 isolates the salvage's contribution cleanly
(caps + raw-cap already held constant since attempt-7).
