# §23.4 r10 n=3 forum repeat analysis

- **Runs:** 9 (unsuccessful runs included)
- **Code revision:** b5eadd0
- **Source:** `/home/rmholston/dev/agora/ops/benchmarks/section23/out/r10-forum/eval-r7/eval-01a23e5e-e856.csv`

> A ledger `supported` label is **not** objective truth (§23.2). Seeding does **not** prove deterministic live inference (§23.3).

## Per-arm metrics (mean + min–max spread over repeats)

### accuracy

| metric | solo | panel | full |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) |
| quote verified rate (exact+normalized) | not observed | not observed | not observed |
| unsupported synthesis-finding rate | not observed | not observed | not observed |
| auditor support rate (ledger label, NOT truth) | not observed | not observed | not observed |
| material-disagreement preservation | not observed | not observed | not observed |
| total synthesis findings | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) |

### cost

| metric | solo | panel | full |
|---|---|---|---|
| tokens per supported finding | not observed | not observed | not observed |
| tokens total (in+out) | 904616.333 (695276.000–1303093.000) | 2409690.667 (2276105.000–2592828.000) | 1927896.000 (1587824.000–2448825.000) |
| wall seconds | 1926.007 (1465.804–2706.302) | 5122.676 (4672.509–5622.941) | 3915.858 (2972.095–4818.207) |

### robustness

| metric | solo | panel | full |
|---|---|---|---|
| invalid-output rate | 0.081 (0.000–0.133) | 0.096 (0.019–0.236) | 0.134 (0.092–0.183) |
| tool failure rate | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) |
| model calls (physical) | 37.667 (30.000–46.000) | 91.000 (72.000–107.000) | 70.000 (60.000–87.000) |
| repairs | 3.000 (0.000–5.000) | 7.333 (2.000–17.000) | 9.000 (8.000–11.000) |

### forum_quality

| metric | solo | panel | full |
|---|---|---|---|
| stance position diversity (positions/stances) | 1.000 (n=1) | 0.278 (0.250–0.333) | 0.778 (0.667–1.000) |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) |
| interaction density (edges/posts) | 0.051 (0.045–0.057) | 0.038 (0.020–0.056) | 0.039 (0.000–0.070) |
| cross-cluster exposure | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) |
| attention HHI (concentration — lower is better) | 0.393 (0.149–0.531) | 0.273 (0.130–0.375) | 0.417 (0.355–0.500) |
| author-activity Gini (inequality — lower is better) | 0.316 (0.300–0.341) | 0.317 (0.290–0.370) | 0.276 (0.250–0.289) |
| modularity (community structure) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) |
| burst score | 1.095 (1.000–1.143) | 1.452 (1.143–1.714) | 1.226 (1.000–1.429) |
| posts (total) | 25.667 (20.000–35.000) | 67.000 (50.000–79.000) | 49.333 (41.000–64.000) |
| stances (declared) | 0.333 (0.000–1.000) | 4.667 (4.000–6.000) | 2.667 (2.000–3.000) |
| interaction edges | 1.333 (1.000–2.000) | 2.667 (1.000–4.000) | 2.000 (0.000–3.000) |

## Does discussion buy accuracy? (§23.4)

### panel vs solo

