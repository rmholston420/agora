"""Claim ledger + passage/source reads (spec §16.2, T5.6).

Operator reads: the claim ledger for a room, one claim's full detail
(versions / evidence / objections / assessments), a single passage with
neighbors + provenance, and a source's versions. These are the read side of
the citation ledger — the verification rows written by the controller
(T5.6) are surfaced here so the UI can render verified/unverified badges.

Visibility: the operator principal sees everything (the agent-side
visibility path — independent-phase isolation, grant joins — is P6/T6.1).
Missing rows are 404.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.api import common
from agora.db.models import (
    Assessment,
    Claim,
    ClaimVersion,
    EvidenceLink,
    Objection,
    Passage,
    PostCitation,
    Source,
    SourceVersion,
)
from agora.db.session import session_scope
from agora.services.visibility import Principal, assert_claim_readable, assert_passage_readable

router = APIRouter(tags=["claims"])


def _operator(request: Request) -> Principal:
    # Operator principal: no room/agent scoping — operators inspect all drafts
    # at any time (§13, §15). The auth+CSRF middleware already authenticated.
    return Principal(role="operator")


@router.get("/api/rooms/{room_id}/claims")
async def list_claims(room_id: str, request: Request, cursor: str | None = None, limit: int = 50) -> Any:
    """The room's claim ledger (§16.2): one row per claim with its current
    version's status. Cursor = the claim id AFTER which to resume; omit for
    the first page. Defaults 50, max 500."""
    if limit < 1:
        raise common.validation_http("limit must be >= 1")
    limit = min(limit, 500)
    async with session_scope(request.app.state.session_factory) as session:
        from agora.db.models import Room

        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if room is None:
            raise common.not_found_http("room")
        q = select(Claim).where(Claim.room_id == room_id).order_by(Claim.created_at, Claim.id)
        if cursor:
            anchor = (await session.execute(select(Claim).where(Claim.id == cursor))).scalars().first()
            if anchor is not None:
                q = q.where(
                    (Claim.created_at > anchor.created_at)
                    | ((Claim.created_at == anchor.created_at) & (Claim.id > anchor.id))
                )
        claims = (await session.execute(q.limit(limit + 1))).scalars().all()
        page = claims[:limit]
        out: list[dict[str, Any]] = []
        for c in page:
            ver = (
                (
                    await session.execute(
                        select(ClaimVersion).where(
                            ClaimVersion.claim_id == c.id, ClaimVersion.version == c.current_version
                        )
                    )
                )
                .scalars()
                .first()
            )
            out.append(
                {
                    "id": c.id,
                    "room_id": c.room_id,
                    "author": c.author,
                    "current_version": c.current_version,
                    "withdrawn": c.withdrawn,
                    "status": ver.computed_status.value if ver is not None else None,
                    "statement": ver.statement[:512] if ver is not None else None,
                    "created_at": c.created_at,
                }
            )
        return {
            "room_id": room_id,
            "items": out,
            "next_cursor": out[-1]["id"] if out else None,
            "has_more": len(claims) > limit,
        }


@router.get("/api/claims/{claim_id}")
async def get_claim(claim_id: str, request: Request) -> Any:
    """One claim's full detail (§16.2): all versions, evidence links (with
    verification), objections, and assessments. Missing or cross-room claims
    are a stable 404 (no existence leak for agents — operators read all)."""
    principal = _operator(request)
    async with session_scope(request.app.state.session_factory) as session:
        claim = await assert_claim_readable(session, claim_id, principal)
        versions = (
            (
                await session.execute(
                    select(ClaimVersion)
                    .where(ClaimVersion.claim_id == claim.id)
                    .order_by(ClaimVersion.created_at)
                )
            )
            .scalars()
            .all()
        )
        links = (
            (await session.execute(select(EvidenceLink).where(EvidenceLink.claim_id == claim.id)))
            .scalars()
            .all()
        )
        objections = (
            (
                await session.execute(
                    select(Objection)
                    .where(Objection.target_claim_id == claim.id)
                    .order_by(Objection.created_at)
                )
            )
            .scalars()
            .all()
        )
        assessments = (
            (
                await session.execute(
                    select(Assessment)
                    .where(Assessment.target_type == "claim", Assessment.target_id == claim.id)
                    .order_by(Assessment.created_at)
                )
            )
            .scalars()
            .all()
        )
        return {
            "id": claim.id,
            "room_id": claim.room_id,
            "run_id": claim.run_id,
            "author": claim.author,
            "current_version": claim.current_version,
            "withdrawn": claim.withdrawn,
            "created_at": claim.created_at,
            "versions": [
                {
                    "id": v.id,
                    "version": v.version,
                    "statement": v.statement,
                    "scope": v.scope,
                    "confidence": v.confidence.value,
                    "rationale": v.rationale,
                    "status": v.computed_status.value,
                    "visibility": v.visibility.value,
                    "created_at": v.created_at,
                }
                for v in versions
            ],
            "evidence": [
                {
                    "id": link.id,
                    "claim_version": link.claim_version,
                    "passage_id": link.passage_id,
                    "relation": link.relation.value,
                    "quote": link.quote,
                    "verification": link.verification,
                    "added_by": link.added_by,
                    "created_at": link.created_at,
                }
                for link in links
            ],
            "objections": [
                {
                    "id": o.id,
                    "target_claim_version_id": o.target_claim_version_id,
                    "author": o.author,
                    "typed_issue": o.typed_issue,
                    "rationale": o.rationale,
                    "requested_resolution": o.requested_resolution,
                    "disposition": o.disposition.value,
                    "created_at": o.created_at,
                }
                for o in objections
            ],
            "assessments": [
                {
                    "id": a.id,
                    "target_version": a.target_version,
                    "reviewer": a.reviewer,
                    "verdict": a.verdict,
                    "rationale": a.rationale,
                    "created_at": a.created_at,
                }
                for a in assessments
            ],
        }


@router.get("/api/passages/{passage_id}")
async def get_passage(passage_id: str, request: Request) -> Any:
    """One passage: text + char offsets + provenance (source URL/title) +
    neighbors (prev/next ordinal in the same source version) + the citations
    that reference it. Denied/missing passages are a stable 404 (§6.6:
    knowing an ID does not authorize access)."""
    principal = _operator(request)
    async with session_scope(request.app.state.session_factory) as session:
        passage = await assert_passage_readable(session, passage_id, principal)
        sv = (
            (
                await session.execute(
                    select(SourceVersion).where(SourceVersion.id == passage.source_version_id)
                )
            )
            .scalars()
            .first()
        )
        assert sv is not None  # the passage's source version always exists (FK)
        prev = (
            (
                await session.execute(
                    select(Passage)
                    .where(
                        Passage.source_version_id == sv.id,
                        Passage.ordinal == passage.ordinal - 1,
                    )
                )
            )
            .scalars()
            .first()
        )
        nxt = (
            (
                await session.execute(
                    select(Passage)
                    .where(Passage.source_version_id == sv.id, Passage.ordinal == passage.ordinal + 1)
                )
            )
            .scalars()
            .first()
        )
        src = (
            (await session.execute(select(Source).where(Source.id == sv.source_id))).scalars().first()
        )
        cits = (
            (
                await session.execute(select(PostCitation).where(PostCitation.passage_id == passage.id))
            )
            .scalars()
            .all()
        )
        return {
            "id": passage.id,
            "source_version_id": passage.source_version_id,
            "ordinal": passage.ordinal,
            "text": passage.text,
            "char_start": passage.char_start,
            "char_end": passage.char_end,
            "prev_id": prev.id if prev is not None else None,
            "next_id": nxt.id if nxt is not None else None,
            "provenance": {
                "source_id": sv.source_id,
                "url": src.canonical_url if src is not None else None,
                "title": src.display_title if src is not None else None,
                "fetched_at": sv.fetched_at,
                "fetch_status": sv.fetch_status,
            },
            "citations": [
                {
                    "id": c.id,
                    "post_id": c.post_id,
                    "quote": c.quote,
                    "verification_mode": c.verification_mode,
                    "verification_version": c.verification_version,
                    "match_offsets": c.match_offsets,
                }
                for c in cits
            ],
        }


@router.get("/api/sources/{source_id}")
async def get_source(source_id: str, request: Request) -> Any:
    """A source's identity + all its versions (§16.2). Missing/unknown
    sources are a stable 404."""
    async with session_scope(request.app.state.session_factory) as session:
        src = (await session.execute(select(Source).where(Source.id == source_id))).scalars().first()
        if src is None:
            raise common.not_found_http("source")
        # Operator visibility: a source with no grant to any room is still
        # inspectable by the operator (§6.6). (Agent-side grant filtering is P6.)
        versions = (
            (
                await session.execute(
                    select(SourceVersion)
                    .where(SourceVersion.source_id == source_id)
                    .order_by(SourceVersion.fetched_at)
                )
            )
            .scalars()
            .all()
        )
        return {
            "id": src.id,
            "canonical_url": src.canonical_url,
            "domain": src.domain,
            "display_title": src.display_title,
            "display_meta": src.display_meta,
            "created_at": src.created_at,
            "versions": [
                {
                    "id": v.id,
                    "fetched_at": v.fetched_at,
                    "fetch_status": v.fetch_status,
                    "fetch_type": v.fetch_type,
                    "normalization_version": v.normalization_version,
                    "original_length": v.original_length,
                    "normalized_length": v.normalized_length,
                    "raw_body_hash": v.raw_body_hash,
                }
                for v in versions
            ],
        }


async def _passage_version_id(session: AsyncSession, passage_id: str) -> str | None:
    """The source_version_id a passage belongs to (operators read all)."""
    return (
        await session.execute(select(Passage.source_version_id).where(Passage.id == passage_id))
    ).scalars().first()
