# ADR-SDX-021 — De-noised SDX action union + precise forum repair feedback

**Date:** 2026-12-02
**Status:** Accepted — flat union + repair-feedback precision committed;
full backend suite green (2966 passed); live validation on the next §23.1 r7
round (attempt 5) after the packaged image rebuild.

## Context

The §23.1 r7 `open_forum` round (attempt 4, 3 arms, `0e1ebf7`) closed with a
flat **23–27% `invalid_output` rate** across all arms — previously attributed
to "27B model property, not harness" (S70h: rule out a grader/harness defect
before blaming the build). This ADR records the full decomposition of the 68
r7 `invalid_output` model calls and the two **harness-side** defects that
multiplied the cost of the model's real errors.

### Decomposition (68 forum `invalid_output` calls)

Pulling `model_calls.raw_response` for all three r7 arms and validating the
nested `choices[0].message.content` against `SdxForumActionBatch` (wire v4):

| class | count | share |
|---|---|---|
| JSON corruption (unparseable; `Expecting ',' delimiter` at char ~4.8k–7k) | 21 | 31% |
| valid JSON, schema-rejected — `string_too_long@rationale` | 34 | 50% |
| valid JSON, schema-rejected — `string_too_long` on body/reason/note | 12 | 18% |
| batch-constraint (`forum_read` not last) | 1 | 1% |

So ~70% of the residual is a 27B capability limit (won't reliably hit field
caps / emit clean JSON) — that part is model, not code. But two code defects
made each failure **costlier** than it needed to:

## Defect 1 — nested SDX union cascade (58 error lines for 1 real defect)

`SdxForumActionBatch.actions` was typed as a **nested** union:

```python
actions: list[
    ForumAction            # = Annotated[13-family union, Discriminator("type")]
    | DeclareStance | ReviseStance | FlagContent | ... | SubmitModerationFinding
] = ...
```

Nesting a discriminated union (`ForumAction`) inside another flat union makes
Pydantic's smart-union probe **every base branch** when an SDX action is
present: a single real defect (e.g. an over-length `rationale`) produced a
**58-error cascade** (`union_tag_invalid` / `literal_error` / `extra_forbidden`
across all 22 members). The first 8 of those lines went into the repair
message — pure noise that told the model to "fix" fields that were fine and
buried the one real error.

**S70h proof it was signal, not behavior:** a clean **flat** 22-family
discriminated union (probe `sdx_union_probe3.py`) over the same 68 batches
rejects the **identical accept/reject set** as the nested production model
(valid=1, reject=47, unparse=21 — the 1 "mismatch" vs probe3's hand-rolled
model is the `_batch_constraints` `forum_read`-last validator the probe
omitted). Accept/reject is **byte-identical**; only the error count changes
(58 → 1, mean 1.0 across all rejected batches). A minimal valid
`declare_stance` (alone and mixed with `publish_post`) parses fine on both —
so there was never a routing bug; the tag routes correctly, the cascade was
pure probe-noise.

**Fix:** `SdxForumAction = Annotated[<all 22 members>, Discriminator("type")]`
— a flat union with no nested discriminator. `SdxForumActionBatch.actions`
now uses it. `ForumActionBatch` (flag-off, 13-family) is untouched — its
single-level discriminator never had the cascade.

## Defect 2 — imprecise repair feedback (`format_batch_error`)

The T8.2 repair loop already re-invokes the model with a diagnosis on
`invalid_output`, but two data-exposed defects made the diagnosis
un-actionable for the 27B's dominant failure classes:

1. **JSON-parse context anchored at the wrong end.** The old message sent the
   *first 600 chars* of the broken output — but the 27B's corruption sits
   **mid-document** (parse offsets 4.8k–7k chars into 5–15k responses). The
   model never saw the broken character. Fix: anchor the 160-char context
   window on the decoder's own `pos`, and name the dominant root cause
   (unescaped double quote inside a string value).
2. **Length errors omitted the model's actual length.** `string_too_long`
   read "String should have at most 600 characters" with no idea how long the
   model's value *was* — the repair had to guess how much to trim. Fix: append
   `(your value was N chars; cap is M)` for `string_too_long`/
   `string_too_short`.

Both changes are feedback-text only — they **weaken no constraint** (the
Pydantic model is still the sole arbiter; a repair is accepted only if
fully schema-valid) and are **family/flag lockstep** (the diagnosis re-parses
against the same `SdxForumActionBatch` the validator accepts, §21.5).

## Consequences

- Every r7 `invalid_output` that is a `string_too_long` (≈50% of the residual)
  or a mid-document JSON break (≈31%) now gets a repair message that names the
  exact field, the exact length over the cap, or the exact broken offset —
  which is what lets the 27B converge on the bounded repair budget instead of
  repeating the identical error.
- Measurable: re-run the §23.1 r7 round (attempt 5) on the rebuilt image; the
  §23.3 report's `invalid_output` rate and the per-arm repair-attempt counts
  (`model_calls` where `attempt > 1`) are the before/after. If the rate is
  unchanged, the residual is confirmed model-bound (not feedback-bound).
- `format_batch_error` message text changed — the ADR-SDX-018 lockstep test
  that pinned the cascade class-name was updated to the de-noised signal
  (discriminator is now the field `actions.0.declare_stance.confidence`, not a
  class name); its intent (SDX repair diagnoses the SDX schema, not v2) is
  preserved and strengthened.
- No migration, no schema-shape change, no wire-version bump (v4 stays v4).
  Flag-off dispatch is byte-identical.

## References

- r7 attempt-4 round: `ops/benchmarks/section23/out/r7-forum/` (`0e1ebf7`)
- S70h probes: `~/.hermes/cache/scratch/sdx_union_probe3.py` (flat-vs-nested
  byte-identity), `sdx_union_verify.py` (58→1 error de-noise on the real mixed
  batch)
- T8.2 repair loop: `runtime/workflow.py` (`repair_feedback` wiring),
  `llm/gateway.py` (`AttemptRunner`)
- §21.5 lockstep precedent: ADR-SDX-018, ADR-0066 (family grammar)
