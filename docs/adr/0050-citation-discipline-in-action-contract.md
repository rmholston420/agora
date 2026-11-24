# ADR-0050 — Citation discipline in the action contract (T8.1 Finding 3)

**Date:** 2026-11-24
**Status:** Accepted

## Context

§23.1 benchmark v1 (three-arm, `ops/benchmarks/section23/out/`) found
(Finding 3) that agents rarely attached citations to claims or posts: the
`ProposeClaim.evidence` and `PublishPost.citations` fields existed in the
action schema (all 36-char `passage_id` + `quote` + `relation`) but the
production action contract never told the model to use them, and never said
which visible ids to cite. Result: un-cited `propose_claim` actions and
`publish_post` bodies with empty `citations`, weakening the §8.2
evidence-traceability the whole claim/assessment machinery depends on.

## Decision

Add a **Citation discipline** block to `action_schema_text()` in
`agora/core/actions.py` — the single source of the action grammar, so the
§21.5 capability probe and production dispatch carry it in lockstep by
construction (probe's `_system_prompt()` delegates to the same function).

The instruction states:
- `propose_claim`: list evidence per supporting passage
  (`passage_id` = UUID after the `⟨passage:` marker in the evidence section,
  `quote` = exact backing text, `relation` = `supports`); a claim with zero
  evidence is unsupported by construction — propose only as low confidence.
- `publish_post`: fill `citations` with the passages the body relies on
  (same shape; `relation` supports|challenges|context).
- Never invent a `passage_id`: cite only ids visible in the evidence section.

Also corrected a marker typo in the existing placement-rule text:
`"passage:"` → `"⟨passage:"` (the actual context marker, per
`runtime/worker.py`).

## Consequences

- Regression pins in `tests/unit/test_policy.py`:
  - `test_action_schema_text_teaches_citation_discipline` — the text teaches
    the discipline + names both fields + carries the no-fabrication rule.
  - `test_capability_probe_carries_citation_text` — probe and production are
    byte-identical (locks the delegation against drift, the §21.5 defect
    class).
- 889 unit tests green (887 prior + 2 new); ruff + mypy clean.
- Effect on citation rates is observable in the NEXT live run
  (`model_calls` → `propose_claim`/`publish_post` action payloads). Not yet
  re-measured — that belongs to a post-deploy §23 rerun, not this ADR.
