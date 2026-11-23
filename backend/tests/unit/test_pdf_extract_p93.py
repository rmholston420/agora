"""P9.3 / ADR-0038 unit tests: bounded PDF text extraction.

Real PDF bytes (hand-rolled with verified xref offsets — pypdf's strict
parser accepts them; pypdf's WRITER path is NOT used because its blank-page
CMap output extracts to U+FFFD in this version), no network, no DB. The
contract under test is the ADR's boundedness guarantees:

* valid PDF -> `Extraction` (text + best-effort title), shared shape with
  the HTML path so the §12.4 pipeline is unchanged;
* malformed / zero-length / truncated bodies -> typed `PdfFailure` (NEVER
  a raise, never a silent index — §12.3(13) "not silently indexed as text");
* `max_pages` bounds the work (§12.3(14) "bound extraction CPU/time"):
  a 5-page document with `max_pages=2` extracts exactly the first two
  pages' text;
* metadata is best-effort (a title is carried when present, None when not).
"""

from __future__ import annotations

import io

import pytest

from agora.tools.extract import Extraction
from agora.tools.pdf_extract import (
    DEFAULT_MAX_PAGES,
    PdfFailure,
    extract_pdf_text,
)

#: A verified minimal single-page PDF (exact xref offsets — pypdf's strict
#: parser accepts it). Same bytes the dev fixture serves.
ONE_PAGE_PDF = (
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


def _build_multipage_pdf(n_pages: int, label: str) -> bytes:
    """A valid N-page PDF (hand-rolled; offsets computed, not hardcoded).

    Page i's text layer is exactly `<label> page <i>`. Object map:
    1=Catalog, 2=Pages, then page i at `3 + 2i` / content i at `4 + 2i`,
    and the shared Helvetica font at `3 + 2N`. The layout mirrors the
    verified one-page fixture (same strict-parsable structure, scaled).
    """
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
            f"/Contents {4 + 2 * i} 0 R "
            f"/Resources << /Font << /F1 {font_num} 0 R >> >> >>"
            "\nendobj\n"
        ).encode("latin-1")
        data = f"BT /F1 12 Tf 72 720 Td ({label} page {i}) Tj ET".encode("latin-1")
        stream = (
            (f"{4 + 2 * i} 0 obj\n<< /Length {len(data)} >>\nstream\n").encode()
            + data
            + b"\nendstream\nendobj\n"
        )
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
    size = len(objs) + 1  # includes object 0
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


def _pages_text(body: bytes) -> list[list[str]]:
    from pypdf import PdfReader  # local: keep the module import-free of it

    reader = PdfReader(io.BytesIO(body))
    return [[ln for ln in p.extract_text().splitlines() if ln.strip()] for p in reader.pages]


# --- success -----------------------------------------------------------------


def test_valid_pdf_extracts_text_and_shape() -> None:
    ex = extract_pdf_text(ONE_PAGE_PDF)
    assert isinstance(ex, Extraction)
    assert ex.text == "Dev Evidence PDF"
    # The HTML path's best-effort title: a hand-rolled fixture has no
    # metadata, so None — the shape, not the value, is the contract.
    assert ex.title is None


def test_multipage_pdf_extracts_all_pages_in_order() -> None:
    body = _build_multipage_pdf(4, "alpha")
    ex = extract_pdf_text(body)
    assert isinstance(ex, Extraction)
    lines = [ln for ln in ex.text.splitlines() if ln.strip()]
    assert lines == [f"alpha page {i}" for i in range(4)]
    # Cross-check with pypdf directly: the BUILDER is what we are pinning.
    assert _pages_text(body) == [[f"alpha page {i}"] for i in range(4)]


def test_max_pages_bounds_work() -> None:
    """§12.3(14): the page budget caps what is EVER parsed, not just what
    is stored — the first N pages are indexed, the rest are not present."""
    body = _build_multipage_pdf(5, "beta")
    ex = extract_pdf_text(body, max_pages=2)
    assert isinstance(ex, Extraction)
    lines = [ln for ln in ex.text.splitlines() if ln.strip()]
    assert lines == ["beta page 0", "beta page 1"]  # pages 2-4 absent


def test_default_max_pages_is_the_operator_default() -> None:
    assert DEFAULT_MAX_PAGES == 200


def test_invalid_max_pages_rejected() -> None:
    with pytest.raises(ValueError, match="max_pages"):
        extract_pdf_text(ONE_PAGE_PDF, max_pages=0)


# --- typed failures (never raise, never silently index) -----------------------


def test_zero_length_body_is_typed_failure() -> None:
    res = extract_pdf_text(b"")
    assert isinstance(res, PdfFailure)
    assert res.kind == "parse_error"
    assert res.detail == "pdf_empty_body"


def test_malformed_bytes_are_typed_failure() -> None:
    for junk in (b"%PDF-1.4 then nothing useful", b"\x00\x01\x02", b"not a pdf at all"):
        res = extract_pdf_text(junk)
        assert isinstance(res, PdfFailure), f"expected PdfFailure for {junk!r}"
        assert res.kind == "parse_error"
        # Machine code only — never page content, never a traceback.
        assert "not a pdf" not in res.detail


def test_truncated_pdf_is_typed_failure() -> None:
    # Cut the verified PDF off before the xref: the stream ends
    # prematurely -> PdfReadError family -> typed, not raised.
    res = extract_pdf_text(ONE_PAGE_PDF[:100])
    assert isinstance(res, PdfFailure)
    assert res.kind == "parse_error"
