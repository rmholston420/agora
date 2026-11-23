"""P9.3 / ADR-0038 acceptance: PDF text extraction through the evidence path.

Run against the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

ADR-0038 acceptance, exercised end-to-end (record_fetch_result is the single
production seam shared by fetch_url, inject-evidence, and the evidence
injection processor):
  (a) default off  the baseline admission set excludes application/pdf (a
                   PDF fetch result under the default set is the typed
                   `unsupported` refusal — the §12.3(13) pin, unchanged)
  (b) flag on      a PDF body admitted as application/pdf extracts its text
                   layer and is indexed through the SAME §12.4 pipeline as
                   HTML: corpus snapshot, offset identity, contiguous
                   passages, SourceVersion.fetch_type = "pdf"
  (c) empty        a text-less PDF (valid structure, empty content stream)
                   -> typed `empty`, no version row
  (d) corrupt      a PDF body that pypdf cannot parse -> typed `pdf_error`
                   (code parse_error), no version row, no crash
  (e) page cap     max_pages=1 on a 3-page PDF indexes page 1 only
  (f) size caps    already pinned by the transport suite (5 MiB compressed +
                   decoded) — the same caps bound PDF bytes before extraction
  live transport   HardenedFetcher with the PDF-allowing admission set serves
                   the dev-fixture /dev-evidence.pdf route byte-for-byte
                   (application/pdf admitted, OK FetchResult)

Determinism: the PDF bodies are hand-rolled (verified xref offsets) so the
corpus hashes are stable across runs; dedup tests use per-run unique URLs.
"""

from __future__ import annotations

import io
import socket
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from pypdf import PdfReader
from sqlalchemy import select, text

from agora.db.models import Passage, Room, Source, SourceVersion
from agora.db.session import make_engine, make_session_factory
from agora.offline_guard import allow_fixture_destinations
from agora.services.evidence import record_fetch_result
from agora.settings import load_settings
from agora.tools.dev_fixture import FIXTURE_PDF_BYTES, FIXTURE_PDF_TEXT, PDF_FIXTURE_PATH
from agora.tools.extract import NORMALIZATION_VERSION, normalize_text, segment
from agora.tools.transport import (
    ALLOWED_CONTENT_TYPES,
    PDF_CONTENT_TYPE,
    FetchOutcome,
    FetchResult,
    HardenedFetcher,
    web_extract_content_types,
)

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


# --- PDF corpus builders (hand-rolled: deterministic, verified offsets) ----------


def _build_pdf(n_pages: int, line: str) -> bytes:
    """N single-line pages, Helvetica 11pt (same structure as the fixture)."""
    font_num = 3 + 2 * n_pages
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(n_pages))
    objs: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>\nendobj\n".encode(),
    ]
    for i in range(n_pages):
        page = (
            f"{3 + 2 * i} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {4 + 2 * i} 0 R /Resources << /Font << /F1 {font_num} 0 R >> >> >>"
            "\nendobj\n"
        ).encode("latin-1")
        data = f"BT /F1 11 Tf 72 720 Td ({line} page {i}) Tj ET".encode("latin-1")
        stream = (f"{4 + 2 * i} 0 obj\n<< /Length {len(data)} >>\nstream\n").encode() + data
        stream += b"\nendstream\nendobj\n"
        objs.extend([page, stream])
    objs.append(
        (f"{font_num} 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n").encode(
            "latin-1"
        )
    )
    header = b"%PDF-1.4\n"
    offsets: list[int] = []
    pos = len(header)
    for o in objs:
        offsets.append(pos)
        pos += len(o)
    size = len(objs) + 1
    entries = b"0000000000 65535 f \n" + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return (
        header
        + b"".join(objs)
        + b"xref\n0 "
        + str(size).encode()
        + b"\n"
        + entries
        + b"trailer\n<< /Size "
        + str(size).encode()
        + b" /Root 1 0 R >>\n"
        + b"startxref\n"
        + str(pos).encode()
        + b"\n%%EOF\n"
    )


def _notext_pdf() -> bytes:
    """Valid one-page PDF with an EMPTY content stream (no text layer)."""
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n"
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Length 0 >>\nstream\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    header = b"%PDF-1.4\n"
    offsets: list[int] = []
    pos = len(header)
    for o in objs:
        offsets.append(pos)
        pos += len(o)
    size = len(objs) + 1
    entries = b"0000000000 65535 f \n" + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return (
        header
        + b"".join(objs)
        + b"xref\n0 "
        + str(size).encode()
        + b"\n"
        + entries
        + b"trailer\n<< /Size "
        + str(size).encode()
        + b" /Root 1 0 R >>\n"
        + b"startxref\n"
        + str(pos).encode()
        + b"\n%%EOF\n"
    )


