# §23.4 round analysis — eval-01a29aa8-f9be

- **Runs:** 9 (unsuccessful runs included)
- **Code revision:** see CSV
- **Source:** `ops/benchmarks/section23/out/v7/eval-01a29aa8-f9be.csv`

> A ledger `supported` label is **not** objective truth (§23.2). Seeding does **not** prove deterministic live inference (§23.3).

## Per-arm metrics (mean + min–max spread over repeats)

### accuracy

| metric | solo | panel_no_discussion | full |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) |
| quote verified rate (exact+normalized) | not observed | not observed | not observed |
| unsupported synthesis-finding rate | not observed | not observed | not observed |
| auditor support rate (ledger label, NOT truth) | not observed | not observed | not observed |
| material-disagreement preservation | 1.000 (n=1) | not observed | not observed |
| total synthesis findings | 0.333 (0.000–1.000) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) |

### cost

| metric | solo | panel_no_discussion | full |
|---|---|---|---|
| tokens per supported finding | not observed | not observed | not observed |
| tokens total (in+out) | 230379.667 (187656.000–266681.000) | 371677.333 (344622.000–396652.000) | 271362.667 (190928.000–341528.000) |
| wall seconds | 350.458 (310.668–395.175) | 459.357 (387.597–597.071) | 319.297 (311.485–332.548) |

### robustness

| metric | solo | panel_no_discussion | full |
|---|---|---|---|
| invalid-output rate | 0.109 (0.043–0.172) | 0.174 (0.143–0.217) | 0.117 (0.054–0.163) |
| tool failure rate | 0.000 (0.000–0.000) | 0.019 (0.000–0.029) | 0.019 (0.000–0.029) |
| model calls (physical) | 26.333 (23.000–29.000) | 43.667 (42.000–46.000) | 36.667 (30.000–43.000) |
| repairs | 3.000 (1.000–5.000) | 7.667 (6.000–10.000) | 4.333 (2.000–7.000) |

### forum_quality

| metric | solo | panel_no_discussion | full |
|---|---|---|---|
| stance position diversity (positions/stances) | not observed | not observed | not observed |
| disagreement rate (oppose/stances) | not observed | not observed | not observed |
| interaction density (edges/posts) | not observed | not observed | not observed |
| cross-cluster exposure | not observed | not observed | not observed |
| attention HHI (concentration — lower is better) | not observed | not observed | not observed |
| author-activity Gini (inequality — lower is better) | not observed | not observed | not observed |
| modularity (community structure) | not observed | not observed | not observed |
| burst score | not observed | not observed | not observed |
| posts (total) | not observed | not observed | not observed |
| stances (declared) | not observed | not observed | not observed |
| interaction edges | not observed | not observed | not observed |

## Does discussion buy accuracy? (§23.4)

### panel_no_discussion vs solo

| metric | solo | panel_no_discussion | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| material-disagreement preservation | 1.000 (n=1) | not observed | not observed (one side) |
| total synthesis findings | 0.333 (0.000–1.000) | 0.000 (0.000–0.000) | discussed arm lower (worse) — **within run-to-run variability** |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 230379.667 (187656.000–266681.000) | 371677.333 (344622.000–396652.000) | discussed arm higher (worse) — **within run-to-run variability** |
| wall seconds | 350.458 (310.668–395.175) | 459.357 (387.597–597.071) | discussed arm higher (worse) — **within run-to-run variability** |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

### full vs solo

| metric | solo | full | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| material-disagreement preservation | 1.000 (n=1) | not observed | not observed (one side) |
| total synthesis findings | 0.333 (0.000–1.000) | 0.000 (0.000–0.000) | discussed arm lower (worse) — **within run-to-run variability** |
| tokens per supported finding | not observed | not observed | not observed both |
| tokens total (in+out) | 230379.667 (187656.000–266681.000) | 271362.667 (190928.000–341528.000) | discussed arm higher (worse) — **within run-to-run variability** |
| wall seconds | 350.458 (310.668–395.175) | 319.297 (311.485–332.548) | discussed arm lower — **within run-to-run variability** |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

## Run integrity (§23.3: unsuccessful runs never omitted)

- `01a29aa8-f9be` solo/rep0: state=completed stop=synthesis_complete invalid_rate=0.172 [CLEAN]
- `01a29aae-b592` solo/rep1: state=completed stop=synthesis_complete invalid_rate=0.043 [CLEAN]
- `01a29ab4-0b8f` solo/rep2: state=completed stop=synthesis_complete invalid_rate=0.111 [CLEAN]
- `01a29aba-a54a` panel_no_discussion/rep0: state=completed stop=synthesis_complete invalid_rate=0.217 [CLEAN]
- `01a29ac1-30e1` panel_no_discussion/rep1: state=completed stop=synthesis_complete invalid_rate=0.163 [CLEAN]
- `01a29aca-c21c` panel_no_discussion/rep2: state=completed stop=synthesis_complete invalid_rate=0.143 [CLEAN]
- `01a29ad1-2b5d` full/rep0: state=completed stop=synthesis_complete invalid_rate=0.054 [CLEAN]
- `01a29ad6-7e54` full/rep1: state=completed stop=synthesis_complete invalid_rate=0.163 [CLEAN]
- `01a29adc-2e5c` full/rep2: state=completed stop=synthesis_complete invalid_rate=0.133 [CLEAN]

All runs clean.

## Caveats

- 3 repeats per arm is a small sample: overlapping spreads are NOT evidence of no effect, only of insufficient separation at this repeat count.
- `assess_supported_rate` is the auditor's ledger label, not ground truth (§23.2).
- Token/wall comparisons assume identical ceilings (§23.1) and serial launch on the single :8090 slot (no cross-arm queueing).
