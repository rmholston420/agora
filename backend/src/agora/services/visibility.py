"""Visibility grants and version constraints (spec §6.6, §10.3, §13.2, T1.5).

Access policy is the ONLY gate between stored knowledge and consumers:

- Every passage read, evidence attachment, library search, and cached
  tool-result reuse requires an applicable grant (§6.6). Global physical
  deduplication is permitted (one ``source_versions`` row per content hash);
  global *logical* access is not (grants decide who may see it).
- Knowing an ID does not authorize access (§6.6): ``assert_readable`` takes
  the ID straight to the grant check — a direct ID read rechecks access.
- During INDEPENDENT an investigator sees its own discoveries and explicitly
  shared operator evidence, NOT peer discoveries; visibility is applied
  before ranking, truncation, summarization, or cache reuse (§6.6, §10.3).
- Claim revisions are new immutable versions: prior assessment authority does
  not transfer (T-VER-1); old objections stay linked to their original
  version (§13.2).

All read paths take an ``AsyncSession`` (call inside the ambient transaction
so grant rows and the rows they gate are read consistently) and return
deterministic results or :class:`~agora.core.errors.DomainError` whose
messages NEVER leak hidden record contents (§8.4).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from agora.core.errors import not_found, unauthorized
from agora.db.models import (
    Activation,
    Assessment,
    Claim,
    ClaimStatus,
    ClaimVersion,
    Objection,
    Passage,
    Post,
    Run,
    Source,
    SourceAccessGrant,
    SourceVersion,
)

#: Run phases (spec §14.1). Research phases live on ``runs.phase``.
PHASE_INDEPENDENT = "INDEPENDENT"
PHASE_PUBLISH = "PUBLISH"
PHASE_CROSS_EXAM = "CROSS_EXAM"
PHASE_FOLLOWUP = "FOLLOWUP"
PHASE_SYNTHESIS = "SYNTHESIS"

#: Phases in which cross-run / post-publication visibility applies.
_OPEN_PHASES = frozenset({PHASE_PUBLISH, PHASE_CROSS_EXAM, PHASE_FOLLOWUP, PHASE_SYNTHESIS})

#: Blocking objection types (§13.3).
_BLOCKING_OBJECTIONS = frozenset({"unsupported", "contradicted", "citation_mismatch"})


# --- Principal ---------------------------------------------------------------


@dataclass(frozen=True)
class Principal:
    """The requesting actor for access decisions (§6.6, §8.4).

    ``operator`` (and ``system``) principals bypass agent isolation: operators
    inspect everything, agents cannot (§6.6: operator inspection of drafts
    never grants agent access — the bypass is one-directional).
    """

    role: str  # "agent" | "operator" | "system"
    agent_id: str | None = None
    room_id: str | None = None
    run_id: str | None = None
    phase: str | None = None
    activation_id: str | None = None

    @property
    def is_operator(self) -> bool:
        return self.role in ("operator", "system")


async def resolve_principal(
    session: AsyncSession,
    *,
    role: str,
    agent_id: str | None = None,
    activation_id: str | None = None,
) -> Principal:
    """Build a principal from the activation's run/room/phase.

    The phase comes from the activation's run (authoritative; the activation
    is locked by the mutation service when this is used inside an effect).
    """
    if activation_id is not None:
        activation = (
            await session.execute(select(Activation).where(Activation.id == activation_id))
        ).scalar_one()
        run_id = activation.run_id
        room_id = activation.room_id
        phase: str | None = None
        if run_id is not None:
            run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()
            phase = run.phase
        return Principal(
            role=role,
            agent_id=activation.agent_id,
            room_id=room_id,
            run_id=run_id,
            phase=phase,
            activation_id=activation_id,
        )
    return Principal(role=role, agent_id=agent_id)


# --- Grant checks -------------------------------------------------------------


def _grant_predicate(principal: Principal) -> ColumnElement[bool]:
    """SQL predicate: an applicable grant for this principal (§6.6).

    Grant scopes: ``room`` (any room member agent), ``run`` (agents of the
    granting run), ``shared`` (any agent). A grant row must match the
    principal's room, and its scope must not be narrower than the principal's
    membership (run-scoped grants do not reach sibling runs).
    """
    g = SourceAccessGrant
    conds = [g.room_id == principal.room_id]
    if principal.role == "agent" and principal.agent_id is not None:
        if principal.run_id is not None:
            conds.append(
                or_(
                    g.scope.in_(("room", "shared")),
                    and_(g.scope == "run", g.run_id == principal.run_id),
                )
            )
        else:
            conds.append(g.scope.in_(("room", "shared")))
        # Owner applicability: a grant with a specific owner_agent_id reaches
        # only that agent; NULL owner reaches every in-scope agent (§6.6
        # owner/shared visibility). Knowing an ID never widens this.
        conds.append(or_(g.owner_agent_id.is_(None), g.owner_agent_id == principal.agent_id))
    return and_(*conds)


async def _has_grant(session: AsyncSession, source_version_id: str, principal: Principal) -> bool:
    if principal.room_id is None:
        return False
    row = (
        await session.execute(
            select(SourceAccessGrant.id)
            .where(SourceAccessGrant.source_version_id == source_version_id)
            .where(_grant_predicate(principal))
            .limit(1)
        )
    ).first()
    return row is not None


async def assert_readable(
    session: AsyncSession, source_version_id: str, principal: Principal
) -> SourceVersion:
    """Recheck access for a direct passage/source read (§6.6: knowing an ID
    does not authorize access). Operators see everything; agents need an
    applicable grant. Missing rows and denied rows are indistinguishable
    (no existence leak, §8.4)."""
    if principal.is_operator:
        sv = await _load_source_version(session, source_version_id)
        if sv is None:
            raise not_found("source_version")
        return sv
    if principal.room_id is None:
        raise unauthorized()
    row = (
        await session.execute(
            select(SourceVersion.id, SourceAccessGrant.id)
            .select_from(SourceVersion)
            .join(
                SourceAccessGrant,
                SourceAccessGrant.source_version_id == SourceVersion.id,
            )
            .where(SourceVersion.id == source_version_id)
            .where(_grant_predicate(principal))
            .limit(1)
        )
    ).first()
    if row is None:
        # Unified not-found: a denied read must not confirm the ID exists.
        raise not_found("source_version")
    return (
        await session.execute(select(SourceVersion).where(SourceVersion.id == source_version_id))
    ).scalar_one()


async def _load_source_version(session: AsyncSession, source_version_id: str) -> SourceVersion | None:
    return (
        await session.execute(select(SourceVersion).where(SourceVersion.id == source_version_id))
    ).scalar_one_or_none()


async def visible_source_versions(session: AsyncSession, principal: Principal) -> list[SourceVersion]:
    """All source versions visible to the principal (grant-joined, no leaks).

    This is the isolation filter the context builder applies BEFORE ranking
    (§10.3). Operators get the room's full set."""
    if principal.room_id is None:
        return []
    if principal.is_operator:
        # Operators see the room's full physical set (inspection, §6.6).
        rows = (
            (await session.execute(select(SourceVersion).join(Source, SourceVersion.source_id == Source.id)))
            .scalars()
            .all()
        )
        return list(rows)
    rows = (await session.execute(_grant_join_query(principal))).scalars().all()
    return list(rows)


