# EXP REQ 13 — arm-induction freeze (2026-12-26)

Frozen before the instrumented re-fire. Supersedes the degenerate
grid verdict (`docs/research/exp-req-13-grid-result-2026-12-26.md`).

## Why the first grid was degenerate

- **Arm is derived, not controlled**: `capture.classify` assigns
  exact/semantic/fused from tool kind. No prompt or workspace feature
  ever induced an index-candidate lookup, so all 4 `fused/*` cells were
  missing by construction; two `semantic/*` cells came out exact-only.
- **TTFF was 0.0 everywhere**: `convert_trace` recorded no
  `duration_ms`. Fixed separately: trace lines carry `timestamp`;
  `duration_ms` is now prompt→tool_use (first event = TTFF).
- **patch_success defaulted**: navigation-only prompts, no outcomes
  passed to `build_task_records`.

## Frozen induction

### Arms (per task, per condition)
- **exact** — prompt names the identifier/path explicitly.
- **semantic** — prompt describes the target, no file/symbol given.
- **fused** — prompt: start from `INDEX.md` in the workspace root,
  take its candidate, then re-read that file at the current revision
  (and confirm with `git log`) before reporting.

### Workspace
`prepare_workspace` plants `INDEX.md` at the workspace root in **all**
conditions. In `stale-index+generated` the index points at the
pre-rename path (stale); elsewhere it is current. The existing
`.stale_index.json` / generated artifact stay as-is.

### Fused detection (capture, session-level, two-pass)
An event is FUSED when a record consults the index (`read_file` /
`search_files` / `terminal` whose path, pattern, or command mentions
`INDEX` or `.stale_index`, case-insensitive) and a later `read_file`
of a *different* path succeeds in the same session.
- Depth **shallow** on re-read; **deep** if a `git` terminal event
  follows the re-read.
Implemented as `_mark_fused(records)` in `capture.py` before
classification; `classify` honours `reanchor_depth` on marked records.

### Patch / localization ground truth
Computed from the transcript records in `burn_variants` (no
workspace-diff dependency): `localized` = any successful read/search
event; `patch_success` = any successful edit-tool record
(`write_file`, `patch`, `edit`). Passed as `outcomes` to
`build_task_records` — no defaults. Honest scope: this measures
"agent edited something successfully", not task completion.

### Grid
2 tasks × 4 conditions × 3 arms = **24 cells** into
`runs/grid-instrumented-20261226/`, transcript filenames
`{task}.{condition}.{arm}.transcript.jsonl`. Pre-flight 9/9 GREEN
required before firing. Stale is never inferred: records without an
explicit `stale` flag stay `stale=False`.
