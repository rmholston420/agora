"""P9.3 / ADR-0038 — bounded PDF text extraction (pure: no I/O).

The extraction half of the PDF evidence path. A PDF body admitted by the
hardened transport (§12.3, `application/pdf` under the operator-gated
`AGORA_FETCH_ALLOW_PDF`) is parsed here with `pypdf` (pure Python) and
returned as an `Extraction` — the SAME shape the HTML path produces in
`tools/extract.py` — so the §12.4 pipeline (versioned NFKC normalization →
hash → dedup triple → segmentation → transactional grant) is shared
verbatim: a PDF that is indexed is indexed exactly like any other
document, and the §12.3(13) "not silently indexed as text" guarantee
survives as `SourceVersion.fetch_type = "pdf"` (the content class is
visible in the source read, never masqueraded as an HTML fetch).

Boundedness (§12.3(14) "bound extraction CPU/time"):
* `max_pages` caps the pages ever handed to `extract_text()` — work is
  linear in pages parsed; the transport's decoded-body cap (§12.3(10))
  already bounds the input memory;
* every `pypdf` failure is caught at the boundary and mapped to a typed
  `PdfFailure` (machine code only — no page content, no tracebacks,
  consistent with the §12.3(16) redaction discipline): the caller records
  a TYPED outcome, never a crash and never a silent index;
* a PDF with no text layer (scanned/image-only) extracts to no text →
  the honest `empty` outcome, the same as an HTML page with no
  extractable content (OCR is out of scope — no vision in the :8090
  budget).
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Literal

from pypdf import PdfReader
from pypdf.errors import EmptyFileError, PdfReadError

from agora.tools.extract import Extraction

#: §12.3(14): default page budget for one extraction (operator-configured
#: via `AGORA_FETCH_PDF_MAX_PAGES`).
DEFAULT_MAX_PAGES = 200

#: Typed extraction failure kinds (machine codes, never page content).
PdfFailureKind = Literal["parse_error", "encrypted"]


@dataclass(frozen=True)
class PdfFailure:
    """A typed PDF extraction failure. `detail` is a machine code only."""

    kind: PdfFailureKind
    detail: str


def extract_pdf_text(body: bytes, *, max_pages: int = DEFAULT_MAX_PAGES) -> Extraction | PdfFailure:
    """Extract the text layer of one PDF body.

    Returns an `Extraction` (text + best-effort display title) on success
    — `text` is "" when the document has pages but no extractable text
    (the caller maps that to the `empty` outcome) — or a `PdfFailure`.
    Never raises on document content: every `pypdf` exception is mapped.
    """
    if max_pages <= 0:
        raise ValueError("max_pages must be >= 1")
    if not body:
        return PdfFailure(kind="parse_error", detail="pdf_empty_body")
    try:
        reader = PdfReader(io.BytesIO(body))
    except (EmptyFileError, PdfReadError):
        return PdfFailure(kind="parse_error", detail="pdf_parse_error")
    if reader.is_encrypted:
        # No credential channel exists (and must not — §12.3(9)); encrypted
        # documents are a typed refusal, not a guess loop.
        return PdfFailure(kind="encrypted", detail="pdf_encrypted")
    try:
        pages = reader.pages[:max_pages]
        chunks = [page.extract_text() for page in pages]
    except (EmptyFileError, PdfReadError):
        return PdfFailure(kind="parse_error", detail="pdf_parse_error")
    text = "\n\n".join(chunk for chunk in chunks if chunk and chunk.strip())
    title: str | None = None
    try:  # metadata is best-effort (same discipline as the HTML path)
        meta = reader.metadata
        if meta is not None:
            raw = meta.get("/Title")
            if raw:
                title = str(raw).strip() or None
    except Exception:  # noqa: BLE001 — metadata must never fail extraction
        title = None
    return Extraction(text=text, title=title)
