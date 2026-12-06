# §23.4 attempt-13 ADR-SDX-039 schema-salvage analysis (full n=3 cap-70, panel/solo n=1)

- **Runs:** 5 (unsuccessful runs included)
- **Code revision:** cff1ab3
- **Source:** `/home/rmholston/dev/agora/ops/benchmarks/section23/out/r13-forum/eval-r13/eval-01a24983-7613.csv`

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
| tokens total (in+out) | 1253578.000 (n=1) | 2070081.000 (n=1) | 3679123.000 (2616359.000–5532377.000) |
| wall seconds | 2706.364 (n=1) | 3571.812 (n=1) | 5731.409 (3776.995–8264.229) |

### robustness

| metric | solo | panel | full |
|---|---|---|---|
| invalid-output rate | 0.045 (n=1) | 0.074 (n=1) | 0.064 (0.000–0.118) |
| tool failure rate | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| model calls (physical) | 44.000 (n=1) | 68.000 (n=1) | 116.333 (83.000–169.000) |
| repairs | 2.000 (n=1) | 5.000 (n=1) | 8.667 (0.000–20.000) |

### forum_quality

| metric | solo | panel | full |
|---|---|---|---|
| stance position diversity (positions/stances) | 0.333 (n=1) | 0.333 (n=1) | 0.231 (0.111–0.333) |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| interaction density (edges/posts) | 0.026 (n=1) | 0.085 (n=1) | 0.034 (0.027–0.045) |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| attention HHI (concentration — lower is better) | 0.292 (n=1) | 0.344 (n=1) | 0.294 (0.076–0.580) |
| author-activity Gini (inequality — lower is better) | 0.314 (n=1) | 0.239 (n=1) | 0.332 (0.318–0.348) |
| modularity (community structure) | 0.000 (n=1) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| burst score | 1.250 (n=1) | 1.250 (n=1) | 1.214 (1.000–1.500) |
| posts (total) | 39.000 (n=1) | 47.000 (n=1) | 89.333 (68.000–112.000) |
| stances (declared) | 3.000 (n=1) | 6.000 (n=1) | 9.333 (4.000–18.000) |
| interaction edges | 1.000 (n=1) | 4.000 (n=1) | 3.000 (2.000–4.000) |

## Does discussion buy accuracy? (§23.4)

### panel vs solo

| metric | solo | panel | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (n=1) | flat |
| total synthesis findings | 0.000 (n=1) | 0.000 (n=1) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 1253578.000 (n=1) | 2070081.000 (n=1) | discussed arm higher (worse) |
| wall seconds | 2706.364 (n=1) | 3571.812 (n=1) | discussed arm higher (worse) |
| stance position diversity (positions/stances) | 0.333 (n=1) | 0.333 (n=1) | flat |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.000 (n=1) | flat |
| interaction density (edges/posts) | 0.026 (n=1) | 0.085 (n=1) | discussed arm higher |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (n=1) | flat |
| attention HHI (concentration — lower is better) | 0.292 (n=1) | 0.344 (n=1) | discussed arm higher (worse) — **within run-to-run variability** |
| author-activity Gini (inequality — lower is better) | 0.314 (n=1) | 0.239 (n=1) | discussed arm lower |
| modularity (community structure) | 0.000 (n=1) | 0.000 (n=1) | neutral |
| burst score | 1.250 (n=1) | 1.250 (n=1) | neutral |
| posts (total) | 39.000 (n=1) | 47.000 (n=1) | neutral |
| stances (declared) | 3.000 (n=1) | 6.000 (n=1) | neutral |
| interaction edges | 1.000 (n=1) | 4.000 (n=1) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

### full vs solo

| metric | solo | full | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| total synthesis findings | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 1253578.000 (n=1) | 3679123.000 (2616359.000–5532377.000) | discussed arm higher (worse) |
| wall seconds | 2706.364 (n=1) | 5731.409 (3776.995–8264.229) | discussed arm higher (worse) |
| stance position diversity (positions/stances) | 0.333 (n=1) | 0.231 (0.111–0.333) | discussed arm lower (worse) — **within run-to-run variability** |
| disagreement rate (oppose/stances) | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| interaction density (edges/posts) | 0.026 (n=1) | 0.034 (0.027–0.045) | discussed arm higher |
| cross-cluster exposure | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| attention HHI (concentration — lower is better) | 0.292 (n=1) | 0.294 (0.076–0.580) | discussed arm higher (worse) — **within run-to-run variability** |
| author-activity Gini (inequality — lower is better) | 0.314 (n=1) | 0.332 (0.318–0.348) | discussed arm higher (worse) |
| modularity (community structure) | 0.000 (n=1) | 0.000 (0.000–0.000) | neutral |
| burst score | 1.250 (n=1) | 1.214 (1.000–1.500) | neutral |
| posts (total) | 39.000 (n=1) | 89.333 (68.000–112.000) | neutral |
| stances (declared) | 3.000 (n=1) | 9.333 (4.000–18.000) | neutral |
| interaction edges | 1.000 (n=1) | 3.000 (2.000–4.000) | neutral |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

## Run integrity (§23.3: unsuccessful runs never omitted)

- `01a24983-7613` solo/rep0: state=completed stop=operator_stop invalid_rate=0.045 [CLEAN]
- `01a249ac-c2fb` panel/rep0: state=completed stop=operator_stop invalid_rate=0.074 [CLEAN]
- `01a249e3-4471` full/rep0: state=completed stop=operator_stop invalid_rate=0.118 [CLEAN]
- `01a24a61-5faa` full/rep1: state=completed stop=operator_stop invalid_rate=0.072 [CLEAN]
- `01a24a9b-029a` full/rep2: state=completed stop=operator_stop invalid_rate=0.000 [CLEAN]

All runs clean.

## Caveats

- 3 repeats per arm is a small sample: overlapping spreads are NOT evidence of no effect, only of insufficient separation at this repeat count.
- `assess_supported_rate` is the auditor's ledger label, not ground truth (§23.2).
- Token/wall comparisons assume identical ceilings (§23.1) and serial launch on the single :8090 slot (no cross-arm queueing).