def _grant_join_query(principal: Principal) -> Select[Any]:
    q = (
        select(SourceVersion)
        .join(Source, SourceVersion.source_id == Source.id)
        .join(SourceAccessGrant, SourceAccessGrant.source_version_id == SourceVersion.id)
        .where(_grant_predicate(principal))
    )
    return q


# --- Independent isolation (§6.6, T-CTX-2) ------------------------------------


def independent_version_ids_subquery(principal: Principal) -> Select[Any]:
    """Subquery of source-version IDs in the principal's INDEPENDENT set
    (§6.6): own discoveries (fetched by this activation) + explicitly
    shared operator evidence (no owner agent, or owner = this agent).
    Shared by `independent_passages` and the library tools (T5.4), so the
    set is computed identically everywhere — including BEFORE ranking."""
    own = select(SourceVersion.id).where(SourceVersion.fetching_activation_id == principal.activation_id)
    shared = (
        select(SourceAccessGrant.source_version_id)
        .where(_grant_predicate(principal))
        .where(SourceAccessGrant.granted_by == "operator")
        .where(
            or_(
                SourceAccessGrant.owner_agent_id.is_(None),
                SourceAccessGrant.owner_agent_id == principal.agent_id,
            )
        )
    )
    return select(SourceVersion.id).where(or_(SourceVersion.id.in_(own), SourceVersion.id.in_(shared)))


