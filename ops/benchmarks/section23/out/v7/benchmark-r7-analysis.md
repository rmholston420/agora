# §23 v7 fixed-build round (ad17202)

- **Runs:** 9 (unsuccessful runs included)
- **Code revision:** ad17202
- **Source:** `ops/benchmarks/section23/out/v7/benchmark-r7.csv`

> A ledger `supported` label is **not** objective truth (§23.2). Seeding does **not** prove deterministic live inference (§23.3).

## Per-arm metrics (mean + min–max spread over repeats)

### accuracy

| metric | solo | panel_no_discussion | full |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 1.000 (1.000–1.000) | 1.333 (1.000–2.000) | 1.000 (1.000–1.000) |
| quote verified rate (exact+normalized) | 1.000 (1.000–1.000) | 0.979 (0.968–1.000) | 1.000 (1.000–1.000) |
| unsupported synthesis-finding rate | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) |
| auditor support rate (ledger label, NOT truth) | 0.838 (0.727–1.000) | 0.681 (0.521–0.780) | 0.605 (0.400–0.932) |
| material-disagreement preservation | 0.667 (0.667–0.667) | 0.528 (0.333–0.750) | 0.667 (0.667–0.667) |
| total synthesis findings | 3.000 (3.000–3.000) | 3.000 (2.000–4.000) | 3.000 (3.000–3.000) |

### cost

| metric | solo | panel_no_discussion | full |
|---|---|---|---|
| tokens per supported finding | 484942.333 (457425.000–527807.000) | 730028.000 (498408.000–858201.000) | 911125.333 (871180.000–941586.000) |
| tokens total (in+out) | 484942.333 (457425.000–527807.000) | 896164.000 (833475.000–996816.000) | 911125.333 (871180.000–941586.000) |
| wall seconds | 972.394 (925.448–1044.875) | 1711.001 (1281.163–2552.622) | 1009.211 (921.795–1094.788) |

### robustness

| metric | solo | panel_no_discussion | full |
|---|---|---|---|
| invalid-output rate | 0.108 (0.102–0.117) | 0.073 (0.060–0.082) | 0.080 (0.066–0.093) |
| tool failure rate | 0.062 (0.000–0.095) | 0.045 (0.000–0.083) | 0.046 (0.000–0.095) |
| model calls (physical) | 52.333 (48.000–60.000) | 86.333 (84.000–90.000) | 88.333 (86.000–91.000) |
| repairs | 5.667 (5.000–7.000) | 6.333 (5.000–7.000) | 7.000 (6.000–8.000) |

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
| supported findings w/ refs (depth + grounding) | 1.000 (1.000–1.000) | 1.333 (1.000–2.000) | discussed arm higher — **within run-to-run variability** |
| quote verified rate (exact+normalized) | 1.000 (1.000–1.000) | 0.979 (0.968–1.000) | discussed arm lower (worse) — **within run-to-run variability** |
| unsupported synthesis-finding rate | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| auditor support rate (ledger label, NOT truth) | 0.838 (0.727–1.000) | 0.681 (0.521–0.780) | discussed arm lower (worse) — **within run-to-run variability** |
| material-disagreement preservation | 0.667 (0.667–0.667) | 0.528 (0.333–0.750) | discussed arm lower (worse) — **within run-to-run variability** |
| total synthesis findings | 3.000 (3.000–3.000) | 3.000 (2.000–4.000) | flat |
| tokens per supported finding | 484942.333 (457425.000–527807.000) | 730028.000 (498408.000–858201.000) | discussed arm higher (worse) — **within run-to-run variability** |
| tokens total (in+out) | 484942.333 (457425.000–527807.000) | 896164.000 (833475.000–996816.000) | discussed arm higher (worse) — **within run-to-run variability** |
| wall seconds | 972.394 (925.448–1044.875) | 1711.001 (1281.163–2552.622) | discussed arm higher (worse) — **within run-to-run variability** |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

### full vs solo

