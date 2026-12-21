# SearXNG Alternatives Evaluation — 2026-12-21

Context: §23 v7 was launched 2026-12-21 on SearXNG + OpenAlex/Crossref
(academic engines, bing down-weighted, dead web engines disabled; gate
10/10 relevant). This evaluation is for a possible *future* replacement,
not a mid-round swap. The binding failure mode is egress-IP + request-fingerprint reputation
(verified 2026-12-21: Collosus egresses via Charter Communications residential
IP 35.149.127.189, AS20115 — shared/CGNAT, NOT a datacenter IP; the same IP
works fine in a real browser, but bare HTTP scrapers with fixed User-Agents,
no cookies/JS, and burst query pacing get suspended by web-search
front-ends — Google CSE "unusual traffic", DDG/Brave/Qwant suspensions —
while API-based academic engines, which don't fingerprint browsers, work).
Bing/Brave/DDG/Qwant/Google CSE all block or degrade from Collosus, so any
scraper-of-the-same-upstreams inherits the same failure.

## Evaluation criteria (Agora-specific)

1. **Drop-in JSON API** — Agora's `SearXNGProvider` (backend/src/agora/tools/search.py)
   calls fixed `/search?q=…&format=json` and takes the first 10 hits.
   SearXNG-compatible shape = near-zero integration.
2. **In-stack Docker sidecar** — must run on agora-app-net / worker loopback,
   no host-published port, no API keys.
3. **Egress-IP resilience** — own index or API-based engines beat
   HTML scrapers of blocked upstreams.
4. **Academic topicality** — §23 evidence needs arXiv/DOI-class sources;
   the distribution gate (search_gate.py) scores academic domains only.
5. **Maintenance** — pushed recently, not archived.

## Verdicts

| App | Type | JSON API | Self-host | Activity | Verdict |
|---|---|---|---|---|---|
| **Degoog** | metasearch aggregator | **SearXNG-compatible JSON** (toggle in Server settings) + native API + MCP | Docker, compose examples (simple/valkey/postgres) | 2,704★, pushed 2026-12-21 | **#1 candidate** |
| **OpenSERP** | browser-rendered SERP API | REST JSON, per-engine + megasearch, MCP, page→Markdown | Docker image `karust/openserp` | 1,696★, pushed 2026-11-25 | **#2 candidate** |
| **DDGS** (`deedy5/ddgs`) | Python metasearch library | FastAPI server (`ddgs[api]`) + MCP (`ddgs[mcp]`) | pip install, no container needed | 3,137★, pushed 2026-10-23 | **#3 — library, not a server** |
| Websurfx | Rust metasearch | **No** — HTML only; REST API is an open issue (#706) | Docker/Rust | 1,238★, pushed 2026-12-01 | Reject: provider rewrite, same scrapers |
| 4get | PHP metasearch | **No** — HTML only (MCP wrappers target public 4get.ca) | Docker/PHP | GitHub mirror stale (2024); canonical git.lolcat.ca | Reject: same scrapers, no API |
| LibreY | PHP metasearch fork | No documented JSON API | Docker/PHP | 338★, last push 2026-06-10 | Reject: small, stale, same scrapers |
| YaCy | own P2P index | JSON/XML via /yacysearch.html | Java, heavy | 4,128★, pushed 2026-12-11 | Reject: cold index = months of crawling, poor relevance |
| Marginalia | own curated index | JSON via Accept header; new API2 needs key | Java, x86-64 only, heavy index build | 2,293★, pushed 2026-12-19 | Reject for §23: text/small-web focus, not academic; heavy |
| Mwmbl | own index | API v1/v2 JSON (key/quota, free tier 1k/mo) | Python, index dumps | 1,919★, pushed 2026-12-19 | Reject: thin coverage, key/quota, own-index relevance risk |
| Whoogle | Google proxy | HTML | Docker | 11,539★, **archived 2026-07-14** — "no longer returns search results" | Reject: dead |
| Stract | own index (Rust) | API existed | — | 2,364★, **archived 2026-04**, stract.com shut down | Reject: dead |
| Vane (ex-Perplexica) | AI answering engine | Chat API, not a search provider | Docker | 38,627★, pushed 2026-12-01 | Wrong layer: it *consumes* a search backend (SearXNG/Brave/Tavily) + LLM synthesis; not a replacement |

## Notes per candidate

**Degoog** (degoog-org/degoog, AGPL-3.0, TypeScript): plugin/transport
system (engines, bang plugins, FlareSolverr/curl transports), MCP compose
example, and a SearXNG-compatible JSON mode. The compat mode means
`SearXNGProvider` could point at Degoog with only a base-URL change —
but that must be verified against the gate, not assumed (compat shape ≠
same ranking/merge). Best next test: scratch sidecar, enable compat,
run `preflight_search.sh` against it via `AGORA_SEARCH_WORKER` override.

**OpenSERP** (karust/openserp, MIT, Go): real-browser rendering for
Google/Bing/Yandex/Baidu/DDG/Ecosia, structured JSON + Markdown page
extraction, MCP native. Attractive because browser rendering may evade
some egress-IP blocks — but unproven from Collosus, and heavier than
SearXNG (Chromium per query). Test with the gate on a scratch port before
any consideration.

**DDGS** (deedy5/ddgs, MIT, Python): backends bing/brave/duckduckgo/
google/grokipedia/mojeek/startpage/yandex/yahoo/wikipedia — i.e. the
*same* blocked upstreams, no academic engines. Value is convenience
(no container, FastAPI/MCP), not resilience. Could be a fallback
provider behind the existing provider abstraction, not a fix.

## Live scratch test (2026-12-21)

Scratch container `agora-degoog-scratch` in worker netns (:4444), fresh
data, engines installed via `/api/store/install` (bing, duckduckgo,
brave, ecosia, startpage, wikipedia), `searxApiEnabled=true` via
`/api/settings/general`. Scored with the real `agora.eval.search_gate`
layer over the 10 `DEFAULT_QUERIES`, first-10 only:

```
search-gate PASS: 8/10 relevant (need >= 6); junk=2 empty=0 dead=0
```

Engine fingerprint (same egress-IP failure mode as SearXNG):
Bing ok but dictionary junk; Brave 429; DuckDuckGo 10s timeout;
Ecosia 403; **Startpage ok (20 results, incl. arXiv/DOI)**; Wikipedia ok.
Weaknesses: first-10 carries 2–8 junk hits per query (gate only needs
topical>=1); the two negation/counter-evidence queries scored 0 topical,
8 junk; no academic engines in the store — topical hits ride on
Startpage scraping arXiv/DOI pages; DDG's 10s timeout drags every query.
Integration cost: provider must call `/api/search` (not `/search`) and
parse `content` — a small `SearXNGProvider`-sibling, not a URL swap.
SearXNG (fixed) scored 10/10 at relaunch, 7/10 on the next mid-run
preflight tick. Scratch container removed after the test; probe script
kept at `.scratch/degoog-gate-probe.py`.

## Live scratch test — OpenSERP (2026-12-21)

Scratch container `agora-openserp-scratch` in worker netns (:7001),
`/mega/search?mode=balanced&limit=10`, organic only, scored with the
real `agora.eval.search_gate` layer over the 10 `DEFAULT_QUERIES`:

```
search-gate PASS: 10/10 relevant (need >= 6); junk=0 empty=0 dead=0
```

But the margin is thin: topical=1–3 per query (SearXNG+OpenAlex/Crossref
fills the top 10), junk=0–4 in the first 10. Every query took ~15.0s —
a fixed timeout floor while one engine hangs. Responded: Google,
Yandex, Bing (browser rendering breaks the egress-IP block);
Baidu flaky (2/10); Ecosia blocked; DuckDuckGo proxy timeout. Google
results come back as `google.com/goto?url=...` redirect links, so the
gate undercounts their topicality. Integration: new `OpenSERPProvider`
(`/mega/search`, `text`/`limit` params, organic filter, `meta` health);
no academic engines — topicality depends on general SERPs surfacing
arXiv/DOI. Scratch container removed; probe kept at
`.scratch/openserp-gate-probe.py`.

## Recommendation

1. **Keep the current SearXNG + OpenAlex/Crossref config** for v7 and any
   near-term round. It passes the distribution gate 10/10 with no keys.
2. **Test Degoog next** (scratch sidecar, SearXNG-compat mode, gate
   probe). If it passes 10/10 and survives a week of mid-run monitors,
   it is the lowest-risk replacement path.
3. **Test OpenSERP second** for browser-rendered evasion of IP blocks.
4. Do not spend time on Whoogle/Stract (dead), Websurfx/4get/LibreY
   (no JSON API, same scrapers), own-index engines (YaCy/Marginalia/Mwmbl)
   for §23 — their relevance/coverage profile does not match an academic
   evidence benchmark, and Vane is a consumer, not a provider.
