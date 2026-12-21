"""ADR-0082 — bounded EPUB + DOCX extraction (unit).

The document-extraction sibling of `test_pdf_extract_p93.py`. Covers:
* `classify_document`: magic-byte dispatch authority (pdf/epub/docx/None),
  bad-zip and unrecognized-binary → None (the typed refusal path).
* `extract_epub_text`: reading-order extraction via spine, best-effort
  title, the max_chapters budget, every typed failure kind, and the
  zip-bomb entry guard (an over-cap content doc is skipped, not decompressed).
* `extract_docx_text`: paragraph extraction, best-effort title, every
  typed failure kind.
* `web_extract_content_types(allow_documents=...)`: the operator gate —
  the default set is byte-identical to the §12.3(13) baseline, and only
  with the flag on are the canonical doc types + binary catch-alls admitted.
* The SAME transport, pointed at a fixture serving a MISDECLARED EPUB
  (application/octet-stream — the real-world case from recon): refused at
  baseline, admitted under the operator gate with the body retained.
"""

from __future__ import annotations

import io
import socket
import threading
import zipfile
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from agora.offline_guard import allow_fixture_destinations
from agora.tools.doc_extract import (
    DocFailure,
    classify_document,
    extract_docx_text,
    extract_epub_text,
)
from agora.tools.extract import Extraction
from agora.tools.transport import (
    BINARY_CATCHALL_CONTENT_TYPES,
    DOCX_CONTENT_TYPE,
    EPUB_CONTENT_TYPE,
    HardenedFetcher,
    web_extract_content_types,
)

# --- deterministic fixtures (hand-rolled, like the PDF test) -------------------

_ZIP_DATE = (2026, 1, 1, 0, 0, 0)


def _zip(entries: list[tuple[str, bytes | str]], stored_first: str | None = None) -> bytes:
    """A deterministic ZIP: entries in order, fixed date; `stored_first`
    (if named) is ZIP_STORED — required for the OCF `mimetype` member."""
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


EPUB_BODY = _zip(
    [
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
        (
            "OEBPS/content.opf",
            b'<?xml version="1.0"?>'
            b'<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            b"<metadata xmlns:dc='http://purl.org/dc/elements/1.1/'>"
            b"<dc:identifier>urn:isbn:123</dc:identifier>"
            b"<dc:title>Unit Test EPUB</dc:title>"
            b"</metadata>"
            b"<manifest>"
            b'<item id="ch1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
            b'<item id="ch2" href="ch2.xhtml" media-type="application/xhtml+xml"/>'
            b"</manifest>"
            b"<spine>"
            b'<itemref idref="ch1"/>'
            b'<itemref idref="ch2"/>'
            b"</spine>"
            b"</package>",
        ),
        (
            "OEBPS/ch1.xhtml",
            b'<?xml version="1.0"?>'
            b'<html xmlns="http://www.w3.org/1999/xhtml">'
            b"<head><title>One</title></head>"
            b"<body><p>First chapter text, long enough to survive extraction.</p>"
            b"<p>Second paragraph of chapter one.</p></body></html>",
        ),
        (
            "OEBPS/ch2.xhtml",
            b'<?xml version="1.0"?>'
            b'<html xmlns="http://www.w3.org/1999/xhtml">'
            b"<head><title>Two</title></head>"
            b"<body><p>Second chapter text, distinct from the first.</p></body></html>",
        ),
    ],
    stored_first="mimetype",
)

