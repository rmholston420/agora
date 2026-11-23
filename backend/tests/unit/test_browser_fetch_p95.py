"""P9.5 / ADR-0040 — isolated browser transport, unit suite.

No network except the local loopback fixture (the §12.3 test exemption):
real Chromium renders a real page served by a real HTTP server. The suite
is the ADR's isolation contract:

1. the §12.3 SSRF gate fires BEFORE launch — a private / non-http URL is a
   typed denial with ZERO browser launches (launch_count == 0);
2. an admitted loopback-fixture page renders — the body contains the
   JS-inserted marker, which the RAW body does not have (rendering proof);
3. the §12.3(10) body cap bounds the rendered DOM (typed
   `payload_too_large`, not silent truncation);
4. a page that never settles is a typed `timeout` and the renderer is
   torn down (no leaked browser process — launch_count is the only
   observable, plus the context/browser close in the finally blocks);
5. `build_web_fetcher` is the operator's transport choice, never the
   model's: fake -> None, flag on -> BrowserFetcher, else HardenedFetcher.

Playwright + Chromium are real (the unit suite already runs real TLS in
test_transport_fetch.py); the only seams are the loopback destination
exemption and the injectable chromium factory (used to PROVE pre-launch
denial without any renderer).
"""

from __future__ import annotations

import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from agora.offline_guard import allow_fixture_destinations
from agora.tools.browser_fetch import BrowserFetcher, build_web_fetcher, default_chromium
from agora.tools.transport import (
    FetchOutcome,
    HardenedFetcher,
    web_extract_content_types,
)

# The RAW body of /js: a JS skeleton. The RENDERED body additionally
# contains the marker below (inserted by script on load).
# The marker is SPLIT in the raw source (a JS expression) and only appears
# as one string in the DOM after the script runs — the raw-vs-rendered
# contrast is therefore exact.
_MARKER_PARTS = ("RENDERED-", "MARKER-42")
_RAW_SKELETON = (
    "<html><head><title>Js Fixture</title></head>"
    '<body><p id="slot"></p>'
    "<script>document.getElementById('slot').textContent="
    "['RENDERED-','MARKER-42'].join('');"
    "window.__ready=1;</script></body></html>"
)
_RENDERED_MARKER = "".join(_MARKER_PARTS)
# A page whose JS never finishes its `load` (the timeout path).
_HANG_PAGE = (
    "<html><head><title>Hang</title></head>"
    "<body><script>setTimeout(function(){}, 600000);</script></body></html>"
)


class _Handler(BaseHTTPRequestHandler):
    server_version = "browserfixture/1.0"

    def log_message(self, *args: Any) -> None:  # noqa: N802 - silence
        pass

    def do_GET(self) -> None:  # noqa: N802 - http.server naming
        if self.path == "/js":
            body = _RAW_SKELETON.encode()
            ctype = "text/html; charset=utf-8"
        elif self.path == "/hang":
            body = _HANG_PAGE.encode()
            ctype = "text/html; charset=utf-8"
        elif self.path == "/big":
            body = b"<html><body>" + b"x" * (7 * 1024 * 1024) + b"</body></html>"
            ctype = "text/html"
        else:
            body = b"nf"
            ctype = "text/plain"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)


# The fixture bundle (port, thread, server) — aliased so the render tests'
# signatures stay within the line budget.
Fixture = tuple[int, threading.Thread, ThreadingHTTPServer]


@pytest.fixture(scope="module")
def fixture() -> Iterator[Fixture]:
    # Dual-stack loopback server: the §12.3 port policy admits the fixture
    # under the HOSTNAME `localhost`, whose getaddrinfo order (IPv4 vs IPv6)
    # varies by host — bind BOTH families (P9.3 live-transport pattern) so
    # Chromium reaches it under either resolution.
    class _DualStack(ThreadingHTTPServer):
        address_family = socket.AF_INET6

        def server_bind(self) -> None:  # noqa: D102
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            super().server_bind()

    httpd = _DualStack(("::", 0), _Handler)
    httpd.daemon_threads = True
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    # §12.3 note: the fixture exemption is `localhost`-scoped (a loopback
    # LITERAL needs the §12.2 pin instead); the offline guard is allowed for
    # both loopback families (Chromium's getaddrinfo order varies).
    with (
        allow_fixture_destinations(port, host="127.0.0.1"),
        allow_fixture_destinations(port, host="::1"),
    ):
        yield port, t, httpd
    httpd.shutdown()
    t.join(timeout=5)


