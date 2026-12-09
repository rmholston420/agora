"""ADR-0082 — bounded EPUB + DOCX text extraction (pure: no I/O, stdlib only).

The document-extraction sibling of `tools/pdf_extract.py` (P9.3 / ADR-0038).
An EPUB or DOCX body admitted by the hardened transport (§12.3, under the
operator-gated `AGORA_FETCH_ALLOW_DOCUMENTS`) is parsed here with the
STDLIB ONLY (`zipfile` + `xml.etree.ElementTree` + trafilatura's existing
HTML path for EPUB content docs) and returned as the SAME `Extraction`
shape the HTML and PDF paths produce — so the §12.4 pipeline (versioned
NFKC normalization → hash → dedup triple → segmentation → transactional
grant) is shared verbatim: a document that is indexed is indexed exactly
like any other, and the §12.3(13) "not silently indexed as text"
guarantee survives as `SourceVersion.fetch_type = "epub"` / `"docx"`.

Why stdlib only (the ADR-0038 "no sandbox escape surface" rationale,
applied): pypdf was acceptable for PDF because it is pure Python with no
native code. EPUB (an Open Container Format = ZIP + XHTML) and DOCX (an
OOXML package = ZIP + XML) are both plain ZIP+XML, so `zipfile` +
`ElementTree` + the existing trafilatura HTML extractor cover them with
ZERO new native dependencies — no new compiled library to escape the
:8090 worker's sandbox, no new build surface in the image.

Dispatch authority — `classify_document`:
Servers are unreliable about declaring EPUB/DOCX content types (they
routinely send `application/octet-stream` or `application/zip`), so the
content-type is NOT the dispatch authority for binary bodies. Instead the
caller classifies the RETAINED (already byte-capped) body by magic bytes:

* `%PDF-`            -> "pdf"  (the P9.3 path, unchanged)
* `PK\\x03\\x04` + `mimetype`==`application/epub+zip`  -> "epub"
* `PK\\x03\\x04` + `word/document.xml` present         -> "docx"
* anything else (a recognized zip that is neither, or a non-zip binary)
                                          -> None  (the caller records the
                                                     TYPED `unsupported`
                                                     refusal — §12.3(13): an
                                                     unknown binary is never
                                                     silently indexed as text)

Boundedness (§12.3(14) "bound extraction CPU/time"):
* the transport's decoded-body cap (§12.3(10)) already bounds the input
  ZIP to `AGORA_FETCH_MAX_BYTES` (5 MiB default);
* `max_chapters` caps the EPUB spine items ever read (work linear in
  chapters);
* `ZipInfo.file_size` (the DECOMPRESSED size, read from the zip header
  WITHOUT decompressing) is checked BEFORE any entry is read, so a zip
  bomb cannot inflate past the per-entry cap in memory — over-cap entries
  are skipped, not decompressed;
* a total extracted-text cap bounds accumulated work for a document with
  many small chapters;
* every parse failure is caught at the boundary and mapped to a typed
  `DocFailure` (machine code only — no document content, no tracebacks,
  the §12.3(16) redaction discipline): the caller records a TYPED outcome,
  never a crash and never a silent index.

Password-protected DOCX needs no special case: an encrypted OOXML part is
an OLE2 compound file (magic `D0 CF 11 E0`), NOT a ZIP — `classify_document`
returns None for it and the caller records the typed `unsupported` refusal,
exactly as for any unrecognized binary (there is no credential channel,
§12.3(9), and there must not be a guess loop).
"""

from __future__ import annotations

import io
import posixpath
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from typing import Literal

from agora.tools.extract import Extraction, extract_document

#: §12.3(14): default chapter budget for one EPUB extraction (operator-
#: configured via `AGORA_FETCH_EPUB_MAX_CHAPTERS`). Work is linear in
#: chapters read; the body cap bounds the input and the per-entry cap
#: bounds a single decompressed content doc.
DEFAULT_MAX_CHAPTERS = 200

#: A single decompressed ZIP entry (an EPUB content doc or the DOCX
#: document part) larger than this is skipped, never decompressed — the
#: zip-bomb guard. 4 MiB decompressed is far beyond any real chapter.
_MAX_ENTRY_BYTES = 4 * 1024 * 1024

#: Accumulated extracted text beyond this stops the walk (bounds a
#: document with many small chapters). ~200 dense pages.
_MAX_TOTAL_TEXT_CHARS = 400_000

#: Typed extraction failure kinds (machine codes, never document content).
DocFailureKind = Literal["parse_error"]