DOCX_BODY = _zip(
    [
        (
            "[Content_Types].xml",
            b'<?xml version="1.0"?>'
            b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            b'<Default Extension="xml" ContentType="application/xml"/>'
            b'<Override PartName="/word/document.xml" '
            b'ContentType="application/vnd.openxmlformats-officedocument'
            b'.wordprocessingml.document.main+xml"/></Types>',
        ),
        (
            "word/document.xml",
            b'<?xml version="1.0"?>'
            b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            b"<w:body>"
            b"<w:p><w:r><w:t>Unit Test DOCX</w:t></w:r>"
            b"<w:r><w:t> first paragraph run two</w:t></w:r></w:p>"
            b"<w:p><w:r><w:t>Second paragraph</w:t></w:r></w:p>"
            b"</w:body></w:document>",
        ),
        (
            "docProps/core.xml",
            b'<?xml version="1.0"?>'
            b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties">'
            b'<dc:title xmlns:dc="http://purl.org/dc/elements/1.1/">Unit Test DOCX Title'
            b"</dc:title></cp:coreProperties>",
        ),
    ]
)

PDF_BODY = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
JUNK_BINARY = b"\x00\x01\x02\x03not a zip at all\x00"
BAD_ZIP = b"PK\x03\x04" + b"\xde\xad\xbe\xef" * 8  # magic, then garbage
PLAIN_ZIP_NO_MARKER = _zip([("some/file.txt", b"hello")])  # zip, but neither epub nor docx


# --- classify_document ---------------------------------------------------------


def test_classify_pdf_by_magic() -> None:
    assert classify_document(PDF_BODY) == "pdf"


def test_classify_epub_by_mime_marker() -> None:
    assert classify_document(EPUB_BODY) == "epub"


def test_classify_docx_by_document_part() -> None:
    assert classify_document(DOCX_BODY) == "docx"


def test_classify_junk_is_none() -> None:
    assert classify_document(JUNK_BINARY) is None


def test_classify_bad_zip_is_none() -> None:
    assert classify_document(BAD_ZIP) is None


def test_classify_plain_zip_is_none() -> None:
    # A real ZIP that is neither EPUB (no mimetype) nor DOCX (no
    # word/document.xml) is NOT a document: the caller refuses it typed.
    assert classify_document(PLAIN_ZIP_NO_MARKER) is None


def test_classify_empty_is_none() -> None:
    assert classify_document(b"") is None


# --- extract_epub_text ---------------------------------------------------------


def test_epub_success_reading_order_and_title() -> None:
    ex = extract_epub_text(EPUB_BODY)
    assert isinstance(ex, Extraction)
    assert ex.title == "Unit Test EPUB"
    assert "First chapter text" in ex.text
    assert "Second chapter text" in ex.text
    # reading order: chapter one BEFORE chapter two
    assert ex.text.index("First chapter text") < ex.text.index("Second chapter text")


def test_epub_max_chapters_bounds_the_walk() -> None:
    ex = extract_epub_text(EPUB_BODY, max_chapters=1)
    assert isinstance(ex, Extraction)
    assert "First chapter text" in ex.text
    assert "Second chapter text" not in ex.text


def test_epub_empty_body() -> None:
    r = extract_epub_text(b"")
    assert isinstance(r, DocFailure) and r.detail == "doc_empty_body"


def test_epub_not_a_zip() -> None:
    r = extract_epub_text(JUNK_BINARY)
    assert isinstance(r, DocFailure) and r.detail == "doc_not_a_zip"


def test_epub_bad_zip() -> None:
    r = extract_epub_text(BAD_ZIP)
    assert isinstance(r, DocFailure) and r.detail == "doc_bad_zip"


def test_epub_zip_without_epub_mime() -> None:
    r = extract_epub_text(PLAIN_ZIP_NO_MARKER)
    assert isinstance(r, DocFailure) and r.detail == "doc_not_an_epub"


