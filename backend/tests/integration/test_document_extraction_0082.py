"""ADR-0082 acceptance: EPUB + DOCX extraction through the evidence path.

Run against the scratch PostgreSQL (integration marker). Mirrors
`test_pdf_extraction_p93.py` (P9.3): `record_fetch_result` is the single
production seam shared by fetch_url, inject-evidence, and the evidence
injection processor, so exercising it here covers all three call paths.

ADR-0082 acceptance, exercised end-to-end:
  (a) default off   the baseline admission set excludes the doc types AND the
                    binary catch-alls; a misdeclared EPUB (served as
                    application/octet-stream — the real-world case) under the
                    default set is the typed `unsupported` refusal (§12.3(13))
  (b) flag on epub  an admitted EPUB body (served misdeclared) is classified
                    by magic bytes, extracted, normalized, segmented, and
                    granted through the SAME §12.4 pipeline as HTML —
                    SourceVersion.fetch_type = "epub"
  (c) flag on docx  same for DOCX -> fetch_type = "docx"
  (d) chapter cap   doc_max_chapters=1 on a 3-chapter EPUB indexes chapter 1
                    only — the §12.3(14) CPU/time bound, operator-configured
  (e) unknown bin   a retained binary that classify_document cannot class is a
                    TYPED `unsupported` refusal (source row, no version)
  (f) corrupt doc   a valid ZIP that is not an EPUB/DOCX -> typed `doc_error`
  live transport    the dev-fixture /dev-evidence.epub + /dev-evidence.docx
                    routes are admitted byte-for-byte under the gate, refused
                    under the default set
"""

from __future__ import annotations

import io
import socket
import threading
import uuid
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest
from sqlalchemy import select, text

from agora.db.models import Passage, Room, Source, SourceVersion
from agora.db.session import make_engine, make_session_factory
from agora.offline_guard import allow_fixture_destinations
from agora.services.evidence import record_fetch_result
from agora.settings import load_settings
from agora.tools.dev_fixture import (
    DOCX_FIXTURE_PATH,
    EPUB_FIXTURE_PATH,
    FIXTURE_DOCX_BYTES,
    FIXTURE_EPUB_BYTES,
)
from agora.tools.doc_extract import classify_document, extract_docx_text, extract_epub_text
from agora.tools.extract import NORMALIZATION_VERSION, normalize_text, segment
from agora.tools.extract import Extraction as DocExtraction
from agora.tools.transport import (
    ALLOWED_CONTENT_TYPES,
    BINARY_CATCHALL_CONTENT_TYPES,
    DOCX_CONTENT_TYPE,
    EPUB_CONTENT_TYPE,
    FetchOutcome,
    FetchResult,
    HardenedFetcher,
    web_extract_content_types,
)

pytestmark = [pytest.mark.integration]

_ZIP_DATE = (2026, 1, 1, 0, 0, 0)

_SENTENCE = (
    "Agora indexed this document through the same normalization and segmentation "
    "pipeline as its HTML evidence so offset identity and the dedup triple hold "
    "for the document content class exactly as they hold for HTML pages. "
)
# 3 reps per chapter -> ~1.9k normalized chars/chapter -> >= 2 segments total.
_LINE = (_SENTENCE * 3).strip()


def rid() -> str:
    return uuid.uuid4().hex[:10]


