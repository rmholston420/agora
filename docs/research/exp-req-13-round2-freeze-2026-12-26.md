# EXP REQ 13 — round-2 freeze: stale flagging + patch-task arm (2026-12-26)

Frozen before any round-2 fire. Supersedes the unmeasurable parts of
the instrumented grid verdict
(`docs/research/exp-req-13-instrumented-grid-result-2026-12-26.md`).

## Stale flagging (implemented, `variants.mark_stale`)

A transcript record is `stale: true` iff it is a **successful**
`read_file` whose path is **absent from the workspace at capture
time**. This is workspace-grounded, not inferred from prose:

- `renamed` condition: `judge.py` is moved to `judge_renamed.py`, so a
  read of the old path is stale by construction.
- `stale-index+generated`: the planted stale `INDEX.md` / `.stale_index.json`
  assert the pre-rename layout; reading a path the snapshot points at
  that no longer exists is stale.
- `uncommitted`: the file exists (just dirty) — reads are *not* stale.
  Dirtiness is a different axis and is not conflated with staleness.
- Failed reads are never flagged; only successful reads can be stale.

`mark_stale` runs in `burn_variants` after loading records and before
`capture()`, while the workspace still exists. `classify` already
propagates `record["stale"]` into `NavEvent.stale`.

## Patch-task arm (frozen prompts, `variants.PATCH_PROMPTS`)

One edit task per target file, alongside the existing
exact/semantic/fused navigation arms:

- `find-lifecycle-contract`: add a one-line docstring to `is_allowed`
  in `backend/src/agora/contracts/lifecycle.py` (terminal states have
  no outgoing transitions), via `patch`, then report the diff.
- `semantic-lookup`: add a one-line comment above
  `validate_composition` in `backend/src/agora/services/composition.py`
  noting `single_seat` permits exactly one member, via `patch`, then
  report the diff.

`patch_success` is measured by a successful edit-tool record
(`write_file` / `patch` / `edit`) whose path touches the task's
`TARGETS` entry — not by any edit anywhere in the tree. The patch
arm is a separate arm dimension for round 2; it is **not** yet wired
into the burn loop, and the round-2 grid shape (arms × conditions)
must be frozen explicitly at fire time. The prompts are frozen here;
do not edit them without a new freeze note.

## Timing (implemented in the same round)

`duration_ms` / TTFF now come from the coder profile `state.db`
per-message timestamps (`hermes_harness.fetch_event_durations`),
with `session_wall_ms` stamped on every record. The trace export's
single session-stamped timestamp is retained only as a fallback.

## Addendum (2026-12-26 evening): patch arm wired

The patch arm is now wired into `burn_variants` (merged into the
per-task arm dict, prompts unchanged). Round-2 grid shape is frozen
as **2 tasks × 4 conditions × 4 arms** (exact / semantic / fused /
patch) = 32 cells. Verified: full `exp_req_13` suite 60 passed and
the fixture dry-run produces a judge report end to end. The live
fire (#11 in the top-20 queue) still requires the ≥1 h pre-flight.