def test_epub_zip_bomb_entry_is_skipped_not_decompressed() -> None:
    # A content doc whose declared size exceeds the 4 MiB entry cap is
    # skipped (never decompressed); the valid chapter still extracts.
    # `_MAX_ENTRY_BYTES` is a module-level constant; import it so the test
    # tracks the cap if it ever changes (a real 4 MiB+1 zero-payload is
    # deflate'd to a few hundred bytes, so the ZIP stays small).
    from agora.tools.doc_extract import _MAX_ENTRY_BYTES

    bomb = _zip(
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
                b"xmlns:dc='http://purl.org/dc/elements/1.1/'>Bomb</dc:title>"
                b"</metadata>"
                b"<manifest>"
                b'<item id="ok" href="ok.xhtml" media-type="application/xhtml+xml"/>'
                b'<item id="bomb" href="bomb.xhtml" media-type="application/xhtml+xml"/>'
                b"</manifest>"
                b"<spine><itemref idref='ok'/><itemref idref='bomb'/></spine>"
                b"</package>",
            ),
            (
                "ok.xhtml",
                b"<html><body><p>Survivor chapter.</p></body></html>",
            ),
            # the bomb: declared size over the cap; content is all-zeros so
            # it compresses to almost nothing (cheap) but its `file_size`
            # trips the guard.
            (
                "bomb.xhtml",
                b"<html><body><p>" + b"\x00" * (_MAX_ENTRY_BYTES + 1) + b"</p></body></html>",
            ),
        ],
        stored_first="mimetype",
    )
    r = extract_epub_text(bomb)
    assert isinstance(r, Extraction)
    assert "Survivor chapter." in r.text
    # the over-cap chapter was skipped, not decompressed / not indexed
    assert b"\x00" * 16 not in r.text.encode()


def test_epub_max_chapters_zero_raises() -> None:
    with pytest.raises(ValueError):
        extract_epub_text(EPUB_BODY, max_chapters=0)


# --- extract_docx_text ---------------------------------------------------------


def test_docx_success_paragraphs_and_title() -> None:
    ex = extract_docx_text(DOCX_BODY)
    assert isinstance(ex, Extraction)
    assert ex.title == "Unit Test DOCX Title"
    assert "Unit Test DOCX first paragraph run two" in ex.text
    assert "Second paragraph" in ex.text


def test_docx_empty_body() -> None:
    r = extract_docx_text(b"")
    assert isinstance(r, DocFailure) and r.detail == "doc_empty_body"


def test_docx_not_a_zip() -> None:
    r = extract_docx_text(JUNK_BINARY)
    assert isinstance(r, DocFailure) and r.detail == "doc_not_a_zip"


def test_docx_bad_zip() -> None:
    r = extract_docx_text(BAD_ZIP)
    assert isinstance(r, DocFailure) and r.detail == "doc_bad_zip"


def test_docx_zip_without_document_part() -> None:
    r = extract_docx_text(PLAIN_ZIP_NO_MARKER)
    assert isinstance(r, DocFailure) and r.detail == "doc_not_a_docx"


def test_docx_bad_xml() -> None:
    body = _zip([("word/document.xml", b"<w:document><unclosed")])
    r = extract_docx_text(body)
    assert isinstance(r, DocFailure) and r.detail == "doc_bad_xml"


# --- transport admission gate (ADR-0082 + the §12.3(13) baseline pin) ----------


def test_web_extract_content_types_default_is_baseline_unchanged() -> None:
    # The default set MUST stay byte-identical to the §12.3(13) baseline:
    # no pdf, no doc types, no binary catch-alls.
    s = web_extract_content_types()
    assert "application/pdf" not in s
    assert EPUB_CONTENT_TYPE not in s
    assert DOCX_CONTENT_TYPE not in s
    assert "application/octet-stream" not in s
    assert "application/zip" not in s
    assert {"text/html", "application/xhtml+xml", "text/plain"} <= s


def test_allow_documents_admits_doc_types_and_catchalls() -> None:
    s = web_extract_content_types(allow_documents=True)
    assert EPUB_CONTENT_TYPE in s
    assert DOCX_CONTENT_TYPE in s
    assert s >= BINARY_CATCHALL_CONTENT_TYPES
    # the flag does NOT pull in the PDF type (separate operator gate)
    assert "application/pdf" not in s


