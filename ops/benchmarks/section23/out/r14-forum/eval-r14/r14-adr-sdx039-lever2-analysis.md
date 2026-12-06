# §23.4 attempt-14 ADR-SDX-039 Lever 2 stance-independence analysis (full n=3 cap-70, panel/solo n=1)

- **Runs:** 5 (unsuccessful runs included)
- **Code revision:** ca890e2
- **Source:** `/home/rmholston/dev/agora/ops/benchmarks/section23/out/r14-forum/eval-r14/eval-01a24b5e-e1cd.csv`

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
| tokens total (in+out) | 1181250.000 (n=1) | 2607294.000 (n=1) | 3379306.000 (2726432.000–3885041.000) |
| wall seconds | 2706.367 (n=1) | 5422.790 (n=1) | 5944.984 (4377.305–7528.928) |

### robustness

| metric | solo | panel | full |
|---|---|---|---|
| invalid-output rate | 0.024 (n=1) | 0.000 (n=1) | 0.060 (0.033–0.080) |
| tool failure rate | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| model calls (physical) | 42.000 (n=1) | 98.000 (n=1) | 107.667 (90.000–121.000) |
| repairs | 1.000 (n=1) | 0.000 (n=1) | 6.333 (4.000–9.000) |

### forum_quality

| metric | solo | panel | full |
|---|---|---|---|
| stance position diversity (positions/stances) | 0.667 (n=1) | 0.167 (n=1) | 0.369 (0.333–0.400) |
| disagreement rate (oppose/stances) | 0.333 (n=1) | 0.000 (n=1) | 0.178 (0.083–0.250) |
| interaction density (edges/posts) | 0.028 (n=1) | 0.034 (n=1) | 0.015 (0.011–0.019) |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| attention HHI (concentration — lower is better) | 0.500 (n=1) | 0.355 (n=1) | 0.316 (0.190–0.556) |
| author-activity Gini (inequality — lower is better) | 0.347 (n=1) | 0.290 (n=1) | 0.304 (0.278–0.346) |
| modularity (community structure) | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| burst score | 1.500 (n=1) | 1.000 (n=1) | 1.120 (1.000–1.250) |
| posts (total) | 36.000 (n=1) | 88.000 (n=1) | 88.667 (68.000–106.000) |
| stances (declared) | 3.000 (n=1) | 12.000 (n=1) | 8.333 (5.000–12.000) |
| interaction edges | 1.000 (n=1) | 3.000 (n=1) | 1.333 (1.000–2.000) |

## Does discussion buy accuracy? (§23.4)

### panel vs solo

| metric | solo | panel | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (n=1) | flat |
| total synthesis findings | 0.000 (n=1) | 0.000 (n=1) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 1181250.000 (n=1) | 2607294.000 (n=1) | discussed arm higher (worse) |
| wall seconds | 2706.367 (n=1) | 5422.790 (n=1) | discussed arm higher (worse) — **within run-to-run variability** |
| stance position diversity (positions/stances) | 0.667 (n=1) | 0.167 (n=1) | discussed arm lower (worse) |
| disagreement rate (oppose/stances) | 0.333 (n=1) | 0.000 (n=1) | discussed arm lower (worse) |
| interaction density (edges/posts) | 0.028 (n=1) | 0.034 (n=1) | discussed arm higher |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (n=1) | flat |
| attention HHI (concentration — lower is better) | 0.500 (n=1) | 0.355 (n=1) | discussed arm lower — **within run-to-run variability** |
| author-activity Gini (inequality — lower is better) | 0.347 (n=1) | 0.290 (n=1) | discussed arm lower — **within run-to-run variability** |
| modularity (community structure) | 0.000 (n=1) | 0.000 (n=1) | neutral |
| burst score | 1.500 (n=1) | 1.000 (n=1) | neutral |
| posts (total) | 36.000 (n=1) | 88.000 (n=1) | neutral |
| stances (declared) | 3.000 (n=1) | 12.000 (n=1) | neutral |
| interaction edges | 1.000 (n=1) | 3.000 (n=1) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

### full vs solo

| metric | solo | full | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| total synthesis findings | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 1181250.000 (n=1) | 3379306.000 (2726432.000–3885041.000) | discussed arm higher (worse) |
| wall seconds | 2706.367 (n=1) | 5944.984 (4377.305–7528.928) | discussed arm higher (worse) — **within run-to-run variability** |
| stance position diversity (positions/stances) | 0.667 (n=1) | 0.369 (0.333–0.400) | discussed arm lower (worse) |
| disagreement rate (oppose/stances) | 0.333 (n=1) | 0.178 (0.083–0.250) | discussed arm lower (worse) |
| interaction density (edges/posts) | 0.028 (n=1) | 0.015 (0.011–0.019) | discussed arm lower (worse) |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| attention HHI (concentration — lower is better) | 0.500 (n=1) | 0.316 (0.190–0.556) | discussed arm lower — **within run-to-run variability** |
| author-activity Gini (inequality — lower is better) | 0.347 (n=1) | 0.304 (0.278–0.346) | discussed arm lower — **within run-to-run variability** |
| modularity (community structure) | 0.000 (n=1) | 0.000 (0.000–0.000) | neutral |
| burst score | 1.500 (n=1) | 1.120 (1.000–1.250) | neutral |
| posts (total) | 36.000 (n=1) | 88.667 (68.000–106.000) | neutral |
| stances (declared) | 3.000 (n=1) | 8.333 (5.000–12.000) | neutral |
| interaction edges | 1.000 (n=1) | 1.333 (1.000–2.000) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

## Run integrity (§23.3: unsuccessful runs never omitted)

- `01a24b5e-e1cd` solo/rep0: state=completed stop=operator_stop invalid_rate=0.024 [CLEAN]
- `01a24b88-2ec3` panel/rep0: state=completed stop=operator_stop invalid_rate=0.000 [CLEAN]
- `01a24bda-ee9f` full/rep0: state=completed stop=operator_stop invalid_rate=0.067 [CLEAN]
- `01a24c1d-ba8c` full/rep1: state=completed stop=operator_stop invalid_rate=0.080 [CLEAN]
- `01a24c78-32d0` full/rep2: state=completed stop=operator_stop invalid_rate=0.033 [CLEAN]

All runs clean.

## Caveats

- 3 repeats per arm is a small sample: overlapping spreads are NOT evidence of no effect, only of insufficient separation at this repeat count.
- `assess_supported_rate` is the auditor's ledger label, not ground truth (§23.2).
- Token/wall comparisons assume identical ceilings (§23.1) and serial launch on the single :8090 slot (no cross-arm queueing).
