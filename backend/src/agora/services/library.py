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
from typing import TYPE_CHECKING, Any

from sqlalchemy import Select, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import DomainError, ErrorCode
from agora.db.models import Activation, Passage, Source, SourceAccessGrant, SourceVersion
from agora.services import visibility
from agora.services.visibility import Principal

if TYPE_CHECKING:
    from agora.llm.embedder import Embedder, EmbedderResult

#: §12.1: library_search limit 1–20.
LIBRARY_MIN_LIMIT = 1
LIBRARY_MAX_LIMIT = 20
#: §12.1: read_passages takes 1–10 passage IDs.
READ_MIN_IDS = 1
READ_MAX_IDS = 10

#: §12.1 library_search query bound (chars, after strip).
MAX_LIBRARY_QUERY_CHARS = 200

#: P9.1 / ADR-0036: RRF constant (the standard reciprocal-rank-fusion k) and
#: the per-leg candidate pool fed into the fusion. The pool is bounded so a
#: large library never makes the fusion O(corpus); both legs apply the same
#: visibility filter, so the pool never contains invisible passages.
RRF_K = 60
HYBRID_LEG_POOL = 100
#: Effective search modes (ADR-0036 §3).
MODE_FTS = "fts"
MODE_HYBRID = "hybrid"
MODE_VECTOR = "vector"
MODE_FTS_FALLBACK = "fts_fallback"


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


async def _fts_leg(
    session: AsyncSession, principal: Principal, q_text: str, limit: int
) -> list[dict[str, object]]:
    """The T5.4 full-text leg, unchanged: tsquery match, ts_rank_cd DESC,
    visibility BEFORE ranking, deterministic tie-break (passage ID)."""
    tsq = func.websearch_to_tsquery("english", q_text)
    rank = func.ts_rank_cd(Passage.tsv, tsq).label("rank")
    q = select(Passage.id, Passage.source_version_id, Passage.ordinal, Passage.text, rank)
    q = q.where(Passage.tsv.op("@@")(tsq))
    q = q.where(Passage.source_version_id.in_(_principal_visible_version_ids(principal)))
    q = q.order_by(rank.desc(), Passage.id).limit(limit)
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


async def _vector_leg(
    session: AsyncSession,
    principal: Principal,
    q_text: str,
    embedder: Embedder,
    limit: int,
) -> tuple[list[dict[str, object]] | None, EmbedderResult | None]:
    """The P9.1 vector leg (ADR-0036 §3). Returns (hits, embed_result);
    hits is None when the leg could not run (embed failed or the visible
    set has no vectors) — the caller degrades to FTS.

    Visibility is applied with the SAME `_principal_visible_version_ids`
    subquery the FTS leg uses (§10.3): the vector leg cannot rank what the
    FTS leg cannot see. Distance is pgvector's `<=>` (cosine) via a CAST
    bind; the tie-break is passage ID (deterministic).
    """
    res = await embedder.embed([q_text])
    if res.outcome != "ok" or not res.vectors or res.dim is None:
        return None, res
    # Build a real Core select that COMPOSES the SAME visibility subquery the
    # FTS leg uses via `.in_(...)` (§10.3: one code path, no drift). The cosine
    # distance is a raw `text()` fragment (pgvector `<=>`); the tie-break is
    # passage ID (deterministic). Embedding is accessed via raw SQL because the
    # vector column is intentionally NOT in the ORM model (ADR-0036 §4).
    dist = text("passages.embedding <=> CAST(:qv AS vector)")
    q = (
        select(Passage.id, Passage.source_version_id, Passage.ordinal, Passage.text)
        .where(text("passages.embedding IS NOT NULL"))
        .where(Passage.source_version_id.in_(_principal_visible_version_ids(principal)))
        .order_by(dist, Passage.id)
        .limit(limit)
    )
    rows = (await session.execute(q, {"qv": _vec_literal(res.vectors[0])})).all()
    return (
        [
            {
                "passage_id": r.id,
                "source_version_id": r.source_version_id,
                "ordinal": r.ordinal,
                "text": r.text,
            }
            for r in rows
        ],
        res,
    )


def _vec_literal(v: list[float]) -> str:
    """Render a vector as a pgvector literal ('[a,b,c]') — numbers only,
    never operator-controlled text (the embedder output is floats)."""
    return "[" + ",".join(repr(float(x)) for x in v) + "]"


