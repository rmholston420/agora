"""T5.3 / §12.1–§12.2 — search providers (offline; no network).

* Fake provider: deterministic, replay-stable, clamped 1–10, query ≤300.
* SearXNG provider: fixed route (`/search?format=json`), destination ONLY
  from the §12.2 pin (model cannot steer), typed outcomes for transport
  failures, JSON parsing (malformed/missing-results/empty/non-web URLs).
* Composition: fake by default; searxng requires the validated
  loopback URL (settings gate) and passes application/json as the
  per-use content-type policy.

The SearXNG parse paths run against a REAL local JSON fixture server over
the REAL composition path: `build_search_provider(settings)` with
`AGORA_SEARXNG_URL` pointing at the fixture, so the §12.2 pin is exactly
what production derives (the offline guard exempts the fixture destination).
The separately opted-in live check lives in `test_search_live_net.py`
(`-m live_net`).
"""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from agora.offline_guard import allow_fixture_destinations
from agora.settings import AgoraSettings, UnsafeSettingsError
from agora.tools.search import (
    MAX_QUERY_CHARS,
    MAX_RESULTS,
    FakeSearchProvider,
    SearchHit,
    SearchProviderResult,
    SearXNGProvider,
    build_search_provider,
    clamp_limit,
    validate_query,
)
from agora.tools.transport import HardenedFetcher

# --- query / limit contract (§12.1) ----------------------------------------------


def test_validate_query() -> None:
    assert validate_query("  hello  ") == "hello"
    assert len(validate_query("x" * MAX_QUERY_CHARS)) == MAX_QUERY_CHARS
    for bad in ("", "   ", "x" * (MAX_QUERY_CHARS + 1)):
        try:
            validate_query(bad)
            raise AssertionError(f"expected ValueError for {bad!r}")
        except ValueError:
            pass


def test_clamp_limit() -> None:
    assert clamp_limit(0) == 1
    assert clamp_limit(1) == 1
    assert clamp_limit(5) == 5
    assert clamp_limit(10) == 10
    assert clamp_limit(99) == 10


# --- fake provider (deterministic, replay-stable) --------------------------------


def test_fake_deterministic_and_clamped() -> None:
    p = FakeSearchProvider()
    r1 = asyncio.run(p.search("agora research", 5))
    r2 = asyncio.run(p.search("agora research", 5))
    assert r1 == r2, "fake must be replay-stable (T3.5 recovery re-runs tools)"
    assert r1.outcome == "ok"
    assert len(r1.hits) == 5
    assert all(isinstance(h, SearchHit) for h in r1.hits)
    assert r1.hits[0].title.startswith("[fake] agora research — result 1")
    assert r1.hits[0].url.startswith("https://fake.search/agora/")
    assert "agora research" in r1.hits[0].snippet
    # Distinct queries produce distinct hit sets (discovery aid, not cache).
    r3 = asyncio.run(p.search("quantum flux", 5))
    assert r3.hits[0].url != r1.hits[0].url


def test_fake_limit_bounds() -> None:
    p = FakeSearchProvider()
    assert len(asyncio.run(p.search("q", 0)).hits) == 1
    assert len(asyncio.run(p.search("q", 1)).hits) == 1
    assert len(asyncio.run(p.search("q", 99)).hits) == MAX_RESULTS


def test_fake_audit_log() -> None:
    p = FakeSearchProvider()
    asyncio.run(p.search("  q  ", 50))
    assert p.calls == [("q", 10)]  # query trimmed, limit clamped


# --- SearXNG provider: fixed route (no model steering, §12.2) ---------------------


def test_fixed_route_and_no_steering() -> None:
    prov = SearXNGProvider(_fetcher(), base_url="http://127.0.0.1:8889")
    url = prov.build_url("hello world")
    assert url == "http://127.0.0.1:8889/search?q=hello+world&format=json"
    # base_url is constructor-fixed; there is no setter and no per-call host arg.
    assert not hasattr(prov, "set_base_url")
    # A query containing a fake host cannot redirect the route.
    url2 = prov.build_url("http://evil.example/x")
    assert url2.startswith("http://127.0.0.1:8889/search?q=")
    assert "evil.example" not in url2.split("q=")[0]


def test_searxng_provider_rejects_bad_query() -> None:
    prov = SearXNGProvider(_fetcher(), base_url="http://127.0.0.1:8889")
    try:
        asyncio.run(prov.search(""))
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


