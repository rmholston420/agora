# EXP REQ 13 — instrumented grid result (2026-12-26)

Artifact: `ops/research/exp_req_13/runs/grid-instrumented-20261226/`
(`judge_report.json`, `navigation.jsonl`, 24 transcripts). Fire: `GRID2 rc=0`
(first attempt `GRID2 rc=1` on an empty transcript — zero-tool-call session;
fixed in `a703f50`: empty transcript = recorded miss, resume-safe burn;
resumed run `proc_aedb4cabb906` completed `GRID2-RESUME rc=0`).

## What fired

24/24 cells (2 tasks × 4 conditions × 3 arms), 79 events, 24 sessions.
Tools used: `read_file` 41, `terminal` 26, `search_files` 12. Zero edit
events. No empty transcripts in the final artifact.

## What the instrumentation proved

- **Fused arm now fires.** 10 sessions produced a fused (index-consult →
  live re-read) event — all 8 fused-prompt cells plus 2 others that used
  the planted `INDEX.md` unprompted. Reanchor depth: 7 shallow, 3 deep.
  The first grid's "fused never fires" gap is closed.
- **Semantic arm produces semantic events** (14 semantic-kind events);
  the judge no longer reports missing cells (`missing_cells: []`).

## What remains unmeasurable — by construction, not by fire failure

- **TTFF is structurally 0.0.** Every one of the 24 transcripts carries
  exactly one distinct `timestamp` value: `hermes sessions export
  --format trace` stamps the session start on every line. The #2 wiring
  (`convert_trace` → `duration_ms` from first-line timestamp) is correct,
  but the source format has no per-event timing. Next lever: harness-side
  wall-clock capture around the `hermes -z` invocation (or per-message
  timestamps from the profile `state.db`), not another export-format fix.
- **patch_success 0.0.** All prompts are navigation-only; no
  `write_file`/`patch` events occurred in any cell. Measuring patch
  success needs edit tasks with a ground-truth predicate.
- **stale_errors 0.** No transcript record carries a `stale` flag and no
  detection path sets one. Staleness is unmeasured, not absent.
- **localization_rate 1.0 is a weak proxy.** `_outcomes_from_records`
  marks a session localized if any `read_file`/`search_files` succeeded —
  it does not check the target file/symbol. Every session read something
  successfully; target-file grounding was not measured.

## Judge verdicts (artifacts of the degenerate metrics, not findings)

- `structural_m3`: NOT CONFIRMED
- `unknown_id_m2`: NOT CONFIRMED
- `cost_m5`: WITHIN SAVINGS — vacuous: `index_cost_units` is 0.0 for all
  records and all TTFF deltas are 0.0.
- `flip`: hold (a) for known-id; routing rule unresolved

## Bottom line

The instrumented fire is a clean, complete fire with working arm
induction. It does **not** discriminate the arms on TTFF, patch success,
or staleness — those need harness-side timing, edit-task ground truth,
and a stale-flagging path respectively. Do not re-fire until at least
one of those levers lands; re-firing the same design reproduces the
same zeros.
