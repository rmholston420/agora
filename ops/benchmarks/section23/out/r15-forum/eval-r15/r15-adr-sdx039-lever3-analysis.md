# §23.4 attempt-15 ADR-SDX-039 Lever 3 truncation-salvage analysis (full n=3 cap-70, panel/solo n=1)

- **Runs:** 5 (unsuccessful runs included)
- **Code revision:** c644c1f
- **Source:** `/home/rmholston/dev/agora/ops/benchmarks/section23/out/r15-forum/eval-r15/eval-01a24d6e-fdb6.csv`

> A ledger `supported` label is **not** objective truth (§23.2). Seeding does **not** prove deterministic live inference (§23.3).

## Per-arm metrics (mean + min–max spread over repeats)

### accuracy

| metric | solo | panel | full |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| quote verified rate (exact+normalized) | not observed | not observed | not observed |
| unsupported synthesis-finding rate | not observed | not observed | not observed |
| auditor support rate (ledger label, NOT truth) | not observed | not observed | not observed |
| material-disagreement preservation | not observed | not observed | not observed |
| total synthesis findings | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |

### cost

| metric | solo | panel | full |
|---|---|---|---|
| tokens per supported finding | not observed | not observed | not observed |
| tokens total (in+out) | 1167082.000 (n=1) | 1079804.000 (n=1) | 2688612.333 (2035453.000–3575634.000) |
| wall seconds | 2706.358 (n=1) | 3007.000 (n=1) | 7353.783 (6743.363–8149.219) |

### robustness

| metric | solo | panel | full |
|---|---|---|---|
| invalid-output rate | 0.024 (n=1) | 0.025 (n=1) | 0.014 (0.000–0.029) |
| tool failure rate | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| model calls (physical) | 42.000 (n=1) | 40.000 (n=1) | 94.333 (69.000–133.000) |
| repairs | 1.000 (n=1) | 1.000 (n=1) | 1.000 (0.000–2.000) |

### forum_quality

| metric | solo | panel | full |
|---|---|---|---|
| stance position diversity (positions/stances) | 0.600 (n=1) | 0.250 (n=1) | 0.455 (0.364–0.500) |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.000 (n=1) | 0.030 (0.000–0.091) |
| interaction density (edges/posts) | 0.026 (n=1) | 0.086 (n=1) | 0.026 (0.010–0.037) |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| attention HHI (concentration — lower is better) | 0.396 (n=1) | 0.250 (n=1) | 0.235 (0.039–0.418) |
| author-activity Gini (inequality — lower is better) | 0.327 (n=1) | 0.250 (n=1) | 0.355 (0.324–0.393) |
| modularity (community structure) | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| burst score | 1.429 (n=1) | 1.000 (n=1) | 1.293 (1.200–1.429) |
| posts (total) | 39.000 (n=1) | 35.000 (n=1) | 73.333 (54.000–103.000) |
| stances (declared) | 5.000 (n=1) | 12.000 (n=1) | 7.000 (4.000–11.000) |
| interaction edges | 1.000 (n=1) | 3.000 (n=1) | 1.667 (1.000–2.000) |

## Does discussion buy accuracy? (§23.4)

### panel vs solo

| metric | solo | panel | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (n=1) | flat |
| total synthesis findings | 0.000 (n=1) | 0.000 (n=1) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 1167082.000 (n=1) | 1079804.000 (n=1) | discussed arm lower |
| wall seconds | 2706.358 (n=1) | 3007.000 (n=1) | discussed arm higher (worse) |
| stance position diversity (positions/stances) | 0.600 (n=1) | 0.250 (n=1) | discussed arm lower (worse) |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.000 (n=1) | flat |
| interaction density (edges/posts) | 0.026 (n=1) | 0.086 (n=1) | discussed arm higher — **within run-to-run variability** |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (n=1) | flat |
| attention HHI (concentration — lower is better) | 0.396 (n=1) | 0.250 (n=1) | discussed arm lower — **within run-to-run variability** |
| author-activity Gini (inequality — lower is better) | 0.327 (n=1) | 0.250 (n=1) | discussed arm lower — **within run-to-run variability** |
| modularity (community structure) | 0.000 (n=1) | 0.000 (n=1) | neutral |
| burst score | 1.429 (n=1) | 1.000 (n=1) | neutral |
| posts (total) | 39.000 (n=1) | 35.000 (n=1) | neutral |
| stances (declared) | 5.000 (n=1) | 12.000 (n=1) | neutral |
| interaction edges | 1.000 (n=1) | 3.000 (n=1) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

### full vs solo

| metric | solo | full | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| total synthesis findings | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 1167082.000 (n=1) | 2688612.333 (2035453.000–3575634.000) | discussed arm higher (worse) |
| wall seconds | 2706.358 (n=1) | 7353.783 (6743.363–8149.219) | discussed arm higher (worse) |
| stance position diversity (positions/stances) | 0.600 (n=1) | 0.455 (0.364–0.500) | discussed arm lower (worse) |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.030 (0.000–0.091) | discussed arm higher — **within run-to-run variability** |
| interaction density (edges/posts) | 0.026 (n=1) | 0.026 (0.010–0.037) | discussed arm higher — **within run-to-run variability** |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| attention HHI (concentration — lower is better) | 0.396 (n=1) | 0.235 (0.039–0.418) | discussed arm lower — **within run-to-run variability** |
| author-activity Gini (inequality — lower is better) | 0.327 (n=1) | 0.355 (0.324–0.393) | discussed arm higher (worse) — **within run-to-run variability** |
| modularity (community structure) | 0.000 (n=1) | 0.000 (0.000–0.000) | neutral |
| burst score | 1.429 (n=1) | 1.293 (1.200–1.429) | neutral |
| posts (total) | 39.000 (n=1) | 73.333 (54.000–103.000) | neutral |
| stances (declared) | 5.000 (n=1) | 7.000 (4.000–11.000) | neutral |
| interaction edges | 1.000 (n=1) | 1.667 (1.000–2.000) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

## Run integrity (§23.3: unsuccessful runs never omitted)

- `01a24d6e-fdb6` solo/rep0: state=completed stop=operator_stop invalid_rate=0.024 [CLEAN]
- `01a24d98-4a90` panel/rep0: state=completed stop=operator_stop invalid_rate=0.025 [CLEAN]
- `01a24dc6-2dd8` full/rep0: state=completed stop=operator_stop invalid_rate=0.012 [CLEAN]
- `01a24e33-91f7` full/rep1: state=completed stop=operator_stop invalid_rate=0.029 [CLEAN]
- `01a24e9a-78a3` full/rep2: state=completed stop=operator_stop invalid_rate=0.000 [CLEAN]

All runs clean.

## Caveats

- 3 repeats per arm is a small sample: overlapping spreads are NOT evidence of no effect, only of insufficient separation at this repeat count.
- `assess_supported_rate` is the auditor's ledger label, not ground truth (§23.2).
- Token/wall comparisons assume identical ceilings (§23.1) and serial launch on the single :8090 slot (no cross-arm queueing).
