"""T5.3 / §12.1–§12.2 — `web_search` providers: fake (default) + SearXNG.

Spec anchors:
* §12.1: `web_search` takes a query (up to 300 chars) and returns 1–10 hits
  (titles, URLs, snippets). Search snippets remain discovery aids, not
  verified evidence (§12.4) — evidence always goes through fetch_url →
  T5.2 extraction.
* §12.2 `fixed_search_service`: the SearXNG destination is operator-
  configured; "The model cannot supply SearXNG host/path." The destination
  arrives ONLY from `AgoraSettings.search_service_pin()` via
  `HardenedFetcher.from_settings` (the §12.2 pin, T5.1) — a model-supplied
  argument can never steer the internal search destination. The search
  ROUTE is also fixed here (`/search?format=json`), not a provider argument.
* Acceptance: offline fake tests (this module) + a separately opted-in
  `live_net` SearXNG check (tests/unit/test_search_live_net.py).

The provider API mirrors the tool's typed contract: `search(query, limit)
-> SearchProviderResult`. `limit` is clamped to 1–10 (§12.1 "results 1–10");
`outcome` is a stable machine string — the model sees the outcome, never a
stack trace.
"""

from __future__ import annotations

import asyncio
import json
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from agora.tools.transport import HardenedFetcher

if TYPE_CHECKING:
    from agora.settings import AgoraSettings

#: §12.1: query up to 300 chars.
MAX_QUERY_CHARS = 300
#: §12.1: results 1–10.
MIN_RESULTS = 1
MAX_RESULTS = 10

#: Fixed SearXNG search route (§12.2: "fixed search route").
SEARXNG_SEARCH_ROUTE = "/search"
#: The JSON output format is a fixed route parameter, not model input.
SEARXNG_FORMAT = "json"


@dataclass(frozen=True)
class SearchHit:
    """One `web_search` result: title, URL, snippet (discovery aids only)."""

    title: str
    url: str
    snippet: str


@dataclass(frozen=True)
class SearchProviderResult:
    """Typed visible outcome (§12.1): `ok` carries hits; failures carry a
    stable `code` (transport outcome / machine string) and no hits."""

    outcome: str
    hits: tuple[SearchHit, ...] = ()
    code: str = ""
    detail: str = ""  # redacted (host + machine code only)
    #: ADR-0088: which provider served this result ("searxng" / "openserp" /
    #: "degoog" / "tavily" / "fake"); "" for results built before stamping.
    provider: str = ""


class SearchProvider(Protocol):
    async def search(self, query: str, limit: int = MAX_RESULTS) -> SearchProviderResult: ...


def clamp_limit(limit: int) -> int:
    return max(MIN_RESULTS, min(MAX_RESULTS, int(limit)))


def validate_query(query: str) -> str:
    """§12.1: query up to 300 chars, non-empty."""
    q = (query or "").strip()
    if not q:
        raise ValueError("empty query")
    if len(q) > MAX_QUERY_CHARS:
        raise ValueError(f"query exceeds {MAX_QUERY_CHARS} chars")
    return q


# --- fake provider (default; offline, deterministic) ----------------------------


class FakeSearchProvider:
    """The dev/fake `web_search` provider (§1.4: fake mode runs the whole
    stack offline). Deterministic per (query, limit): the same query yields
    the same hits on every call and in every recovery replay — the fake
    inference mode must be replay-stable (T3.5 recovery re-runs tool calls).

    Hits are SYNTHETIC discovery aids: `https://fake.search/agora/<slug>`
    URLs that resolve nowhere real; they never carry evidence (fetching one
    through the hardened transport is a normal public_web fetch that will
    fail DNS — a typed outcome, as it should).
    """

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []  # audit: (query, clamped limit)

    async def search(self, query: str, limit: int = MAX_RESULTS) -> SearchProviderResult:
        q = validate_query(query)
        n = clamp_limit(limit)
        self.calls.append((q, n))
        slug = _slug(q)
        hits = tuple(
            SearchHit(
                title=f"[fake] {q} — result {i + 1}",
                url=f"https://fake.search/agora/{slug}/result-{i + 1}",
                snippet=f"Fake search snippet {i + 1} for: {q[:120]}",
            )
            for i in range(n)
        )
        return SearchProviderResult(outcome="ok", hits=hits)


