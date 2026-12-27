# EXP REQ 13 — round-2 verdict (2026-12-26)

Live fire: `ops/research/exp_req_13/runs/grid-round2-20261226/`
(32 cells: 2 tasks × 4 conditions × 4 arms; 32 transcripts +
`navigation.jsonl` (104 events) + `judge_report.json`).
Preflight 9/9 GREEN before firing; judge report produced by the
burn itself. This doc reads the judge's frozen rules, not raw
counts, and adds the separate patch-arm census the judge does not
score.

## Judge verdict (`judge_report.json`)

| Arm | Records | Localization | TTFF-unknown (s) | TTFF-all (s) | Stale errors | Patch-success rate | Index cost |
|---|---|---|---|---|---|---|---|
| exact | 32 | 1.000 | 0.000 | 50.68 | 22 | 0.250 | 0.0 |
| semantic | 24 | 1.000 | 36.68 | 36.68 | 0 | 0.208 | 0.0 |
| fused | 20 | 1.000 | 58.40 | 58.40 | 9 | 0.400 | 0.0 |

- **Structural M3: NOT CONFIRMED.** The rule requires zero stale
  reads for exact in every cell and positive stale for both RAG
  arms in every cell. Exact accrued 22 stale errors (stale by
  condition: uncommitted 10, stale-index+generated 9, baseline 7,
  renamed 5 — 31 stale of 104 events in `navigation.jsonl`),
  semantic accrued 0. The stale signal is real and workspace-
  grounded (`mark_stale`), but it does not separate by arm the
  way the frozen rule requires: the exact arm read planted-stale
  paths too.
- **Unknown-ID M2: NOT CONFIRMED.** Exact has no unknown-identifier
  subset (every exact event was `identifier_known: True`, so
  `ttff_unknown_s` is the empty-subset 0.0), while fused TTFF-
  unknown (58.40 s) exceeds semantic (36.68 s). There is no
  exact baseline to beat.
- **Cost M5: WITHIN SAVINGS.** `index_cost_units` is 0.0 for all
  three arms in this grid, so the cost test is vacuous here, not
  evidence for or against the index.
- **Flip: `hold (a) for known-id; routing rule unresolved`.**
  The frozen flip needs fused success ≥ 0.95, fused TTFF-unknown
  ≤ 0.6× exact, and fused stale ≤ the anchor stale rate (0.2981).
  Fused patch-success is 0.400 and its TTFF-unknown is the worst
  of the three arms. All 104 events succeeded, so this is a
  latency/staleness verdict, not a capability failure.

## Patch-arm census (judge does not score this arm)

8/8 patch transcripts contain exactly one `patch` tool call, and
all 8 succeeded — 100% edit success when the task names the
target file. The judge's `patch_success_rate` for exact/semantic/
fused is a different accounting unit (per `ArmRecord`, not per
patch call), so the patch arm is not ranked against it here.
What it establishes: the edit itself is reliable; the losses in
the navigation arms are in finding the file, not editing it.

## What round 2 settles

- Stale flagging is now measurable and fires in practice (31/104
  events), closing the "unmeasurable by construction" gap from
  the instrumented grid. It does not confirm the structural
  M3 hypothesis.
- The exact arm's TTFF-unknown baseline does not exist because
  the exact prompt always supplies a known identifier; M2 and
  the flip need a design where exact must also resolve an
  unknown id, or the unknown-id comparison is vacuous.
- Localization is 1.000 for every arm — the grid distinguishes
  arms on time and staleness only.
- Next lever is instrumentation/design (an unknown-id exact
  baseline; a stale-generating semantic condition), not another
  burn of the same grid.
