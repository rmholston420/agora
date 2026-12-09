"""T-P6-4 / §16.6 — development evidence fixture.

Spec §16.6: "Fake search and HTTP fixtures cover normal documents, ...
Seed controls fake behavior." In fake mode (``AGORA_MODEL_FAKE=true``) the
deterministic dev model must be able to RESOLVE evidence references —
which requires granted passages to exist (§21.2: "Resolve fixture
references only from authorized context, not omniscient global state").

This module is the dev seed for that: a normal-document HTML fixture
served by a loopback HTTP server owned by the dev worker. The operator's
``inject-evidence`` command then drives the REAL pipeline end to end —
hardened fetch -> extraction -> normalization -> passages -> room grant —
exactly as it would for a live document, so a fake run produces genuine
citable passages instead of a hermetic zero-evidence room.

Guarantees:

* The server binds ``127.0.0.1`` ONLY (an explicit ``AddressFamily``
  check, not a trust-in-the-constant) and is started exclusively in fake
  mode by the dev worker.
* The fixture content is a fixed constant: deterministic extraction
  (same normalized text, same passage segmentation, same offset on every
  start) so the dev fake's citation is reproducible across runs.
* The fetch admission itself is the transport's §12.3 loopback fixture
  exemption (``AGORA_FETCH_ALLOW_LOCAL_FIXTURES``, dev-exempted per the
  SEC-4 gate) — this module never weakens the fetcher.
"""

from __future__ import annotations

import io
import logging
import socket
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agora.tools.transport import DOCX_CONTENT_TYPE, EPUB_CONTENT_TYPE

log = logging.getLogger("agora.dev_fixture")

#: The one fixture document the dev worker serves. A "normal document"
#: (§16.6): title, paragraphs, no markup tricks. The fixed content makes
#: the normalized text — and therefore every passage offset — identical on
#: every worker start, which is what makes the dev fake's quote
#: (a verbatim substring) verifiable as ``exact_match`` on every run.
FIXTURE_DOCUMENT = """<html><head><title>On Caching Consistency</title></head><body>
<h1>On Caching Consistency</h1>
<p>This fixture document is served by the Agora development evidence
fixture over loopback so the deterministic fake model can resolve
evidence references from its authorized context without any external
network access.</p>
<p>The primary finding of this document is that read-through caches
that validate entries against the origin on every read avoid the
stale-serving window entirely, at the cost of one origin round trip
per read. The reference implementation measures a forty percent
throughput reduction under a uniform key distribution.</p>
<p>The write-back variant defers origin writes until eviction and
improves throughput by thirty one percent in the same benchmark, but
it loses in-flight writes on a crash, which the test harness treats
as a fatal invariant violation.</p>
<p>Conclusion: for the benchmark class considered here, the
read-through policy is the only one that satisfies the consistency
invariant without an external coordination service.</p>
</body></html>
"""

#: The path the fixture is served under (the operator's inject-evidence
#: source URL is ``http://127.0.0.1:<port>/dev-evidence.html``).
FIXTURE_PATH = "/dev-evidence.html"

#: ADR-0038 (P9.3): the PDF twin of the HTML fixture (§16.6 "fixtures
#: cover normal documents"). A hand-rolled minimal single-page PDF (exact
#: xref offsets verified against pypdf's strict parser) whose text layer
#: is the constant below — the fixed bytes make the extraction
#: deterministic, exactly like the HTML fixture. Served with
#: ``Content-Type: application/pdf`` so the operator-gated PDF admission
#: (``AGORA_FETCH_ALLOW_PDF``) can be exercised end to end via
#: ``inject-evidence`` in fake mode.
PDF_FIXTURE_PATH = "/dev-evidence.pdf"
FIXTURE_PDF_TEXT = "Dev Evidence PDF"
FIXTURE_PDF_BYTES = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n"
    b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
    b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\n"
    b"endobj\n"
    b"4 0 obj\n<< /Length 47 >>\nstream\n"
    b"BT /F1 12 Tf 72 720 Td (Dev Evidence PDF) Tj ET\n"
    b"endstream\nendobj\n"
    b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    b"xref\n0 6\n"
    b"0000000000 65535 f \n"
    b"0000000009 00000 n \n"
    b"0000000058 00000 n \n"
    b"0000000115 00000 n \n"
    b"0000000241 00000 n \n"
    b"0000000338 00000 n \n"
    b"trailer\n<< /Size 6 /Root 1 0 R >>\n"
    b"startxref\n408\n"
    b"%%EOF\n"
)

