# §23.4 round analysis — benchmark-r6

- **Runs:** 9 (unsuccessful runs included)
- **Code revision:** see CSV
- **Source:** `out/v6/benchmark-r6.csv`

> A ledger `supported` label is **not** objective truth (§23.2). Seeding does **not** prove deterministic live inference (§23.3).

## Per-arm metrics (mean + min–max spread over repeats)

### accuracy

| metric | solo | panel_no_discussion | full |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 2.000 (0.000–3.000) | 1.333 (0.000–4.000) | 1.667 (0.000–4.000) |
| quote verified rate (exact+normalized) | 0.798 (0.750–0.846) | 0.542 (0.500–0.583) | 0.657 (0.500–0.778) |
| unsupported synthesis-finding rate | 0.000 (0.000–0.000) | 0.000 (n=1) | 0.000 (0.000–0.000) |
| auditor support rate (ledger label, NOT truth) | 0.917 (0.833–1.000) | 0.350 (0.200–0.500) | 0.734 (0.312–1.000) |
| material-disagreement preservation | 0.500 (0.250–1.000) | 0.333 (n=1) | 0.433 (0.200–0.667) |
| total synthesis findings | 4.333 (4.000–5.000) | 2.000 (0.000–6.000) | 2.667 (0.000–5.000) |

### cost

| metric | solo | panel_no_discussion | full |
|---|---|---|---|
| tokens per supported finding | 429629.833 (222394.333–636865.333) | 234981.500 (n=1) | 1137854.500 (194601.000–2081108.000) |
| tokens total (in+out) | 976038.667 (350337.000–1910596.000) | 452182.667 (38878.000–939926.000) | 1496361.000 (778404.000–2081108.000) |
| wall seconds | 1680.145 (620.142–2421.456) | 3092.147 (1927.726–4190.592) | 2163.080 (1987.330–2482.813) |

### robustness

| metric | solo | panel_no_discussion | full |
|---|---|---|---|
| invalid-output rate | 0.165 (0.105–0.207) | 0.089 (0.048–0.143) | 0.111 (0.093–0.143) |
| tool failure rate | 0.043 (0.000–0.071) | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) |
| model calls (physical) | 38.667 (29.000–49.000) | 37.000 (13.000–56.000) | 59.333 (54.000–63.000) |
| repairs | 6.333 (4.000–9.000) | 3.667 (1.000–8.000) | 6.000 (5.000–8.000) |

## Does discussion buy accuracy? (§23.4)

### panel_no_discussion vs solo

| metric | solo | panel_no_discussion | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 2.000 (0.000–3.000) | 1.333 (0.000–4.000) | discussed arm lower (worse) — **within run-to-run variability** |
| quote verified rate (exact+normalized) | 0.798 (0.750–0.846) | 0.542 (0.500–0.583) | discussed arm lower (worse) — **within run-to-run variability** |
| unsupported synthesis-finding rate | 0.000 (0.000–0.000) | 0.000 (n=1) | flat |
| auditor support rate (ledger label, NOT truth) | 0.917 (0.833–1.000) | 0.350 (0.200–0.500) | discussed arm lower (worse) — **within run-to-run variability** |
| material-disagreement preservation | 0.500 (0.250–1.000) | 0.333 (n=1) | discussed arm lower (worse) — **within run-to-run variability** |
| total synthesis findings | 4.333 (4.000–5.000) | 2.000 (0.000–6.000) | discussed arm lower (worse) — **within run-to-run variability** |
| tokens per supported finding | 429629.833 (222394.333–636865.333) | 234981.500 (n=1) | discussed arm lower — **within run-to-run variability** |
| tokens total (in+out) | 976038.667 (350337.000–1910596.000) | 452182.667 (38878.000–939926.000) | discussed arm lower — **within run-to-run variability** |
| wall seconds | 1680.145 (620.142–2421.456) | 3092.147 (1927.726–4190.592) | discussed arm higher (worse) — **within run-to-run variability** |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

### full vs solo