| metric | solo | full | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | flat |
| quote verified rate (exact+normalized) | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | flat |
| unsupported synthesis-finding rate | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| auditor support rate (ledger label, NOT truth) | 0.838 (0.727–1.000) | 0.605 (0.400–0.932) | discussed arm lower (worse) — **within run-to-run variability** |
| material-disagreement preservation | 0.667 (0.667–0.667) | 0.667 (0.667–0.667) | flat |
| total synthesis findings | 3.000 (3.000–3.000) | 3.000 (3.000–3.000) | flat |
| tokens per supported finding | 484942.333 (457425.000–527807.000) | 911125.333 (871180.000–941586.000) | discussed arm higher (worse) — **within run-to-run variability** |
| tokens total (in+out) | 484942.333 (457425.000–527807.000) | 911125.333 (871180.000–941586.000) | discussed arm higher (worse) — **within run-to-run variability** |
| wall seconds | 972.394 (925.448–1044.875) | 1009.211 (921.795–1094.788) | discussed arm higher (worse) — **within run-to-run variability** |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

## vs baseline round

| metric | arm | baseline | this round | read |
|---|---|---|---|---|
| supported findings w/ refs (depth + grounding) | solo | 2.000 (0.000–3.000) | 1.000 (1.000–1.000) | down |
| quote verified rate (exact+normalized) | solo | 0.798 (0.750–0.846) | 1.000 (1.000–1.000) | up |
| unsupported synthesis-finding rate | solo | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | solo | 429629.833 (222394.333–636865.333) | 484942.333 (457425.000–527807.000) | down |
| tokens total (in+out) | solo | 976038.667 (350337.000–1910596.000) | 484942.333 (457425.000–527807.000) | up |
| supported findings w/ refs (depth + grounding) | panel_no_discussion | 1.333 (0.000–4.000) | 1.333 (1.000–2.000) | flat |
| quote verified rate (exact+normalized) | panel_no_discussion | 0.542 (0.500–0.583) | 0.979 (0.968–1.000) | up |
| unsupported synthesis-finding rate | panel_no_discussion | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | panel_no_discussion | 234981.500 (n=1) | 730028.000 (498408.000–858201.000) | down |
| tokens total (in+out) | panel_no_discussion | 452182.667 (38878.000–939926.000) | 896164.000 (833475.000–996816.000) | down |
| supported findings w/ refs (depth + grounding) | full | 1.667 (0.000–4.000) | 1.000 (1.000–1.000) | down |
| quote verified rate (exact+normalized) | full | 0.657 (0.500–0.778) | 1.000 (1.000–1.000) | up |
| unsupported synthesis-finding rate | full | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | full | 1137854.500 (194601.000–2081108.000) | 911125.333 (871180.000–941586.000) | up |
| tokens total (in+out) | full | 1496361.000 (778404.000–2081108.000) | 911125.333 (871180.000–941586.000) | up |

_Baseline comparison is directional only: different search provider (SearXNG era vs Tavily) and code revision change retrieval quality, not just the arms._

## Run integrity (§23.3: unsuccessful runs never omitted)

- `01a29cf3-cf3c` solo/rep0: state=completed stop=synthesis_complete invalid_rate=0.104 [CLEAN]
- `01a29d06-46cc` solo/rep1: state=completed stop=synthesis_complete invalid_rate=0.117 [CLEAN]
- `01a29d17-127b` solo/rep2: state=completed stop=synthesis_complete invalid_rate=0.102 [CLEAN]
- `01a29d28-52ba` panel_no_discussion/rep0: state=completed stop=synthesis_complete invalid_rate=0.060 [CLEAN]
- `01a29d3e-7dae` panel_no_discussion/rep1: state=completed stop=synthesis_complete invalid_rate=0.082 [CLEAN]
- `01a29d67-9480` panel_no_discussion/rep2: state=completed stop=synthesis_complete invalid_rate=0.078 [CLEAN]
- `01a29d7d-a8c2` full/rep0: state=completed stop=synthesis_complete invalid_rate=0.066 [CLEAN]
- `01a29d8f-ab9d` full/rep1: state=completed stop=synthesis_complete invalid_rate=0.093 [CLEAN]
- `01a29da0-67fd` full/rep2: state=completed stop=synthesis_complete invalid_rate=0.080 [CLEAN]

All runs clean.

## Caveats

- 3 repeats per arm is a small sample: overlapping spreads are NOT evidence of no effect, only of insufficient separation at this repeat count.
- `assess_supported_rate` is the auditor's ledger label, not ground truth (§23.2).
- Token/wall comparisons assume identical ceilings (§23.1) and serial launch on the single :8090 slot (no cross-arm queueing).