def _slug(query: str) -> str:
    slug = "-".join(_alnum(c) for c in query.lower().split() if _alnum(c))
    return slug[:80] or "query"


def _alnum(c: str) -> str:
    return c if c.isalnum() else ""


# --- SearXNG provider (fixed_search_service, §12.2) ------------------------------


class SearXNGProvider:
    """The §12.2 `fixed_search_service` provider.

    The destination is the fetcher's pin (derived from `AGORA_SEARXNG_URL`);
    this class builds ONLY the fixed route and parses the JSON. It holds no
    host, no path override, no credentials — the model cannot steer it.
    """

    def __init__(self, fetcher: HardenedFetcher, *, base_url: str) -> None:
        self._fetcher = fetcher
        self._base_url = base_url.rstrip("/")

    def build_url(self, query: str) -> str:
        """Fixed search route: `<base>/search?format=json&<urlencoded query>`."""
        q = validate_query(query)
        return (
            self._base_url
            + SEARXNG_SEARCH_ROUTE
            + "?"
            + urllib.parse.urlencode({"q": q, "format": SEARXNG_FORMAT})
        )

    async def search(self, query: str, limit: int = MAX_RESULTS) -> SearchProviderResult:
        q = validate_query(query)
        n = clamp_limit(limit)
        res = self._fetcher.fetch(self.build_url(q))
        if not res.ok:
            return SearchProviderResult(
                outcome=_map_outcome(res.outcome),
                code=res.code or res.outcome.value,
                detail=res.detail,
            )
        try:
            payload = json.loads(res.body.decode("utf-8", errors="replace"))
        except (ValueError, UnicodeDecodeError):
            return SearchProviderResult(outcome="malformed", code="not_json", detail="redacted_host")
        if not isinstance(payload, dict):
            return SearchProviderResult(outcome="malformed", code="not_json_object", detail="")
        raw = payload.get("results")
        if not isinstance(raw, list):
            return SearchProviderResult(outcome="malformed", code="missing_results", detail="")
        hits: list[SearchHit] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "")
            if not url.startswith(("http://", "https://")):
                continue  # never surface a non-web result as a hit
            hits.append(
                SearchHit(
                    title=str(item.get("title") or "")[:512],
                    url=url,
                    snippet=str(item.get("content") or "")[:1000],
                )
            )
            if len(hits) >= n:
                break
        if not hits:
            return SearchProviderResult(outcome="empty", code="no_results")
        return SearchProviderResult(outcome="ok", hits=tuple(hits))


def _map_outcome(outcome: object) -> str:
    """Transport outcome → search-visible outcome (the model sees outcomes,
    not tracebacks; codes preserve the transport machine string)."""
    from agora.tools.transport import FetchOutcome

    if outcome is FetchOutcome.PAYLOAD_TOO_LARGE:
        return "oversize"
    if outcome is FetchOutcome.TIMEOUT:
        return "timeout"
    if outcome is FetchOutcome.HTTP_ERROR:
        return "http_error"
    if outcome is FetchOutcome.UNSUPPORTED_CONTENT_TYPE:
        return "unsupported_content_type"
    return "unavailable"


# --- Tavily provider (keyed search API, ADR-0058) ---------------------------------