| metric | solo | full | read |
|---|---|---|---|
| supported findings w/ refs (depth + grounding) | 2.000 (0.000–3.000) | 1.667 (0.000–4.000) | discussed arm lower (worse) — **within run-to-run variability** |
| quote verified rate (exact+normalized) | 0.798 (0.750–0.846) | 0.657 (0.500–0.778) | discussed arm lower (worse) — **within run-to-run variability** |
| unsupported synthesis-finding rate | 0.000 (0.000–0.000) | 0.000 (0.000–0.000) | flat |
| auditor support rate (ledger label, NOT truth) | 0.917 (0.833–1.000) | 0.734 (0.312–1.000) | discussed arm lower (worse) — **within run-to-run variability** |
| material-disagreement preservation | 0.500 (0.250–1.000) | 0.433 (0.200–0.667) | discussed arm lower (worse) — **within run-to-run variability** |
| total synthesis findings | 4.333 (4.000–5.000) | 2.667 (0.000–5.000) | discussed arm lower (worse) — **within run-to-run variability** |
| tokens per supported finding | 429629.833 (222394.333–636865.333) | 1137854.500 (194601.000–2081108.000) | discussed arm higher (worse) — **within run-to-run variability** |
| tokens total (in+out) | 976038.667 (350337.000–1910596.000) | 1496361.000 (778404.000–2081108.000) | discussed arm higher (worse) — **within run-to-run variability** |
| wall seconds | 1680.145 (620.142–2421.456) | 2163.080 (1987.330–2482.813) | discussed arm higher (worse) — **within run-to-run variability** |

_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms overlap, so the delta is not separable at this repeat count (no win claimed)._

## vs baseline round

| metric | arm | baseline | this round | read |
|---|---|---|---|---|
| supported findings w/ refs (depth + grounding) | solo | 2.000 (n=1) | 2.000 (0.000–3.000) | flat |
| quote verified rate (exact+normalized) | solo | 0.720 (n=1) | 0.798 (0.750–0.846) | up |
| unsupported synthesis-finding rate | solo | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | solo | 490966.500 (n=1) | 429629.833 (222394.333–636865.333) | up |
| tokens total (in+out) | solo | 981933.000 (n=1) | 976038.667 (350337.000–1910596.000) | up |
| supported findings w/ refs (depth + grounding) | panel_no_discussion | 2.000 (n=1) | 1.333 (0.000–4.000) | down |
| quote verified rate (exact+normalized) | panel_no_discussion | 0.842 (n=1) | 0.542 (0.500–0.583) | down |
| unsupported synthesis-finding rate | panel_no_discussion | 0.000 (n=1) | 0.000 (n=1) | flat |
| tokens per supported finding | panel_no_discussion | 565358.500 (n=1) | 234981.500 (n=1) | up |
| tokens total (in+out) | panel_no_discussion | 1130717.000 (n=1) | 452182.667 (38878.000–939926.000) | up |
| supported findings w/ refs (depth + grounding) | full | 1.000 (n=1) | 1.667 (0.000–4.000) | up |
| quote verified rate (exact+normalized) | full | 0.750 (n=1) | 0.657 (0.500–0.778) | down |
| unsupported synthesis-finding rate | full | 0.000 (n=1) | 0.000 (0.000–0.000) | flat |
| tokens per supported finding | full | 1607462.000 (n=1) | 1137854.500 (194601.000–2081108.000) | up |
| tokens total (in+out) | full | 1607462.000 (n=1) | 1496361.000 (778404.000–2081108.000) | up |

_Baseline comparison is directional only: different search provider (SearXNG era vs Tavily) and code revision change retrieval quality, not just the arms._

## Run integrity (§23.3: unsuccessful runs never omitted)

- `01a2121b-bd63` solo/rep0: state=completed stop=synthesis_complete invalid_rate=0.184 [CLEAN]
- `01a2123a-9cd7` solo/rep1: state=completed stop=synthesis_complete invalid_rate=0.207 [CLEAN]
- `01a21244-46f5` solo/rep2: state=completed stop=synthesis_complete invalid_rate=0.105 [CLEAN]
- `01a21269-976c` panel_no_discussion/rep0: state=awaiting_operator stop=synthesis_fallback invalid_rate=0.048 [NON-CLEAN]
- `01a212a9-f48a` panel_no_discussion/rep1: state=awaiting_operator stop=synthesis_fallback invalid_rate=0.077 [NON-CLEAN]
- `01a212c7-bfab` panel_no_discussion/rep2: state=completed stop=synthesis_complete invalid_rate=0.143 [CLEAN]
- `01a212f8-49f9` full/rep0: state=completed stop=synthesis_complete invalid_rate=0.143 [CLEAN]
- `01a2131e-86a5` full/rep1: state=awaiting_operator stop=synthesis_fallback invalid_rate=0.098 [NON-CLEAN]
- `01a2133d-37f1` full/rep2: state=completed stop=synthesis_complete invalid_rate=0.093 [CLEAN]

**3 of 9 runs are non-clean** — interpret their metrics accordingly.

## Caveats

- 3 repeats per arm is a small sample: overlapping spreads are NOT evidence of no effect, only of insufficient separation at this repeat count.
- `assess_supported_rate` is the auditor's ledger label, not ground truth (§23.2).
- Token/wall comparisons assume identical ceilings (§23.1) and serial launch on the single :8090 slot (no cross-arm queueing).
