"""P9.5 / ADR-0040 acceptance: isolated browser transport through the
evidence path.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

ADR-0040 acceptance, exercised end-to-end (record_fetch_result is the single
production seam shared by fetch_url, inject-evidence, and the evidence
injection processor):
  (a) live render     a REAL Chromium (no mocks, no fake) renders the
                      dev-fixture JS page over the loopback; the result is
                      the RENDERED DOM (text inserted by the script at load
                      is present, the raw source skeleton is not) and the
                      §12.3 gate fired before launch (launch_count == 1 only
                      after a PASS)
  (b) evidence seam   a browser fetch result (browser=True) is indexed through
                      the SAME §12.4 pipeline as any fetch and records
                      SourceVersion.fetch_type = "browser" — a rendered page
                      is visible as such, never masquerading as raw HTTP
  (c) operator gate   build_web_fetcher is the single transport choice:
                      AGORA_MODEL_FAKE -> None (typed §9.1 denial, unchanged);
                      AGORA_FETCH_ALLOW_BROWSER on -> BrowserFetcher;
                      off (default) -> the HardenedFetcher raw-socket baseline
Determinism: the JS page is static; the render is byte-stable enough that the
marker assertions hold across runs; evidence tests use per-run unique URLs.
"""

from __future__ import annotations

import asyncio
import socket
import threading
import uuid
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from sqlalchemy import select, text

from agora.db.models import Passage, Room, SourceVersion
from agora.db.session import make_engine, make_session_factory
from agora.offline_guard import allow_fixture_destinations
from agora.services.evidence import record_fetch_result
from agora.settings import load_settings
from agora.tools.browser_fetch import BrowserFetcher, build_web_fetcher
from agora.tools.transport import FetchOutcome, FetchResult, HardenedFetcher

pytestmark = [pytest.mark.integration]


def rid() -> str:
    return uuid.uuid4().hex[:10]


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module")
def settings():
    return load_settings()


# --- the JS fixture page: marker is SPLIT in the raw source --------------------
# The raw skeleton contains neither marker piece as a contiguous string; only
# the rendered DOM (after the script runs) does. A raw fetch (or a render that
# silently failed to execute JS) cannot produce the marker.
_MARKER_A = "RENDERED"
_MARKER_B = "JS-OK-42"
_JS_PAGE = (
    "<html><head><title>Browser Fixture</title></head>"
    "<body><p id='slot'></p>"
    "<script>document.getElementById('slot').textContent="
    "['RENDER','ED','JS-OK-42'].join('-');window.__ready=1;</script>"
    "</body></html>"
)
# The JS joins the three parts with '-', so the RENDERED text is this
# exact string; it never appears contiguously in the RAW source (where the
# parts are separate quoted literals separated by `','`).
_RENDERED_MARKER = "RENDER-ED-JS-OK-42"


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        body = _JS_PAGE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # type: ignore[override]
        pass


class _DualStackServer(ThreadingHTTPServer):
    """Binds BOTH loopback families: `localhost` resolves ::1-first on this
    host, and the §12.3 port policy admits the fixture only under the
    hostname `localhost` (the P6 SSRF pin)."""

    address_family = socket.AF_INET6

    def server_bind(self) -> None:  # noqa: D102
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


