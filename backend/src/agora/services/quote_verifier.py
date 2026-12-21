"""§13.1 Quote verification — pure layer (no I/O).

A citation quote is verified against the FULL stored passage text:

- ``exact_match``: the quote is an exact substring of the stored passage.
- ``normalized_match``: no exact match, but a match under the versioned
  quote-comparison normalization (Unicode normalization, consistent
  quote/dash forms, whitespace folding, case folding). Offsets are
  reported through a character-position map from the normalized string
  back to the original stored text — a failed offset mapping yields
  ``offsets=None`` (the UI then shows the verified normalized quote
  separately; it never highlights guessed offsets).
- ``not_found``: neither matched.
- ``no_quote``: the citation carries no quote.

Exact and normalized matches are distinct (§13.1: "Exact and normalized
matches are visibly distinct"). Neither is proof of entailment or truth,
and the original webpage may differ from the normalized stored text —
the mode is what the UI reports as verified.
"""

from __future__ import annotations

import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import Passage

QUOTE_COMPARISON_VERSION = 2

# Fetched HTML leaves footnote/citation artifacts glued to words, e.g.
# "Paris[b] is the capital…" or "word[1]". A model quoting the sentence
# cleanly ("Paris is the capital…") must still verify — strip bracketed
# artifacts that directly follow a non-whitespace character (v2). The
# offset map then cannot reconstruct the normalized string and safely
# returns None (offsets unknown, match still stands — §13.1).
_FOOTNOTE_ARTIFACT = re.compile(r"(?<=\S)\[[^\]\n]{0,32}\]")


def _strip_footnote_artifacts(text: str) -> str:
    return _FOOTNOTE_ARTIFACT.sub("", text)


# Characters folded to a canonical ASCII form under quote comparison.
_QUOTE_FOLDS: dict[str, str] = {
    "\u2018": "'",  # '
    "\u2019": "'",  # '
    "\u201b": "'",  # ‛
    "\u201c": '"',  # "
    "\u201d": '"',  # "
    "\u201e": '"',  # „
    "\u2013": "-",  # –
    "\u2014": "-",  # —
    "\u2026": "...",  # …
    "\u00a0": " ",  # NBSP
}


def quote_comparison_normalize(text: str, *, version: int = QUOTE_COMPARISON_VERSION) -> str:
    """Versioned conservative comparison normalization (§13.1).

    NFKC -> quote/dash fold -> footnote-artifact strip (v2) -> whitespace
    folding (every run of whitespace to a single space, newlines included)
    -> lowercasing. A quote split across a line break still matches, and
    a fetched passage's ``Paris[b]`` artifact does not break a clean quote.
    """
    if version != QUOTE_COMPARISON_VERSION:
        raise ValueError(f"unknown quote comparison version: {version}")
    out = unicodedata.normalize("NFKC", text or "")
    out = "".join(_QUOTE_FOLDS.get(ch, ch) for ch in out)
    out = _strip_footnote_artifacts(out)
    out = " ".join(out.split())
    return out.lower()


def _offset_map(normalized: str, original: str, *, version: int) -> list[int] | None:
    """Position map: index in ``normalized`` -> index in ``original``.

    Mirrors ``" ".join(s.split())`` exactly: word runs of non-whitespace
    characters (each mapped to its original index) with ONE inserted space
    between runs (mapped to the start of the following run). If the
    rebuilt string differs from the precomputed ``normalized`` — which can
    happen for characters whose NFKC is context-dependent — returns None:
    no offsets, never guessed highlights (§13.1).
    """
    if version != QUOTE_COMPARISON_VERSION:
        raise ValueError(f"unknown quote comparison version: {version}")
    words: list[list[tuple[str, int]]] = []
    cur: list[tuple[str, int]] = []
    for i, ch in enumerate(original or ""):
        nfkc_ch = unicodedata.normalize("NFKC", ch)
        rep = "".join(_QUOTE_FOLDS.get(c, c) for c in nfkc_ch)
        if rep == "" or rep.isspace():
            if cur:
                words.append(cur)
                cur = []
            continue
        for c in rep:
            cur.append((c.lower(), i))
    if cur:
        words.append(cur)
    tokens: list[str] = []
    token_map: list[int] = []
    for wi, word in enumerate(words):
        if wi:
            tokens.append(" ")
            token_map.append(word[0][1])
        for c, idx in word:
            tokens.append(c)
            token_map.append(idx)
    if "".join(tokens) != normalized:
        return None
    return token_map