| metric | solo | panel | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| total synthesis findings | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 904616.333 (695276.000–1303093.000) | 2409690.667 (2276105.000–2592828.000) | discussed arm higher (worse) — **within run-to-run variability** |
| wall seconds | 1926.007 (1465.804–2706.302) | 5122.676 (4672.509–5622.941) | discussed arm higher (worse) — **within run-to-run variability** |
| stance position diversity (positions/stances) | 1.000 (n=1) | 0.278 (0.250–0.333) | discussed arm lower (worse) — **within run-to-run variability** |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| interaction density (edges/posts) | 0.051 (0.045–0.057) | 0.038 (0.020–0.056) | discussed arm lower (worse) — **within run-to-run variability** |
| cross-cluster exposure | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| attention HHI (concentration — lower is better) | 0.393 (0.149–0.531) | 0.273 (0.130–0.375) | discussed arm lower — **within run-to-run variability** |
| author-activity Gini (inequality — lower is better) | 0.316 (0.300–0.341) | 0.317 (0.290–0.370) | discussed arm higher (worse) — **within run-to-run variability** |
| modularity (community structure) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | neutral |
| burst score | 1.095 (1.000–1.143) | 1.452 (1.143–1.714) | neutral |
| posts (total) | 25.667 (20.000–35.000) | 67.000 (50.000–79.000) | neutral |
| stances (declared) | 0.333 (0.000–1.000) | 4.667 (4.000–6.000) | neutral |
| interaction edges | 1.333 (1.000–2.000) | 2.667 (1.000–4.000) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

### full vs solo

| metric | solo | full | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| total synthesis findings | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 904616.333 (695276.000–1303093.000) | 1927896.000 (1587824.000–2448825.000) | discussed arm higher (worse) — **within run-to-run variability** |
| wall seconds | 1926.007 (1465.804–2706.302) | 3915.858 (2972.095–4818.207) | discussed arm higher (worse) — **within run-to-run variability** |
| stance position diversity (positions/stances) | 1.000 (n=1) | 0.778 (0.667–1.000) | discussed arm lower (worse) — **within run-to-run variability** |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| interaction density (edges/posts) | 0.051 (0.045–0.057) | 0.039 (0.000–0.070) | discussed arm lower (worse) — **within run-to-run variability** |
| cross-cluster exposure | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| attention HHI (concentration — lower is better) | 0.393 (0.149–0.531) | 0.417 (0.355–0.500) | discussed arm higher (worse) — **within run-to-run variability** |
| author-activity Gini (inequality — lower is better) | 0.316 (0.300–0.341) | 0.276 (0.250–0.289) | discussed arm lower — **within run-to-run variability** |
| modularity (community structure) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | neutral |
| burst score | 1.095 (1.000–1.143) | 1.226 (1.000–1.429) | neutral |
| posts (total) | 25.667 (20.000–35.000) | 49.333 (41.000–64.000) | neutral |
| stances (declared) | 0.333 (0.000–1.000) | 2.667 (2.000–3.000) | neutral |
| interaction edges | 1.333 (1.000–2.000) | 2.000 (0.000–3.000) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

## Run integrity (§23.3: unsuccessful runs never omitted)

- `01a23e5e-e856` solo/rep0: state=completed stop=operator_stop invalid_rate=0.109 [CLEAN]
- `01a23e88-34f3` panel/rep0: state=completed stop=operator_stop invalid_rate=0.236 [CLEAN]
- `01a23ede-02b6` full/rep0: state=completed stop=operator_stop invalid_rate=0.183 [CLEAN]
- `01a23f27-88f3` solo/rep1: state=completed stop=operator_stop invalid_rate=0.000 [CLEAN]
- `01a23f40-0b1a` panel/rep1: state=completed stop=operator_stop invalid_rate=0.032 [CLEAN]
- `01a23f87-5826` full/rep1: state=completed stop=operator_stop invalid_rate=0.092 [CLEAN]
- `01a23fc3-bbe9` solo/rep2: state=completed stop=operator_stop invalid_rate=0.133 [CLEAN]
- `01a23fda-1ae3` panel/rep2: state=completed stop=operator_stop invalid_rate=0.019 [CLEAN]
- `01a24027-85a0` full/rep2: state=completed stop=operator_stop invalid_rate=0.127 [CLEAN]

All runs clean.

## Caveats

- 3 repeats per arm is a small sample: overlapping spreads are NOT evidence of no effect, only of insufficient separation at this repeat count.
- `assess_supported_rate` is the auditor's ledger label, not ground truth (§23.2).
- Token/wall comparisons assume identical ceilings (§23.1) and serial launch on the single :8090 slot (no cross-arm queueing).
