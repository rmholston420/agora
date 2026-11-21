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

import json
import urllib.parse
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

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


# --- composition -----------------------------------------------------------------


def build_search_provider(
    settings: AgoraSettings, *, fetcher: HardenedFetcher | None = None
) -> SearchProvider:
    """§12.1 composition point. `fake` (default) → the offline deterministic
    provider; `searxng` → the fixed-service provider over the pinned fetcher
    (constructed from settings when not injected). The content-type policy is
    per-use: web extraction admits html/text, the search route admits
    application/json — composition decides, never the model."""
    if settings.AGORA_SEARCH_PROVIDER == "searxng":
        f = fetcher or HardenedFetcher.from_settings(settings, content_types=frozenset({"application/json"}))
        return SearXNGProvider(f, base_url=settings.AGORA_SEARXNG_URL)
    return FakeSearchProvider()


__all__ = [
    "FakeSearchProvider",
    "SearXNGProvider",
    "SearchHit",
    "SearchProvider",
    "SearchProviderResult",
    "SEARXNG_FORMAT",
    "SEARXNG_SEARCH_ROUTE",
    "MAX_QUERY_CHARS",
    "MAX_RESULTS",
    "MIN_RESULTS",
    "build_search_provider",
    "clamp_limit",
    "validate_query",
]