def _fuse_rrf(*legs: list[dict[str, object]]) -> list[dict[str, object]]:
    """Reciprocal Rank Fusion (ADR-0036 §3): score = Σ 1/(k + rank) over the
    legs in which each passage appears (1-based rank). Deterministic
    tie-break on passage ID. Empty legs contribute nothing."""
    scores: dict[str, float] = {}
    rows_by_id: dict[str, dict[str, object]] = {}
    for leg in legs:
        for rank, hit in enumerate(leg, start=1):
            pid = str(hit["passage_id"])
            scores[pid] = scores.get(pid, 0.0) + 1.0 / (RRF_K + rank)
            rows_by_id.setdefault(pid, hit)
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{**rows_by_id[pid], "rank": score, "rrf_score": score} for pid, score in ordered]


async def library_search(
    session: AsyncSession,
    principal: Principal,
    query: str,
    *,
    limit: int = LIBRARY_MAX_LIMIT,
    mode: str = MODE_FTS,
    embedder: Embedder | None = None,
) -> list[dict[str, object]]:
    """Access-filtered library search.

    `mode` (ADR-0036 §3, chosen by operator config — NOT a model
    argument): `fts` (default, the T5.4 behavior, unchanged), `hybrid`
    (RRF of the FTS leg + the vector leg), `vector` (vector leg only).
    `hybrid`/`vector` require `embedder`; when it is missing, fails, or
    the visible set has no vectors, the call degrades to FTS and tags
    every hit `mode: "fts_fallback"`. In `hybrid`/`vector` success every
    hit carries the effective `mode`.
    """
    q_text = (query or "").strip()
    if not q_text:
        return []
    if len(q_text) > MAX_LIBRARY_QUERY_CHARS:
        return []
    n = _clamp_limit(limit)

    if mode == MODE_FTS:
        hits = await _fts_leg(session, principal, q_text, n)
        return hits

    if embedder is None:
        hits = await _fts_leg(session, principal, q_text, n)
        return [{**h, "mode": MODE_FTS_FALLBACK} for h in hits]

    if mode == MODE_VECTOR:
        vec_hits, _embed = await _vector_leg(session, principal, q_text, embedder, n)
        if vec_hits is None:
            hits = await _fts_leg(session, principal, q_text, n)
            return [{**h, "mode": MODE_FTS_FALLBACK} for h in hits]
        return [{**h, "mode": MODE_VECTOR} for h in vec_hits]

    # MODE_HYBRID: both legs over the same visibility-filtered pool, fused.
    # The legs run SEQUENTIALLY: one AsyncSession is single-flight (a
    # concurrent `gather` over the same session raises IllegalStateChangeError).
    pool = max(n, HYBRID_LEG_POOL)
    fts_hits = await _fts_leg(session, principal, q_text, pool)
    v_hits, _ = await _vector_leg(session, principal, q_text, embedder, pool)
    if v_hits is None:
        hits = fts_hits[:n]
        return [{**h, "mode": MODE_FTS_FALLBACK} for h in hits]
    fused = _fuse_rrf(fts_hits, v_hits)[:n]
    return [{**h, "mode": MODE_HYBRID} for h in fused]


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


def library_cache_key(
    principal: Principal,
    query: str,
    limit: int,
    mode: str = MODE_FTS,
    embedder_fp: str = "",
) -> str:
    """§12.5/§10.3: the library-search cache key carries the isolation
    generation (role/agent/run/phase/activation) plus the exact query, the
    clamped limit, the effective MODE, and the embedder fingerprint (host +
    model + dim). Two principals that differ in ANY isolation dimension
    never share a key; `fts` and `hybrid`/`vector` results never share an
    entry; and an embedder config change is a visible cache miss, never a
    silent re-rank (ADR-0036 §3)."""
    canon = "|".join(
        [
            principal.role,
            principal.agent_id or "-",
            principal.run_id or "-",
            principal.phase or "-",
            principal.activation_id or "-",
            (query or "").strip().lower()[:MAX_LIBRARY_QUERY_CHARS],
            str(_clamp_limit(limit)),
            mode,
            embedder_fp,
        ]
    )
    return "lib|" + hashlib.sha256(canon.encode("utf-8")).hexdigest()
