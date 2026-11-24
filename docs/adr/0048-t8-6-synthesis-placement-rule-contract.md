# ADR-0048 — Synthesis placement rule (T-SYN-1) added to the action contract; misleading repair hint corrected

- Status: accepted
- Date: 2026-11-24
- Supersedes: —
- Complements: ADR-0046 (json_object), ADR-0047 (ref-shape contract), ADR-0043 (green-state ≠ work-done)
- Spec anchors: §18.2 (synthesis validation), §13.3 (claim computed status), §21.5 (single grammar source)

## Context

RERUN-6 (clean run: 3 real claims, 0 search failures) closed
`synthesis_fallback` / 0 artifacts even though the synthesizer **parsed fine on
every activation** — zero ref-shape errors (ADR-0047 holding). Both synthesis
decisions were rejected by §18.2 `validate_synthesis`:

- decision 1: `["contested_in_supported", "unrepresented_objection"]`
- decision 2 (post-repair): `["contested_in_supported"]`

Ground truth for that run (`claim_versions.computed_status`): claim1 v1
`contested` (1 open objection), claim2 v1 `proposed` (0 objections), claim3 v2
`proposed` (1 open objection). **No claim computed `supported`.** The validator
(synthesis.py, `_SUPPORTED_OK_STATUSES = {"supported"}`) accepts a
`supported_findings` entry only when backed by a `supported` claim whose live
objections are carried in `objection_ids`. With no supported claims, the ONLY
passing synthesis has an **empty** `supported_findings`.

Two contract defects, both the ADR-0047 class (the wire contract demands a
decision the grammar never describes):

1. **Placement rule absent from the grammar.** The model saw the statuses in
   context (`status=contested`, `status=proposed` — the context bundle's only
   status tokens) yet placed its two strongest findings in
   `supported_findings`, citing the `contested` and `proposed` claims. Nothing
   in `action_schema_text()` said what "supported" requires.
2. **The T8.5 repair hint was affirmatively misleading.** The
   `contested_in_supported` fix text read *"move it to contested_or_unresolved,
   or reference a claim version without a material objection"* — but claim2 had
   ZERO open objections and still computed `proposed`. Decision 2 shows the
   model followed exactly that wrong hint: it moved claim1 to
   contested_or_unresolved but kept claim2 in `supported_findings` → rejected
   again → `synthesis_fallback`.

## Decision

Both changes in the two existing single-source locations (no schema, model, or
validator change):

1. `core/actions.py::action_schema_text()` — the `submit_synthesis` block gains
   the placement rule, verbatim semantics of the validator: a
   `supported_findings` entry is accepted only if it cites a claim whose
   `status=` in the claims section is EXACTLY `supported`; `contested`/`proposed`
   never qualify; a supported finding must list that claim's open objection ids
   in `objection_ids`; findings backed only by non-supported claims belong in
   `contested_or_unresolved`; **`supported_findings` may be EMPTY when no claim
   computed `supported` — that is the correct synthesis for such a run, not a
   failure**.
2. `core/synthesis.py::SYNTHESIS_REPAIR_GUIDANCE["contested_in_supported"]` —
   the fix text now states the actual rule (status exactly `supported`; a
   contested/proposed claim never qualifies *even with no open objections*)
   instead of the "without a material objection" phrasing that produced the R6
   decision-2 rejection.

## Evidence

Deterministic replay (`/tmp/r6_replay.py`) through the real `validate_synthesis`
with the real R6 claim snapshot (ids, versions, statuses, open objection ids
from the DB; the R6 model batches from `model_calls`):

- R6 decision 1 as emitted → rejected `["contested_in_supported",
  "unrepresented_objection"]` (reproduces live).
- R6 decision 2 as emitted → rejected `["contested_in_supported"]` (reproduces
  live, incl. the misleading-hint trap).
- Corrected placement per the new grammar (empty `supported_findings`; substance
  in `contested_or_unresolved`; open objections represented) → **passes**.
- Control: a `supported` claim with its objection carried in `objection_ids`
  still passes — the rule is not "supported_findings must be empty".

Gates: ruff + format + mypy clean; 313 targeted unit tests green (incl. two new
regression pins: the grammar carries the placement rule; the repair hint no
longer contains "without a material objection" and states "exactly
'supported'").

## Spec faithfulness

§18.2's rules are unchanged — this ADR only makes the model *told* what §18.2
already enforces (the ADR-0047 pattern: contract completeness, not policy
change). §13.3 statuses are already rendered in context; the grammar now maps
them to the placement decision. §21.5 single-source lockstep holds: production
dispatch and the capability probe both derive from `action_schema_text()`.
No model swap; Qwen3.8-27B ceiling respected.

## Consequences

RERUN-7 (fresh room, rebuilt image, sidecar co-recreated) is the live
confirmation: expect `synthesis_artifacts > 0` — either grounded in supported
claims (if the debate produces one) or a correct empty-`supported_findings`
synthesis (if it does not). Either closure is a genuine synthesis, not a
fallback. Then the §23 three-arm benchmark runs on a stack whose synthesis path
is live-verified.

## RERUN-7 measurement (2026-11-24, run `01a20cee-0503`, room `01a20cee-0496`)

**CONFIRMED — full green closure.** 95 calls, 20 invalid (~21%), 1 http
(ReadTimeout, non-terminal), 0 `transfer_error`. The debate produced 5 claims
(4 `supported`, 1 `contested` — the stronger branch than R6's zero-supported)
and 3 objections (1 upheld, 2 resolved via revision). Both synthesizer
decisions **accepted** by §18.2 (R6: 2/2 rejected); run closed
`completed | synthesis_complete` (R6: `synthesis_fallback`). 2 artifacts, each
**4 supported + 1 contested findings** — grounded on the supported claims, the
contested claim parked in `contested_or_unresolved` (the predicted behavior,
both branches of the placement rule now live-verified: R6 empty-supported
rejection-repro, R7 grounded-supported acceptance).

Invalid classes (all 20): 8× `JSON_PARSE` (json_object soft-mode ceiling) + 12×
other `PYDANTIC_SHAPE` — **0 ref-shape, 0 placement-rule** rejections. The
synthesis residual is closed: three consecutive clean-run synthesis attempts
(R5 confounded-but-parsing, R6 placement-rejected, R7 accepted×2) show the
contract now states everything §18.2 enforces.
