"""T5.2 / §12.4 — evidence service: fetch result -> normalized version ->
passages -> transactional visibility grant.

The database half of the evidence pipeline (the pure half lives in
`tools/extract.py`). Given a `FetchResult` from the hardened transport it:

1. maps non-OK transport outcomes to the typed visible outcomes of §12.4 —
   fetch errors, unsupported types, and oversized responses never produce a
   version row, they produce a typed outcome;
2. extracts (trafilatura: comments out, tables in, precision), normalizes
   (versioned NFKC pipeline), and hashes the FINAL normalized text;
3. deduplicates on `(source, normalized_hash, normalization_version)` —
   a version is reused only when source, hash, and normalization version
   all match (§12.4);
4. segments ~800–1,200 chars and stores passages whose `(char_start,
   char_end)` are offsets into the normalized text (offset identity:
   `normalized_text[start:end] == passage.text`);
5. grants visibility IN THE CALLER'S TRANSACTION via `make_grant` — the
   grant exists iff the effect commits.

The service never commits: it participates in the caller's session/transaction
(the mutation service or activation worker owns the commit), which is what
makes the grant transactional.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.db.models import Passage, Source, SourceVersion
from agora.services.visibility import make_grant
from agora.tools.extract import (
    NORMALIZATION_VERSION,
    Extraction,
    hash_normalized,
    normalize_text,
    segment,
)
from agora.tools.pdf_extract import PdfFailure
from agora.tools.transport import PDF_CONTENT_TYPE, FetchOutcome, FetchResult


@dataclass(frozen=True)
class EvidenceResult:
    outcome: str
    code: str = ""
    detail: str = ""
    source_id: str | None = None
    source_version_id: str | None = None
    grant_id: str | None = None
    passage_count: int = 0
    normalized_length: int = 0

    @property
    def reused(self) -> bool:
        return self.outcome == "duplicate"


# Transport outcome -> §12.4 visible outcome.
_FAILED_OUTCOMES = {
    FetchOutcome.DENIED: "fetch_failed",
    FetchOutcome.TIMEOUT: "fetch_failed",
    FetchOutcome.HTTP_ERROR: "fetch_failed",
    FetchOutcome.TLS_ERROR: "fetch_failed",
    FetchOutcome.TRANSFER_ERROR: "fetch_failed",
    FetchOutcome.UNSUPPORTED_CONTENT_TYPE: "unsupported",
    FetchOutcome.PAYLOAD_TOO_LARGE: "oversize",
}


def _decode(body: bytes) -> str:
    return body.decode("utf-8", errors="replace")


async def record_fetch_result(
    session: AsyncSession,
    *,
    fetch: FetchResult,
    canonical_url: str,
    room_id: str,
    granted_by: str,
    run_id: str | None = None,
    owner_agent_id: str | None = None,
    scope: str = "room",
    fetching_activation_id: str | None = None,
    pdf_max_pages: int = 200,
) -> EvidenceResult:
    """Persist one fetch result as a (possibly reused) source version.

    Runs entirely inside `session`'s open transaction — the caller commits
    (mutation service / worker) or rolls back, and the version, passages, and
    grant all stand or fall together.
    """
    if not fetch.ok:
        return EvidenceResult(
            outcome=_FAILED_OUTCOMES[fetch.outcome],
            code=fetch.code or fetch.outcome.value,
            detail=fetch.detail,
        )
    is_pdf = fetch.content_type == PDF_CONTENT_TYPE
    # ADR-0040 (P9.5): the rendering class is visible in the source read. A
    # browser-produced body is recorded as fetch_type="browser" (never
    # masquerading as a plain HTTP fetch); a raw fetch is "http" or "pdf".
    fetch_type = "browser" if fetch.browser else ("pdf" if is_pdf else "http")
    if is_pdf:
        from agora.tools.pdf_extract import extract_pdf_text  # local: pypdf import

        pdf = extract_pdf_text(fetch.body, max_pages=pdf_max_pages)
        if isinstance(pdf, PdfFailure):
            # §12.3(13)/(14): unparseable / encrypted / empty-body PDFs are a
            # TYPED refusal — never a crash, never a silent text index.
            src = await _source_row(session, canonical_url, fetch, title=None)
            return EvidenceResult(
                outcome="pdf_error",
                code=pdf.kind,
                detail=pdf.detail,
                source_id=src.id,
            )
        extraction: Extraction = pdf
    else:
        from agora.tools.extract import extract_document  # local: trafilatura import

        html = extract_document(_decode(fetch.body))
        if html is None:
            src = await _source_row(session, canonical_url, fetch, title=None)
            return EvidenceResult(outcome="empty", source_id=src.id)
        extraction = html
    if not extraction.text.strip():
        # No extractable content (HTML with no body, or a text-less PDF):
        # the honest `empty` outcome, never a zero-length version.
        src = await _source_row(session, canonical_url, fetch, title=None)
        return EvidenceResult(outcome="empty", source_id=src.id)

    normalized = normalize_text(extraction.text)
    if not normalized:
        return EvidenceResult(outcome="empty")
    h = hash_normalized(normalized)
    src = await _source_row(session, canonical_url, fetch, title=extraction.title)

    existing = (
        await session.execute(
            select(SourceVersion.id).where(
                SourceVersion.source_id == src.id,
                SourceVersion.normalized_hash == h,
                SourceVersion.normalization_version == NORMALIZATION_VERSION,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        # §12.4: reuse only when source, hash, AND normalization version
        # match — the unique constraint is the same triple.
        grant = await make_grant(
            session,
            source_version_id=existing,
            room_id=room_id,
            granted_by=granted_by,
            scope=scope,
            run_id=run_id,
            owner_agent_id=owner_agent_id,
        )
        return EvidenceResult(
            outcome="duplicate",
            source_id=src.id,
            source_version_id=existing,
            grant_id=grant.id,
            normalized_length=len(normalized),
        )

    sv = SourceVersion(
        source_id=src.id,
        fetch_status="ok",
        fetch_type=fetch_type,
        normalized_hash=h,
        normalization_version=NORMALIZATION_VERSION,
        extracted_text=normalized,
        # A PDF body is binary: its honest "original length" is the byte
        # length (decoding it to text would count garbage). HTML keeps the
        # decoded character length (T5.2 semantics).
        original_length=len(fetch.body) if is_pdf else len(_decode(fetch.body)),
        normalized_length=len(normalized),
        raw_body_hash=hashlib.sha256(fetch.body).hexdigest(),
        fetching_activation_id=fetching_activation_id,
    )
    session.add(sv)
    await session.flush()

    offsets = segment(normalized)
    for ordinal, (start, end) in enumerate(offsets):
        session.add(
            Passage(
                source_version_id=sv.id,
                ordinal=ordinal,
                char_start=start,
                char_end=end,
                text=normalized[start:end],
                tsv="",  # computed server-side below (english config)
            )
        )
    await session.flush()
    # english full-text config, server-side — a client-side cast would use
    # the simple config (T-visibility pattern).
    from sqlalchemy import text as sa_text

    await session.execute(
        sa_text("UPDATE passages SET tsv = to_tsvector('english', text) WHERE source_version_id = :id"),
        {"id": sv.id},
    )

    grant = await make_grant(
        session,
        source_version_id=sv.id,
        room_id=room_id,
        granted_by=granted_by,
        scope=scope,
        run_id=run_id,
        owner_agent_id=owner_agent_id,
    )
    return EvidenceResult(
        outcome="ok",
        source_id=src.id,
        source_version_id=sv.id,
        grant_id=grant.id,
        passage_count=len(offsets),
        normalized_length=len(normalized),
    )


async def _source_row(
    session: AsyncSession,
    canonical_url: str,
    fetch: FetchResult,
    *,
    title: str | None,
) -> Source:
    """Fetch-or-create the Source row for the canonical (requested) URL."""
    src = (
        await session.execute(select(Source).where(Source.canonical_url == canonical_url))
    ).scalar_one_or_none()
    if src is not None:
        if title is not None and not src.display_title:
            src.display_title = title
        return src
    parsed = urlparse(canonical_url)
    src = Source(
        canonical_url=canonical_url,
        domain=parsed.netloc or parsed.path.split("/", 1)[0] or "?",
        display_title=(title or "")[:512] or None,
        display_meta={
            "final_url": fetch.final_url or None,
            "content_type": fetch.content_type or None,
            "hops": fetch.hops,
        },
    )
    session.add(src)
    await session.flush()
    return src
