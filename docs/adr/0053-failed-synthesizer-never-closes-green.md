# ADR-0053 — §18.3: a failed synthesizer never closes green

**Date:** 2026-11-24
**Status:** Accepted

## Context

Spec §18.3 (line 1357): *"After failure or hard exhaustion, render a
deterministic ledger-based partial report … enter `AWAITING_OPERATOR`. …
Never label a failed synthesis successful."*

The driver already routes two failed-synthesis shapes through the fallback
close (`synthesis_fallback` → AWAITING_OPERATOR): hard deadline exhaustion
(T6.4) and a §18.2 gate-rejected synthesis (T8.5 — a recorded
`machine_reason='validation_error'` outcome with no artifact).

The smoke run `01a20d8d-7faa` (2026-11-24) exposed a third shape the
predicate did not catch: the synthesizer activation **failed outright** —
all 3 attempts were `invalid_output` (the 27B JSON-corruption class,
ADR-0052), the workflow died, and **no `action_outcome` row was ever
written** (the batch never parsed, so the §18.2 gate never ran). The
gate-rejection count was 0, so `_synthesis_rejected` returned False and the
run closed `synthesis_complete` → **DONE** with **0 synthesis artifacts** —
a failed synthesis labeled successful, exactly what §18.3 forbids.

The distinguishing signal that must be preserved: the T46-ADVANCE fake chain
seeds a synthesizer **member** but runs **no activation**, and legitimately
closes `synthesis_complete` (labeled `partial: True`). A completed
synthesizer (yielded, or a labeled-partial close) also closes
`synthesis_complete`. Only a *failed* synthesizer with no artifact is a
failed synthesis.

## Decision

`_synthesis_rejected` (phase_exit.py) now treats two fingerprints as
independent OR'd conditions, with `artifacts > 0` short-circuiting to
"complete":

- **gate rejection** — a recorded `machine_reason='validation_error'`
  `action_outcome` for the run (T8.5, unchanged), OR
- **synthesizer workflow death** — an activation with
  `state='failed'` belonging to an `agents.default_role = 'synthesizer'`
  (new, `_synthesizer_failed`).

Either fingerprint + zero `synthesis_artifact` → `rejected_synthesis` mode →
`synthesis_fallback` close (AWAITING_OPERATOR, partial, never green). A
failed activation with an artifact, a completed synthesizer, or a run that
never ran one returns False (stays `synthesis_complete`).

The role is resolved via `agents.default_role` (the join key the driver
already trusts), not a free-text agent name.

## Evidence

- Smoke run `01a20d8d-7faa` (packaged DB): synthesizer activation
  `01a20d93-0a34` `state='failed'` (`workflow dead`), 0 `action_outcome`
  rows, 0 `synthesis_artifact` → new predicate returns True → fallback close.
- New integration test `test_failed_synthesizer_enters_awaiting_operator`
  seeds the exact shape (failed synthesizer activation, no outcome, no
  artifact) and asserts AWAITING_OPERATOR / `synthesis_fallback` /
  `partial: True`.
- `test_phase_exit_t46.py` 8/8 green (the T46-ADVANCE `synthesis_complete`
  case and the T8.5 rejected-synthesis case both preserved);
  test_protocol_t37 + test_controller + test_publication_t61 +
  test_transitions = 347 passed. ruff + mypy clean.

## Consequences

- A run whose synthesis produced nothing valid is now *always* labeled
  partial / awaiting-operator, never `synthesis_complete`/DONE. Closes the
  last known §18.3 hole after ADR-0048 (placement) and T8.5 (gate-reject).
- Combined with ADR-0052 (salvage), the two smoke-run failure causes are
  addressed end-to-end: the salvage rescues structurally-corrupted but
  intended batches (so the synthesizer no longer dies on a tail fumble), and
  this ADR guarantees that any synthesis that *does* still fail is labeled
  failed, not successful.
- No behavior change for the fake/test chains: they run no failed
  synthesizer activation, so they continue to close `synthesis_complete`.