@pytest.fixture(scope="module")
def fixture() -> Iterator[int]:
    httpd = _DualStackServer(("::", 0), _Handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield port
    httpd.shutdown()
    t.join(timeout=5)


# --- (a) live render: real Chromium, loopback fixture, no mocks ----------------


async def test_live_render_returns_rendered_dom(settings, fixture: int) -> None:
    """The core P9.5 property, LIVE: the body is the rendered DOM (JS ran at
    load), and the §12.3 gate + caps applied before/after render exactly as
    to any fetch. The fetcher is built from settings the same way production
    builds it (build_web_fetcher, operator flag on, fake mode off)."""
    live = settings.model_copy(
        update={
            "AGORA_MODEL_FAKE": False,
            "AGORA_FETCH_ALLOW_BROWSER": True,
            "AGORA_FETCH_ALLOW_LOCAL_FIXTURES": True,
        }
    )
    fetcher = build_web_fetcher(live)
    assert isinstance(fetcher, BrowserFetcher), "operator flag on must select the browser transport"
    url = f"http://localhost:{fixture}/js"
    with (
        allow_fixture_destinations(fixture, host="127.0.0.1"),
        allow_fixture_destinations(fixture, host="::1"),
    ):
        # Drive the sync fetcher the way PRODUCTION does (tool_exec's fetch_url
        # runs it via asyncio.to_thread): a sync Playwright API cannot run
        # inside a running event loop, so the fetch hops to a worker thread.
        res = await asyncio.to_thread(fetcher.fetch, url)
    assert res.outcome is FetchOutcome.OK, f"render failed: {res.outcome} {res.detail}"
    assert res.browser is True
    assert res.status == 200
    assert res.content_type == "text/html"
    body = res.body.decode()
    # THE rendered-DOM acceptance: JS-inserted text is present...
    assert _RENDERED_MARKER in body
    # ...and the raw source cannot produce it (both pieces are split by the
    # join in the script, so a raw fetch of this page has no contiguous match).
    assert _RENDERED_MARKER not in _JS_PAGE
    assert fetcher.launch_count == 1  # exactly one renderer for one fetch


# --- (b) evidence seam: fetch_type = "browser" ---------------------------------


async def test_browser_fetch_records_fetch_type_browser(session_factory) -> None:
    """A browser fetch result is indexed through the SAME §12.4 pipeline as
    any fetch and records fetch_type='browser' (offset identity, passages,
    dedup — all inherited); a plain HTTP result records fetch_type='http'."""
    room = Room(id=str(uuid.uuid4()), title=f"p95-b-{rid()}", mode="research")
    async with session_factory() as session:
        session.add(room)
        await session.commit()
    room_id = room.id

    url = f"https://browser-{rid()}.example/rendered.html"
    html = (
        "<html><head><title>t</title></head><body><p>Agora indexed the "
        "rendered page through the same normalization pipeline as its raw "
        "HTML evidence so offset identity holds for the browser content "
        "class exactly as it holds for plain HTTP pages.</p></body></html>"
    )
    browser_fetch = FetchResult(
        outcome=FetchOutcome.OK,
        status=200,
        final_url=url,
        content_type="text/html",
        body=html.encode(),
        browser=True,
    )
    async with session_factory() as session:
        result = await record_fetch_result(
            session, fetch=browser_fetch, canonical_url=url, room_id=room_id, granted_by="activation"
        )
        await session.commit()
    assert result.outcome == "ok"
    assert result.source_version_id is not None
    assert result.passage_count >= 1

    async with session_factory() as session:
        sv = (
            await session.execute(select(SourceVersion).where(SourceVersion.id == result.source_version_id))
        ).scalar_one()
        assert sv.fetch_type == "browser"  # the transport class is visible, never 'http'
        assert sv.fetch_status == "ok"
        rows = (
            (
                await session.execute(
                    select(Passage).where(Passage.source_version_id == sv.id).order_by(Passage.ordinal)
                )
            )
            .scalars()
            .all()
        )
        for i, p in enumerate(rows):
            assert p.ordinal == i
            assert sv.extracted_text[p.char_start : p.char_end] == p.text  # offset identity


async def test_raw_fetch_records_fetch_type_http(session_factory) -> None:
    """The control: an equivalent body from the RAW socket transport keeps
    fetch_type='http' — the browser class is opt-in and recorded, not the
    default."""
    room = Room(id=str(uuid.uuid4()), title=f"p95-http-{rid()}", mode="research")
    async with session_factory() as session:
        session.add(room)
        await session.commit()
    url = f"https://http-{rid()}.example/plain.html"
    html = (
        "<html><head><title>t</title></head><body><p>The same normalization "
        "pipeline indexes this plain HTTP body and records its transport "
        "class as http, keeping the browser content class distinguishable in "
        "the source read.</p></body></html>"
    )
    raw_fetch = FetchResult(
        outcome=FetchOutcome.OK,
        status=200,
        final_url=url,
        content_type="text/html",
        body=html.encode(),
        browser=False,
    )
    async with session_factory() as session:
        result = await record_fetch_result(
            session, fetch=raw_fetch, canonical_url=url, room_id=room.id, granted_by="activation"
        )
        await session.commit()
    assert result.outcome == "ok"
    async with session_factory() as session:
        sv = (
            await session.execute(select(SourceVersion).where(SourceVersion.id == result.source_version_id))
        ).scalar_one()
        assert sv.fetch_type == "http"


# --- (c) operator gate: build_web_fetcher is the single transport choice -------


async def test_build_web_fetcher_matrix(settings) -> None:
    """The transport choice is composition (settings), never the model:
    fake mode -> None (fetch_url stays the typed §9.1 denial); operator flag
    on -> BrowserFetcher; default (off) -> the raw-socket baseline with the
    per-use admission set (P9.3's PDF knob still flows through)."""
    from agora.tools.transport import web_extract_content_types

    base = settings.model_copy(update={"AGORA_MODEL_FAKE": False})

    # (i) fake model mode: no fetcher at all (the §9.1 typed denial path).
    fake = base.model_copy(update={"AGORA_MODEL_FAKE": True})
    assert build_web_fetcher(fake) is None

    # (ii) operator flag on: the isolated browser transport.
    on = base.model_copy(update={"AGORA_FETCH_ALLOW_BROWSER": True})
    assert isinstance(build_web_fetcher(on), BrowserFetcher)

    # (iii) default off: the raw-socket baseline, admission set respected.
    off = base.model_copy(update={"AGORA_FETCH_ALLOW_BROWSER": False})
    off_fetcher = build_web_fetcher(off, content_types=web_extract_content_types(allow_pdf=True))
    assert isinstance(off_fetcher, HardenedFetcher)
    assert not isinstance(off_fetcher, BrowserFetcher)


async def _no_versions_for_url(session_factory, url: str) -> int:
    async with session_factory() as session:
        n = (
            await session.execute(
                text(
                    "SELECT count(*) FROM source_versions sv JOIN sources s "
                    "ON s.id = sv.source_id WHERE s.canonical_url = :url"
                ),
                {"url": url},
            )
        ).scalar_one()
    return n


# --- (b-adjacent) dedup: a second browser render of the same content reuses ----


async def test_browser_duplicate_is_version_reuse(session_factory) -> None:
    """Same (source, hash, norm-version) rendered twice -> version REUSED,
    grant (re)granted transactionally — identical to the HTML/PDF dedup path
    (the content class is a transport fact, not a dedup key)."""
    room = Room(id=str(uuid.uuid4()), title=f"p95-dup-{rid()}", mode="research")
    async with session_factory() as session:
        session.add(room)
        await session.commit()
    url = f"https://dup-{rid()}.example/rendered.html"
    html = (
        "<html><head><title>t</title></head><body><p>The rendered page is "
        "deduped by content identity exactly like any other evidence class: "
        "a second browser fetch of the same normalized body reuses the "
        "version row and re-grants it transactionally, no second row.</p>"
        "</body></html>"
    )
    fetch = FetchResult(
        outcome=FetchOutcome.OK,
        status=200,
        final_url=url,
        content_type="text/html",
        body=html.encode(),
        browser=True,
    )
    async with session_factory() as session:
        first = await record_fetch_result(
            session, fetch=fetch, canonical_url=url, room_id=room.id, granted_by="activation"
        )
        await session.commit()
    assert first.outcome == "ok"
    assert first.source_version_id is not None

    async with session_factory() as session:
        second = await record_fetch_result(
            session, fetch=fetch, canonical_url=url, room_id=room.id, granted_by="activation"
        )
        await session.commit()
    assert second.outcome == "duplicate"
    assert second.source_version_id == first.source_version_id
    assert await _no_versions_for_url(session_factory, url) == 1