class TavilyProvider:
    """ADR-0058 keyed search provider (Tavily `/search`).

    Escapes the datacenter IP-level search-engine degradation the internal
    SearXNG path is subject to (ADR-0057): results are computed on the
    provider's infrastructure. The endpoint is OPERATOR-fixed (settings
    `AGORA_TAVILY_BASE_URL`, default `https://api.tavily.com`) and the
    credential is OPERATOR-held (`AGORA_TAVILY_API_KEY`) — the model supplies
    only the query, so it cannot steer the destination or the credential.
    The transport is the same §12.3 hardened fetcher (public https, 443),
    via `post_json` (the POST-with-body path added for keyed APIs).
    """

    def __init__(self, settings: AgoraSettings, *, search_post: Callable[..., Any] | None = None) -> None:
        self._settings = settings
        self._base_url = settings.AGORA_TAVILY_BASE_URL.rstrip("/")
        self._api_key = settings.AGORA_TAVILY_API_KEY
        self._search_post = search_post  # test seam: (url, payload, headers) -> (status, body)

    async def search(self, query: str, limit: int = MAX_RESULTS) -> SearchProviderResult:
        q = validate_query(query)
        n = clamp_limit(limit)
        if not self._api_key:
            return SearchProviderResult(
                outcome="unavailable", code="no_api_key", detail="operator credential not configured"
            )
        if self._search_post is not None:
            status, body = self._search_post(
                self._base_url + "/search",
                {"query": q, "max_results": n},
                {"Authorization": f"Bearer {self._api_key}"},
            )
            if status >= 400:
                return SearchProviderResult(outcome="http_error", code=f"status_{status}", detail="")
            payload: Any
            try:
                payload = json.loads(body)
            except (ValueError, UnicodeDecodeError):
                return SearchProviderResult(outcome="malformed", code="not_json", detail="")
            if not isinstance(payload, dict):
                return SearchProviderResult(outcome="malformed", code="not_json_object", detail="")
        else:
            res = HardenedFetcher.from_settings(
                self._settings, content_types=frozenset({"application/json"})
            ).post_json(
                self._base_url + "/search",
                payload={"query": q, "max_results": n},
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
            if not res.ok:
                return SearchProviderResult(
                    outcome=_map_outcome(res.outcome),
                    code=res.code or res.outcome.value,
                    detail=res.detail,
                )
            try:
                payload = json.loads(res.body.decode("utf-8", errors="replace"))
            except (ValueError, UnicodeDecodeError):
                return SearchProviderResult(outcome="malformed", code="not_json", detail="")
            if not isinstance(payload, dict):
                return SearchProviderResult(outcome="malformed", code="not_json_object", detail="")
        raw = payload.get("results")
        if not isinstance(raw, list):
            return SearchProviderResult(outcome="malformed", code="missing_results", detail="")
        hits: list[SearchHit] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "")
            if not url.startswith(("http://", "https://")):
                continue  # never surface a non-web result as a hit
            hits.append(
                SearchHit(
                    title=str(item.get("title") or "")[:512],
                    url=url,
                    snippet=str(item.get("content") or "")[:1000],
                )
            )
            if len(hits) >= n:
                break
        if not hits:
            return SearchProviderResult(outcome="empty", code="no_results")
        return SearchProviderResult(outcome="ok", hits=tuple(hits))


# --- ADR-0088 fallback providers (internal services, §12.2 pin discipline) ------

#: Fixed OpenSERP route: browser-rendered mega search, balanced mode.
OPENSERP_SEARCH_ROUTE = "/mega/search"
OPENSERP_MODE = "balanced"
#: Fixed Degoog route: SearXNG-compatible JSON shape, native /api path.
DEGOOG_SEARCH_ROUTE = "/api/search"
#: Fixed Forage route (ADR-0089): SearXNG-compatible JSON, native /search.
FORAGE_SEARCH_ROUTE = "/search"
FORAGE_FORMAT = "json"


