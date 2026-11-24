# ADR-0045: T8.5/T8.4 live-debate defect fixes — synthesis rejection must be fed back, and a rejected synthesis must not close green

**Status:** ACCEPTED
**Date:** 2026-11-23
**Fixes:** two defects surfaced by the live **debate** runs on the packaged
stack (T8.2 `01a207d5`, T8.3 gate-fix `01a20aa4-de63`, `qwen3.8-27b-code @
:8090` single slot + real SearXNG). Bug fixes to existing normative behavior —
no spec boundary lifted, no new route/tool/action added, no new table or
column (no migration).

## Context

Both T8.2 (run `01a207d5`) and T8.3 (run `01a20aa4-de63`) closed
`synthesis_complete` with **zero `synthesis_artifacts`** — the
ADR-0043 "green-state ≠ work-done" signature. T8.3's own validation (17
completed activations, 3 claims / 2 objections / 3 posts, **zero gate
timeouts** — the ADR-0044 gate fix worked) still produced the degenerate
close, which isolates the remaining cause to the synthesis path:

**The §18.2 rejection is recorded but never acted on, and never surfaced.**
The `action_outcomes` ledger for run `01a20aa4-de63` carries **4× rejected
`submit_synthesis` rows with `machine_reason='validation_error'`** and 0
accepted. Two independent defects combine to produce the green-but-empty
close:

1. **No repair feedback.** When `_apply_synthesis` (controller.py:1410)
   rejects a synthesis at the §18.2 validation seam, the rejection's
   **reason codes** (e.g. `contested_in_supported`, `unresolvable_claim_ref`)
   are computed server-side but **dropped** — `_record_rejection` writes a
   fixed `machine_reason` string and a `None` `result_ref`. The decision loop
   then rebuilds context for decision+1 and the model re-emits **blind**,
   repeating the same §18.2 violation until the decision budget exhausts. The
   model is never told *why* the synthesis was rejected, so it cannot correct
   it. (Distinct from ADR-0043's *structural* JSON repair feedback, which only
   covers unparseable/malformed batches — not §18.2 *semantic* rejections.)

2. **The close is not artifact-gated.** §18.3: "Never label a failed
   synthesis successful." But the phase-exit driver (`phase_exit.py`) treats
   an exhausted SYNTHESIS phase as `synthesis_complete` unconditionally — a
   run whose every `submit_synthesis` was §18.2-rejected (0 artifacts) still
   closes `completed`/`synthesis_complete`. The degenerate completion is the
   *absence* of a recorded rejection + artifact, not the *presence* of a
   failure — so the driver has no signal to route it elsewhere.

## Decision

Two surgical, spec-faithful changes (the user directed BOTH, not one):

### (A) Repair feedback — feed the §18.2 reason codes back to the model

- **Persist the reasons at the rejection seam.** `_record_rejection`
  (controller.py) now persists the §18.2 **stable reason codes** in the
  rejected outcome's `result_ref` (a detail column — `String(256)`, **no
  migration**). The wire still carries the **fixed** `machine_reason`
  (`validation_error`) only; `result_ref` is server-side detail, never record
  contents, never on the wire (§8.4 honored). Stored as a JSON-serialized
  sorted-unique list of the stable codes; idempotent (a replay overwrites the
  same value).