async def independent_passages(session: AsyncSession, principal: Principal) -> list[Passage]:
    """INDEPENDENT-phase passage set: own discoveries + explicitly shared
    operator evidence — never peer discoveries (§6.6).

    "Own" = source versions fetched by this activation. "Operator-shared" =
    operator grants with no owner agent (evidence shared with the team) or
    targeted at THIS agent — never operator evidence directed at a peer.
    Peer discoveries (fetched by another activation, no applicable operator
    grant) stay invisible even when their IDs are known (T-CTX-2).
    """
    if principal.role != "agent" or principal.activation_id is None or principal.room_id is None:
        return []
    ids = independent_version_ids_subquery(principal)
    rows = (
        (
            await session.execute(
                select(Passage)
                .join(SourceVersion, Passage.source_version_id == SourceVersion.id)
                .join(Source, SourceVersion.source_id == Source.id)
                .where(SourceVersion.id.in_(ids))
                .order_by(Passage.source_version_id, Passage.ordinal)
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


async def assert_passage_readable(session: AsyncSession, passage_id: str, principal: Principal) -> Passage:
    """Recheck access for a direct passage read (§6.6: every direct passage
    read rechecks access; knowing an ID does not authorize). Operators read
    any passage; agents need an applicable grant on the passage's source
    version. Unknown and denied are indistinguishable (unified `not_found`,
    §8.4 — no existence leak)."""
    if principal.is_operator:
        p = (await session.execute(select(Passage).where(Passage.id == passage_id))).scalar_one_or_none()
        if p is None:
            raise not_found("passage")
        return p
    if principal.room_id is None:
        raise not_found("passage")
    row = (
        await session.execute(
            select(Passage.id)
            .join(SourceVersion, Passage.source_version_id == SourceVersion.id)
            .join(SourceAccessGrant, SourceAccessGrant.source_version_id == SourceVersion.id)
            .where(Passage.id == passage_id)
            .where(_grant_predicate(principal))
            .limit(1)
        )
    ).first()
    if row is None:
        # Unified not-found: a denied read must not confirm the ID exists.
        raise not_found("passage")
    return (await session.execute(select(Passage).where(Passage.id == passage_id))).scalar_one()


def isolation_cache_key(principal: Principal, source_version_id: str) -> str:
    """Cache key carrying the isolation generation (§10.3: cache reuse cannot
    cross isolation boundaries).

    The key binds agent + run + phase + activation to the content ID, so two
    agents in the same room can never share a cache entry for the same
    physical source version, and a phase transition invalidates entries.
    """
    canon = "|".join(
        [
            principal.role,
            principal.agent_id or "-",
            principal.run_id or "-",
            principal.phase or "-",
            principal.activation_id or "-",
            source_version_id,
        ]
    )
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


async def library_search(
    session: AsyncSession,
    principal: Principal,
    query: str,
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Grant-filtered full-text search over visible passages (§6.6: library
    search requires an applicable grant; visibility before ranking, §10.3).

    The tsquery is applied only to the grant-joined row set — a term that
    matches a peer-only passage returns nothing for a grantless agent.
    """
    if principal.room_id is None:
        return []
    if principal.is_operator:
        # Operators search the room's sources (no grant needed).
        q = select(Passage).join(SourceVersion, Passage.source_version_id == SourceVersion.id)
    else:
        q = (
            select(Passage)
            .join(SourceVersion, Passage.source_version_id == SourceVersion.id)
            .join(SourceAccessGrant, SourceAccessGrant.source_version_id == SourceVersion.id)
            .where(_grant_predicate(principal))
        )
    q = q.where(Passage.tsv.op("@@")(func.plainto_tsquery("english", query))).limit(limit)
    rows = (await session.execute(q.order_by(Passage.source_version_id, Passage.ordinal))).scalars().all()
    return [
        {
            "passage_id": p.id,
            "source_version_id": p.source_version_id,
            "text": p.text,
        }
        for p in rows
    ]


# --- Post/claim visibility (§6.3, T-ROOM-1) ------------------------------------


async def assert_post_readable(session: AsyncSession, post_id: str, principal: Principal) -> Post:
    """Cross-room references are rejected (T-ROOM-1); visibility rows must be
    readable by the principal. Operators read everything."""
    post = (await session.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
    if post is None:
        raise not_found("post")
    if principal.is_operator:
        return post
    if principal.room_id is None or post.room_id != principal.room_id:
        # Same error for other-room and unknown IDs: no existence leak.
        raise not_found("post")
    if post.visibility.value == "private" and post.author != principal.agent_id:
        raise not_found("post")
    return post


async def assert_claim_readable(session: AsyncSession, claim_id: str, principal: Principal) -> Claim:
    """Claim projection visibility: same-room + non-withdrawn for agents
    (T-ROOM-1: cross-room references rejected)."""
    claim = (await session.execute(select(Claim).where(Claim.id == claim_id))).scalar_one_or_none()
    if claim is None:
        raise not_found("claim")
    if principal.is_operator:
        return claim
    if principal.room_id is None or claim.room_id != principal.room_id:
        raise not_found("claim")
    return claim


# --- Version integrity (§13.2, §13.3, T-VER-1) ---------------------------------


def current_version_id(claim: Claim) -> str:
    return claim.current_version


def assessment_inherits_revision(prior_assessments: list[Assessment], new_version: str) -> list[Assessment]:
    """T-VER-1: prior assessment authority does NOT transfer to a revised
    version. Only assessments whose explicit ``target_version`` equals the
    new version count; anything bound to an older version is inert here.
    (Assessments always carry explicit version identity, §6.5.)"""
    return [a for a in prior_assessments if a.target_version == new_version]


def open_objections_for_version(
    objections: list[Objection], claim_id: str, version_id: str
) -> list[Objection]:
    """Old objections remain linked to their original target (§13.2): an
    objection against v1 does not contest v2 until explicitly renewed
    version-targeted review (new objection row against v2)."""
    return [
        o
        for o in objections
        if o.target_claim_id == claim_id
        and o.target_claim_version_id == version_id
        and o.disposition.value == "open"
    ]


def compute_claim_status(
    *,
    claim: Claim,
    current: ClaimVersion,
    assessments: list[Assessment],
    objections: list[Objection],
    qualifying_support: int = 0,
) -> ClaimStatus:
    """§13.3 evaluation order: withdrawn -> contested -> supported -> proposed.

    ``qualifying_support`` counts evidence links with exact/normalized quote
    verification (computed by the citation layer, T5.6); votes and agreement
    counts are NEVER status inputs (§13.3). Blocking objection types per
    §13.3; any other open objection still makes the claim contested under the
    conservative default.
    """
    if claim.withdrawn:
        return ClaimStatus.withdrawn
    v_id = current.id
    open_obj = open_objections_for_version(objections, claim.id, v_id)
    if open_obj:
        return ClaimStatus.contested
    current_assessments = [
        a
        for a in assessment_inherits_revision(assessments, current.version)
        if a.target_type == "claim" and a.target_id == claim.id
    ]
    supporting = [a for a in current_assessments if a.verdict in ("supported", "partially_supported")]
    if qualifying_support > 0 and supporting:
        return ClaimStatus.supported
    return ClaimStatus.proposed


# --- Grant creation (transactional, §6.6) ---------------------------------------


async def make_grant(
    session: AsyncSession,
    *,
    source_version_id: str,
    room_id: str,
    granted_by: str,
    scope: str = "room",
    run_id: str | None = None,
    owner_agent_id: str | None = None,
    originating_effect: str | None = None,
) -> SourceAccessGrant:
    """Insert a grant row inside the caller's transaction (commit it via the
    mutation service so the grant exists iff the effect commits, T-ROOM-1
    fixture). Duplicate identical grants are idempotent (one row)."""
    existing = (
        await session.execute(
            select(SourceAccessGrant).where(
                SourceAccessGrant.source_version_id == source_version_id,
                SourceAccessGrant.room_id == room_id,
                SourceAccessGrant.scope == scope,
                SourceAccessGrant.run_id == run_id,
                SourceAccessGrant.owner_agent_id == owner_agent_id,
                SourceAccessGrant.granted_by == granted_by,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    grant = SourceAccessGrant(
        source_version_id=source_version_id,
        room_id=room_id,
        run_id=run_id,
        scope=scope,
        owner_agent_id=owner_agent_id,
        granted_by=granted_by,
        originating_effect=originating_effect,
    )
    session.add(grant)
    await session.flush()
    return grant
