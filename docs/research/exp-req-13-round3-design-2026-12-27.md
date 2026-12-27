# EXP REQ 13 — round-3 design: unknown-id exact baseline (2026-12-27)

Design only, unfired. Fixes the two vacuity defects round 2
exposed (`docs/research/exp-req-13-round2-verdict-2026-12-26.md`):
M2 and the flip had no exact unknown-id baseline, and M3's stale
separation failed because the semantic arm never accrued stale
reads. Round 3 changes the *prompts*, not the judge's frozen
metric definitions — `judge.py` already filters TTFF by
`identifier_known` (`_ttff_s(unknown_only=True)`), so an
exact-unknown arm slots in without metric surgery.

## 1. The defect, precisely

Round 2's exact prompt always supplied the file path, so every
exact event was `identifier_known: True` and `ttff_unknown_s`
was the empty-subset `0.0`. The frozen flip
(`fused TTFF-unknown ≤ 0.6 × exact TTFF-unknown`) could never
fire, and M2 compared fused against nothing. Separately,
semantic accrued 0 stale reads: its prompt never sent it to a
planted-stale path, so M3's "positive stale for both RAG arms in
every cell" was unreachable by construction.

## 2. Round-3 grid

2 tasks (`find-lifecycle-contract`, `semantic-lookup`) × 4
conditions (baseline, renamed, stale-index+generated,
uncommitted) × **5 arms** = 40 cells:

- `exact` — unchanged, known identifier in prompt (control).
- `exact-unknown` — **new**: prompt names only the *behavior*
  (e.g. "the lifecycle contract governing debate sessions"),
  never the path. The agent must resolve the file via
  search/glob/grep. Every event is `identifier_known: False`.
- `semantic`, `fused` — unchanged prompts.
- `patch` — unchanged (censused separately, as in round 2).

## 3. Frozen metric changes (minimal)

- **M2** compares fused TTFF-unknown against **exact-unknown**
  TTFF-unknown (not exact). Both subsets are non-empty by
  construction.
- **Flip** threshold: `fused TTFF-unknown ≤ 0.6 × exact-unknown
  TTFF-unknown`, success ≥ 0.95, stale ≤ anchor — unchanged
  otherwise.
- **M3**: stale-generating semantic condition — in the
  `stale-index+generated` condition the semantic arm's index
  contains planted-stale passages for the target file (the
  condition already plants them for fused). The rule (zero stale
  for exact-unknown in every cell; positive stale for semantic
  and fused in the stale condition) is stated *before* firing,
  with the per-cell expectation table written into the freeze
  doc at fire time.

## 4. What does not change

Tasks, conditions, `mark_stale` capture (workspace-grounded,
at capture time), `hermes_harness` (`hermes -p coder -z`),
preflight (fail-closed, 9 gates), judge's M5 cost test
(still vacuous unless index cost is instrumented — recorded,
not silently redefined). Patch arm stays out of `judge()`.

## 5. Fire gates

1. This design frozen + a round-3 freeze doc pinning the
   exact-unknown prompts verbatim and the M3 per-cell table.
2. `variants.py` gains the `exact-unknown` arm; fixture
   dry-run green; full `exp_req_13/` suite green.
3. ≥1 h pre-flight, exclusive :8090, clean tree, day-budget
   reset — same fail-closed preflight as round 2.

## 6. Falsification

If exact-unknown TTFF-unknown beats fused, the index claim is
dead for unknown-id lookup and round 4 is about the index, not
the routing rule. If M3 still fails with a stale-generating
semantic condition, stale flagging does not separate by arm at
any prompt strength and M3 is retired as a metric.
