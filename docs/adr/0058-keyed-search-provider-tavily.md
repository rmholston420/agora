# ADR-0058: Keyed search provider (Tavily) as primary; SearXNG as fallback

**Status:** Accepted
**Date:** 2026-11-25
**Supersedes:** the §12.2 internal-SearXNG-only assumption for live research search

## Context

ADR-0057 (v5 benchmark, §23) pinned a root cause: the internal SearXNG's
primary engine (bing), when sourced from this datacenter IP, degrades to
**word-level token matching on long topical queries** — it serves the exact
paper-shaped query cleanly but returns ~70% junk (dictionary definitions,
unrelated domains) for the agent's *paraphrased topical* queries. All three
v5 attempts were contaminated by this; the per-launch canary gate is
structurally blind because it gates on the one query shape that works.

No same-IP fix escapes the degradation (OpenSERP/4get are same-IP scrapers;
disabling bing suspends all engines). The only class that escapes
IP-level degradation is a **keyed provider**: results are computed on the
provider's infrastructure, not from our IP. Tavily (key held by the
operator, `tvly-dev…`) was verified live against all five failing query
classes: **0 junk**, real arXiv results.

## Decision

1. **Tavily is the primary search provider** for the packaged stack
   (`AGORA_SEARCH_PROVIDER=tavily`). SearXNG stays deployed and reachable as
   the `searxng` fallback (flip the env back to use it).
2. **Transport:** add a `post_json` path to the §12.3 hardened fetcher
   (`tools/transport.py`). The fetcher is GET-only by construction (the
   fixed SearXNG route is a GET); a keyed API needs a POST with a JSON body
   and an operator credential. `post_json` reuses the *exact same* validated
   connect machinery — SSRF policy, deny-networks, manual redirect
   revalidation, content-type gate, size caps — so a keyed API is not an
   unvalidated escape hatch.
3. **§12.2 pin scope:** the `fixed_search_service` pin
   (`settings.search_service_pin()`) is the *internal SearXNG's* policy
   (loopback, model cannot steer it). For a **public keyed API** the
   pin correctly returns `None` (provider ≠ searxng), so Tavily is reached
   over the normal public §12.3 policy (`api.tavily.com:443`). This is the
   spec-faithful boundary: the internal-service permission is not a
   general private-network exemption, and a public API does not need the
   loopback pin.
4. **Credential handling:** the Tavily base URL and API key are
   **operator-held** (`AGORA_TAVILY_BASE_URL`, `AGORA_TAVILY_API_KEY`,
   sourced from `.env.local`). The model supplies only the query, so it
   cannot steer the destination or the credential. No key in the DB, no key
   in the model's context, no key in logs (transport redacts headers).
   Missing key → typed `unavailable`/`no_api_key`, never a crash.
5. **Provider parity:** `TavilyProvider` returns the same
   `SearchProviderResult` contract (`outcome`, `hits`, `code`, `detail`),
   same `clamp_limit` / `validate_query`, same non-web-URL skip as SearXNG.
   Composition (`build_search_provider`) gains a `tavily` branch; `fake`
   remains the offline default.

## Security properties preserved (spec cross-check)

- **§12.1** query/limit contract unchanged (≤300 chars, 1–10 hits).
- **§12.2** model cannot steer the destination — `AGORA_TAVILY_BASE_URL` is
  settings-only; the route (`/search`) is fixed in code.
- **§12.3** the keyed API runs through the *same* hardened fetcher
  (raw-socket, no proxy, DNS-pinned, no cookie jar, size-capped,
  content-type-gated to `application/json`).
- **§12.4** search hits are discovery aids only; evidence still flows
  through `fetch_url` → T5.2 extraction.
- **Redaction:** the `Authorization` header value is never logged; transport
  detail carries host + machine code only.

## Consequences

- Live research search now works from this IP for **all** query shapes
  (the v5 contamination class is eliminated at the source, not papered over
  by a gate).
- The packaged image must be rebuilt (`up --build`) to carry the new code;
  the worker's public egress to `api.tavily.com:443` was verified live
  before wiring.
- A keyed provider introduces an operator credential into the packaged
  env. It is loopback-published-only (SEC-1), env-sourced (not baked into
  the image), and never reaches the model or logs. SearXNG remains the
  zero-credential fallback if the key is revoked or the provider changes.
- The distribution-level search gate (ROI #3) and the clean round (ROI #4)
  remain valid next steps; the gate is now meaningful because the backend
  actually returns relevant results for paraphrase queries.

## Rejected alternatives

- **Same-IP scraper (OpenSERP/4get):** inherits the same IP-level
  degradation. Rejected (ADR-0057).
- **Disabling bing / engine tuning:** bing is the most resilient engine from
  this IP; disabling it suspends all engines. Rejected (ADR-0057).
- **Ride-out window:** the degradation is persistent, not transient. Not a
  durable fix.
