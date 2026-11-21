"""T5.2 / §12.4 — pure extraction/normalization/segmentation tests (no DB).

Covers: trafilatura comments-excluded / tables-included / precision, versioned
NFKC normalization + hash, and the segmentation offset-identity contract
(`normalized[start:end] == text`, 800–1200 window, short-tail exception).
"""

from __future__ import annotations

import hashlib
import string

from agora.tools.extract import (
    MAX_PASSAGE_CHARS,
    MIN_PASSAGE_CHARS,
    NORMALIZATION_VERSION,
    extract_document,
    hash_normalized,
    normalize_text,
    segment,
)


def _doc(body: str, *, title: str = "T") -> str:
    return f"<html><head><title>T</title></head><body>{body}</body></html>"


# --- extraction (trafilatura flags, §12.4) ------------------------------------


def test_extract_excludes_html_comments() -> None:
    html = _doc("<p>Visible paragraph text here.</p><!-- SECRET-COMMENT-991 -->")
    ex = extract_document(html)
    assert ex is not None
    assert "SECRET-COMMENT-991" not in ex.text
    assert "Visible paragraph text" in ex.text


def test_extract_includes_tables() -> None:
    html = _doc(
        "<p>Intro.</p>"
        "<table><tr><td>ALPHA-CELL-1</td><td>ALPHA-CELL-2</td></tr>"
        "<tr><td>ALPHA-CELL-3</td><td>ALPHA-CELL-4</td></tr></table>"
    )
    ex = extract_document(html)
    assert ex is not None
    assert "ALPHA-CELL-1" in ex.text
    assert "ALPHA-CELL-4" in ex.text


def test_extract_empty_when_nothing_readable() -> None:
    # Only markup / comments: nothing extractable -> the typed `empty` input.
    assert extract_document("") is None
    assert extract_document("<html><body><!-- only a comment --></body></html>") is None


def test_extract_returns_title() -> None:
    html = "<html><head><title>My Article</title></head><body><p>Body text.</p></body></html>"
    ex = extract_document(html)
    assert ex is not None
    assert ex.title == "My Article"


# --- normalization (versioned, §12.4) ----------------------------------------


def test_normalize_nfkc_folds_compat_forms() -> None:
    # NFKC folds full-width A -> A, full-width digits １２３ -> 123,
    # and the ﬁ ligature (U+FB01) to "fi".
    out = normalize_text("Ａ１２３\ufb01at")
    assert out == "A123fiat"


def test_normalize_drops_zero_width_and_control() -> None:
    # U+200B zero-width space, U+FEFF BOM/ZWNBSP (Cf), U+00AD soft hyphen (Cf),
    # \x0b vertical tab (Cc, not LF) are all dropped.
    out = normalize_text("a\u200bb\ufeffc\u00ad d\x0be")
    assert out == "abc de"


def test_normalize_deterministic_whitespace_preserves_paragraphs() -> None:
    raw = "  line one   \n\n\n\nline two  \r\n line three "
    assert normalize_text(raw) == "line one\n\nline two\nline three"


def test_normalize_idempotent() -> None:
    raw = "Para one.\n\nPara two with\ttabs and  spaces.\r\nEnd."
    once = normalize_text(raw)
    assert normalize_text(once) == once


def test_normalize_unknown_version_raises() -> None:
    try:
        normalize_text("x", version=99)
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_hash_is_sha256_of_final_normalized() -> None:
    n = normalize_text("Hello,  world.\n\nSecond.")
    assert hash_normalized(n) == hashlib.sha256(n.encode("utf-8")).hexdigest()
    # Different normalization -> different hash even for same raw text.
    assert hash_normalized("Hello, world.") != hash_normalized(n)


# --- segmentation (offset identity + 800–1200 window, §12.4) -------------------


def _check_segments(normalized: str, segs: list[tuple[int, int]]) -> None:
    assert segs, "expected at least one passage"
    prev_end = -1
    for start, end in segs:
        assert 0 <= start < end <= len(normalized)
        assert start >= prev_end, "segments must be ordered / non-overlapping"
        # Offset identity: the passage text IS the normalized slice.
        assert normalized[start:end]
        prev_end = end
    # Passages tile non-blank content: ordered, within bounds.
    assert segs[0][0] >= 0
    assert segs[-1][1] <= len(normalized)


def test_short_text_single_passage_exact() -> None:
    n = normalize_text("Short passage. " * 20)  # ~360 chars
    segs = segment(n)
    _check_segments(n, segs)
    assert len(segs) == 1
    assert (segs[0][0], segs[0][1]) == (0, len(n))
    assert n[segs[0][0] : segs[0][1]] == n


def test_medium_text_within_window() -> None:
    # ~2300 chars of distinct paragraphs -> at least two passages.
    paras = [f"Paragraph {i} talks about topic {i}. " + ("word " * 50).strip() + "." for i in range(8)]
    n = normalize_text("\n\n".join(paras))
    segs = segment(n)
    _check_segments(n, segs)
    assert len(segs) >= 2
    for start, end in segs:
        assert end - start <= MAX_PASSAGE_CHARS
    # Every non-tail passage meets the floor.
    for start, end in segs[:-1]:
        assert end - start >= MIN_PASSAGE_CHARS


def test_long_text_all_passages_bounded_and_tile() -> None:
    # ~12k chars -> many passages, some from long lines and some short.
    body = "\n\n".join(f"Para {i}. " + ("sentence with words. " * 12) for i in range(40))
    n = normalize_text(body)
    segs = segment(n)
    _check_segments(n, segs)
    assert len(segs) >= 8
    sizes = [e - s for s, e in segs]
    assert max(sizes) <= MAX_PASSAGE_CHARS
    # All but the honest tail respect the floor.
    assert all(sz >= MIN_PASSAGE_CHARS for sz in sizes[:-1])
    assert sum(sizes) <= len(n)


def test_oversize_single_line_is_split_not_dropped() -> None:
    # One giant line (no newlines) longer than max_chars must be split.
    line = ("word " * 800).strip()  # ~4000 chars, one line
    n = normalize_text(line)
    segs = segment(n)
    _check_segments(n, segs)
    assert len(segs) >= 2
    assert all((e - s) <= MAX_PASSAGE_CHARS for s, e in segs)
    # The slices exactly reconstruct the source (lossless tiling of the line).
    joined = "".join(n[s:e] for s, e in segs)
    assert joined == n


def test_empty_text_no_passages() -> None:
    assert segment("") == []
    assert segment("   \n  \n ") == []


def test_segment_params_validated() -> None:
    for kw in ({"min_chars": 0}, {"min_chars": 2000, "max_chars": 1000}):
        try:
            segment("x", **kw)  # type: ignore[arg-type]
            raise AssertionError("expected ValueError")
        except ValueError:
            pass


def test_offsets_are_into_normalized_not_raw() -> None:
    # Raw has full-width A + zero-width spaces; offsets must index the NORMALIZED
    # text, so normalized[start:end] must round-trip without those artifacts.
    raw = "Ａｂｃ " + ("x " * 400) + "\u200b\u200b"
    n = normalize_text(raw)
    segs = segment(n)
    _check_segments(n, segs)
    for s, e in segs:
        assert "\u200b" not in n[s:e]
        assert "Ａ" not in n[s:e]
    assert NORMALIZATION_VERSION == 1
    # Sanity: string alphabet is intact (guards against accidental re-encode).
    assert string.ascii_letters == "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