@dataclass(frozen=True)
class DocFailure:
    """A typed document extraction failure. `detail` is a machine code only
    (§12.3(16): no document content, no traceback)."""

    kind: DocFailureKind
    detail: str


# --- dispatch authority --------------------------------------------------------


def classify_document(body: bytes) -> str | None:
    """Classify a retained binary body by magic bytes (the dispatch
    authority — see the module docstring). Returns `"pdf" | "epub" |
    "docx" | None`. Never raises; an unrecognized binary is `None` (the
    caller records the typed `unsupported` refusal)."""
    if not body:
        return None
    if body[:5] == b"%PDF-":
        return "pdf"
    if body[:4] != b"PK\x03\x04":
        return None
    try:
        zf = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile:
        return None
    try:
        names = set(zf.namelist())
        if "mimetype" in names:
            try:
                if zf.read("mimetype").strip() == b"application/epub+zip":
                    return "epub"
            except Exception:  # noqa: BLE001 — bounded: treat as not-an-epub
                pass
        if "word/document.xml" in names:
            return "docx"
    finally:
        zf.close()
    return None


def _localname(tag: object) -> str:
    """The namespace-agnostic local name of an ElementTree tag (robust to
    EPUB/DOCX producers that declare, omit, or vary the XML namespace)."""
    if isinstance(tag, str):
        return tag.rsplit("}", 1)[-1]
    return ""


def _by_local(root: ET.Element, local: str) -> list[ET.Element]:
    """All descendants of `root` whose tag's local name is `local`."""
    return [el for el in root.iter() if _localname(el.tag) == local]


# --- EPUB ----------------------------------------------------------------------


def _find_opf(zf: zipfile.ZipFile, names: dict[str, zipfile.ZipInfo]) -> str | None:
    """Locate the OPF package document: via `META-INF/container.xml`'s
    rootfile, falling back to a single `.opf` member. Returns the zip path."""
    ci = names.get("META-INF/container.xml")
    if ci is not None and ci.file_size <= _MAX_ENTRY_BYTES:
        try:
            root = ET.fromstring(zf.read("META-INF/container.xml"))
        except ET.ParseError:
            root = None
        if root is not None:
            for rf in _by_local(root, "rootfile"):
                path = rf.get("full-path")
                if path:
                    key = path.lstrip("/")
                    if key in names:
                        return key
    # Fallback: exactly one .opf member in the container.
    opfs = [n.lstrip("/") for n in names if n.lower().endswith(".opf")]
    return opfs[0] if len(opfs) == 1 else None


def _epub_title(opf_root: ET.Element) -> str | None:
    """Best-effort `dc:title` from the OPF metadata (None when absent)."""
    for t in _by_local(opf_root, "title"):
        if t.text and t.text.strip():
            return t.text.strip()
    return None


def _epub_spine_hrefs(opf_root: ET.Element) -> list[str]:
    """The spine's content-doc hrefs in reading order (manifest-resolved)."""
    manifest: dict[str, str] = {}
    for item in _by_local(opf_root, "item"):
        iid = item.get("id")
        href = item.get("href")
        if iid and href:
            manifest[iid] = href
    refs = [r.get("idref") for r in _by_local(opf_root, "itemref") if r.get("idref")]
    return [manifest[r] for r in refs if r in manifest]


def _resolve_zip_path(opf_path: str, href: str) -> str:
    """Resolve a manifest href (relative to the OPF's directory) to a zip
    path (forward slashes, no leading slash, `..`/`.` normalized)."""
    base = posixpath.dirname(opf_path)
    return posixpath.normpath(posixpath.join(base, href)).lstrip("/")


