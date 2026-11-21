"""T5.2 / §12.4 — evidence extraction and normalization (pure: no I/O).

The deterministic core of the evidence pipeline, isolated from the database
service so the normalization version, segmentation, and offset identity
contract are unit-testable without a session:

* `extract_document` — trafilatura: comments excluded, tables included,
  precision preference (§12.4).
* `normalize_text` — versioned (v1) normalization: NFKC, control/zero-width
  cleanup, deterministic whitespace handling that preserves paragraph
  boundaries. The version is part of the source-version identity (§12.4:
  reuse a version only when source, hash, and normalization version match).
* `hash_normalized` — SHA-256 over the FINAL normalized text.
* `segment` — ~800–1200 character passages at paragraph/sentence boundaries
  where practical. Returns `(start, end)` offsets INTO the normalized text;
  `normalized_text[start:end] == passage.text` is the offset-identity
  acceptance.

Segmentation contract (pinned by tests):
* every passage is at most `max_chars`;
* passages are ordered, non-overlapping, and exact normalized substrings;
* when the text is longer than `2*min_chars`, every passage except the last
  is at least `min_chars` (a short tail is the documented exception —
  cutting mid-paragraph to hit a floor is worse than an honest short tail).
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass

import trafilatura
from trafilatura.metadata import extract_metadata

#: §12.4 "versioned" normalization: stored on the source-version row and part
#: of its unique identity.
NORMALIZATION_VERSION = 1

#: §12.4 segmentation window (characters of normalized text).
MIN_PASSAGE_CHARS = 800
MAX_PASSAGE_CHARS = 1200

#: Non-blank run — one "line" (a block between paragraph breaks).
_NONLINE = re.compile(r"[^\n]+")
#: Sentential cut points: sentence-final punctuation followed by whitespace.
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")

_ZS = "Zs"
_CF = "Cf"
_CC = "Cc"


@dataclass(frozen=True)
class Extraction:
    """A successful extraction: the extracted text plus a display title."""

    text: str
    title: str | None


def extract_document(html: str) -> Extraction | None:
    """§12.4: trafilatura with comments excluded, tables included, precision
    preference. Returns None when nothing extractable remains — the caller
    records the typed `empty` outcome."""
    if not html:
        return None
    text = trafilatura.extract(
        html,
        include_comments=False,
        include_tables=True,
        favor_precision=True,
    )
    if text is None or not text.strip():
        return None
    title: str | None = None
    try:
        meta = extract_metadata(html)
        if meta is not None:
            title = (meta.title or "").strip() or None
    except Exception:  # pragma: no cover — metadata is best-effort
        title = None
    return Extraction(text=text, title=title)


# --- normalization (v1) ----------------------------------------------------------


def normalize_text(text: str, *, version: int = NORMALIZATION_VERSION) -> str:
    """Versioned deterministic normalization (§12.4).

    v1 pipeline (order matters; all steps are idempotent):
    1. Unicode NFKC (compatibility decomposition + canonical composition).
    2. CRLF -> LF, lone CR -> LF.
    3. Every horizontal whitespace (Zs) -> single ASCII space.
    4. Drop Cc controls other than LF; drop all Cf format/zero-width chars.
    5. Collapse space runs; trim spaces at line edges.
    6. Collapse 3+ newlines to 2 (paragraph gap); trim the whole text.
    """
    if version != NORMALIZATION_VERSION:
        raise ValueError(f"unknown normalization version: {version}")
    out = unicodedata.normalize("NFKC", text or "")
    out = out.replace("\r\n", "\n").replace("\r", "\n")
    out = "".join(" " if unicodedata.category(c) == _ZS else c for c in out)
    out = "".join(
        c
        for c in out
        if not ((unicodedata.category(c) == _CC and c != "\n") or unicodedata.category(c) == _CF)
    )
    out = re.sub(r" {2,}", " ", out)
    out = "\n".join(line.strip(" ") for line in out.split("\n"))
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def hash_normalized(normalized: str) -> str:
    """§12.4: hash the FINAL normalized text."""
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


# --- segmentation ----------------------------------------------------------------


def segment(
    normalized: str,
    *,
    min_chars: int = MIN_PASSAGE_CHARS,
    max_chars: int = MAX_PASSAGE_CHARS,
) -> list[tuple[int, int]]:
    """§12.4: ~800–1200 char passages at paragraph/sentence boundaries where
    practical. Returns `(start, end)` offsets into `normalized`, ordered and
    non-overlapping, each satisfying `normalized[start:end]` = passage text."""
    if min_chars <= 0 or max_chars < min_chars:
        raise ValueError("require 0 < min_chars <= max_chars")
    lines = [(m.start(), m.end()) for m in _NONLINE.finditer(normalized)]
    if not lines:
        return []

    segments: list[tuple[int, int]] = []
    cur: tuple[int, int] | None = None

    def flush() -> None:
        nonlocal cur
        if cur is not None:
            segments.append(cur)
            cur = None

    for s, e in lines:
        if not normalized[s:e].strip():
            continue  # whitespace-only line (defensive; normalized input is clean)
        if e - s > max_chars:
            # A single line longer than the window: split internally.
            flush()
            segments.extend(_split_long(normalized, s, e, max_chars))
            continue
        if cur is None:
            cur = (s, e)
        elif e - cur[0] <= max_chars:
            cur = (cur[0], e)
        else:
            flush()
            cur = (s, e)
    flush()
    return _merge_short(segments, min_chars, max_chars)


def _merge_short(segments: list[tuple[int, int]], min_chars: int, max_chars: int) -> list[tuple[int, int]]:
    """Merge any sub-min passage into a fitting neighbor (left preferred, so
    the short TAIL stays the documented honest exception). Merging across a
    paragraph gap is a continuous normalized slice, so offset identity holds;
    a neighbor is only absorbed when the combined span stays <= max_chars.
    Each merge strictly reduces the count, so the loop terminates."""
    out = list(segments)
    changed = True
    while changed and len(out) > 1:
        changed = False
        i = 0
        while i < len(out):
            s, e = out[i]
            if (e - s) >= min_chars:
                i += 1
                continue
            if i > 0:
                ps, _ = out[i - 1]
                if e - ps <= max_chars:
                    out[i - 1] = (ps, e)
                    del out[i]
                    changed = True
                    continue
            if i + 1 < len(out):
                _, ne = out[i + 1]
                if ne - s <= max_chars:
                    out[i] = (s, ne)
                    del out[i + 1]
                    changed = True
                    continue
            i += 1  # no neighbor fits: leave the honest short passage
    return out


def _split_long(text: str, s: int, e: int, max_chars: int) -> list[tuple[int, int]]:
    """Split one over-long line: prefer sentence ends, then the last
    whitespace in the cut window (avoiding mid-word fragments), then a hard
    cut."""
    parts: list[tuple[int, int]] = []
    pos = s
    while e - pos > max_chars:
        window = text[pos : pos + max_chars]
        cut = -1
        for m in _SENTENCE_END.finditer(window):
            cut = m.start()  # whitespace index; the cut keeps the sentence
        if cut < 1:
            ws = window.rfind(" ")
            cut = ws if ws > 0 else max_chars
        parts.append((pos, pos + cut))
        pos = pos + cut
    parts.append((pos, e))
    return parts
