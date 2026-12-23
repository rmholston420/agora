# §23 v8 closeout — clean re-fire on ad17202 (four v7-yield fixes)

Filled 2026-12-22 07:19 EST from `analyze_round.py` on
`ops/benchmarks/section23/out/v7/benchmark-r7.csv` (launcher exit 0,
07:19 EST; background `proc_ccd4d1aeece1`, launched 03:47 EST), diffed
against the v7 baseline (fa65921, commit `66fb4f5`) and the v6
baseline. Analysis: `ops/benchmarks/section23/out/v7/benchmark-r7-analysis.md`
(committed; the original scratch copy was pruned). NOTE: this is the
same 9-run ad17202 round as `docs/research/v7-closeout.md` (canonical
closeout, 09:38 EST) — the two files document one round from two
angles (v8 = code-only diff vs fa65921; v7 = diff vs v6 baseline).

## Comparability

- **v8 vs v7 is code-only.** Same launcher (`launch_v7.sh`, repinned
  `fa65921` → `ad17202`, commit `e01ed06`), same model (mu_d,
  PVID `01a29721-bf95-76a8-8029-20747be084c0`), same suite (t7.1/7),
  same provider (ADR-0089 merged primary), same 9-run shape
  (solo / panel_no_discussion / full × 3). Only the four v7-yield
  fixes differ: `b3f4099` (authorized_tools / fetch-first duties),
  `ea8e6c6` (third §18.3 fingerprint), `db48850` (title dedupe),
  `ad17202` (decision cap 4→6, post-on-first-fetch, stop after
  submit_synthesis). Verified in the running worker image before
  firing (probe 9 accepted on ad17202).
- **v8 vs v6 is three-way confounded** (model Qwen3.8-27B → mu_d,
  suite t7.1/5 → t7.1/7, provider Tavily → merged primary). Do not
  attribute v8-vs-v6 movement to any single factor.

## Headline table

| metric | v7 solo (fa65921) | v7 panel | v7 full | v8 solo (ad17202) | v8 panel | v8 full |
|---|---|---|---|---|---|---|
| runs completed | 2/3 | 2/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| quote-verified rate | not observed | not observed | not observed | 1.000 | 0.979 | 1.000 |
| citations (mean) | 0.000 | 0.000 | 0.000 | 8.33 | 27.33 | 21.33 |
| findings_total (mean) | 1.000 | 0.000 | 0.000 | 3.000 | 3.000 | 3.000 |
| supported findings w/ refs (mean) | 0.000 | 0.000 | 0.000 | 1.000 | 1.333 | 1.000 |
| auditor support rate | not observed | not observed | not observed | 0.838 | 0.681 | 0.605 |
| unsupported finding rate | not observed | not observed | not observed | 0.000 | 0.000 | 0.000 |
| tokens per supported finding | not observed | not observed | not observed | 484,942 | 730,028 | 911,125 |
| tokens total (mean) | 206,999 | 329,765 | 348,693 | 484,942 | 896,164 | 911,125 |
| tool failure rate | 0.000 | 0.010 | 0.000 | 0.063 | 0.044 | 0.046 |
| wall_s (mean) | 607 | 1,331 | 640 | 972 | 1,711 | 1,009 |

v6 reference (confounded): quote-verified solo 0.798 / panel 0.542 /
full 0.657; tokens per supported finding solo 429,630 / full
1,137,855; citations (mean) solo 8.33 / panel 4.00 / full 11.33.

## Verdict

**The four fixes cured the v7 yield collapse.** Every v8 run is
`completed`/`synthesis_complete` (9/9, all CLEAN per §23.3 — vs
8/9 with a `detached_room` panel rep2 in v7), every arm produces
findings and citations (round totals: 171 citations, 27 findings,
10 supported-with-refs), and quote-verified rate is 0.979–1.000 in
all arms. Probe 9's solo signal (quote-verified 1.0, 6 citations)
generalizes to panel and full at round scale.

Cost side: the fix makes agents actually work — tokens total
roughly doubles vs v7 in every arm (solo 207k → 485k, full
349k → 911k). Tokens per supported finding (solo 484,942) is in
the v6 ballpark (solo 429,630) rather than v7's unobserved.

Discussion still buys no separable accuracy at n=3: supported
findings w/ refs panel 1.333 vs solo 1.000, quote-verified 0.979
vs 1.000, auditor support 0.681 vs 0.838 — all within overlapping
min–max spreads (`analyze_round.py` reads: "within run-to-run
variability"). Full is flat vs solo on accuracy at 1.88× the
tokens per supported finding.

## Checks

- [x] Pre-flight: scratch `v7-preflight.sh` RED=0 (pin updated to
      ad17202; SearXNG check timeout raised 10 s → 30 s after
      verifying live 200 in 5.1–9.3 s — the `000` was a slow-hit
      race, not a dead sidecar); `ops/research/preflight.py` 3/3
      GREEN; `preflight_search.sh` PASS 9/10, junk=0.
- [x] All 9 runs banked, 9/9 `completed`/`synthesis_complete`,
      all CLEAN. Round-start + per-run search gates PASS in
      `clean-round.log` (10/10, junk=0 on the final run).
- [x] `AGORA_EVAL_CODE_REVISION=ad17202` in every CSV row;
      backend/frontend identical to pin at fire time.
- [x] Forage observation only during wait: container `unhealthy`
      but `/health` 200 in-worker; Google SERP captcha-challenge
      throttling (19 hits/2 h), three-stage resolution degrading.
      No `resolve_budget` change, no Forage code change — per
      instructions.
- [ ] `analyze_round.py --selftest` not re-run for v8 (analysis
      generated cleanly from the new CSV; selftest was the v7
      closeout's check).

## Next

No further GPU burn authorized by this closeout. Remaining
EXP REQ long-tail (`docs/research/experiment-long-tail-2026-12-21.md`):
Motion 14 C2 battery is the top pick — draft spec in hand,
operator sign-off required to freeze before any fire.
