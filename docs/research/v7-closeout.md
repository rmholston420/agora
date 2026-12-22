# §23 v7 closeout — fixed-build round (ad17202)

Filled 2026-12-22 from `analyze_round.py` on
`ops/benchmarks/section23/out/v7/benchmark-r7.csv` (launcher exit 0,
9/9 runs), diffed against the v6 baseline
`ops/benchmarks/section23/out/v6/benchmark-r6.csv`. Generated analysis:
`ops/benchmarks/section23/out/v7/benchmark-r7-analysis.md`.
Supersedes the Dec 21 `fa65921` attempt (evidence-starved: 3 findings,
0 citations across the round — preserved as
`v7-closeout-20261221-fa65921.md`).

## Integrity

- **9/9 completed, all CLEAN**, all `synthesis_complete` (solo ×3,
  panel_no_discussion ×3, full ×3), code revision `ad17202`,
  profile `mu_d` (PVID `01a29721-bf95-76a8-8029-20747be084c0`).
- No unsuccessful runs omitted (§23.3).

## Headline result: yield restored

The four v7-yield fixes in `e01ed06` (finding citation gate,
quote-verifier v2, investigator fetch→cite duty, synthesis payload fix)
restored evidence production vs the Dec 21 round:

| metric (mean) | solo | panel_no_discussion | full |
|---|---|---|---|
| total synthesis findings | 3.00 (3.00–3.00) | 3.00 (2.00–4.00) | 3.00 (3.00–3.00) |
| citations total | 7–9 | 19–32 | 20–24 |
| quote-verified rate | **1.000** | **0.979** | **1.000** |
| unsupported finding rate | 0.000 | 0.000 | 0.000 |
| supported findings w/ refs | 1.000 | 1.333 | 1.000 |

v6 baseline quote-verified rates were 0.798 / 0.542 / 0.657 — the
fixed build is at ceiling on all three arms. Supported findings
w/ refs are down vs v6 solo (2.000) and full (1.667) but the
min–max spreads overlap the baseline ranges (0.000–3.000 /
0.000–4.000), so the delta is not separable at n=3.

## §23.4: does discussion buy accuracy?

**No separable delta at 3 repeats.** Every panel-vs-solo and
full-vs-solo comparison has overlapping min–max spreads
("within run-to-run variability"): quote-verified flat (1.000/0.979/1.000),
supported findings flat-to-slightly-higher for panel (1.333 vs 1.000),
auditor support rate lower for both discussed arms (0.681 panel,
0.605 full vs 0.838 solo — ledger label, not truth, §23.2).
Discussion costs: panel tokens 896,164 vs solo 484,942 (~1.85×),
full 911,125 (~1.88×); panel wall 1,711 s vs solo 972 s.
Tokens per supported finding: 484,942 / 730,028 / 911,125.

## Caveats

- **Provider confound:** v6 ran on Tavily-era search; v7 ran on the
  ADR-0089 merged primary (SearXNG + Forage, Tavily exception-only).
  Baseline comparison is directional only.
- 3 repeats per arm: overlapping spreads are insufficient separation,
  not evidence of no effect.
- `forum_quality` metrics not observed (research mode).
- Forage deadline pre-judged: `ForageProvider` uses a hardcoded
  `total_deadline_s=60.0` (`search.py:632`); no `resolve_budget`
  lever exists (see `v7-closeout-template.md`).

## Verdict

The fixed-build round is valid and complete. The yield collapse is
fixed; discussion buys no separable accuracy at n=3 while roughly
doubling token cost. Further discrimination needs more repeats,
not different arms.