# --- SearXNG provider: JSON parse against a REAL local fixture server ------------


class _SearXNGHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        split = urlsplit(self.path)
        if split.path == "/healthz":
            self._send(b"OK", "text/plain")
            return
        if split.path != "/search":
            self._send(b"not found", "text/plain", 404)
            return
        q = (parse_qs(split.query).get("q") or [""])[0]
        if q == "marker-html":
            # The JSON-scoped fetcher must reject a non-JSON content type at
            # the same route (§12.3(12) is per-use).
            self._send(b"<html>not json</html>", "text/html")
            return
        self._send(self._expected(q).encode("utf-8"), "application/json")

    @staticmethod
    def _expected(q: str) -> str:
        if q == "marker-empty":
            return json.dumps({"query": q, "results": []})
        if q == "marker-malformed":
            return "not-json-at-all"
        if q == "marker-missing":
            return json.dumps({"query": q})
        if q == "marker-badtype":
            return json.dumps({"query": q, "results": "nope"})
        return json.dumps(
            {
                "query": q,
                "results": [
                    {
                        "title": "Result One",
                        "url": "https://example.com/one",
                        "content": "Snippet one.",
                    },
                    {
                        "title": "Result Two",
                        "url": "https://example.com/two",
                        "content": "Snippet two.",
                    },
                    {
                        "title": "Result Three",
                        "url": "https://example.com/three",
                        "content": "Snippet three.",
                    },
                    # Non-web result must be skipped, not surfaced.
                    {"title": "Odd", "url": "javascript:alert(1)", "content": "x"},
                ],
            }
        )

    def _send(self, body: bytes, ctype: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # silence
        pass


class _FixtureServer:
    def __init__(self) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _SearXNGHandler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture(scope="module")
def srv() -> Iterator[_FixtureServer]:
    server = _FixtureServer()
    with allow_fixture_destinations(server.port):
        yield server
    server.close()


def _fetcher() -> HardenedFetcher:
    return HardenedFetcher(allow_local=False)


def _searxng(srv: _FixtureServer) -> SearXNGProvider:
    # The REAL production composition path: the §12.2 pin is derived from
    # `AGORA_SEARXNG_URL` at settings-construction time and is the ONLY
    # reason this loopback destination is admitted (no general
    # private-network exemption, no broad loopback fixture allowance).
    s = _settings(
        AGORA_SEARCH_PROVIDER="searxng",
        AGORA_SEARXNG_URL=f"http://127.0.0.1:{srv.port}",
    )
    prov = build_search_provider(s)
    assert isinstance(prov, SearXNGProvider)
    return prov


def test_searxng_parses_results_and_clamps(srv: _FixtureServer) -> None:
    prov = _searxng(srv)
    res = asyncio.run(prov.search("q", 2))
    assert res.outcome == "ok"
    assert len(res.hits) == 2  # clamped from 4 available (3 web + skipped odd)
    assert res.hits[0].title == "Result One"
    assert res.hits[0].url == "https://example.com/one"
    assert res.hits[0].snippet == "Snippet one."
    # The javascript: URL was skipped, not surfaced.
    assert all(h.url.startswith("https://") for h in res.hits)


def test_searxng_empty_results_typed(srv: _FixtureServer) -> None:
    res = asyncio.run(_searxng(srv).search("marker-empty", 3))
    assert res.outcome == "empty"
    assert res.code == "no_results"
    assert res.hits == ()


def test_searxng_malformed_json_typed(srv: _FixtureServer) -> None:
    res = asyncio.run(_searxng(srv).search("marker-malformed", 3))
    assert res.outcome == "malformed"
    assert res.code == "not_json"


def test_searxng_missing_results_typed(srv: _FixtureServer) -> None:
    res = asyncio.run(_searxng(srv).search("marker-missing", 3))
    assert res.outcome == "malformed"
    assert res.code == "missing_results"


def test_searxng_results_wrong_type_typed(srv: _FixtureServer) -> None:
    res = asyncio.run(_searxng(srv).search("marker-badtype", 3))
    assert res.outcome == "malformed"
    assert res.code == "missing_results"


def test_searxng_http_error_typed(srv: _FixtureServer) -> None:
    # A 404 from the (pinned) service is a typed http_error, not a crash.
    # The pin (not a broad loopback allowance) admits this exact destination.
    f = HardenedFetcher(
        pinned_destination=("127.0.0.1", srv.port),
        content_types=frozenset({"application/json"}),
    )
    prov = SearXNGProvider(f, base_url=f"http://127.0.0.1:{srv.port}/nope")
    res = asyncio.run(prov.search("x", 3))
    assert res.outcome == "http_error"
    # The transport carries the status in `detail` (`status_404:<host>`) and
    # `res.status`; the search-visible `code` falls back to the outcome.
    assert "status_404" in res.detail
    assert res.hits == ()


# --- per-use content-type policy (§12.3(12)) --------------------------------------


def test_json_policy_denies_html(srv: _FixtureServer) -> None:
    # A JSON-scoped fetcher must not accept text/html (the route is JSON-only).
    res = asyncio.run(_searxng(srv).search("marker-html", 3))
    assert res.outcome == "unsupported_content_type"


# --- composition -------------------------------------------------------------------


def _settings(**kw: object) -> AgoraSettings:
    return AgoraSettings(_env_file=None, **kw)  # type: ignore[arg-type]


def test_composition_fake_default() -> None:
    s = _settings(AGORA_SEARCH_PROVIDER="fake")
    assert isinstance(build_search_provider(s), FakeSearchProvider)


def test_composition_searxng_requires_validated_loopback() -> None:
    s = _settings(AGORA_SEARCH_PROVIDER="searxng", AGORA_SEARXNG_URL="http://127.0.0.1:8889")
    s.validate_safety()  # loopback passes the SEC-4 gate
    assert isinstance(build_search_provider(s), SearXNGProvider)
    # Non-loopback searxng URL is rejected by the safety gate, never composed.
    bad = _settings(AGORA_SEARCH_PROVIDER="searxng", AGORA_SEARXNG_URL="http://searx.public:8889")
    with pytest.raises(UnsafeSettingsError):
        bad.validate_safety()


# --- ADR-0058 keyed provider (Tavily) ---------------------------------------------


def _tavily(**kw: object) -> AgoraSettings:
    return _settings(
        AGORA_SEARCH_PROVIDER="tavily",
        AGORA_TAVILY_API_KEY="tvly-test-key",
        **kw,
    )


def test_composition_tavily() -> None:
    from agora.tools.search import TavilyProvider

    assert isinstance(build_search_provider(_tavily()), TavilyProvider)


def test_tavily_no_key_is_typed_unavailable() -> None:
    from agora.tools.search import TavilyProvider

    s = _settings(AGORA_SEARCH_PROVIDER="tavily")  # no key
    prov = build_search_provider(s)
    assert isinstance(prov, TavilyProvider)
    res = asyncio.run(prov.search("q", 3))
    assert res.outcome == "unavailable"
    assert res.code == "no_api_key"
    assert res.hits == ()


def _tavily_responder(payload: dict[str, object] | str, status: int = 200):
    captured: dict[str, object] = {}

    def _post(url: str, body: dict[str, object], headers: dict[str, str]):
        captured["url"] = url
        captured["body"] = body
        captured["headers"] = headers
        if isinstance(payload, str):
            return status, payload
        return status, json.dumps(payload)

    return _post, captured


def test_tavily_parses_results_clamps_and_sends_auth() -> None:
    from agora.tools.search import build_search_provider

    responder, cap = _tavily_responder(
        {
            "results": [
                {"title": "One", "url": "https://example.com/one", "content": "s1", "score": 0.9},
                {"title": "Two", "url": "https://example.com/two", "content": "s2", "score": 0.8},
                {"title": "Three", "url": "https://example.com/three", "content": "s3", "score": 0.7},
                {"title": "Odd", "url": "javascript:alert(1)", "content": "x"},
            ]
        }
    )
    prov = build_search_provider(_tavily(), search_post=responder)
    res = asyncio.run(prov.search("du et al 2023 debate", 2))
    assert res.outcome == "ok"
    assert len(res.hits) == 2  # clamped from 3 web hits (odd url skipped)
    assert res.hits[0].url == "https://example.com/one"
    assert res.hits[0].snippet == "s1"
    # The operator credential is sent as Bearer; the destination is fixed.
    assert cap["headers"] == {"Authorization": "Bearer tvly-test-key"}
    assert cap["url"] == "https://api.tavily.com/search"
    assert cap["body"] == {"query": "du et al 2023 debate", "max_results": 2}


def test_tavily_empty_and_error_and_malformed_typed() -> None:
    from agora.tools.search import build_search_provider

    ok, _ = _tavily_responder({"results": []})
    res = asyncio.run(build_search_provider(_tavily(), search_post=ok).search("q", 3))
    assert res.outcome == "empty" and res.code == "no_results"

    err, _ = _tavily_responder({"detail": "invalid"}, status=401)
    res = asyncio.run(build_search_provider(_tavily(), search_post=err).search("q", 3))
    assert res.outcome == "http_error" and res.code == "status_401"

    bad, _ = _tavily_responder("not-json")
    res = asyncio.run(build_search_provider(_tavily(), search_post=bad).search("q", 3))
    assert res.outcome == "malformed" and res.code == "not_json"


# --- ADR-0088 fallback providers (OpenSERP + Degoog) ------------------------------


class _OpenSERPHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        split = urlsplit(self.path)
        if split.path != "/mega/search":
            self._send(b"not found", "text/plain", 404)
            return
        q = (parse_qs(split.query).get("text") or [""])[0]
        if q == "marker-empty":
            payload: object = {"results": [], "meta": {}}
        elif q == "marker-malformed":
            self._send(b"not-json-at-all", "application/json")
            return
        elif q == "marker-missing":
            payload = {"meta": {}}
        else:
            payload = {
                "results": [
                    {
                        "title": "Organic One",
                        "url": "https://arxiv.org/abs/1",
                        "snippet": "s1",
                        "type": "organic",
                    },
                    {
                        "title": "News Skip",
                        "url": "https://news.example/x",
                        "snippet": "skip",
                        "type": "news",
                    },
                    {
                        "title": "Organic Two",
                        "url": "https://example.com/two",
                        "snippet": "s2",
                        "type": "organic",
                    },
                    {"title": "Odd", "url": "javascript:alert(1)", "snippet": "x", "type": "organic"},
                ],
                "meta": {"took_ms": 15_000},
            }
        self._send(json.dumps(payload).encode("utf-8"), "application/json")

    def _send(self, body: bytes, ctype: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # silence
        pass


class _DegoogHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        split = urlsplit(self.path)
        if split.path != "/api/search":
            self._send(b"not found", "text/plain", 404)
            return
        q = (parse_qs(split.query).get("q") or [""])[0]
        if q == "marker-empty":
            payload: object = {"results": []}
        elif q == "marker-malformed":
            self._send(b"not-json-at-all", "application/json")
            return
        elif q == "marker-missing":
            payload = {"query": q}
        else:
            payload = {
                "results": [
                    {
                        "title": "Degoog One",
                        "url": "https://example.com/one",
                        "content": "d1",
                        "engine": "startpage",
                    },
                    {
                        "title": "Degoog Two",
                        "url": "https://example.com/two",
                        "content": "d2",
                        "engine": "bing",
                    },
                ],
                "unresponsive_engines": [{"engine": "brave", "error": "rate_limited"}],
            }
        self._send(json.dumps(payload).encode("utf-8"), "application/json")

    def _send(self, body: bytes, ctype: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # silence
        pass


def _fixture_server(handler: type[BaseHTTPRequestHandler]) -> Iterator[tuple[ThreadingHTTPServer, int]]:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    with allow_fixture_destinations(httpd.server_address[1]):
        yield httpd, httpd.server_address[1]
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture(scope="module")
def openserp_srv() -> Iterator[tuple[ThreadingHTTPServer, int]]:
    yield from _fixture_server(_OpenSERPHandler)


@pytest.fixture(scope="module")
def degoog_srv() -> Iterator[tuple[ThreadingHTTPServer, int]]:
    yield from _fixture_server(_DegoogHandler)


def test_openserp_route_and_organic_filter(openserp_srv: tuple[ThreadingHTTPServer, int]) -> None:
    from agora.tools.search import FallbackSearchProvider, OpenSERPProvider

    prov = OpenSERPProvider(_fetcher(), base_url=f"http://127.0.0.1:{openserp_srv[1]}")
    assert prov.build_url("hello world", 3) == (
        f"http://127.0.0.1:{openserp_srv[1]}/mega/search?text=hello+world&limit=3&mode=balanced"
    )
    s = _settings(
        AGORA_SEARCH_PROVIDER="searxng",
        AGORA_SEARXNG_URL=f"http://127.0.0.1:{openserp_srv[1]}",
        AGORA_SEARCH_FALLBACKS="openserp",
        AGORA_OPENSERP_URL=f"http://127.0.0.1:{openserp_srv[1]}",
    )
    wrapped = build_search_provider(s)
    assert isinstance(wrapped, FallbackSearchProvider)
    res = asyncio.run(wrapped.search("q", 5))
    # Primary fixture 404s on /search, so the OpenSERP fallback serves:
    # news item dropped, javascript: URL dropped, clamped to 2 organic hits.
    assert res.outcome == "ok" and res.provider == "openserp"
    assert [h.url for h in res.hits] == ["https://arxiv.org/abs/1", "https://example.com/two"]


def test_openserp_empty_and_malformed_and_missing(openserp_srv: tuple[ThreadingHTTPServer, int]) -> None:
    from agora.tools.search import OpenSERPProvider

    url = f"http://127.0.0.1:{openserp_srv[1]}"
    fetcher = HardenedFetcher.from_settings(
        _settings(AGORA_SEARXNG_URL=url),
        content_types=frozenset({"application/json"}),
        pin_url=url,
    )
    prov = OpenSERPProvider(fetcher, base_url=url)
    assert asyncio.run(prov.search("marker-empty", 3)).outcome == "empty"
    bad = asyncio.run(prov.search("marker-malformed", 3))
    assert bad.outcome == "malformed" and bad.code == "not_json"
    miss = asyncio.run(prov.search("marker-missing", 3))
    assert miss.outcome == "malformed" and miss.code == "missing_results"


def test_degoog_parses_content_snippets(degoog_srv: tuple[ThreadingHTTPServer, int]) -> None:
    from agora.tools.search import DegoogProvider

    url = f"http://127.0.0.1:{degoog_srv[1]}"
    fetcher = HardenedFetcher.from_settings(
        _settings(AGORA_SEARXNG_URL=url),
        content_types=frozenset({"application/json"}),
        pin_url=url,
    )
    prov = DegoogProvider(fetcher, base_url=url)
    assert prov.build_url("hello world") == (f"{url}/api/search?q=hello+world&format=json")
    res = asyncio.run(prov.search("q", 10))
    assert res.outcome == "ok" and res.provider == "degoog"
    assert res.hits[0].snippet == "d1"  # `content`, not `snippet`
    assert asyncio.run(prov.search("marker-empty", 3)).outcome == "empty"


class _StubProvider:
    def __init__(self, result: SearchProviderResult) -> None:
        self.result = result
        self.calls = 0

    async def search(self, query: str, limit: int = MAX_RESULTS) -> SearchProviderResult:
        self.calls += 1
        return self.result


def test_fallback_primary_ok_short_circuits() -> None:
    from agora.tools.search import FallbackSearchProvider

    primary = _StubProvider(SearchProviderResult(outcome="ok", provider="searxng"))
    fb = _StubProvider(SearchProviderResult(outcome="ok", provider="openserp"))
    res = asyncio.run(FallbackSearchProvider(primary, (("openserp", fb),)).search("q"))
    assert res.provider == "searxng" and fb.calls == 0


def test_fallback_on_empty_and_error_in_order() -> None:
    from agora.tools.search import FallbackSearchProvider

    primary = _StubProvider(SearchProviderResult(outcome="empty", code="no_results"))
    first = _StubProvider(SearchProviderResult(outcome="timeout", code="timeout"))
    second = _StubProvider(
        SearchProviderResult(
            outcome="ok", provider="degoog", hits=(SearchHit("t", "https://x.example", "s"),)
        )
    )
    wrapped = FallbackSearchProvider(primary, (("openserp", first), ("degoog", second)))
    res = asyncio.run(wrapped.search("q", 3))
    assert res.outcome == "ok" and res.provider == "degoog"
    assert (primary.calls, first.calls, second.calls) == (1, 1, 1)


def test_fallback_all_fail_returns_last_typed() -> None:
    from agora.tools.search import FallbackSearchProvider

    wrapped = FallbackSearchProvider(
        _StubProvider(SearchProviderResult(outcome="http_error", code="http_error")),
        (("openserp", _StubProvider(SearchProviderResult(outcome="timeout", code="timeout"))),),
    )
    res = asyncio.run(wrapped.search("q"))
    assert res.outcome == "timeout" and res.code == "timeout"


def test_composition_fallbacks_unknown_name_fails_closed() -> None:
    s = _settings(
        AGORA_SEARCH_PROVIDER="searxng",
        AGORA_SEARXNG_URL="http://127.0.0.1:8889",
        AGORA_SEARCH_FALLBACKS="bogus",
    )
    with pytest.raises(ValueError, match="unknown search fallback"):
        build_search_provider(s)
    with pytest.raises(UnsafeSettingsError):
        s.validate_safety()


def test_composition_fallbacks_reject_non_loopback() -> None:
    s = _settings(
        AGORA_SEARCH_PROVIDER="searxng",
        AGORA_SEARXNG_URL="http://127.0.0.1:8889",
        AGORA_SEARCH_FALLBACKS="openserp",
        AGORA_OPENSERP_URL="http://openserp.public:7001",
    )
    with pytest.raises(UnsafeSettingsError):
        s.validate_safety()


def test_composition_fake_ignores_fallbacks() -> None:
    s = _settings(AGORA_SEARCH_PROVIDER="fake", AGORA_SEARCH_FALLBACKS="openserp,degoog")
    assert isinstance(build_search_provider(s), FakeSearchProvider)


# --- ADR-0089 merged primary: Forage (browser leg) + SearXNG (academic leg) -----


class _ForageHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        if parsed.path != "/search":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        q = parse_qs(parsed.query).get("q", [""])[0]
        if q == "marker-empty":
            payload: dict[str, object] = {"results": []}
        elif q == "marker-malformed":
            self._send(b"not-json-at-all", "application/json")
            return
        elif q == "marker-missing":
            payload = {"meta": {}}
        else:
            payload = {
                "results": [
                    {"title": "Forage One", "url": "https://example.com/one", "content": "f1"},
                    {"title": "Forage Dup", "url": "https://arxiv.org/abs/1/", "content": "f2"},
                ]
            }
        self._send(json.dumps(payload).encode("utf-8"), "application/json")

    def _send(self, body: bytes, ctype: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # silence
        pass


@pytest.fixture(scope="module")
def forage_srv() -> Iterator[tuple[ThreadingHTTPServer, int]]:
    yield from _fixture_server(_ForageHandler)


def test_forage_route_and_parse(forage_srv: tuple[ThreadingHTTPServer, int]) -> None:
    from agora.tools.search import ForageProvider

    url = f"http://127.0.0.1:{forage_srv[1]}"
    fetcher = HardenedFetcher.from_settings(
        _settings(AGORA_SEARXNG_URL=url),
        content_types=frozenset({"application/json"}),
        pin_url=url,
    )
    prov = ForageProvider(fetcher, base_url=url)
    assert prov.build_url("hello world", 3) == (f"{url}/search?q=hello+world&format=json&limit=3")
    res = asyncio.run(prov.search("q", 10))
    assert res.outcome == "ok" and res.provider == "forage"
    assert res.hits[0].snippet == "f1"  # `content` snippet
    assert asyncio.run(prov.search("marker-empty", 3)).outcome == "empty"
    bad = asyncio.run(prov.search("marker-malformed", 3))
    assert bad.outcome == "malformed" and bad.code == "not_json"
    miss = asyncio.run(prov.search("marker-missing", 3))
    assert miss.outcome == "malformed" and miss.code == "missing_results"


def _hit(title: str, url: str) -> SearchHit:
    return SearchHit(title=title, url=url, snippet="")


def test_merged_academic_first_dedupe_and_cap() -> None:
    from agora.tools.search import MergedSearchProvider

    academic_leg = _StubProvider(
        SearchProviderResult(
            outcome="ok",
            provider="searxng",
            hits=(_hit("A1", "https://arxiv.org/abs/1"), _hit("G1", "https://example.com/g1")),
        )
    )
    browser_leg = _StubProvider(
        SearchProviderResult(
            outcome="ok",
            provider="forage",
            hits=(
                _hit("G2", "https://example.com/g2"),
                # Same paper, trailing-slash variant: dedupe drops it.
                _hit("A1 dup", "https://arxiv.org/abs/1/"),
                _hit("A2", "https://aclanthology.org/papers/x"),
            ),
        )
    )
    merged = MergedSearchProvider((academic_leg, browser_leg))
    res = asyncio.run(merged.search("q", 10))
    assert res.outcome == "ok" and res.provider == "merged"
    assert [h.title for h in res.hits] == ["A1", "A2", "G1", "G2"]
    assert len(asyncio.run(merged.search("q", 2)).hits) == 2  # capped


def test_merged_title_dedupe_frees_hit_slots() -> None:
    """Same work under abstract/PDF/mirror URLs collapses to one hit
    (§23 v7: 3 of 10 slots were the same paper). Empty titles never
    dedupe; first occurrence (academic leg first) wins."""
    from agora.tools.search import MergedSearchProvider

    academic_leg = _StubProvider(
        SearchProviderResult(
            outcome="ok",
            provider="searxng",
            hits=(_hit("Debate or Vote?", "https://aclanthology.org/papers/x"),),
        )
    )
    browser_leg = _StubProvider(
        SearchProviderResult(
            outcome="ok",
            provider="forage",
            hits=(
                _hit("debate or vote", "https://example.com/pdf/x.pdf"),
                _hit("Debate or Vote?:", "https://mirror.example/abs/x"),
                _hit("", "https://example.com/untitled-1"),
                _hit("", "https://example.com/untitled-2"),
                _hit("A Different Paper", "https://example.com/other"),
            ),
        )
    )
    merged = MergedSearchProvider((academic_leg, browser_leg))
    res = asyncio.run(merged.search("q", 10))
    assert res.outcome == "ok"
    assert [h.title for h in res.hits] == [
        "Debate or Vote?",
        "",
        "",
        "A Different Paper",
    ]


def test_merged_one_leg_failure_still_serves() -> None:
    from agora.tools.search import MergedSearchProvider

    merged = MergedSearchProvider(
        (
            _StubProvider(SearchProviderResult(outcome="timeout", code="timeout")),
            _StubProvider(
                SearchProviderResult(
                    outcome="ok", provider="forage", hits=(_hit("B", "https://example.com/b"),)
                )
            ),
        )
    )
    res = asyncio.run(merged.search("q"))
    assert res.outcome == "ok" and [h.title for h in res.hits] == ["B"]


def test_merged_both_empty_is_empty_and_both_fail_is_typed() -> None:
    from agora.tools.search import MergedSearchProvider

    empty = MergedSearchProvider(
        (
            _StubProvider(SearchProviderResult(outcome="empty", code="no_results")),
            _StubProvider(SearchProviderResult(outcome="empty", code="no_results")),
        )
    )
    res = asyncio.run(empty.search("q"))
    assert res.outcome == "empty"

    failed = MergedSearchProvider(
        (
            _StubProvider(SearchProviderResult(outcome="http_error", code="http_error")),
            _StubProvider(SearchProviderResult(outcome="timeout", code="timeout")),
        )
    )
    res = asyncio.run(failed.search("q"))
    assert res.outcome == "http_error" and res.code == "http_error"


def test_merged_requires_a_leg() -> None:
    from agora.tools.search import MergedSearchProvider

    with pytest.raises(ValueError, match="at least one leg"):
        MergedSearchProvider(())


def test_composition_merged_when_forage_url_set() -> None:
    from agora.tools.search import MergedSearchProvider, SearXNGProvider

    s = _settings(
        AGORA_SEARCH_PROVIDER="searxng",
        AGORA_SEARXNG_URL="http://127.0.0.1:8080",
        AGORA_FORAGE_URL="http://127.0.0.1:3672",
    )
    assert isinstance(build_search_provider(s), MergedSearchProvider)
    # No Forage URL: today's pure-SearXNG primary.
    s2 = _settings(AGORA_SEARCH_PROVIDER="searxng", AGORA_SEARXNG_URL="http://127.0.0.1:8080")
    assert isinstance(build_search_provider(s2), SearXNGProvider)


def test_composition_forage_rejects_non_loopback() -> None:
    s = _settings(
        AGORA_SEARCH_PROVIDER="searxng",
        AGORA_SEARXNG_URL="http://127.0.0.1:8080",
        AGORA_FORAGE_URL="http://forage.public:3672",
    )
    with pytest.raises(UnsafeSettingsError):
        s.validate_safety()
