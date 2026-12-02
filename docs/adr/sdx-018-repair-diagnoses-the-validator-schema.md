# ADR-SDX-018 — The repair prompt diagnoses the schema the validator accepts

**Status:** Accepted (SDX §21.5 repair-diagnosis lockstep fix, 2026-12-01)
**Supersedes:** nothing (narrows the repair-diagnosis rule; the validator and the
capability probe are unchanged — this brings the third leg into step with them).

## Context

When a forum agent's action batch fails **structural** validation, the worker
feeds a compact, model-readable diagnosis back into the model's next context
bundle so it can self-correct (the ADR-0043 repair pattern). The diagnosis is
produced by `format_batch_error` (`policy.py`), which re-parses the raw batch
against a Pydantic model and renders the `ValidationError` field paths.

Spec §21.5 is a **lockstep rule**: the validator, the repair prompt, and the
capability probe must all describe the **same** action grammar for a given
feature-flag state, or the model is taught one schema and then diagnosed
against another — it is told to remove an action it was explicitly told to
emit, which drives it into a repair loop it cannot escape.

Two of the three legs were already SDX-aware:

* **Validator** — `_forum_batch_validator(b, sdx=...)` (`workflow.py:176`)
  parses against `SdxForumActionBatch` (wire **v4**, stance family + the 7
  moderation actions) when `AGORA_FEATURE_SOCIAL_DYNAMICS` is on, and
  `ForumActionBatch` (wire v2, 13-family) when it is off.
* **Probe** — `capability_tests.py` builds the v4 grammar byte-identically via
  `forum_action_schema_text(sdx=settings.AGORA_FEATURE_SOCIAL_DYNAMICS)`.

The **repair diagnosis** was the one that lagged: `format_batch_error`
**hardcoded `ForumActionBatch` (v2)** and had no `sdx` parameter. So in the
live dev stack (`AGORA_FEATURE_SOCIAL_DYNAMICS=1`) a forum agent that emitted a
structurally-invalid v4 batch got a diagnosis built from the *wrong* schema.
Because the v2 model has **no** stance variant, a perfectly valid `declare_stance`
action was re-rended as `Input tag 'declare_stance' … does not match any of the
expected tags: 'publish_post', 'set_reaction', …` — i.e. the repair prompt told
the model to **drop an action it was taught to emit**, and the message's "fix
those exact fields" footer pointed at fields that were never wrong.

This is the §21.5 fidelity defect class, and it is exactly the "feed the wrong
Pydantic path into the repair prompt" failure mode the top-5 item #1 named.

## Decision

`format_batch_error` gains an `sdx: bool = False` parameter. When `forum` and
`sdx` are both set it re-parses against `_forum_batch_model(True)`
(`SdxForumActionBatch`, wire v4); otherwise it keeps the existing behaviour
(`ForumActionBatch` v2 for a forum batch, `ActionBatch` v1 for research). The
default `sdx=False` preserves every existing call site byte-for-byte.

The single call site in `run_model_step` (`workflow.py`) threads the flag
through from the same source the validator already reads:

```python
repair_feedback = (
    (lambda b: format_batch_error(
        b, forum=True, sdx=bool(settings.AGORA_FEATURE_SOCIAL_DYNAMICS)))
    if is_forum else format_batch_error
)
```

So validator, repair prompt, and probe now all key off the same flag — the §21.5
lockstep holds for both flag states.

### Why this is safe

* `sdx=False` (the default, and the value whenever SDX is off) is a byte-for-byte
  no-op: the v2/v1 diagnosis is unchanged, so research families and the SDX-off
  forum path see zero behaviour change.
* `sdx=True` only fires when the **validator is already** parsing the same v4
  model, so the diagnosis now diagnoses what the validator actually checked —
  never a stricter or different schema. A batch the validator accepts now
  returns `None` (nothing to repair) instead of a false diagnosis.
* No schema migration, no prompt-grammar change, no probe change.

## Verification

* **Regression pins** (`tests/unit/test_forum_execution_soc66.py`, ADR-SDX-018
  block): a valid v4 stance batch is accepted by `format_batch_error(sdx=True)`
  (returns `None`) while the legacy path rejects it with the spurious "unknown
  tag" line; a genuinely-invalid v4 batch is diagnosed against the SDX schema
  (`DeclareStance` variant named, real field `confidence` surfaced) whereas the
  legacy path names no SDX variant; feature-off (`sdx=False`) still uses v2; and
  the validator and the repair diagnosis **agree** on both a valid and an invalid
  v4 batch (the §21.5 invariant). 904/904 unit tests green; ruff check + format
  + mypy (src) clean.
* **Live proof on :8090** (`qwen3.8-27b-code`, single real completion): a forum
  agent prompted with the production v4 grammar emitted a valid v4 batch
  containing a `declare_stance` action. The production SDX validator **accepted**
  it; `format_batch_error(sdx=True)` returned **None** (no spurious repair); the
  legacy `format_batch_error(sdx=False)` fired the false
  `Input tag 'declare_stance' … does not match any of the expected tags`
  message that the pre-fix path would have fed back and sent the model to delete
  the stance. Verdict: **PASS** — the defect and the fix are demonstrated against
  the live model, not a fixture.

## Consequences

* SDX forum agents no longer receive a self-contradictory repair prompt: a valid
  v4 batch (stances + moderation actions) is not re-reported as an unknown tag,
  so the structural-repair loop converges instead of nudging the model off a
  correctly-emitted action.
* The repair prompt, validator, and capability probe are once again a single
  §21.5 surface for both flag states; any future grammar that diverges one leg
  from the others is now caught by the lockstep regression pin.
