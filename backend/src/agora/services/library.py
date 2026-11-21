"""T5.4 / §12.5 — library tools: access-filtered FTS + bounded reads.

Spec anchors:
* §12.1: `library_search` (bounded query, limit 1–20, access-filtered
  PostgreSQL FTS) and `read_passages` (1–10 passage IDs, access-filtered
  full passages). Authorization itself is composed in T5.5; this service
  is the ACCESS-FILTERED half: every result row requires an applicable
  grant, and a direct ID read rechecks access (§6.6: knowing an ID does
  not authorize).
* §12.5: `websearch_to_tsquery` + `ts_rank_cd`, deterministic tie-breaks,
  and the visibility filter applied BEFORE ranking (a match in an
  invisible passage must not change an agent's result set at all);
  cache keys carry the isolation generation (agent/run/phase/activation)
  so cache reuse cannot cross isolation boundaries (§10.3).
* T-CTX-2: IDs, caches, and library search cannot bypass independent
  isolation — the INDEPENDENT principal is restricted to its own
  discoveries + explicitly shared operator evidence BEFORE the query
  runs (see `library_search`).

This module never returns hidden content: a denied/unknown passage ID
yields the unified `not_found` for the whole call (the caller cannot tell
which ID was the problem, §8.4), and search results contain only rows the
principal holds a grant for.
"""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import Activation, Passage, Source, SourceAccessGrant, SourceVersion
from agora.services import visibility
from agora.services.visibility import Principal

#: §12.1: library_search limit 1–20.
LIBRARY_MIN_LIMIT = 1
LIBRARY_MAX_LIMIT = 20
#: §12.1: read_passages takes 1–10 passage IDs.
READ_MIN_IDS = 1
READ_MAX_IDS = 10

#: §12.1 library_search query bound (chars, after strip).
MAX_LIBRARY_QUERY_CHARS = 200


def _clamp_limit(limit: int) -> int:
    return max(LIBRARY_MIN_LIMIT, min(LIBRARY_MAX_LIMIT, int(limit)))


def _principal_visible_version_ids(principal: Principal) -> Select[Any]:
    """Subquery of the source-version IDs visible to this principal — the
    visibility filter applied BEFORE ranking (§12.5/§10.3).

    * Operators: the room's evidence pool (sources fetched by this room's
      activations or granted into this room) — never the global physical
      set (§6.6: global logical access is not).
    * INDEPENDENT agents: the independent set (§6.6/T-CTX-2) — own
      discoveries + explicitly shared operator evidence. An own discovery
      has NO grant row yet (grants appear at publication), so this is the
      independent set itself, not grant∩independent.
    * Agents in publication phases: the applicable-grant set.
    """
    if principal.is_operator:
        if principal.room_id is None:
            return select(SourceVersion.id).where(SourceVersion.id.is_(None))
        fetched = (
            select(SourceVersion.id)
            .where(SourceVersion.fetching_activation_id.is_not(None))
            .where(
                SourceVersion.fetching_activation_id.in_(
                    select(Activation.id).where(Activation.room_id == principal.room_id)
                )
            )
        )
        granted = select(SourceAccessGrant.source_version_id).where(
            SourceAccessGrant.room_id == principal.room_id
        )
        return select(SourceVersion.id).where(SourceVersion.id.in_(fetched) | SourceVersion.id.in_(granted))
    if principal.phase == visibility.PHASE_INDEPENDENT:
        return visibility.independent_version_ids_subquery(principal)
    return visibility._grant_join_query(principal).with_only_columns(SourceVersion.id)