- **Surface them in the synthesizer's next context.** `context_loader` gains
  `_latest_synthesis_repair`, which reads the activation's most recent
  rejected `validation_error` outcome and, if its `result_ref` carries reason
  codes, renders them via `synthesis_repair_text` (core/synthesis.py) into the
  **already-existing-but-never-populated** `ContextInputs.repair_feedback`
  slot (row 9 "repair", trusted server structure — not escaped data). Gated on
  `Role.synthesizer` (only the synthesizer can have such an outcome) so the
  common path takes no extra query. `core/synthesis.py` gains
  `synthesis_repair_text(reasons)` + `SYNTHESIS_REPAIR_GUIDANCE` mapping each
  stable §18.2 code to a human-readable meaning + a concrete fix.

  The net effect: after a §18.2 rejection, the synthesizer's next decision
  carries "Your previous submit_synthesis was REJECTED … `-
  contested_in_supported: <meaning>. Fix: <how to resolve>`" — so the model
  re-emits **informed** instead of blind.

### (B) Artifact-gated close — a rejected synthesis never closes green

- `phase_exit.py` SYNTHESIS close now consults `_synthesis_rejected`: if the
  run has a **recorded rejected `submit_synthesis`** (`machine_reason =
  validation_error`) **and no `synthesis_artifacts`**, the close mode is
  `synthesis_rejected` (alongside the existing `hard_deadline` path), routing
  to **`synthesis_fallback` → `AWAITING_OPERATOR`** (partial) instead of
  `synthesis_complete`. The keying is *attempts-and-rejected-and-no-artifact*,
  not a raw artifact count: a run that **never** emitted `submit_synthesis`
  (the fake/T4.6 gap-report closure path) has no `validation_error` outcome,
  so the gate does not fire and that path stays `synthesis_complete`.

### T8.4: the assess verdict↔target_type rule is now model-visible

The T7.4/ADR-0033 `action_schema_text()` is the single source of the action
grammar the model is told in production and the §21.5 probe. RERUN 2's
`invalid_output` census showed ~3× were the **assess cross-field rule**
(verdict must match `target_type`) that lives **only** as a Pydantic
`model_validator` and is **invisible in the JSON schema** the model sees. T8.4
adds that rule to `action_schema_text()` — `claim`/`evidence` →
`supported`/`partially_supported`/`not_supported` only; `objection` →
`upheld`/`dismissed` only — so the model knows it **up front** instead of
discovering it via rejection. The validator (already correct) is pinned by a
parametrized unit test so it cannot regress, and the schema text is pinned to
carry the rule (probe/production stay in lockstep per ADR-0033).

**Scope note (honest):** the T8.4 plan originally also included a `parse_batch`
pre-validation normalization (moving a mid-batch `tool_request` to the end
before `model_validate`). On re-reading `policy.py` + `actions.py`, that
"normalization" would **silently convert a structural rejection into an
accept** — the `tool_request must be last` constraint is spec-mandated
(`ActionBatch._batch_constraints` enforces it, the schema text states it, and
the T-ACT-1 matrix tests pin the rejection). Normalizing it away contradicts
the documented T-ACT-1 contract and would break those tests. And RERUN 2's
census showed `tool_request-mid-batch` was 1×/~99 (negligible) — not a real
defect class. **So that half is dropped as spec-unfaithful; T8.4 is the
schema-text rule + the validator pin.** Recorded here so the decision is
durable and not silently reverted later.

## Consequences

- **A §18.2-rejected synthesis can now self-correct.** The synthesizer sees
  the exact reasons on its next decision; a fixable rejection no longer
  guarantees budget exhaustion.
- **A run whose synthesis was rejected (0 artifacts) closes honestly** —
  `synthesis_fallback` / `AWAITING_OPERATOR` (partial), never green. §18.3
  ("Never label a failed synthesis successful") is now enforced at the close.
- **The fake/T4.6 and e2e paths are untouched by (B):** they never emit
  `submit_synthesis`, so there is no `validation_error` outcome, so the gate
  stays off — `synthesis_complete` (gap-report) is preserved. e2e-safe by
  construction.
- **No schema change.** `result_ref` (String(256)) and the existing
  `ContextInputs.repair_feedback` slot are both reused; `SYNTHESIS_REPAIR_GUIDANCE`
  + `synthesis_repair_text` are pure additions in core/synthesis.py.
- **Fairness note:** the packaged image still runs the pre-fix code; the fix
  applies from the next image rebuild (post-commit ops step). The two
  degenerate runs stand as evidence for the bug, not as a model-quality
  verdict.
- **Residual, accepted:** §18.2 rejections can still exhaust the decision
  budget if the model cannot correct them (a genuine model ceiling) — but it
  now does so *having been told the reasons*, and the run closes
  `synthesis_fallback`, not a false `synthesis_complete`.

## Tests (targeted, no mocks where a real seam exists)

- `tests/unit/test_synthesis_validation.py` (+5): `synthesis_repair_text`
  empty→None, per-code meaning+fix carried, dedupe/order preserved, unknown
  code degrades not fails, and every `validate_synthesis`-emittable code has
  guidance (no silent degradation for a known code).
- `tests/integration/test_controller.py` (+1, live DB): the full chain — a
  §18.2-rejected `submit_synthesis` persists its reason codes in the rejected
  outcome's `result_ref` (wire `machine_reason` still the fixed code) and the
  context loader surfaces them as trusted `repair_feedback` in the
  synthesizer's next decision.
- `tests/integration/test_phase_exit_t46.py` (+1, live DB): a run whose
  synthesizer activation has a rejected `submit_synthesis` (no artifact) closes
  `AWAITING_OPERATOR` via `synthesis_fallback`, **not** `synthesis_complete`.
  The pre-existing `synthesis_complete` seed (no worker/model, no `submit_synthesis`)
  is untouched and stays green.
- `tests/unit/test_policy.py` (+15): parametrized `assess` verdict↔target_type
  (7 valid + 7 invalid, validator pinned) + `action_schema_text()` carries the
  rule (probe/production lockstep).
- GATE: ruff check + format clean (6 src files), mypy clean (6 touched files),
  unit 907 passed (test_policy + test_synthesis_validation + test_context),
  targeted integration 77 passed (test_controller + test_phase_exit_t46 +
  test_synthesis_cap_t64 + test_gateway + test_context unit). **Full canonical
  suite + e2e: NOT RUN at commit time** — the dev DBOS executor is held by the
  in-flight live debate, so the long integration/e2e specs cannot run safely
  alongside it; they run at the post-debate checkpoint.