def _ok_pdf_fetch(body: bytes, final_url: str) -> FetchResult:
    return FetchResult(
        outcome=FetchOutcome.OK,
        status=200,
        final_url=final_url,
        content_type=PDF_CONTENT_TYPE,
        body=body,
        hops=0,
        headers={"Content-Type": PDF_CONTENT_TYPE},
    )


async def _seed_room(session_factory, title: str) -> str:
    room = Room(id=str(uuid.uuid4()), title=title, mode="research")
    async with session_factory() as session:
        session.add(room)
        await session.commit()
    return room.id


async def _version_rows(session_factory, source_version_id: str) -> list[Passage]:
    async with session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(Passage)
                    .where(Passage.source_version_id == source_version_id)
                    .order_by(Passage.ordinal)
                )
            )
            .scalars()
            .all()
        )
        return list(rows)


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


# --- (a) default off: baseline pin ------------------------------------------------


async def test_default_admission_set_excludes_pdf(session_factory) -> None:
    """§12.3(13) baseline unchanged: the default set never admits PDF, and a
    PDF fetch result under it is the typed `unsupported` refusal."""
    assert PDF_CONTENT_TYPE not in web_extract_content_types(allow_pdf=False)
    assert web_extract_content_types(allow_pdf=False) == ALLOWED_CONTENT_TYPES

    room_id = await _seed_room(session_factory, f"p93-off-{rid()}")
    url = f"https://off-{rid()}.example/doc.pdf"
    async with session_factory() as session:
        r = await record_fetch_result(
            session,
            fetch=FetchResult(
                outcome=FetchOutcome.UNSUPPORTED_CONTENT_TYPE,
                content_type=PDF_CONTENT_TYPE,
            ),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()
    assert r.outcome == "unsupported"
    assert r.source_version_id is None
    assert await _no_versions_for_url(session_factory, url) == 0


# --- (b) flag on: PDF indexed through the §12.4 pipeline --------------------------

_SENTENCE = (
    "Agora indexed this PDF through the same normalization and segmentation "
    "pipeline as its HTML evidence so offset identity and the dedup triple "
    "hold for the PDF content class exactly as they hold for HTML pages. "
)
# 3 repetitions per page: 4 pages -> ~2.5k normalized chars -> 4 segments, so
# `passage_count >= 2` holds with margin (one page alone is < 1 segment).
_LINE = (_SENTENCE * 3).strip()


async def test_pdf_flag_on_indexes_like_html(session_factory) -> None:
    """(b): an admitted PDF body is extracted, normalized, segmented, and
    granted through the SAME pipeline as HTML — fetch_type="pdf" records the
    content class (§12.3(13) 'not silently indexed as text')."""
    # Sanity: the body parses and yields >= 2 segments (the test's premise).
    body = _build_pdf(4, _LINE)
    r_pdf = PdfReader(io.BytesIO(body))
    joined = "\n\n".join(ln for p in r_pdf.pages for ln in p.extract_text().splitlines() if ln.strip())
    assert len(segment(normalize_text(joined))) >= 2

    room_id = await _seed_room(session_factory, f"p93-on-{rid()}")
    url = f"https://on-{rid()}.example/spec.pdf"
    async with session_factory() as session:
        result = await record_fetch_result(
            session,
            fetch=_ok_pdf_fetch(body, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()

    assert result.outcome == "ok"
    assert result.source_version_id is not None
    assert result.passage_count >= 2

    # Corpus snapshot + offset identity, straight from the rows (T5.2 rules).
    async with session_factory() as session:
        sv = (
            await session.execute(select(SourceVersion).where(SourceVersion.id == result.source_version_id))
        ).scalar_one()
        src = (await session.execute(select(Source).where(Source.id == sv.source_id))).scalar_one()
        assert sv.fetch_status == "ok"
        assert sv.fetch_type == "pdf"  # the content class is visible, never HTML
        assert sv.normalization_version == NORMALIZATION_VERSION
        assert sv.normalized_length == len(sv.extracted_text)
        assert src.canonical_url == url
        # `domain` is the netloc (parsed.netloc), not the path.
        assert src.domain == url.split("/")[2]

        rows = (
            (
                await session.execute(
                    select(Passage).where(Passage.source_version_id == sv.id).order_by(Passage.ordinal)
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == result.passage_count
        prev_end = 0
        for i, p in enumerate(rows):
            assert p.ordinal == i
            assert 0 <= p.char_start < p.char_end <= len(sv.extracted_text)
            # THE offset-identity acceptance (same rule as T5.2).
            assert sv.extracted_text[p.char_start : p.char_end] == p.text
            assert p.text
            if i > 0:
                # Ordered and non-overlapping (paragraph gaps may be skipped).
                assert p.char_start >= prev_end
            prev_end = p.char_end
        # Normalization: NFKC-stable, no zero-width leftovers.
        assert sv.extracted_text == normalize_text(sv.extracted_text)
        # PDF text landed in the corpus.
        assert "PDF" in sv.extracted_text
    assert await _no_versions_for_url(session_factory, url) == 1


async def test_pdf_duplicate_is_version_reuse(session_factory) -> None:
    """Same (source, hash, norm-version) PDF -> version REUSED, grant
    (re)granted transactionally — identical to the HTML dedup path."""
    body = _build_pdf(4, _LINE)
    room_id = await _seed_room(session_factory, f"p93-dup-{rid()}")
    url = f"https://dup-{rid()}.example/dedup.pdf"

    async with session_factory() as session:
        first = await record_fetch_result(
            session,
            fetch=_ok_pdf_fetch(body, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()
    assert first.outcome == "ok"
    assert first.source_version_id is not None

    async with session_factory() as session:
        second = await record_fetch_result(
            session,
            fetch=_ok_pdf_fetch(body, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()

    assert second.outcome == "duplicate"
    assert second.source_version_id == first.source_version_id
    assert await _no_versions_for_url(session_factory, url) == 1  # no second row
    rows = await _version_rows(session_factory, first.source_version_id)
    assert len(rows) >= 2


# --- (c) empty: text-less PDF -----------------------------------------------------


async def test_pdf_no_text_layer_is_empty(session_factory) -> None:
    """(c): a valid PDF with pages but no extractable text -> the honest
    `empty` outcome (same as an HTML page with no body), no version row."""
    room_id = await _seed_room(session_factory, f"p93-notext-{rid()}")
    url = f"https://notext-{rid()}.example/scanned.pdf"
    async with session_factory() as session:
        r = await record_fetch_result(
            session,
            fetch=_ok_pdf_fetch(_notext_pdf(), final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()
    assert r.outcome == "empty"
    assert r.source_version_id is None
    assert await _no_versions_for_url(session_factory, url) == 0


# --- (d) corrupt: typed pdf_error --------------------------------------------------


async def test_pdf_corrupt_is_typed_error(session_factory) -> None:
    """(d): a body that pypdf cannot parse -> typed `pdf_error` (code
    parse_error), a source row but NO version row, never a crash."""
    room_id = await _seed_room(session_factory, f"p93-corr-{rid()}")
    url = f"https://corr-{rid()}.example/junk.pdf"
    body = b"%PDF-1.4 this is not really a pdf at all\n%%EOF\n"
    async with session_factory() as session:
        r = await record_fetch_result(
            session,
            fetch=_ok_pdf_fetch(body, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()
    assert r.outcome == "pdf_error"
    assert r.code == "parse_error"
    assert r.source_id is not None
    assert r.source_version_id is None
    assert r.passage_count == 0
    assert await _no_versions_for_url(session_factory, url) == 0


# --- (e) page cap bounds the extraction -------------------------------------------


async def test_pdf_page_cap_bounds_extraction(session_factory) -> None:
    """(e): max_pages=1 on a 3-page PDF indexes page 1 ONLY — the §12.3(14)
    CPU/time bound is operator-configurable and honored end-to-end."""
    # Three pages, each with a UNIQUE marker line so the cap is observable:
    body = _pdf_distinct_pages(3)

    room_id = await _seed_room(session_factory, f"p93-cap-{rid()}")
    url = f"https://cap-{rid()}.example/paged.pdf"
    async with session_factory() as session:
        capped = await record_fetch_result(
            session,
            fetch=_ok_pdf_fetch(body, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
            pdf_max_pages=1,
        )
        await session.commit()
    assert capped.outcome == "ok"
    assert capped.source_version_id is not None

    async with session_factory() as session:
        sv = (
            await session.execute(select(SourceVersion).where(SourceVersion.id == capped.source_version_id))
        ).scalar_one()
        # Page 1's marker is present; pages 2 and 3's markers are NOT.
        assert "page-0" in sv.extracted_text
        assert "page-1" not in sv.extracted_text
        assert "page-2" not in sv.extracted_text


def _pdf_distinct_pages(n: int) -> bytes:
    """N pages, each with a UNIQUE marker line (cap observability)."""

    def _page_line(i: int) -> str:
        return f"page-{i} unique-marker-{i}"

    # Reuse _build_pdf with a per-page line is not supported; build inline:
    font_num = 3 + 2 * n
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(n))
    objs: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {n} >>\nendobj\n".encode(),
    ]
    for i in range(n):
        page = (
            f"{3 + 2 * i} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Contents {4 + 2 * i} 0 R /Resources << /Font << /F1 {font_num} 0 R >> >> >>"
            "\nendobj\n"
        ).encode("latin-1")
        data = f"BT /F1 11 Tf 72 720 Td ({_page_line(i)}) Tj ET".encode("latin-1")
        stream = (f"{4 + 2 * i} 0 obj\n<< /Length {len(data)} >>\nstream\n").encode() + data
        stream += b"\nendstream\nendobj\n"
        objs.extend([page, stream])
    objs.append(
        (f"{font_num} 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n").encode(
            "latin-1"
        )
    )
    header = b"%PDF-1.4\n"
    offsets: list[int] = []
    pos = len(header)
    for o in objs:
        offsets.append(pos)
        pos += len(o)
    size = len(objs) + 1
    entries = b"0000000000 65535 f \n" + b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return (
        header
        + b"".join(objs)
        + b"xref\n0 "
        + str(size).encode()
        + b"\n"
        + entries
        + b"trailer\n<< /Size "
        + str(size).encode()
        + b" /Root 1 0 R >>\n"
        + b"startxref\n"
        + str(pos).encode()
        + b"\n%%EOF\n"
    )


# --- (f-adjacent) live transport: dev-fixture PDF admitted when flag on -----------


async def test_live_transport_admits_pdf_when_flag_on(settings) -> None:
    """Live HardenedFetcher (no mocks): with the PDF-allowing admission set the
    dev-fixture /dev-evidence.pdf route is admitted byte-for-byte; with the
    default set the same body is the typed unsupported refusal."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == PDF_FIXTURE_PATH:
                body = FIXTURE_PDF_BYTES
                ctype = PDF_CONTENT_TYPE
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:  # type: ignore[override]
            pass

    class DualStackServer(HTTPServer):
        address_family = socket.AF_INET6

        def server_bind(self) -> None:  # noqa: D102
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            super().server_bind()

    httpd = DualStackServer(("::", 0), Handler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    url = f"http://localhost:{port}{PDF_FIXTURE_PATH}"
    live = settings.model_copy(update={"AGORA_FETCH_ALLOW_LOCAL_FIXTURES": True, "AGORA_MODEL_FAKE": False})
    with allow_fixture_destinations(port, host="127.0.0.1"), allow_fixture_destinations(port, host="::1"):
        # (b) flag on: admitted, OK, body byte-identical to the fixture.
        fetcher_on = HardenedFetcher.from_settings(
            live, content_types=web_extract_content_types(allow_pdf=True)
        )
        res_on = fetcher_on.fetch(url)
        assert res_on.outcome is FetchOutcome.OK, f"flag-on fetch failed: {res_on.outcome} {res_on.detail}"
        assert res_on.content_type == PDF_CONTENT_TYPE
        assert res_on.body == FIXTURE_PDF_BYTES
        # The body is real: pypdf extracts the fixture text.
        assert FIXTURE_PDF_TEXT in PdfReader(io.BytesIO(res_on.body)).pages[0].extract_text()

        # (a) flag off: the SAME body under the default set is a typed refusal.
        fetcher_off = HardenedFetcher.from_settings(
            live, content_types=web_extract_content_types(allow_pdf=False)
        )
        res_off = fetcher_off.fetch(url)
        assert res_off.outcome is FetchOutcome.UNSUPPORTED_CONTENT_TYPE
        assert res_off.body == b""
    httpd.shutdown()
    t.join(timeout=5)
