# ADR-0018: Search providers (fake default + fixed SearXNG service)

Date: 2026-11-21
Status: accepted
Task: T5.3 (spec §12.1, §12.2)

## Context

§12.1 requires a `web_search` tool (query ≤300 chars, 1–10 hits of
title/URL/snippet) that runs the whole stack offline in fake mode (§1.4)
AND against a real search service in live mode. §12.2 makes the real
service a `fixed_search_service`: operator-configured, fixed route, "the
model cannot supply SearXNG host/path." Search snippets are discovery
aids only — verified evidence always goes through fetch_url → T5.2
extraction (§12.4).

## Decision

**Two providers behind one typed contract, selected at composition only.**
`tools/search.py` defines `SearchProvider.search(query, limit) ->
SearchProviderResult` with a stable machine `outcome` string — the model
sees outcomes, never tracebacks.

- **`FakeSearchProvider` (default, `AGORA_SEARCH_PROVIDER=fake`):**
  deterministic per (query, limit) — replay-stable across T3.5 recovery.
  Synthetic `https://fake.search/...` URLs (fetching one through the
  hardened transport is a normal typed failure, as it should be).
- **`SearXNGProvider` (`searxng`):** the §12.2 fixed service. It holds no
  host, no path override, no credentials — only the fetcher's §12.2 pin
  (derived from `AGORA_SEARXNG_URL` in `search_service_pin()`, T5.1)
  decides the destination. The route (`/search`, `format=json`) is
  module-fixed, not a provider argument. A query containing URLs cannot
  steer the route (URL-encoded into `q`).
- **Per-use content-type policy (§12.3(12)):** `HardenedFetcher` now
  takes `content_types: frozenset[str]` (default = web extraction
  html/xhtml/plain). The search route is composed with
  `frozenset({"application/json"})` — a JSON-scoped fetcher rejects
  `text/html` from the same route. Composition decides; the model never
  does.

## Consequences

- The SEC-4 gate (`validate_safety`) rejects any non-loopback
  `AGORA_SEARXNG_URL`, so the fixed service can never point at the
  public internet even in dev.
- A `live_net` check (`tests/unit/test_search_live_net.py`) exercises
  the real compose SearXNG under explicit operator authorization
  (`AGORA_LIVE=1` + `AGORA_LIVE_AUTH`); ordinary runs deselect it.
- **Latent transport bug found and fixed:** `HardenedFetcher._request`
  built the request target from the URL *path only*, silently dropping
  the query string — every query-parameter API (including the entire
  SearXNG route) would have fetched the bare path. The target is now
  path + query, with a CR/LF control-character guard (header-injection
  deny) since the target is string-formatted into the raw request.
  Pinned by `test_request_target_carrys_query_not_just_path`
  (test_transport_fetch.py). T5.1 missed it because its fixture routes
  on path only.
