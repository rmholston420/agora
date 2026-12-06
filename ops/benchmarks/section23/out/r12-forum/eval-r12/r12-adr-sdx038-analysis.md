# §23.4 attempt-12 ADR-SDX-038 salvage analysis (full n=3 cap-70, panel/solo n=1)

- **Runs:** 5 (unsuccessful runs included)
- **Code revision:** 4600909
- **Source:** `/home/rmholston/dev/agora/ops/benchmarks/section23/out/r12-forum/eval-r12/eval-01a244bb-8c65.csv`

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
| tokens total (in+out) | 563874.000 (n=1) | 1950769.000 (n=1) | 3161077.333 (1663190.000–4363983.000) |
| wall seconds | 1745.906 (n=1) | 4252.115 (n=1) | 6106.495 (2976.646–8384.417) |

### robustness

| metric | solo | panel | full |
|---|---|---|---|
| invalid-output rate | 0.000 (n=1) | 0.060 (n=1) | 0.063 (0.000–0.173) |
| tool failure rate | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| model calls (physical) | 28.000 (n=1) | 67.000 (n=1) | 107.667 (64.000–132.000) |
| repairs | 0.000 (n=1) | 4.000 (n=1) | 8.000 (0.000–22.000) |

### forum_quality

| metric | solo | panel | full |
|---|---|---|---|
| stance position diversity (positions/stances) | 0.667 (n=1) | 0.273 (n=1) | 0.391 (0.273–0.500) |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.091 (n=1) | 0.061 (0.000–0.182) |
| interaction density (edges/posts) | 0.042 (n=1) | 0.071 (n=1) | 0.027 (0.000–0.041) |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| attention HHI (concentration — lower is better) | 0.349 (n=1) | 0.405 (n=1) | 0.380 (0.084–0.556) |
| author-activity Gini (inequality — lower is better) | 0.354 (n=1) | 0.339 (n=1) | 0.312 (0.260–0.343) |
| modularity (community structure) | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| burst score | 1.500 (n=1) | 1.111 (n=1) | 1.333 (1.000–1.500) |
| posts (total) | 24.000 (n=1) | 56.000 (n=1) | 85.000 (55.000–102.000) |
| stances (declared) | 3.000 (n=1) | 11.000 (n=1) | 6.000 (2.000–11.000) |
| interaction edges | 1.000 (n=1) | 4.000 (n=1) | 2.667 (0.000–4.000) |

## Does discussion buy accuracy? (§23.4)

### panel vs solo

| metric | solo | panel | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (n=1) | flat |
| total synthesis findings | 0.000 (n=1) | 0.000 (n=1) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 563874.000 (n=1) | 1950769.000 (n=1) | discussed arm higher (worse) — **within run-to-run variability** |
| wall seconds | 1745.906 (n=1) | 4252.115 (n=1) | discussed arm higher (worse) — **within run-to-run variability** |
| stance position diversity (positions/stances) | 0.667 (n=1) | 0.273 (n=1) | discussed arm lower (worse) — **within run-to-run variability** |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.091 (n=1) | discussed arm higher — **within run-to-run variability** |
| interaction density (edges/posts) | 0.042 (n=1) | 0.071 (n=1) | discussed arm higher |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (n=1) | flat |
| attention HHI (concentration — lower is better) | 0.349 (n=1) | 0.405 (n=1) | discussed arm higher (worse) — **within run-to-run variability** |
| author-activity Gini (inequality — lower is better) | 0.354 (n=1) | 0.339 (n=1) | discussed arm lower — **within run-to-run variability** |
| modularity (community structure) | 0.000 (n=1) | 0.000 (n=1) | neutral |
| burst score | 1.500 (n=1) | 1.111 (n=1) | neutral |
| posts (total) | 24.000 (n=1) | 56.000 (n=1) | neutral |
| stances (declared) | 3.000 (n=1) | 11.000 (n=1) | neutral |
| interaction edges | 1.000 (n=1) | 4.000 (n=1) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

### full vs solo

| metric | solo | full | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| total synthesis findings | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 563874.000 (n=1) | 3161077.333 (1663190.000–4363983.000) | discussed arm higher (worse) — **within run-to-run variability** |
| wall seconds | 1745.906 (n=1) | 6106.495 (2976.646–8384.417) | discussed arm higher (worse) — **within run-to-run variability** |
| stance position diversity (positions/stances) | 0.667 (n=1) | 0.391 (0.273–0.500) | discussed arm lower (worse) — **within run-to-run variability** |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.061 (0.000–0.182) | discussed arm higher — **within run-to-run variability** |
| interaction density (edges/posts) | 0.042 (n=1) | 0.027 (0.000–0.041) | discussed arm lower (worse) |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| attention HHI (concentration — lower is better) | 0.349 (n=1) | 0.380 (0.084–0.556) | discussed arm higher (worse) — **within run-to-run variability** |
| author-activity Gini (inequality — lower is better) | 0.354 (n=1) | 0.312 (0.260–0.343) | discussed arm lower — **within run-to-run variability** |
| modularity (community structure) | 0.000 (n=1) | 0.000 (0.000–0.000) | neutral |
| burst score | 1.500 (n=1) | 1.333 (1.000–1.500) | neutral |
| posts (total) | 24.000 (n=1) | 85.000 (55.000–102.000) | neutral |
| stances (declared) | 3.000 (n=1) | 6.000 (2.000–11.000) | neutral |
| interaction edges | 1.000 (n=1) | 2.667 (0.000–4.000) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

## Run integrity (§23.3: unsuccessful runs never omitted)

- `01a244bb-8c65` solo/rep0: state=completed stop=operator_stop invalid_rate=0.000 [CLEAN]
- `01a244d6-3173` panel/rep0: state=completed stop=operator_stop invalid_rate=0.060 [CLEAN]
- `01a24517-145d` full/rep0: state=completed stop=operator_stop invalid_rate=0.000 [CLEAN]
- `01a24544-80f8` full/rep1: state=completed stop=operator_stop invalid_rate=0.015 [CLEAN]
- `01a245ae-af78` full/rep2: state=completed stop=operator_stop invalid_rate=0.173 [CLEAN]

All runs clean.

## Caveats

- 3 repeats per arm is a small sample: overlapping spreads are NOT evidence of no effect, only of insufficient separation at this repeat count.
- `assess_supported_rate` is the auditor's ledger label, not ground truth (§23.2).
- Token/wall comparisons assume identical ceilings (§23.1) and serial launch on the single :8090 slot (no cross-arm queueing).
