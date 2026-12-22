# §23 v7 closeout diff template (pre-written while round runs)

Filled at round end from `analyze_round.py` output on
`ops/benchmarks/section23/out/v7/benchmark-v7.csv`, diffed against the
v6 Tavily-era baseline (`~/.hermes/cache/scratch/v6-baseline.md`).

## Comparability caveat (state first, before any numbers)

v7 is the first round on the ADR-0089 merged primary (SearXNG academic
leg + Forage browser-rendered SERP leg, deduped, academic first).
Rounds v2–v6 used Tavily. Any movement in citations/findings may be a
provider effect, not a model effect. Attribute accordingly.

## Headline table

| metric | v6 solo | v6 panel | v6 full | v7 solo | v7 panel | v7 full |
|---|---|---|---|---|---|---|
| quote-verified rate | 0.798 | 0.542 | 0.657 | | | |
| tokens per supported finding | 429,630 | — | 1,137,855 | | | |
| tool failure rate | 0.043 | 0.000 | 0.000 | | | |
| findings_total (mean) | | | | | | |
| citations (mean) | | | | | | |
| wall_s (mean) | | | | | | |

## Checks

- [ ] All 9 runs banked (3 arms × 3 repeats); per-run search-gate
      PASS recorded in `clean-round.log` (10/10 relevant, junk=0 at
      round start).
- [ ] Forage URL-less drops: count `url_source="unresolved"`-adjacent
      warnings in `docker logs agora-app-forage` during the round;
      if they correlate with low-citation runs, raise `resolve_budget`
      as the post-round lever (see `v7-waiting-period-notes.md`).
- [ ] Aborted Tavily partial (`out/v7/solo-r1.csv`, 0 findings /
      0 citations, tool_failure_rate 0.625) excluded — directional only.
- [ ] `analyze_round.py --selftest` passes on the final CSV.

## Verdict line

(One paragraph: provider-change effect vs arm effect, with numbers.)

## Forage lever — pre-judged 2026-12-22 (do not apply)

The "Forage `resolve_budget` 15→25 s" lever does not exist: there is no
`resolve_budget` symbol and no Forage timeout setting. Forage runs on a
hardcoded `total_deadline_s=60.0` (`backend/src/agora/tools/search.py:632`,
ADR-0089 merged primary). If this closeout shows URL-less drops, diagnose
fetch/parse handling — do not raise a budget. probe-9 (fake-mode) cannot
pre-judge this; only live-round rows count.