async def library_search(
    session: AsyncSession,
    principal: Principal,
    query: str,
    *,
    limit: int = LIBRARY_MAX_LIMIT,
) -> list[dict[str, object]]:
    """Access-filtered, ranked full-text search over visible passages.

    Visibility is applied BEFORE ranking: the tsquery only ever runs
    against the principal's grant-filtered row set (INDEPENDENT: the
    independent set), so a term unique to a peer's passage returns
    nothing — not a lower-ranked, not a truncated, not a shadowed row.
    Ranking is `ts_rank_cd` DESC with a deterministic tie-break (passage
    ID) so identical scores never produce order-dependent output.
    """
    q_text = (query or "").strip()
    if not q_text:
        return []
    if len(q_text) > MAX_LIBRARY_QUERY_CHARS:
        return []
    n = _clamp_limit(limit)

    tsq = func.websearch_to_tsquery("english", q_text)
    rank = func.ts_rank_cd(Passage.tsv, tsq).label("rank")
    q = select(Passage.id, Passage.source_version_id, Passage.ordinal, Passage.text, rank)
    q = q.where(Passage.tsv.op("@@")(tsq))
    vis = _principal_visible_version_ids(principal)
    if vis is not None:
        q = q.where(Passage.source_version_id.in_(vis))
    q = q.order_by(rank.desc(), Passage.id).limit(n)
    rows = (await session.execute(q)).all()
    return [
        {
            "passage_id": r.id,
            "source_version_id": r.source_version_id,
            "ordinal": r.ordinal,
            "text": r.text,
            "rank": float(r.rank),
        }
        for r in rows
    ]


async def read_passages(
    session: AsyncSession, principal: Principal, passage_ids: list[str]
) -> list[dict[str, object]]:
    """Read 1–10 full passages by ID, in caller order.

    The 1–10 bound applies to the RAW input (before de-dup): a caller cannot
    probe with 11 IDs. Every ID is then rechecked against the principal's
    access (§6.6); if ANY ID is unknown or unreadable the whole call raises
    the unified `not_found` — no per-ID disclosure of which one failed
    (§8.4).
    """
    raw = list(passage_ids or [])
    if not (READ_MIN_IDS <= len(raw) <= READ_MAX_IDS):
        raise DomainError(
            ErrorCode.validation_error,
            f"read_passages takes {READ_MIN_IDS}–{READ_MAX_IDS} passage ids",
        )
    ids = list(dict.fromkeys(raw))
    for pid in ids:
        await visibility.assert_passage_readable(session, pid, principal)
    rows = (
        await session.execute(
            select(
                Passage.id,
                Passage.source_version_id,
                Passage.ordinal,
                Passage.char_start,
                Passage.char_end,
                Passage.text,
                SourceVersion.source_id,
                Source.canonical_url,
                Source.display_title,
            )
            .join(SourceVersion, Passage.source_version_id == SourceVersion.id)
            .join(Source, SourceVersion.source_id == Source.id)
            .where(Passage.id.in_(ids))
        )
    ).all()
    by_id = {r.id: r for r in rows}
    return [
        {
            "passage_id": pid,
            "source_version_id": by_id[pid].source_version_id,
            "source_id": by_id[pid].source_id,
            "canonical_url": by_id[pid].canonical_url,
            "display_title": by_id[pid].display_title,
            "ordinal": by_id[pid].ordinal,
            "char_start": by_id[pid].char_start,
            "char_end": by_id[pid].char_end,
            "text": by_id[pid].text,
        }
        for pid in ids
    ]


def library_cache_key(principal: Principal, query: str, limit: int) -> str:
    """§12.5/§10.3: the library-search cache key carries the isolation
    generation (role/agent/run/phase/activation) plus the exact query and
    clamped limit. Two principals that differ in ANY isolation dimension
    never share a key, so a cached result can never leak across agent,
    run, phase, or activation boundaries; a grant change in a new phase
    misses every old entry by construction."""
    canon = "|".join(
        [
            principal.role,
            principal.agent_id or "-",
            principal.run_id or "-",
            principal.phase or "-",
            principal.activation_id or "-",
            (query or "").strip().lower()[:MAX_LIBRARY_QUERY_CHARS],
            str(_clamp_limit(limit)),
        ]
    )
    return "lib|" + hashlib.sha256(canon.encode("utf-8")).hexdigest()
