# ADR-0088: OpenSERP + Degoog as exception-only search fallbacks

- Status: Accepted (implementation on branch `feat/search-fallbacks-openserp-degoog`;
  merge/deploy only after §23 v7 completes — the v7 pin freezes `backend/`
  at `4f42873` for the round)
- Date: 2026-12-21
- Supersedes: none. Extends ADR-0087 (SearXNG primary, Tavily exception-only);
  preserves ADR-0057/ADR-0060 (the distribution gate decides fitness — a
  fallback that fails the gate is not "available", it is dead).

## Context

The first §23 v7 fire aborted: SearXNG had degraded to Bing-only junk
(0/10 relevant; Brave/DuckDuckGo/Google CSE/Qwant suspended on the
datacenter IP) and Tavily was HTTP 432. The primary was fixed in-place
(OpenAlex + Crossref into `general`, Bing down-weighted, dead web
engines disabled → gate 10/10), but the round had no second live
transport. Two candidates were scratch-tested through the real
`agora.eval.search_gate` scoring (first-10, `docs/research/searxng-alternatives-evaluation-2026-12-21.md`):

| provider | gate | density / latency |
|---|---|---|
| SearXNG + OpenAlex/Crossref | 10/10 | topical fills top-10, fast |
| OpenSERP | 10/10 | topical 1–3/query, ~15 s/query fixed floor |
| Degoog | 8/10 | 2–8 junk in first-10, Startpage transport works, no academic engines |

Both pass the distribution gate; both are strictly worse than the
fixed primary. They earn a place as **fallbacks only**, never primaries.

## Decision

1. **Fallback chain, exception-only.** `AGORA_SEARCH_FALLBACKS` (CSV of
   `openserp,degoog`, default empty) wraps the primary in
   `FallbackSearchProvider`. A fallback is tried, in order, only when the
   primary returns a non-`ok` outcome (transport failure, malformed, or
   empty — an empty primary is a dead distribution, not an answer). The
   first `ok` wins; if all fail, the last typed failure is returned.
   With `AGORA_SEARCH_FALLBACKS` unset the composition is byte-identical
   to ADR-0087.
2. **Same §12.2 pin discipline.** Each fallback runs in the worker
   network namespace on loopback only (`:7001` OpenSERP, `:4444` Degoog)
   and gets its own exact `(host, port)` pin derived ONLY from its
   operator `AGORA_*_URL` (`HardenedFetcher.from_settings(pin_url=...)`).
   Unknown fallback names and non-trusted destinations fail closed in
   `validate_safety` and in composition.
3. **Providers.** `OpenSERPProvider`: fixed `/mega/search?text=&limit=&mode=balanced`,
   organic results only, re-clamped 1–10. `DegoogProvider`: fixed
   `/api/search?q=&format=json`, `content` snippets. `SearchProviderResult`
   gains `provider` so the serving provider is auditable.
4. **Degoog needs a one-time init** (fresh instance = zero engines,
   compat off): `deploy/degoog/init.sh` enables `searxApiEnabled` and
   installs the comparable engine set, via the worker netns.
5. **The gate stays the fitness test.** After deployment, each fallback
   must pass `preflight_search.sh` pointed at it before being trusted
   (the scratch scores above are the baseline, not a deployment claim).

## Consequences

- Fallback latency: OpenSERP's ~15 s floor is inside a 60 s fallback
  deadline (fallback fetchers get `total_deadline_s=60.0`; the primary
  keeps the 30 s `AGORA_FETCH_TOTAL_DEADLINE_S` envelope). A dead primary
  costs one primary attempt + one fallback attempt per query, which the
  gate's retry budget already absorbs. Live-verified 2026-12-21 via a
  branch-code overlay in the worker netns with a deliberately dead
  primary: `FallbackSearchProvider` served ok/10 from OpenSERP and from
  Degoog. (The first cut used `fetch()`'s HTML `Accept` header and
  OpenSERP content-negotiated to `text/plain` — fixed with `fetch_json`.)
- Tavily is untouched (still exception-only, keyed); `fake` provider
  ignores fallbacks (replay stability).
- Enabling fallbacks requires a worker restart (in-memory settings),
  exactly like the ADR-0087 provider flips.