def _zip(entries: list[tuple[str, bytes | str]], stored_first: str | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", allowZip64=False) as zf:
        for name, data in entries:
            info = zipfile.ZipInfo(name, date_time=_ZIP_DATE)
            info.compress_type = (
                zipfile.ZIP_STORED
                if stored_first is not None and name == stored_first
                else zipfile.ZIP_DEFLATED
            )
            info.external_attr = 0o644 << 16
            zf.writestr(info, data)
    return buf.getvalue()


def _build_epub(chapter_bodies: list[str], title: str = "Integration EPUB") -> bytes:
    items: list[str] = []
    spine: list[str] = []
    entries: list[tuple[str, bytes | str]] = [
        ("mimetype", b"application/epub+zip"),
        (
            "META-INF/container.xml",
            b'<?xml version="1.0"?'
            b'<container version="1.0" '
            b'xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            b'<rootfiles><rootfile full-path="OEBPS/content.opf" '
            b'media-type="application/oebps-package+xml"/>'
            b"</rootfiles></container>",
        ),
    ]
    for i, body in enumerate(chapter_bodies):
        iid = f"ch{i}"
        href = f"ch{i}.xhtml"
        items.append(f'<item id="{iid}" href="{href}" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="{iid}"/>')
        entries.append(
            (
                f"OEBPS/{href}",
                f'<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>{i}</title></head><body><p>{body}</p></body></html>',
            )
        )
    opf = (
        '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
        f"<metadata><dc:title xmlns:dc='http://purl.org/dc/elements/1.1/'>{title}</dc:title></metadata>"
        f"<manifest>{''.join(items)}</manifest>"
        f"<spine>{''.join(spine)}</spine></package>"
    ).encode()
    entries.insert(2, ("OEBPS/content.opf", opf))
    return _zip(entries, stored_first="mimetype")


def _build_docx(paragraphs: list[str], title: str = "Integration DOCX") -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    doc = (
        '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    ).encode()
    return _zip(
        [
            (
                "[Content_Types].xml",
                b'<?xml version="1.0"?'
                b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                b'<Override PartName="/word/document.xml" '
                b'ContentType="application/vnd.openxmlformats-officedocument'
                b'.wordprocessingml.document.main+xml"/></Types>',
            ),
            ("word/document.xml", doc),
            (
                "docProps/core.xml",
                (
                    '<?xml version="1.0"?>'
                    '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties">'
                    '<dc:title xmlns:dc="http://purl.org/dc/elements/1.1/">'
                    + title
                    + "</dc:title></cp:coreProperties>"
                ),
            ),
        ]
    )


def _ok_fetch(body: bytes, content_type: str, final_url: str) -> FetchResult:
    return FetchResult(
        outcome=FetchOutcome.OK,
        status=200,
        final_url=final_url,
        content_type=content_type,
        body=body,
        hops=0,
        headers={"Content-Type": content_type},
    )


@pytest.fixture(scope="module")
def engine():
    return make_engine(load_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture(scope="module")
def settings():
    return load_settings()


async def _seed_room(session_factory, title: str) -> str:
    room = Room(id=str(uuid.uuid4()), title=title, mode="research")
    async with session_factory() as session:
        session.add(room)
        await session.commit()
    return room.id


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


async def test_default_admission_set_excludes_documents(session_factory) -> None:
    """§12.3(13) baseline unchanged: the default set admits neither the doc
    types nor the binary catch-alls, so a misdeclared EPUB under it is a
    typed `unsupported` refusal."""
    base = web_extract_content_types(allow_documents=False)
    assert base == ALLOWED_CONTENT_TYPES
    assert EPUB_CONTENT_TYPE not in base
    assert DOCX_CONTENT_TYPE not in base
    assert not (BINARY_CATCHALL_CONTENT_TYPES & base)

    room_id = await _seed_room(session_factory, f"a0082-off-{rid()}")
    url = f"https://off-{rid()}.example/book.epub"
    async with session_factory() as session:
        r = await record_fetch_result(
            session,
            fetch=FetchResult(
                outcome=FetchOutcome.UNSUPPORTED_CONTENT_TYPE,
                content_type="application/octet-stream",
            ),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()
    assert r.outcome == "unsupported"
    assert r.source_version_id is None
    assert await _no_versions_for_url(session_factory, url) == 0


# --- (b) flag on: EPUB indexed through the §12.4 pipeline --------------------------


async def test_epub_flag_on_indexes_like_html(session_factory) -> None:
    """(b): a misdeclared EPUB body (served application/octet-stream) is
    classified by magic bytes, extracted, and granted through the SAME
    pipeline as HTML — fetch_type="epub" records the content class."""
    body = _build_epub([_LINE, _LINE])
    assert classify_document(body) == "epub"
    ex = extract_epub_text(body)
    assert isinstance(ex, DocExtraction)
    assert len(segment(normalize_text(ex.text))) >= 2  # the test's premise

    room_id = await _seed_room(session_factory, f"a0082-epub-{rid()}")
    url = f"https://epub-{rid()}.example/spec.epub"
    # Served misdeclared — exactly the recon case.
    async with session_factory() as session:
        result = await record_fetch_result(
            session,
            fetch=_ok_fetch(body, "application/octet-stream", final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()

    assert result.outcome == "ok"
    assert result.source_version_id is not None
    assert result.passage_count >= 2

    async with session_factory() as session:
        sv = (
            await session.execute(select(SourceVersion).where(SourceVersion.id == result.source_version_id))
        ).scalar_one()
        src = (await session.execute(select(Source).where(Source.id == sv.source_id))).scalar_one()
        assert sv.fetch_status == "ok"
        assert sv.fetch_type == "epub"  # the content class is visible, never HTML
        assert sv.normalization_version == NORMALIZATION_VERSION
        assert sv.normalized_length == len(sv.extracted_text)
        assert src.canonical_url == url
        # A binary body: original_length is the BYTE length (not decoded chars).
        assert sv.original_length == len(body)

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
            assert sv.extracted_text[p.char_start : p.char_end] == p.text  # offset identity
            assert p.text
            if i > 0:
                assert p.char_start >= prev_end
            prev_end = p.char_end
        assert sv.extracted_text == normalize_text(sv.extracted_text)
    assert await _no_versions_for_url(session_factory, url) == 1


# --- (c) flag on: DOCX indexed -----------------------------------------------------


async def test_docx_flag_on_indexes_like_html(session_factory) -> None:
    """(c): a DOCX body (canonical or misdeclared type) -> fetch_type="docx"
    through the same pipeline."""
    body = _build_docx([_LINE, _LINE])
    assert classify_document(body) == "docx"
    ex = extract_docx_text(body)
    assert isinstance(ex, DocExtraction)
    assert len(segment(normalize_text(ex.text))) >= 2

    room_id = await _seed_room(session_factory, f"a0082-docx-{rid()}")
    url = f"https://docx-{rid()}.example/spec.docx"
    async with session_factory() as session:
        result = await record_fetch_result(
            session,
            fetch=_ok_fetch(body, DOCX_CONTENT_TYPE, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()

    assert result.outcome == "ok"
    assert result.source_version_id is not None
    assert result.passage_count >= 2
    async with session_factory() as session:
        sv = (
            await session.execute(select(SourceVersion).where(SourceVersion.id == result.source_version_id))
        ).scalar_one()
        assert sv.fetch_type == "docx"
        assert "document content class" in sv.extracted_text
    assert await _no_versions_for_url(session_factory, url) == 1


# --- (d) chapter cap bounds the extraction -----------------------------------------


async def test_epub_chapter_cap_bounds_extraction(session_factory) -> None:
    """(d): doc_max_chapters=1 on a 3-chapter EPUB indexes chapter 1 ONLY —
    the §12.3(14) bound is operator-configurable and honored end-to-end."""
    body = _build_epub(["page-0 unique-marker-0", "page-1 unique-marker-1", "page-2 unique-marker-2"])
    room_id = await _seed_room(session_factory, f"a0082-cap-{rid()}")
    url = f"https://cap-{rid()}.example/chapters.epub"
    async with session_factory() as session:
        capped = await record_fetch_result(
            session,
            fetch=_ok_fetch(body, "application/octet-stream", final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
            doc_max_chapters=1,
        )
        await session.commit()
    assert capped.outcome == "ok"
    assert capped.source_version_id is not None
    async with session_factory() as session:
        sv = (
            await session.execute(select(SourceVersion).where(SourceVersion.id == capped.source_version_id))
        ).scalar_one()
        assert "page-0" in sv.extracted_text
        assert "page-1" not in sv.extracted_text
        assert "page-2" not in sv.extracted_text


# --- (e) retained binary that is not a document -> typed unsupported ---------------


async def test_unknown_binary_is_typed_unsupported(session_factory) -> None:
    """(e): a body admitted under the catch-all gate that classify_document
    cannot class is a TYPED refusal — a source row, but no version row, never
    a silent text index."""
    room_id = await _seed_room(session_factory, f"a0082-unk-{rid()}")
    url = f"https://unk-{rid()}.example/mystery.bin"
    body = b"\x00\x01\x02\x03some opaque binary that is not a document"
    assert classify_document(body) is None
    async with session_factory() as session:
        r = await record_fetch_result(
            session,
            fetch=_ok_fetch(body, "application/octet-stream", final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()
    assert r.outcome == "unsupported"
    assert r.code == "unsupported_content_type"
    assert r.source_id is not None
    assert r.source_version_id is None
    assert r.passage_count == 0
    assert await _no_versions_for_url(session_factory, url) == 0


# --- (f) corrupt document -> typed doc_error ---------------------------------------


async def test_corrupt_epub_is_typed_error(session_factory) -> None:
    """(f): a body that classify_document classes AS an EPUB (it carries the
    OCF mimetype marker) but whose package has no spine -> the extractor
    returns a typed DocFailure -> `doc_error` (code parse_error), a source row
    but NO version row, never a crash.

    (A ZIP with NO epub marker at all is `unsupported`, not `doc_error` — it
    never reaches the extractor. That is the safer path and is covered by the
    (e) unknown-binary test.)
    """
    room_id = await _seed_room(session_factory, f"a0082-corr-{rid()}")
    url = f"https://corr-{rid()}.example/broken.epub"
    # marker-valid (mimetype present -> classify="epub") but the package has
    # no <spine>: extract_epub_text returns DocFailure("parse_error",
    # "doc_no_spine").
    body = _zip(
        [
            ("mimetype", b"application/epub+zip"),
            (
                "META-INF/container.xml",
                b'<?xml version="1.0"?'
                b'<container version="1.0" '
                b'xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                b'<rootfiles><rootfile full-path="content.opf" '
                b'media-type="application/oebps-package+xml"/>'
                b"</rootfiles></container>",
            ),
            (
                "content.opf",
                b'<?xml version="1.0"?>'
                b'<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
                b"<metadata><dc:title "
                b'xmlns:dc="http://purl.org/dc/elements/1.1/">Broken</dc:title>'
                b"</metadata></package>",
            ),
        ],
        stored_first="mimetype",
    )
    from agora.tools.doc_extract import extract_epub_text as _ep

    _r = _ep(body)
    assert not isinstance(_r, DocExtraction), "premise: this body must fail extraction"

    async with session_factory() as session:
        r = await record_fetch_result(
            session,
            fetch=_ok_fetch(body, EPUB_CONTENT_TYPE, final_url=url),
            canonical_url=url,
            room_id=room_id,
            granted_by="activation",
        )
        await session.commit()
    assert r.outcome == "doc_error"
    assert r.code == "parse_error"
    assert r.source_id is not None
    assert r.source_version_id is None
    assert r.passage_count == 0
    assert await _no_versions_for_url(session_factory, url) == 0


# --- live transport: dev-fixture EPUB/DOCX admitted when flag on --------------------


async def test_live_transport_admits_documents_when_flag_on(settings) -> None:
    """Live HardenedFetcher (no mocks): under the operator gate the
    dev-fixture /dev-evidence.epub + /dev-evidence.docx routes are admitted
    byte-for-byte; under the default set the same bodies are typed refusals."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path.split("?", 1)[0] == EPUB_FIXTURE_PATH:
                body, ctype = FIXTURE_EPUB_BYTES, EPUB_CONTENT_TYPE
            elif self.path.split("?", 1)[0] == DOCX_FIXTURE_PATH:
                body, ctype = FIXTURE_DOCX_BYTES, DOCX_CONTENT_TYPE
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
    live = settings.model_copy(update={"AGORA_FETCH_ALLOW_LOCAL_FIXTURES": True, "AGORA_MODEL_FAKE": False})
    with allow_fixture_destinations(port, host="127.0.0.1"), allow_fixture_destinations(port, host="::1"):
        gate = web_extract_content_types(allow_documents=True)
        # EPUB: admitted, body byte-identical, and classifies as epub.
        epub_url = f"http://localhost:{port}{EPUB_FIXTURE_PATH}"
        res_epub = HardenedFetcher.from_settings(live, content_types=gate).fetch(epub_url)
        assert res_epub.outcome is FetchOutcome.OK, f"epub flag-on: {res_epub.outcome} {res_epub.detail}"
        assert res_epub.body == FIXTURE_EPUB_BYTES
        assert classify_document(res_epub.body) == "epub"
        # DOCX: same.
        docx_url = f"http://localhost:{port}{DOCX_FIXTURE_PATH}"
        res_docx = HardenedFetcher.from_settings(live, content_types=gate).fetch(docx_url)
        assert res_docx.outcome is FetchOutcome.OK, f"docx flag-on: {res_docx.outcome} {res_docx.detail}"
        assert res_docx.body == FIXTURE_DOCX_BYTES
        assert classify_document(res_docx.body) == "docx"
        # flag off: the SAME bodies under the default set are typed refusals.
        off = HardenedFetcher.from_settings(
            live, content_types=web_extract_content_types(allow_documents=False)
        )
        assert off.fetch(epub_url).outcome is FetchOutcome.UNSUPPORTED_CONTENT_TYPE
        assert off.fetch(docx_url).outcome is FetchOutcome.UNSUPPORTED_CONTENT_TYPE
    httpd.shutdown()
    t.join(timeout=5)
