# EXP REQ 13 completion grid — fired, degenerate measurement (2026-12-26)

Artifact: `ops/research/exp_req_13/runs/grid-20261226/`
(8 cells: 2 tasks × 4 conditions; 36 events; `GRID rc=0`).

## What the grid actually measured

- All 8 cells produced transcripts. `localization_rate` = 1.0 for
  exact (8 sessions) and semantic (2 sessions) — the agent found the
  target file in every cell, including renamed / uncommitted /
  stale-index conditions.
- Events are navigation-only: `search_files`, `read_file`, `git`
  terminal calls. No edits, no index/RAG tool, no re-anchoring.

## Why the judge is INCOMPLETE (not a failure of the fire)

- **Fused arm never fires.** Arm is derived from tool kind in
  `capture.classify`, not controlled by the burn. No prompt/workspace
  feature induces an index-candidate lookup re-anchored to the live
  revision, so all 4 `fused/*` cells are missing by construction.
- **Semantic cells partial.** Sessions in `semantic/baseline` and
  `semantic/uncommitted` produced only exact-kind events, so no
  semantic TaskRecord exists for them.
- **TTFF degenerate.** `trace_import.convert_trace` records no
  `duration_ms`, so every `ttff_*` is 0.0 — Metric 2 unmeasurable.
- **Stale never flagged.** No transcript record carries an explicit
  `stale` flag (never inferred, by design), so Metric 3 reads 0.
- **Patch success unmeasured.** `build_task_records` defaults
  `patch_success=False` when no outcome is supplied; the harness
  runs navigation prompts, not patch tasks.

## Verdict

The completion grid proves the live path end-to-end (clone →
mutate → `hermes -p coder` → trace → capture → judge) and that
localization survives all four workspace-state conditions. It does
**not** judge Metrics 2–5 or the flip rule — those need arm control
(prompt-level arm induction or a dedicated index tool), TTFF
timestamps from the trace, and patch-task prompts with ground-truth
outcomes. Next lever is instrumentation, not another fire.