def _parse_json_body(res: Any) -> SearchProviderResult | dict[str, Any]:
    """Shared JSON-body decoding for the ADR-0088 providers (same typed
    malformed outcomes as the SearXNG/Tavily paths)."""
    try:
        payload = json.loads(res.body.decode("utf-8", errors="replace"))
    except (ValueError, UnicodeDecodeError):
        return SearchProviderResult(outcome="malformed", code="not_json", detail="redacted_host")
    if not isinstance(payload, dict):
        return SearchProviderResult(outcome="malformed", code="not_json_object", detail="")
    return payload


def _hits_from_results(
    raw: Any, n: int, *, snippet_keys: tuple[str, ...] = ("content",), only_type: str | None = None
) -> tuple[SearchHit, ...] | None:
    """Shared `results`-list parsing: web URLs only, clamped to `n`.
    Returns None when `raw` is not a list (caller maps to `missing_results`);
    filters out items whose `type` is present and != `only_type`."""
    if not isinstance(raw, list):
        return None
    hits: list[SearchHit] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        if only_type is not None and "type" in item and item.get("type") != only_type:
            continue  # e.g. OpenSERP news/images — §12.1 wants web hits only
        url = str(item.get("url") or "")
        if not url.startswith(("http://", "https://")):
            continue  # never surface a non-web result as a hit
        snippet = ""
        for key in snippet_keys:
            snippet = str(item.get(key) or "")
            if snippet:
                break
        hits.append(SearchHit(title=str(item.get("title") or "")[:512], url=url, snippet=snippet[:1000]))
        if len(hits) >= n:
            break
    return tuple(hits)


class _PinnedJsonProvider:
    """Base for the ADR-0088 internal-service providers: fixed route,
    destination ONLY from the constructor-fixed base_url (the §12.2 pin
    derived from the operator's `AGORA_*_URL`), JSON parse, typed outcomes."""

    NAME: str = ""

    def __init__(self, fetcher: HardenedFetcher, *, base_url: str) -> None:
        self._fetcher = fetcher
        self._base_url = base_url.rstrip("/")

    def build_url(self, query: str, limit: int = MAX_RESULTS) -> str:  # noqa: D102 - subclass route
        raise NotImplementedError

    async def _fetch(self, query: str, limit: int) -> SearchProviderResult | tuple[int, dict[str, Any]]:
        q = validate_query(query)
        n = clamp_limit(limit)
        res = self._fetcher.fetch_json(self.build_url(q, n))
        if not res.ok:
            return SearchProviderResult(
                outcome=_map_outcome(res.outcome),
                code=res.code or res.outcome.value,
                detail=res.detail,
                provider=self.NAME,
            )
        parsed = _parse_json_body(res)
        if isinstance(parsed, SearchProviderResult):
            return SearchProviderResult(
                outcome=parsed.outcome, code=parsed.code, detail=parsed.detail, provider=self.NAME
            )
        return n, parsed

    @staticmethod
    def _finish(
        name: str, parsed: tuple[int, dict[str, Any]], *, snippet_keys: tuple[str, ...], only_type: str | None
    ) -> SearchProviderResult:
        n, payload = parsed
        hits = _hits_from_results(payload.get("results"), n, snippet_keys=snippet_keys, only_type=only_type)
        if hits is None:
            return SearchProviderResult(outcome="malformed", code="missing_results", provider=name)
        if not hits:
            return SearchProviderResult(outcome="empty", code="no_results", provider=name)
        return SearchProviderResult(outcome="ok", hits=hits, provider=name)


