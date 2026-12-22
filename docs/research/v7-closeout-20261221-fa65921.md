# §23 v7 closeout — merged-primary round (ADR-0089)

Filled 2026-12-21 22:53 EST from `analyze_round.py` on
`ops/benchmarks/section23/out/v7/benchmark-r7.csv` (launcher exit 0,
22:52 EST), diffed against the v6 baseline (`benchmark-r6.csv`).

## Comparability caveat (state first, before any numbers)

This diff is **three-way confounded**, not provider-only:

- Provider: Tavily (v6) → ADR-0089 merged primary (SearXNG academic
  leg + Forage browser-rendered SERP leg, deduped, academic first).
- **Model: Qwen3.8-27B (v6, `qwen3.8-27b-code`) → mu_d
  (Muse-Glimmer-1.5-30B, v7).** The v6 baseline is *not* a
  same-model baseline.
- Suite: t7.1/5 (v6) → t7.1/7 (v7).

Any movement in citations/findings may be a model, suite, or provider
effect. Do not attribute to the provider alone.

## Headline table

| metric | v6 solo | v6 panel | v6 full | v7 solo | v7 panel | v7 full |
|---|---|---|---|---|---|---|
| quote-verified rate | 0.798 | 0.542 | 0.657 | not observed | not observed | not observed |
| tokens per supported finding | 429,630 | — | 1,137,855 | not observed | not observed | not observed |
| tool failure rate | 0.043 | 0.000 | 0.000 | 0.000 | 0.010 | 0.000 |
| findings_total (mean) | 4.33 | 2.00 | 4.00 | 1.000 | 0.000 | 0.000 |
| citations (mean) | 8.33 | 4.00 | 11.33 | 0.000 | 0.000 | 0.000 |
| tokens total (mean) | 922,713 | 424,204 | 1,423,681 | 206,999 | 329,765 | 348,693 |
| wall_s (mean) | — | — | — | 607 | 1,331 | 640 |

Source: `analyze_round.py` per-arm tables (v7) and per-run CSV rows
(v6). v6 panel/full means include 3 `awaiting_operator` (incomplete)
runs; v6 tool-failure means recomputed from CSV rows.

## Checks

- [x] All 9 runs banked (3 arms × 3 repeats). Search gate PASS
      **10/10** (1 round-start + 9 per-run), junk=0, recorded in
      `clean-round.log`. 8 runs `completed`/`synthesis_complete`;
      1 run NON-CLEAN: `panel_no_discussion` rep2
      (`01a29b9d-f898`) failed `detached_room` — kept in the
      analysis per §23.3, never omitted.
- [x] Tool health during round (packaged DB, last 3h): web_search
      196 ok, library_search 53 ok, fetch_url 19 ok / 1 failed.
      Search/fetch are **not** the bottleneck.
- [ ] Forage URL-less drops: 120 URL-less mentions in the last 3h of
      `docker logs agora-app-forage` (7 error lines). No correlation
      with per-run citation yield is measurable — citations are 0 in
      **every** run, not just Forage-heavy ones. `resolve_budget`
      raise is NOT justified by this round; the binding constraint is
      synthesis yield, not search leg yield.
- [x] Aborted Tavily partial (`out/v7/solo-r1.csv`) excluded —
      directional only.
- [x] `analyze_round.py --selftest` passes; v7 analysis generated
      cleanly (`~/.hermes/cache/scratch/v7-analysis.md`).
- [x] Synthesis yield confirmed at source: 1 synthesis artifact and
      0 `post_citations` rows in the last 3h; only solo rep1 produced
      findings (3, uncited).

## Verdict

**v7 is a valid measurement (gates passed, all 9 runs banked, tools
healthy) but evidence-starved: 3 findings and 0 citations across the
entire round, so no accuracy signal is separable and the
does-discussion-buy-accuracy question (§23.4) is unanswerable from
this round.** Runs terminate `synthesis_complete` while producing
near-empty synthesis on mu_d / t7.1/7 — a synthesis-yield result, not
a provider outage and not a search failure. The next lever is
diagnosing synthesis on mu_d (suite t7.1/7 behaviour vs model), not
re-firing the round as-is and not raising Forage `resolve_budget`.
If a re-fire is wanted, it needs a same-model A/B (mu_d on Tavily vs
merged primary) to deconfound provider from model.
