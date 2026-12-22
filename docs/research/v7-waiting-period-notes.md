# §23 v7 waiting-period notes (2026-12-21/22)

Staged while the §23 v7 clean round runs (pin `fa65921`, ADR-0089 merged
primary: SearXNG + Forage). Docs-only; no backend/frontend changes.

## Pre-computed baselines (regenerable, do not hand-edit)

- `analyze_round.py --round-csv ops/benchmarks/section23/out/v2/benchmark-v2.csv`
- `analyze_round.py --round-csv ops/benchmarks/section23/out/v6/benchmark-r6.csv`

v6 headline (Tavily era, n=3 arms): solo quote-verified 0.798 vs panel
0.542 / full 0.657; tokens per supported finding solo 429,630 / full
1,137,855; tool failure rate solo 0.043, panel/full 0.000. v7 closeout
should diff against these and call out the provider change (ADR-0089
comparability caveat) before attributing any movement to the model.

## Aborted v7 Tavily partial (`out/v7/solo-r1.csv`)

Completed (`synthesis_complete`, 24/24 calls ok, 232k tokens, 130s) but
0 citations / 0 findings — evidence-starved, directional only. Do not
bank it as a v7 data point.

## Forage URL-resolution follow-up (ADR-0089)

One query in 30 min returned 6/10 Google results without a URL
("redirect token did not resolve"). Source review (`/srv/forage/app/serp.py`,
`_apply_redirect_resolution`): three-stage resolution — cookie-less
stateless → browser request context → committed navigation — with
`resolve_urls=True` (default), `resolve_timeout=8s`, `resolve_budget=15s`.
All three stages exhausting/throttling for one query is known behaviour,
not a bug; unresolved results are kept with `url_source="unresolved"`
and dropped upstream. No live config change during the round. Candidate
post-round lever: raise `resolve_budget` (e.g. 15→25s) only if the v7
closeout shows URL-less drops depressing Forage-leg yield vs SearXNG.

## CPU benchmark queue (`~/cpubench`, r2 running)

Round-2 manifest includes Nemotron-Labs-Cascade-3-30B-A3B IQ4_XS/Q4_K_M
and other `ok` picks; most earlier picks are `pruned`. Qwen3.6-14B and
Qwen3-8B are NOT in the manifest and NOT present in `~/models/` — staging
them requires downloads, deferred until `cbbench` r2 finishes (avoid
bandwidth/disk contention with the live CPU benchmark).

## Stale-pin sweep

Remaining `4f42873` references are historical only
(`docs/adr/0088…`, `ops/research/post-v7-search-fallbacks-deploy.md`).
Launcher and code pin correctly at `fa65921`. Leave history alone.