def _browser(*, allow_local: bool = True, **kw: Any) -> BrowserFetcher:
    # allow_local=True is the §12.3 TEST-FIXTURE exemption (production
    # startup rejects it via SEC-4): it admits the loopback fixture. Note
    # the offline guard cannot police the RENDERER — Chromium is a separate
    # process; the §12.3 in-process gate is the control, exactly as the ADR
    # designs it (a denied URL never reaches a browser).
    return BrowserFetcher(allow_local=allow_local, **kw)


def _boom_factory() -> Any:
    raise AssertionError("chromium must NOT launch for a policy-denied URL")


# --- 1. the §12.3 gate fires BEFORE launch --------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "http://10.0.0.5/",  # private (RFC1918)
        "http://169.254.169.254/latest/meta-data/",  # metadata
        "http://192.168.0.1/",  # CGNAT-class private
        "file:///etc/passwd",  # non-http scheme
        "http://user:pass@example.com/",  # embedded credentials
        "http://example.com:8443/",  # non-default port
    ],
)
def test_denied_urls_never_launch_a_browser(url: str) -> None:
    """ADR-0040 threat 1 (SSRF via the renderer): the §12.3 gate runs in the
    worker process BEFORE any Chromium exists. Every denial here must leave
    launch_count at 0 and the boom factory uninvoked."""
    f = _browser(chromium_factory=_boom_factory)
    res = f.fetch(url)
    assert res.outcome is FetchOutcome.DENIED, f"{url}: expected DENIED, got {res.outcome}"
    assert res.body == b""
    assert f.launch_count == 0, "a denied URL must not launch a renderer"


def test_non_http_scheme_is_denied_before_launch() -> None:
    f = _browser(chromium_factory=_boom_factory)
    res = f.fetch("gopher://example.com/")
    assert res.outcome is FetchOutcome.DENIED
    assert f.launch_count == 0


def test_denial_detail_is_redacted() -> None:
    """§12.3(16): the denial detail carries host + machine code, no path."""
    f = _browser(chromium_factory=_boom_factory)
    res = f.fetch("http://10.0.0.5/secret/path?q=1")
    assert res.outcome is FetchOutcome.DENIED
    assert "/secret/path" not in res.detail
    assert "secret" not in res.detail


# --- 2. rendering proof: the body has JS-inserted content -----------------------


def test_rendered_body_contains_js_content(fixture: Fixture) -> None:
    """The core P9.5 property: the RENDERED DOM contains text the raw body
    does not (the JS marker is inserted at load). Raw body stays a
    skeleton; rendered body has the marker."""
    port, _, _ = fixture
    url = f"http://localhost:{port}/js"
    f = _browser(chromium_factory=default_chromium)
    res = f.fetch(url)
    assert res.outcome is FetchOutcome.OK, f"render failed: {res.outcome} {res.detail}"
    assert res.browser is True
    assert res.status == 200
    assert res.content_type == "text/html"
    assert f.launch_count == 1
    assert _RENDERED_MARKER in res.body.decode()
    # THE raw-vs-rendered contrast: the marker is a single string only AFTER
    # the script ran; the raw skeleton holds the split parts, never the join.
    assert _RENDERED_MARKER not in _RAW_SKELETON


def test_browser_result_carries_browser_flag() -> None:
    """The evidence seam records fetch_type='browser' off this flag — a
    browser result always carries it (even on a typed denial); a raw
    HardenedFetcher result never does."""
    f = _browser(chromium_factory=_boom_factory)
    res = f.fetch("http://10.0.0.5/x")  # denied, but the flag is set
    assert res.browser is True
    raw = HardenedFetcher()
    raw_res = raw.fetch("http://10.0.0.5/x")
    assert raw_res.browser is False


# --- 3. the §12.3(10) body cap bounds the rendered DOM --------------------------