def test_allow_pdf_and_documents_combine() -> None:
    s = web_extract_content_types(allow_pdf=True, allow_documents=True)
    assert "application/pdf" in s
    assert EPUB_CONTENT_TYPE in s
    assert DOCX_CONTENT_TYPE in s
    assert s >= BINARY_CATCHALL_CONTENT_TYPES


# --- the transport against a misdeclared fixture (the recon case) ---------------

MISDECLARED_EPUB = EPUB_BODY  # served as application/octet-stream


class _DocHandler(BaseHTTPRequestHandler):
    def log_message(self, *args: Any) -> None:  # silence
        pass

    def do_GET(self) -> None:  # noqa: N802 — http.server naming
        if self.path == "/misdeclared-epub":
            # The real-world case: a valid EPUB body, misdeclared type.
            body = MISDECLARED_EPUB
            ctype = "application/octet-stream"
        elif self.path == "/canonical-epub":
            body = MISDECLARED_EPUB
            ctype = EPUB_CONTENT_TYPE
        elif self.path == "/pdf":
            body = PDF_BODY
            ctype = "application/pdf"
        else:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)


class _DocFixtureServer:
    def __init__(self) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _DocHandler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


@pytest.fixture(scope="module")
def docfixture() -> Iterator[_DocFixtureServer]:
    srv = _DocFixtureServer()
    with allow_fixture_destinations(srv.port):
        yield srv
    srv.stop()


def _fetcher(content_types: frozenset[str]) -> HardenedFetcher:
    return HardenedFetcher(
        max_bytes=100_000,
        max_compressed_bytes=100_000,
        connect_timeout_s=2.0,
        total_deadline_s=2.0,
        allow_local=True,
        content_types=content_types,
    )  # type: ignore[return-value]


def _resolve(port: int):
    return lambda h, p: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", p))]


def test_misdeclared_epub_refused_at_baseline(docfixture: _DocFixtureServer) -> None:
    # §12.3(13): under the baseline admission set the misdeclared binary is
    # a typed refusal — never silently indexed.
    res = _fetcher(web_extract_content_types()).fetch(
        f"http://localhost:{docfixture.port}/misdeclared-epub", resolver=_resolve(docfixture.port)
    )
    assert not res.ok
    assert res.outcome.name == "UNSUPPORTED_CONTENT_TYPE"


def test_misdeclared_epub_admitted_under_operator_gate(docfixture: _DocFixtureServer) -> None:
    # ADR-0082: with the operator gate on, the catch-all admits the body and
    # the byte is RETAINED for magic-byte classification downstream.
    res = _fetcher(web_extract_content_types(allow_documents=True)).fetch(
        f"http://localhost:{docfixture.port}/misdeclared-epub", resolver=_resolve(docfixture.port)
    )
    assert res.ok
    assert res.content_type == "application/octet-stream"
    assert res.body == MISDECLARED_EPUB
    assert classify_document(res.body) == "epub"


def test_canonical_epub_admitted_under_operator_gate(docfixture: _DocFixtureServer) -> None:
    res = _fetcher(web_extract_content_types(allow_documents=True)).fetch(
        f"http://localhost:{docfixture.port}/canonical-epub", resolver=_resolve(docfixture.port)
    )
    assert res.ok
    assert res.content_type == EPUB_CONTENT_TYPE
    assert res.body == MISDECLARED_EPUB


def test_pdf_still_refused_without_its_own_gate(docfixture: _DocFixtureServer) -> None:
    # The documents gate must NOT enable PDF: a separate operator decision.
    res = _fetcher(web_extract_content_types(allow_documents=True)).fetch(
        f"http://localhost:{docfixture.port}/pdf", resolver=_resolve(docfixture.port)
    )
    assert not res.ok
    assert res.outcome.name == "UNSUPPORTED_CONTENT_TYPE"