class OpenSERPProvider(_PinnedJsonProvider):
    """ADR-0088 fallback: browser-rendered mega search (`/mega/search`).

    Transport diversity, not quality: headless-browser rendering breaks
    the datacenter-IP blocks that suspend HTTP scrapers (gate-measured
    10/10 relevant, topical=1–3/query, ~15s/query on 2026-12-21) — hence
    fallback-only behind SearXNG, never primary. `limit` is sent upstream
    and re-clamped here (§12.1 1–10); non-organic types are dropped.
    """

    NAME = "openserp"

    def build_url(self, query: str, limit: int = MAX_RESULTS) -> str:
        q = validate_query(query)
        return (
            self._base_url
            + OPENSERP_SEARCH_ROUTE
            + "?"
            + urllib.parse.urlencode({"text": q, "limit": str(clamp_limit(limit)), "mode": OPENSERP_MODE})
        )

    async def search(self, query: str, limit: int = MAX_RESULTS) -> SearchProviderResult:
        fetched = await self._fetch(query, limit)
        if isinstance(fetched, SearchProviderResult):
            return fetched
        return self._finish(self.NAME, fetched, snippet_keys=("snippet",), only_type="organic")


class DegoogProvider(_PinnedJsonProvider):
    """ADR-0088 fallback: Degoog's SearXNG-compatible JSON (`/api/search`).

    Same `results`/`unresponsive_engines` shape as SearXNG but a different
    route and `content` snippets; gate-measured 8/10 relevant on
    2026-12-21 (Startpage transport works from this IP; no academic
    engines in the store). Requires the instance's `searxApiEnabled`
    setting (deploy/degoog/init.sh) — without it the route is disabled.
    """

    NAME = "degoog"

    def build_url(self, query: str, limit: int = MAX_RESULTS) -> str:
        q = validate_query(query)
        return self._base_url + DEGOOG_SEARCH_ROUTE + "?" + urllib.parse.urlencode({"q": q, "format": "json"})

    async def search(self, query: str, limit: int = MAX_RESULTS) -> SearchProviderResult:
        fetched = await self._fetch(query, limit)
        if isinstance(fetched, SearchProviderResult):
            return fetched
        return self._finish(self.NAME, fetched, snippet_keys=("content", "snippet"), only_type=None)


class ForageProvider(_PinnedJsonProvider):
    """ADR-0089 browser-rendered general-web leg: Forage `/search`.

    Forage renders Google/Bing/DDG SERPs in a real browser (Playwright/
    Patchright, paced with jitter), so it answers from egress IPs where
    bare-HTTP scrapers are fingerprint-suspended — gate-measured 10/10
    relevant, topical=3–6/query, junk=0, ~1.8s/query on 2026-12-21. It is
    NOT a fallback: it is one leg of the merged primary, whose other leg
    (SearXNG) supplies the academic-API coverage Forage lacks. Same
    SearXNG-compatible `results` shape; `limit` is sent upstream and
    re-clamped here (§12.1 1–10).
    """

    NAME = "forage"

    def build_url(self, query: str, limit: int = MAX_RESULTS) -> str:
        q = validate_query(query)
        return (
            self._base_url
            + FORAGE_SEARCH_ROUTE
            + "?"
            + urllib.parse.urlencode({"q": q, "format": FORAGE_FORMAT, "limit": str(clamp_limit(limit))})
        )

    async def search(self, query: str, limit: int = MAX_RESULTS) -> SearchProviderResult:
        fetched = await self._fetch(query, limit)
        if isinstance(fetched, SearchProviderResult):
            return fetched
        return self._finish(self.NAME, fetched, snippet_keys=("content", "snippet"), only_type=None)


# --- ADR-0089 merged primary -------------------------------------------------

#: Host suffixes treated as academic sources when ranking merged results.
#: Mirrors the topical-domain set used by the ADR-0057 distribution gate
#: (`agora.eval.search_gate.TOPICAL_DOMAINS`), plus the proceedings hosts
#: Forage's browser SERPs surface for the same queries.
ACADEMIC_DOMAINS = frozenset(
    {
        "arxiv.org",
        "semanticscholar.org",
        "openreview.net",
        "aclanthology.org",
        "dl.acm.org",
        "doi.org",
        "openaccess.thecvf.com",
        "jmlr.org",
        "ojs.aaai.org",
        "proceedings.neurips.cc",
        "link.springer.com",
        "nature.com",
        "science.org",
        "pubmed.ncbi.nlm.nih.gov",
    }
)


