# ADR-0025: T6.4 — synthesis validation and the §18.3 partial-closure path

**Status:** accepted (2026-11-22)
**Task:** T6.4 — Synthesis and notebook (spec §17, §18)

## Decisions

1. **§18.2 validation is a pure, verdict-only module (`core/synthesis.py`)**.
   `validate_synthesis(ref, room_id, run_id, claims) -> SynthesisVerdict` takes
   the agent's `SynthesisRef` plus a room-/run-scoped snapshot of claim facts
   (`ClaimFact`: current version, computed status, material objection ids) and
   returns an `ok` flag + machine-readable reason codes. It never mutates the
   ref. The controller (`services/controller.py::_apply_synthesis`) builds the
   snapshot from authoritative state (claims + material objections with
   `open`/`accepted` dispositions, same room, same run) and rejects via
   `DomainError(validation_error)` — which `MutationService.execute()`
   propagates, so the run records a rejected outcome with the reason codes.
   Reason codes: `reference_not_found`, `reference_out_of_run`,
   `stale_claim_version`, `unresolvable_claim_ref`, `unsupported_finding`
   (T-SYN-1 + no-claim-ref), `contested_in_supported` (T-SYN-1),
   `unrepresented_objection` (material-objection representation),
   `too_many_findings` / `too_many_open_questions` (§18.1 re-check —
   defense in depth: `SynthesisRef` already enforces the bounds at Pydantic
   construction, so over-bounds refs can only reach the validator via a
   bypassed model, e.g. `model_construct`).

2. **A failed synthesis is never labeled successful (§18.3).** Before T6.4,
   the phase-exit driver's hard-deadline close path routed EVERY run —
   including one still in SYNTHESIS that had produced no valid artifact —
   through `synthesis_complete → DONE` (the first `phase == SYNTHESIS`
   return in `_advance` made the later hard-deadline branch dead code).
   Now `_close(..., fallback=...)` distinguishes the two closes:
   - **complete** (valid structured synthesis persisted, or ordinary
     research-exhaustion closure): `synthesis_complete → DONE`,
     `stop_reason = synthesis_complete`, room → completed.
   - **fallback** (hard deadline crossed / hard exhaustion at synthesis):
     `synthesis_fallback → AWAITING_OPERATOR`, `stop_reason =
     synthesis_fallback`, room → idle, `RunClosure.partial = True` with the
     deterministic ledger-based gap report (the operator inspects and can
     resume). `protocol.transition` now derives the terminal `stop_reason`
     from the transition reason instead of hardcoding `operator_stop`
     (that label is reserved for the operator stop command, which sets it
     directly and never goes through `transition`).

3. **The §18.3 activation cap counts CREATED synthesis activations (any
   state), cap = 2 (`MAX_SYNTHESIS_ACTIVATIONS` in `runtime/scheduler.py`).**
   A failed synthesis still consumed its allowance, so the run cannot loop
   synthesis forever; past the cap the synthesis wakes stay `pending` and
   the phase-exit driver owns the partial-closure transition. The cap sits
   after the generic run-budget gate and only applies when
   `run.phase == "SYNTHESIS"`.

## Consequences

- The API read surface (`GET /api/runs/{id}/synthesis`) needed no schema
  change: `RunClosure` already carries `phase`/`stop_reason`/`partial`/
  `report`, and the Notebook (`SynthesisNotebook.tsx`) already renders the
  partial badge, phase, stop reason, and the six §18.1 sections in spec
  order.
- The fake-gateway dev path (T-RUN-1) always produces a VALID synthesis, so
  the complete path (DONE) is what e2e exercises end-to-end; the fallback
  path is integration-tested directly (hard deadline crossed at SYNTHESIS).
- e2e T4.6 assertions are unchanged: the fake run still lands
  `completed`/`synthesis_complete`/non-partial.

## Alternatives considered

- Raising the activation cap or making it per-agent: rejected — §18.3 fixes
  the allowance at two synthesis activations per run.
- Closing the fallback run to DONE with `partial=True`: rejected — §18.3
  requires the failure path to enter AWAITING_OPERATOR so the operator
  reviews the partial closure.