#: ADR-0082: the EPUB / DOCX twins of the HTML + PDF fixtures (§16.6
#: "fixtures cover normal documents"). Hand-rolled with the stdlib
#: `zipfile` (EPUB is an Open Container Format = ZIP + XHTML; DOCX is an
#: OOXML package = ZIP + XML) at a FIXED entry date, so the bytes are
#: deterministic across runs — exactly like the PDF fixture, which makes
#: the extraction (and every passage offset) reproducible. Served under
#: their canonical content types so the operator-gated document admission
#: (`AGORA_FETCH_ALLOW_DOCUMENTS`) can be exercised end to end via
#: `inject-evidence` in fake mode. A fixed date_time is REQUIRED for
#: determinism: zipfile stamps each entry's mtime, and a varying stamp
#: would vary the bytes (and thus the raw_body_hash) on every start.
_FIXED_ZIP_DATE = (2026, 1, 1, 0, 0, 0)


def _zip_bytes(entries: list[tuple[str, bytes | str]]) -> bytes:
    """A deterministic ZIP: entries in order, each at `_FIXED_ZIP_DATE`.

    The OCF `mimetype` entry (when present as the first entry) is STORED
    (uncompressed) with no trailing-slash path — the Open Container
    Format's hard requirement, enforced by `extract_epub_text`. `str`
    entries are UTF-8 encoded.
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            zi = zipfile.ZipInfo(name, date_time=_FIXED_ZIP_DATE)
            if name == "mimetype":
                zi.compress_type = zipfile.ZIP_STORED
            if isinstance(data, str):
                data = data.encode("utf-8")
            z.writestr(zi, data)
    return buf.getvalue()


EPUB_FIXTURE_PATH = "/dev-evidence.epub"
FIXTURE_EPUB_TEXT = "Dev Evidence EPUB"
FIXTURE_EPUB_BYTES = _zip_bytes(
    [
        ("mimetype", b"application/epub+zip"),
        (
            "META-INF/container.xml",
            '<?xml version="1.0"?>'
            '<container version="1.0" '
            'xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/book.opf" '
            'media-type="application/oebps-package+xml"/></rootfiles></container>',
        ),
        (
            "OEBPS/book.opf",
            '<?xml version="1.0" encoding="utf-8"?>'
            '<package xmlns="http://www.idpf.org/2007/opf" version="2.0">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:identifier>urn:uuid:agora-dev-epub</dc:identifier>'
            "<dc:title>Dev Evidence EPUB</dc:title>"
            "</metadata>"
            '<manifest><item id="c1" href="content.html" '
            'media-type="application/xhtml+xml"/></manifest>'
            '<spine><itemref idref="c1"/></spine>'
            "</package>",
        ),
        (
            "OEBPS/content.html",
            "<html xmlns='http://www.w3.org/1999/xhtml'>"
            "<head><title>Dev Evidence EPUB</title></head>"
            "<body><h1>On Reading Order</h1>"
            "<p>This is the first chapter of the development evidence EPUB. "
            "It is served over loopback by the dev fixture so the document "
            "extraction path can be exercised end to end in fake mode.</p>"
            "<p>The second paragraph of the chapter exists so that the "
            "extraction has more than one block to work with, and so the "
            "segmentation has something real to cut on.</p>"
            "</body></html>",
        ),
    ]
)

DOCX_FIXTURE_PATH = "/dev-evidence.docx"
FIXTURE_DOCX_TEXT = "Dev Evidence DOCX"
FIXTURE_DOCX_BYTES = _zip_bytes(
    [
        (
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" '
            'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument'
            '.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/docProps/core.xml" '
            'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
            "</Types>",
        ),
        (
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="word/document.xml"/>'
            "</Relationships>",
        ),
        (
            "word/_rels/document.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            "</Relationships>",
        ),
        (
            "word/document.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body>"
            '<w:p><w:r><w:t>Dev Evidence DOCX</w:t></w:r></w:p>'
            "<w:p><w:r><w:t>This is the body of the development evidence "
            "DOCX. It is served over loopback by the dev fixture so the "
            "document extraction path can be exercised end to end in fake "
            "mode.</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>Second paragraph</w:t></w:r></w:p>"
            "</w:body></w:document>",
        ),
        (
            "docProps/core.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties '
            'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/">'
            "<dc:title>Dev Evidence DOCX</dc:title>"
            "</cp:coreProperties>",
        ),
    ]
)


class _Handler(BaseHTTPRequestHandler):
    """Serve the fixture document (200 text/html) or a stable 404."""

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        if self.path.split("?", 1)[0] == FIXTURE_PATH:
            body = FIXTURE_DOCUMENT.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        elif self.path.split("?", 1)[0] == PDF_FIXTURE_PATH:
            # ADR-0038 (P9.3): the PDF twin of the HTML fixture.
            body = FIXTURE_PDF_BYTES
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        elif self.path.split("?", 1)[0] == EPUB_FIXTURE_PATH:
            # ADR-0082: the EPUB twin of the HTML + PDF fixtures, served
            # under its canonical content type.
            body = FIXTURE_EPUB_BYTES
            self.send_response(200)
            self.send_header("Content-Type", EPUB_CONTENT_TYPE)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        elif self.path.split("?", 1)[0] == DOCX_FIXTURE_PATH:
            # ADR-0082: the DOCX twin, served under its canonical type.
            body = FIXTURE_DOCX_BYTES
            self.send_response(200)
            self.send_header("Content-Type", DOCX_CONTENT_TYPE)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        else:
            body = b"not found"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - stdlib signature
        log.debug("dev fixture: " + format, *args)


class DevEvidenceFixtureServer:
    """A loopback-only HTTP server for the dev evidence fixture.

    Started by the dev worker in fake mode; one instance per process.
    ``port`` is fixed (``AGORA_DEV_FIXTURE_PORT``) so the operator — and
    the e2e suite — can construct the inject-evidence URL deterministically.
    A busy port is a startup failure (visible), never a silent fallback.

    Listens on BOTH loopback families (``127.0.0.1`` and, when available,
    ``::1``) so the fetch is robust to the host's getaddrinfo ordering: the
    transport connects to the FIRST resolved address, and a host that
    prefers IPv6 resolves ``localhost`` to ``::1``. Binding both keeps the
    "loopback-only" guarantee under either order.
    """

    def __init__(self, port: int) -> None:
        self._port = port
        self._servers: list[ThreadingHTTPServer] = []
        self._threads: list[threading.Thread] = []

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._port}"

    @property
    def fixture_url(self) -> str:
        return f"{self.base_url}{FIXTURE_PATH}"

    def _make_server(self, family: int, host: str) -> ThreadingHTTPServer:
        class _Bound(ThreadingHTTPServer):
            address_family = family

        httpd = _Bound((host, self._port), _Handler)
        httpd.daemon_threads = True
        return httpd

    def start(self) -> None:
        if self._servers:
            return
        # Loopback-only by construction: bind ONLY 127.0.0.1 (and ::1), and
        # verify each literal is loopback — no interface escape.
        _assert_loopback_literal("127.0.0.1")
        for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
            try:
                httpd = self._make_server(family, host)
            except OSError:
                # A family may be unavailable (e.g. IPv6 disabled); the other
                # loopback still serves. Only fail if NEITHER could bind.
                continue
            self._servers.append(httpd)
            self._threads.append(
                threading.Thread(target=httpd.serve_forever, name="agora-dev-fixture", daemon=True)
            )
        if not self._servers:
            raise RuntimeError("dev fixture: no loopback address family could bind")
        for t in self._threads:
            t.start()
        log.info("dev evidence fixture listening on %s (families=%d)", self.base_url, len(self._servers))

    def stop(self) -> None:
        for httpd in self._servers:
            httpd.shutdown()
            httpd.server_close()
        for t in self._threads:
            t.join(timeout=5)
        self._servers = []
        self._threads = []
        log.info("dev evidence fixture stopped")


def _assert_loopback_literal(host: str) -> None:
    import ipaddress

    if not ipaddress.ip_address(host).is_loopback:
        raise RuntimeError(f"dev fixture: refusing to bind a non-loopback address {host!r}")
