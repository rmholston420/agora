# ADR-0089: Forage as the browser-rendered leg of a merged primary

- Status: Accepted (deployed to the packaged stack 2026-12-21; gate
  re-verified against the deployed instance after rebuild)
- Date: 2026-12-21
- Supersedes: none. Extends ADR-0087 (SearXNG primary, Tavily
  exception-only) and ADR-0088 (OpenSERP/Degoog exception-only
  fallbacks); preserves ADR-0057/ADR-0060 (the distribution gate
  decides fitness — a leg that fails the gate is not "available",
  it is dead).

## Context

The §23 v7 fire aborted on a search-distribution failure: SearXNG
degraded to Bing-only junk and Tavily returned HTTP 432. Paid search
APIs are not an option for this deployment, and spoofing the egress IP
does not address the root cause. The binding failure mode, established
by `docs/research/searxng-alternatives-evaluation-2026-12-21.md`, is
**egress-IP + request-fingerprint reputation, not IP alone**: the
Collosus egress (Charter residential 35.149.127.189, AS20115,
shared/CGNAT) works fine in a real browser, while bare HTTP scrapers
with fixed User-Agents are suspended. A forged IP with the same
scraper fingerprint changes nothing; a real browser with the genuine
IP already works. The fix is therefore transport, not identity.

Scratch gate scores (real `agora.eval.search_gate` scoring, first-10)
showed Forage — a self-hosted, browser-rendered SERP API
(Google/Bing/DuckDuckGo) — at 10/10 relevant, topical 3–6/query,
junk=0, ~1.8 s/query, comparable to the fixed SearXNG academic leg and
far denser than OpenSERP (~15 s/query floor). Forage is not a
fallback: its distribution is good enough to serve in parallel, and
the academic leg (OpenAlex/Crossref) and the general-web leg cover
different corpora.

## Decision

1. **Merged primary, not a fallback chain.** When
   `AGORA_FORAGE_URL` is set and `AGORA_SEARCH_PROVIDER=searxng`,
   `build_search_provider` returns a `MergedSearchProvider` over two
   legs: SearXNG (academic APIs) and Forage (browser SERPs). Legs are
   queried concurrently, deduped by normalized URL, ranked academic
   hits first (stable within each tier), capped at `limit`, and
   stamped `provider="merged"`. One leg failing never masks the
   other; only when both legs return no hits does the merged result
   become non-`ok`, so the ADR-0088 fallback chain still fires on a
   genuinely dead distribution, never on a one-leg outage.
2. **Empty disables the merge.** `AGORA_FORAGE_URL` defaults to `""`
   (settings) — pure SearXNG, byte-identical to ADR-0087/0088. The
   packaged compose default is `http://127.0.0.1:3672`; an empty
   export disables the merge on recreate.
3. **Same §12.2 pin discipline.** Forage runs in the worker network
   namespace on loopback `:3672` only (`network_mode:
   service:worker`), with its own exact `(host, port)` pin derived
   only from the operator `AGORA_FORAGE_URL`
   (`HardenedFetcher.from_settings(pin_url=...)`, 60 s deadline).
   Non-trusted destinations fail closed in `validate_safety` and in
   composition. The model supplies only the query — the destination
   can never be model-steered.
4. **Provider.** `ForageProvider`: fixed `/search?q=&format=json&limit=`,
   `content` snippets, re-clamped 1–10.
5. **The gate stays the fitness test.** Deployment verification is a
   gate run against the *deployed* instance from inside the worker
   (the scratch score is a baseline, not a deployment claim).

## Consequences

- General-web coverage no longer depends on SearXNG's web engines
  (suspended on this egress) and no longer requires a paid key;
  Tavily remains an exception-only provider, unused in this
  deployment.
- Cost: a headless-browser container in the worker netns, and a
  60 s deadline on the browser leg. A one-leg outage degrades to the
  surviving leg instead of falling back to a weaker provider.
- `AGORA_SEARCH_FALLBACKS=degoog,openserp` (ADR-0088) remains the
  last resort when both merged legs are dead.
- The Degoog admin password is a secret: it lives in gitignored
  `.env.local` only, exported at stack-up time. It must never be
  committed to `deploy/.env.deploy`.