def extract_epub_text(body: bytes, *, max_chapters: int = DEFAULT_MAX_CHAPTERS) -> Extraction | DocFailure:
    """Extract the reading-order text of one EPUB body.

    Returns an `Extraction` (text + best-effort title) on success — `text`
    is "" when the container is valid but yields no extractable content
    (the caller maps that to the `empty` outcome) — or a `DocFailure`.
    Never raises on document content: every parse error is mapped.
    """
    if max_chapters <= 0:
        raise ValueError("max_chapters must be >= 1")
    if not body:
        return DocFailure(kind="parse_error", detail="doc_empty_body")
    if body[:4] != b"PK\x03\x04":
        return DocFailure(kind="parse_error", detail="doc_not_a_zip")
    try:
        zf = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile:
        return DocFailure(kind="parse_error", detail="doc_bad_zip")
    try:
        names = {info.filename: info for info in zf.infolist()}
        # OCF: an uncompressed `mimetype` member == application/epub+zip.
        mt = names.get("mimetype")
        if (
            mt is None
            or mt.file_size > 512
            or mt.compress_type != zipfile.ZIP_STORED
            or zf.read("mimetype").strip() != b"application/epub+zip"
        ):
            return DocFailure(kind="parse_error", detail="doc_not_an_epub")
        opf_path = _find_opf(zf, names)
        if opf_path is None or names[opf_path].file_size > _MAX_ENTRY_BYTES:
            return DocFailure(kind="parse_error", detail="doc_no_package")
        try:
            opf_root = ET.fromstring(zf.read(opf_path))
        except ET.ParseError:
            return DocFailure(kind="parse_error", detail="doc_bad_xml")
        title = _epub_title(opf_root)
        spine_hrefs = _epub_spine_hrefs(opf_root)
        if not spine_hrefs:
            return DocFailure(kind="parse_error", detail="doc_no_spine")
        chunks: list[str] = []
        total = 0
        for href in spine_hrefs[:max_chapters]:
            resolved = _resolve_zip_path(opf_path, href)
            info = names.get(resolved)
            # Missing or over-cap content doc: skip (never decompress a bomb).
            if info is None or info.file_size > _MAX_ENTRY_BYTES:
                continue
            try:
                html = zf.read(resolved).decode("utf-8", "replace")
            except Exception:  # noqa: BLE001 — bounded: skip an unreadable doc
                continue
            ex = extract_document(html)
            if ex is not None and ex.text.strip():
                chunk = ex.text.strip()
                chunks.append(chunk)
                total += len(chunk)
                if total >= _MAX_TOTAL_TEXT_CHARS:
                    break
    finally:
        zf.close()
    return Extraction(text="\n\n".join(chunks), title=title)


# --- DOCX ----------------------------------------------------------------------


def _docx_paragraphs(root: ET.Element) -> list[str]:
    """Each `w:p` paragraph as one line: its `w:t` runs joined, `w:tab` ->
    space, `w:br`/`w:cr` -> newline. Whitespace-only paragraphs dropped."""
    out: list[str] = []
    for p in _by_local(root, "p"):
        parts: list[str] = []
        for node in p.iter():
            ln = _localname(node.tag)
            if ln == "t" and node.text:
                parts.append(node.text)
            elif ln == "tab":
                parts.append(" ")
            elif ln in ("br", "cr"):
                parts.append("\n")
        line = "".join(parts)
        if line.strip():
            out.append(line)
    return out


def _docx_title(zf: zipfile.ZipFile, names: dict[str, zipfile.ZipInfo]) -> str | None:
    """Best-effort `dc:title` from `docProps/core.xml` (None when absent)."""
    core = names.get("docProps/core.xml")
    if core is None or core.file_size > _MAX_ENTRY_BYTES:
        return None
    try:
        root = ET.fromstring(zf.read("docProps/core.xml"))
    except ET.ParseError:
        return None
    for t in _by_local(root, "title"):
        if t.text and t.text.strip():
            return t.text.strip()
    return None


def extract_docx_text(body: bytes) -> Extraction | DocFailure:
    """Extract the body text of one DOCX (OOXML wordprocessing) body.

    Returns an `Extraction` (text + best-effort title) on success — `text`
    is "" when the package is valid but has no text runs (the caller maps
    that to the `empty` outcome) — or a `DocFailure`. Never raises on
    document content: every parse error is mapped.
    """
    if not body:
        return DocFailure(kind="parse_error", detail="doc_empty_body")
    if body[:4] != b"PK\x03\x04":
        return DocFailure(kind="parse_error", detail="doc_not_a_zip")
    try:
        zf = zipfile.ZipFile(io.BytesIO(body))
    except zipfile.BadZipFile:
        return DocFailure(kind="parse_error", detail="doc_bad_zip")
    try:
        names = {info.filename: info for info in zf.infolist()}
        doc = names.get("word/document.xml")
        if doc is None:
            return DocFailure(kind="parse_error", detail="doc_not_a_docx")
        if doc.file_size > _MAX_ENTRY_BYTES:
            return DocFailure(kind="parse_error", detail="doc_entry_too_large")
        try:
            root = ET.fromstring(zf.read("word/document.xml"))
        except ET.ParseError:
            return DocFailure(kind="parse_error", detail="doc_bad_xml")
        paragraphs = _docx_paragraphs(root)
        text = "\n\n".join(p for p in paragraphs if p.strip())
        title = _docx_title(zf, names)
    finally:
        zf.close()
    return Extraction(text=text, title=title)


__all__ = [
    "DEFAULT_MAX_CHAPTERS",
    "DocFailure",
    "DocFailureKind",
    "classify_document",
    "extract_docx_text",
    "extract_epub_text",
]