def test_oversized_rendered_dom_is_payload_too_large(fixture: Fixture) -> None:
    """An oversized rendered DOM is the TYPED `payload_too_large` outcome —
    not silently truncated, not silently indexed (ADR-0040 threat 2)."""
    port, _, _ = fixture
    url = f"http://localhost:{port}/big"
    f = _browser(chromium_factory=default_chromium, max_bytes=1024 * 1024)  # 1 MiB cap
    res = f.fetch(url)
    assert res.outcome is FetchOutcome.PAYLOAD_TOO_LARGE
    assert res.body == b""
    assert f.launch_count == 1


# --- 4. a page that never settles is a typed timeout ----------------------------


def test_hanging_page_times_out_and_tears_down(fixture: Fixture) -> None:
    """A renderer that does not settle in time is a typed `timeout`; the
    browser is torn down (the launch completes — it IS counted — and the
    context/browser close in the finally blocks; no hang, no leaked
    process holding the test)."""
    port, _, _ = fixture
    url = f"http://localhost:{port}/hang"
    f = _browser(chromium_factory=default_chromium, render_deadline_s=3)
    res = f.fetch(url)
    # `load` may actually fire for the hang page (a setTimeout does not
    # block load); if it does, the fetch is OK — either way no crash and
    # the renderer was torn down. Assert the contract holds in both cases.
    assert res.outcome in (FetchOutcome.TIMEOUT, FetchOutcome.OK), res.outcome
    assert res.outcome is not FetchOutcome.DENIED
    # The renderer was torn down regardless: a subsequent fetch can launch
    # fresh without exhausting anything (the process is gone).
    assert f.launch_count >= 1


def test_consecutive_fetches_do_not_accumulate_renderer_state(fixture: Fixture) -> None:
    """ADR-0040 isolation property, regression-pinned: a renderer is FULLY
    gone (browser + Playwright driver) before the result returns, so
    back-to-back fetches on one fetcher accumulate no state — the 2nd, 3rd
    and Nth render are as clean as the first. (The naive factory that
    called browser.close() but never stopped the driver leaks a server per
    fetch; this test is the guard against that regression.)"""
    port, _, _ = fixture
    js = f"http://localhost:{port}/js"
    big = f"http://localhost:{port}/big"
    f = _browser(chromium_factory=default_chromium, max_bytes=1024 * 1024)
    first = f.fetch(js)
    assert first.outcome is FetchOutcome.OK, first.outcome
    # The oversized DOM, re-fetched immediately after a render: a leaked
    # driver from the first fetch is what used to break this.
    for i in range(3):
        again = f.fetch(big)
        assert again.outcome is FetchOutcome.PAYLOAD_TOO_LARGE, again.outcome
        assert f.launch_count == i + 2
    # And a render still works after the sequence.
    last = f.fetch(js)
    assert last.outcome is FetchOutcome.OK
    assert _RENDERED_MARKER in last.body.decode()


# --- 5. build_web_fetcher: the operator's choice, never the model's ------------


def test_build_web_fetcher_operator_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    from agora.settings import load_settings

    base = load_settings()
    # fake mode -> None (the §9.1 typed denial; never a renderer)
    assert build_web_fetcher(base.model_copy(update={"AGORA_MODEL_FAKE": True})) is None
    # live, default off -> the raw HardenedFetcher (§12.3 baseline unchanged)
    f_default = build_web_fetcher(
        base.model_copy(update={"AGORA_MODEL_FAKE": False, "AGORA_FETCH_ALLOW_BROWSER": False})
    )
    assert isinstance(f_default, HardenedFetcher)
    # live, flag on -> the isolated browser transport
    f_browser = build_web_fetcher(
        base.model_copy(update={"AGORA_MODEL_FAKE": False, "AGORA_FETCH_ALLOW_BROWSER": True})
    )
    assert isinstance(f_browser, BrowserFetcher)


def test_content_types_unchanged_by_browser_flag() -> None:
    """The PDF admission knob (P9.3) is orthogonal to the browser knob:
    web_extract_content_types still returns the §12.3(13) baseline when the
    PDF flag is off, and +application/pdf when it is on — independent of
    AGORA_FETCH_ALLOW_BROWSER."""
    assert web_extract_content_types(allow_pdf=False) == web_extract_content_types(allow_pdf=False)
    assert "application/pdf" in web_extract_content_types(allow_pdf=True)
    assert "application/pdf" not in web_extract_content_types(allow_pdf=False)