class QuoteVerification:
    """Result of verifying one quote against one passage text."""

    __slots__ = ("mode", "offsets", "version", "normalized_quote")

    def __init__(
        self,
        *,
        mode: str,
        offsets: tuple[int, int] | None,
        version: int,
        normalized_quote: str | None,
    ) -> None:
        self.mode = mode
        self.offsets = offsets
        self.version = version
        self.normalized_quote = normalized_quote

    @property
    def verified(self) -> bool:
        return self.mode in ("exact_match", "normalized_match")

    def to_json(self) -> dict[str, object]:
        return {
            "mode": self.mode,
            "verified": self.verified,
            "version": self.version,
            "offsets": list(self.offsets) if self.offsets is not None else None,
            "normalized_quote": self.normalized_quote,
        }


def verify_quote(
    quote: str | None,
    passage_text: str,
    *,
    version: int = QUOTE_COMPARISON_VERSION,
) -> QuoteVerification:
    """Verify ``quote`` against the full stored ``passage_text`` (§13.1).

    Exact substring first; then normalized comparison with an offset map
    back to the original text. Never raises for content — only for an
    unknown version.
    """
    if quote is None or quote == "":
        return QuoteVerification(mode="no_quote", offsets=None, version=version, normalized_quote=None)
    passage_text = passage_text or ""
    if quote in passage_text:
        start = passage_text.index(quote)
        return QuoteVerification(
            mode="exact_match",
            offsets=(start, start + len(quote)),
            version=version,
            normalized_quote=None,
        )
    norm_quote = quote_comparison_normalize(quote, version=version)
    norm_passage = quote_comparison_normalize(passage_text, version=version)
    pos = norm_passage.find(norm_quote)
    if pos < 0:
        return QuoteVerification(
            mode="not_found",
            offsets=None,
            version=version,
            normalized_quote=norm_quote,
        )
    end = pos + len(norm_quote)
    offsets: tuple[int, int] | None = None
    mapping = _offset_map(norm_passage, passage_text, version=version)
    if mapping and 0 <= pos < len(mapping) and end - 1 < len(mapping):
        start = mapping[pos]
        last = mapping[end - 1]
        if start <= last and last - start < len(passage_text):
            offsets = (start, min(last + 1, len(passage_text)))
    return QuoteVerification(
        mode="normalized_match",
        offsets=offsets,
        version=version,
        normalized_quote=norm_quote,
    )


async def passage_exists(session: AsyncSession, passage_id: str) -> bool:
    """Whether a passage row exists for ``passage_id`` (T-SDX-50 / ADR-SDX-014).

    A model can cite a passage id it was never given (hallucination). The
    applier guards with this before :func:`verify_quote_for_passage` so a
    missing passage DEGRADES the citation (the post stays visible and the
    link contributes no support — §13.1) instead of raising
    ``NoResultFound`` out of the durable DBOS step and killing the
    activation.
    """
    row = (await session.execute(select(Passage.id).where(Passage.id == str(passage_id)))).scalars().first()
    return row is not None


async def verify_quote_for_passage(
    session: AsyncSession, passage_id: str, quote: str | None
) -> QuoteVerification:
    """Verify a citation quote against the FULL stored passage (§13.1).

    The passage text is the normalized corpus row. A missing passage is an
    integrity failure (a citation must reference an existing passage) —
    raise so the caller's transaction fails loud rather than silently
    recording an unverifiable citation. Callers that may receive a
    model-fabricated id (agent action paths) MUST guard with
    :func:`passage_exists` first (T-SDX-50 / ADR-SDX-014) and degrade to
    a visible, support-less post instead of letting the step die.
    """
    passage = (await session.execute(select(Passage).where(Passage.id == passage_id))).scalar_one()
    return verify_quote(quote, passage.text)
