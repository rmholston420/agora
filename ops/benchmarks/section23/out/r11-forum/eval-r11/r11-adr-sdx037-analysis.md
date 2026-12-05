# §23.4 attempt-11 ADR-SDX-037 lever analysis (full n=3, panel/solo n=1)

- **Runs:** 5 (unsuccessful runs included)
- **Code revision:** d26050a
- **Source:** `/home/rmholston/dev/agora/ops/benchmarks/section23/out/r11-forum/eval-r11/eval-01a2427b-fce3.csv`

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
| tokens total (in+out) | 874520.000 (n=1) | 2369644.000 (n=1) | 3727477.667 (2461387.000–4834274.000) |
| wall seconds | 2706.329 (n=1) | 5452.670 (n=1) | 6248.460 (5497.727–7293.982) |

### robustness

| metric | solo | panel | full |
|---|---|---|---|
| invalid-output rate | 0.097 (n=1) | 0.123 (n=1) | 0.162 (0.080–0.265) |
| tool failure rate | not observed | 0.000 (n=1) | 0.000 (0.000–0.000) |
| model calls (physical) | 31.000 (n=1) | 73.000 (n=1) | 113.000 (100.000–132.000) |
| repairs | 3.000 (n=1) | 9.000 (n=1) | 19.000 (7.000–35.000) |

### forum_quality

| metric | solo | panel | full |
|---|---|---|---|
| stance position diversity (positions/stances) | 1.000 (n=1) | 0.273 (n=1) | 0.533 (0.200–1.000) |
| disagreement rate (oppose/stances) | 0.500 (n=1) | 0.000 (n=1) | 0.044 (0.000–0.133) |
| interaction density (edges/posts) | 0.038 (n=1) | 0.038 (n=1) | 0.026 (0.011–0.054) |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| attention HHI (concentration — lower is better) | 0.500 (n=1) | 0.531 (n=1) | 0.153 (0.100–0.256) |
| author-activity Gini (inequality — lower is better) | 0.346 (n=1) | 0.288 (n=1) | 0.303 (0.293–0.315) |
| modularity (community structure) | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| burst score | 1.500 (n=1) | 1.333 (n=1) | 1.179 (1.143–1.250) |
| posts (total) | 26.000 (n=1) | 53.000 (n=1) | 84.000 (69.000–93.000) |
| stances (declared) | 2.000 (n=1) | 11.000 (n=1) | 7.000 (1.000–15.000) |
| interaction edges | 1.000 (n=1) | 2.000 (n=1) | 2.333 (1.000–5.000) |

## Does discussion buy accuracy? (§23.4)

### panel vs solo

| metric | solo | panel | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (n=1) | flat |
| total synthesis findings | 0.000 (n=1) | 0.000 (n=1) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 874520.000 (n=1) | 2369644.000 (n=1) | discussed arm higher (worse) |
| wall seconds | 2706.329 (n=1) | 5452.670 (n=1) | discussed arm higher (worse) |
| stance position diversity (positions/stances) | 1.000 (n=1) | 0.273 (n=1) | discussed arm lower (worse) — **within run-to-run variability** |
| disagreement rate (oppose/stances) | 0.500 (n=1) | 0.000 (n=1) | discussed arm lower (worse) — **within run-to-run variability** |
| interaction density (edges/posts) | 0.038 (n=1) | 0.038 (n=1) | discussed arm lower (worse) — **within run-to-run variability** |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (n=1) | flat |
| attention HHI (concentration — lower is better) | 0.500 (n=1) | 0.531 (n=1) | discussed arm higher (worse) |
| author-activity Gini (inequality — lower is better) | 0.346 (n=1) | 0.288 (n=1) | discussed arm lower |
| modularity (community structure) | 0.000 (n=1) | 0.000 (n=1) | neutral |
| burst score | 1.500 (n=1) | 1.333 (n=1) | neutral |
| posts (total) | 26.000 (n=1) | 53.000 (n=1) | neutral |
| stances (declared) | 2.000 (n=1) | 11.000 (n=1) | neutral |
| interaction edges | 1.000 (n=1) | 2.000 (n=1) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

### full vs solo

| metric | solo | full | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| total synthesis findings | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 874520.000 (n=1) | 3727477.667 (2461387.000–4834274.000) | discussed arm higher (worse) |
| wall seconds | 2706.329 (n=1) | 6248.460 (5497.727–7293.982) | discussed arm higher (worse) |
| stance position diversity (positions/stances) | 1.000 (n=1) | 0.533 (0.200–1.000) | discussed arm lower (worse) — **within run-to-run variability** |
| disagreement rate (oppose/stances) | 0.500 (n=1) | 0.044 (0.000–0.133) | discussed arm lower (worse) — **within run-to-run variability** |
| interaction density (edges/posts) | 0.038 (n=1) | 0.026 (0.011–0.054) | discussed arm lower (worse) — **within run-to-run variability** |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| attention HHI (concentration — lower is better) | 0.500 (n=1) | 0.153 (0.100–0.256) | discussed arm lower |
| author-activity Gini (inequality — lower is better) | 0.346 (n=1) | 0.303 (0.293–0.315) | discussed arm lower |
| modularity (community structure) | 0.000 (n=1) | 0.000 (0.000–0.000) | neutral |
| burst score | 1.500 (n=1) | 1.179 (1.143–1.250) | neutral |
| posts (total) | 26.000 (n=1) | 84.000 (69.000–93.000) | neutral |
| stances (declared) | 2.000 (n=1) | 7.000 (1.000–15.000) | neutral |
| interaction edges | 1.000 (n=1) | 2.333 (1.000–5.000) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

## Run integrity (§23.3: unsuccessful runs never omitted)

- `01a2427b-fce3` solo/rep0: state=completed stop=operator_stop invalid_rate=0.097 [CLEAN]
- `01a242a5-49af` panel/rep0: state=completed stop=operator_stop invalid_rate=0.123 [CLEAN]
- `01a242f8-7e40` full/rep0: state=completed stop=operator_stop invalid_rate=0.080 [CLEAN]
- `01a2434c-62d5` full/rep1: state=completed stop=operator_stop invalid_rate=0.140 [CLEAN]
- `01a243a7-3c7c` full/rep2: state=completed stop=operator_stop invalid_rate=0.265 [CLEAN]

All runs clean.

## Caveats

- 3 repeats per arm is a small sample: overlapping spreads are NOT evidence of no effect, only of insufficient separation at this repeat count.
- `assess_supported_rate` is the auditor's ledger label, not ground truth (§23.2).
- Token/wall comparisons assume identical ceilings (§23.1) and serial launch on the single :8090 slot (no cross-arm queueing).
