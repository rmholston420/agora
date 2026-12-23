# EXP REQ 04 — 67-pass protocol scoping (2026-12-22)

Status: **protocol specified, artifacts missing — not fire-ready.**
The feasibility triage called 04 "fully specified"; ground truth
says the skeleton is specified in the adjudication/transcript but
no executable artifact exists in the repo. Build first, burn second.

## Row

Appendix A row 04 (motion 04, D3): verdict "Option (c): 2–3 personas
+ one structural axis"; experiment required: "67-pass". Tests whether
the evidence-access structural axis beats repeated sampling on one
local model when compute budget is held constant.

## What exists (adjudication, 2026-12-09, n=1 self-referential)

- **67-pass protocol**: Phase 0 (4 passes, sampling-variance floor)
  → Phase 1 (36: 3 tasks × 3 configs × 4 runs) → Phase 2 (27:
  conditional expansion). Budget held constant across arms;
  plain repeated-sampling baseline included.
- **Phase 1.5 control** (4 passes): isolates the 2-axis confound —
  the cheapest disambiguation (~4 min :8090, pre-registered).
- **Pre-declared flip**: <20% overlap → no change.
- **Profile spec**: display_name/style_label = cosmetic persona;
  evidence_access / tool_permissions / task_decomposition /
  verification_procedure = operationally meaningful; per-field costs
  estimated (persona ~50–200 tokens; verification = extra output
  tokens; decomposition = extra input tokens).

## Unknowns (blockers)

1. **No task set.** The 3 tasks are referenced ("exact task-set
   prompts (L1591)") but no task files exist anywhere in the repo.
2. **No harness.** No driver exists for Phase 0/1/1.5/2; the
   ARA-phase-2 harness is the closest template (salted prompts,
   per-draw records), but 04 needs config arms (persona vs
   structural axis), not prompt arms.
3. **No scoring rubric / inter-rater protocol.** Referenced as
   pre-registered hardening (L1520) but not written down.
4. **Frozen SearXNG cache** (kills the web-state temporal confound,
   L1688) does not exist; the live search lane is stateful.
5. **Axis-selection rule** for divergent diagnostics (L1627) is
   named, not written.
6. **G1 seat-disengagement fix** was attributed to the C-2 seat fix
   and re-tested on A-2; the 67-pass runs use the harness directly,
   but the seat-enforcement state (ADR-0081-style gating) should be
   confirmed before assuming seat structure holds.

## Cheaper path

Phase 1.5 first (~4 min :8090, 4 passes): it disambiguates the
2-axis confound before any 67-pass commitment. If Phase 1.5 shows
no structural-axis signal, Phase 1/2 are moot. Build the harness
around Phase 1.5 only, then expand.

## ETA

Harness + task set + rubric: ~1 day (build, zero GPU). Phase 1.5:
~4 min :8090. Phase 1: hours on :8090 (36 passes, budget-constant).
Phase 2 (27 passes): only if Phase 1 flips toward expansion.
The triage's "2–4 days" is a burn-only estimate; with the build it
is ~2–5 days total.