def _is_academic(url: str) -> bool:
    try:
        host = urllib.parse.urlsplit(url).netloc.lower()
    except ValueError:
        return False
    return any(host == d or host.endswith("." + d) for d in ACADEMIC_DOMAINS)


def _url_key(url: str) -> tuple[str, str, str, str]:
    """Dedupe key: scheme/host case-insensitive, trailing-slash-insensitive
    path, query preserved (case-sensitive), fragment dropped."""
    parts = urllib.parse.urlsplit(url)
    return (parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", parts.query)


def _title_key(title: str) -> str:
    """Dedupe key for the same work under different URLs (abstract page,
    PDF, mirror): casefold, whitespace-collapsed, trailing punctuation
    stripped. Empty titles never dedupe (return "")."""
    key = " ".join(title.casefold().split()).rstrip(".:;-—–?!")
    return key


class MergedSearchProvider:
    """ADR-0089: query the academic leg (SearXNG/OpenAlex/Crossref) and the
    browser leg (Forage) concurrently, merge + dedupe by normalized URL,
    rank academic hits first (stable within each tier), cap at `limit`.

    One leg failing never masks the other: a transport failure on either
    side still yields the surviving leg's hits. Only when BOTH legs return
    no hits does the merged result become non-`ok` (empty when both are
    empty, else the first leg's typed failure) — so the ADR-0088 fallback
    chain still fires on a genuinely dead distribution, never on a
    one-leg outage.
    """

    def __init__(self, legs: tuple[SearchProvider, ...]) -> None:
        if not legs:
            raise ValueError("MergedSearchProvider requires at least one leg")
        self._legs = legs

    async def search(self, query: str, limit: int = MAX_RESULTS) -> SearchProviderResult:
        q = validate_query(query)
        n = clamp_limit(limit)
        results = await asyncio.gather(*(leg.search(q, n) for leg in self._legs))
        seen: set[tuple[str, str, str, str]] = set()
        seen_titles: set[str] = set()
        academic: list[SearchHit] = []
        general: list[SearchHit] = []
        for result in results:
            if result.outcome != "ok":
                continue
            for hit in result.hits:
                key = _url_key(hit.url)
                if key in seen:
                    continue
                title_key = _title_key(hit.title)
                if title_key and title_key in seen_titles:
                    continue  # same work under a second URL — frees a hit slot
                seen.add(key)
                if title_key:
                    seen_titles.add(title_key)
                (academic if _is_academic(hit.url) else general).append(hit)
        merged = (academic + general)[:n]
        if merged:
            return SearchProviderResult(outcome="ok", hits=tuple(merged), provider="merged")
        if all(r.outcome == "empty" for r in results):
            return SearchProviderResult(outcome="empty", code="no_results", provider="merged")
        for result in results:
            if result.outcome != "ok":
                return result
        return SearchProviderResult(outcome="empty", code="no_results", provider="merged")


class FallbackSearchProvider:
    """ADR-0088: try the primary, then each fallback in order, on any
    non-`ok` outcome (transport failure, malformed, or empty — an empty
    primary is a dead distribution, not an answer). The first `ok`
    result wins, stamped with the serving provider. If all fail, the
    LAST tried result is returned (the most recent failure, still a
    typed outcome — never a silent primary-only mask)."""

    def __init__(self, primary: SearchProvider, fallbacks: tuple[tuple[str, SearchProvider], ...]) -> None:
        self._primary = primary
        self._fallbacks = fallbacks

    async def search(self, query: str, limit: int = MAX_RESULTS) -> SearchProviderResult:
        last = await self._primary.search(query, limit)
        if last.outcome == "ok":
            return last
        for _name, provider in self._fallbacks:
            result = await provider.search(query, limit)
            if result.outcome == "ok":
                return result
            last = result
        return last


# --- composition -----------------------------------------------------------------


def build_search_provider(
    settings: AgoraSettings,
    *,
    fetcher: HardenedFetcher | None = None,
    search_post: Callable[..., Any] | None = None,
) -> SearchProvider:
    """§12.1 composition point. `fake` (default) → the offline deterministic
    provider; `searxng` → the fixed internal service over the pinned fetcher;
    `tavily` → the keyed API (ADR-0058) over the same hardened fetcher.
    `search_post` is a test seam (inject a canned (status, body) responder).
    The content-type policy is per-use: web extraction admits html/text, the
    search routes admit application/json — composition decides, never the
    model."""
    if settings.AGORA_SEARCH_PROVIDER == "searxng":
        f = fetcher or HardenedFetcher.from_settings(settings, content_types=frozenset({"application/json"}))
        searxng_leg: SearchProvider = SearXNGProvider(f, base_url=settings.AGORA_SEARXNG_URL)
        if settings.AGORA_FORAGE_URL:
            # ADR-0089: merged primary — academic APIs (SearXNG) + browser
            # SERPs (Forage). Forage gets its own §12.2 pin from its operator
            # URL and a 60s deadline (browser fan-out, like ADR-0088).
            forage_fetcher = HardenedFetcher.from_settings(
                settings,
                content_types=frozenset({"application/json"}),
                pin_url=settings.AGORA_FORAGE_URL,
                total_deadline_s=60.0,
            )
            primary: SearchProvider = MergedSearchProvider(
                (
                    searxng_leg,
                    ForageProvider(forage_fetcher, base_url=settings.AGORA_FORAGE_URL),
                )
            )
        else:
            primary = searxng_leg
    elif settings.AGORA_SEARCH_PROVIDER == "tavily":
        primary = TavilyProvider(settings, search_post=search_post)
    else:
        return FakeSearchProvider()
    # ADR-0088: exception-only fallbacks (live providers only; the fake
    # provider stays deterministic and un-wrapped). Each fallback gets its
    # own §12.2 pin from its operator URL. Unknown names fail closed.
    fallbacks: list[tuple[str, SearchProvider]] = []
    for name in settings.search_fallbacks():
        url = settings.search_fallback_url(name)
        if url is None:
            raise ValueError(f"unknown search fallback {name!r} (allowed: openserp, degoog)")
        fb_fetcher = HardenedFetcher.from_settings(
            # ADR-0088: fallbacks get a 60s deadline — OpenSERP's browser
            # fan-out cold queries exceed the 30s primary envelope.
            settings,
            content_types=frozenset({"application/json"}),
            pin_url=url,
            total_deadline_s=60.0,
        )
        if name == "openserp":
            fallbacks.append((name, OpenSERPProvider(fb_fetcher, base_url=url)))
        else:
            fallbacks.append((name, DegoogProvider(fb_fetcher, base_url=url)))
    if not fallbacks:
        return primary
    return FallbackSearchProvider(primary, tuple(fallbacks))


__all__ = [
    "DegoogProvider",
    "FallbackSearchProvider",
    "FakeSearchProvider",
    "ForageProvider",
    "MergedSearchProvider",
    "OpenSERPProvider",
    "SearXNGProvider",
    "TavilyProvider",
    "SearchHit",
    "SearchProvider",
    "SearchProviderResult",
    "DEGOOG_SEARCH_ROUTE",
    "FORAGE_FORMAT",
    "FORAGE_SEARCH_ROUTE",
    "OPENSERP_MODE",
    "OPENSERP_SEARCH_ROUTE",
    "SEARXNG_FORMAT",
    "SEARXNG_SEARCH_ROUTE",
    "ACADEMIC_DOMAINS",
    "MAX_QUERY_CHARS",
    "MAX_RESULTS",
    "MIN_RESULTS",
    "build_search_provider",
    "clamp_limit",
    "validate_query",
]
