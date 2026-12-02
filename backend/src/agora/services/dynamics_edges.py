"""SDX §7.1 / ADR-SDX-007: interaction edge projection extraction.

Two layers:

* **Query layer** (``extract_room_edges``) — reads committed forum state for
  one room and returns the raw edge-derivation inputs. This is the source of
  truth for ``scripts/sdx_rebuild_projections.py`` (full rebuild, T-SDX-45)
  and for the incremental ``dynamics_recompute`` pass.
* **Pure derivation** (``derive_edges``) — a pure function from those inputs
  to the current weighted edge list (spec §7.1). Unit-testable without a DB.

Edge sources in the v1.1 + SRC-1.0 storage model (reconciliation notes):

* ``reply``      — ``posts.reply_target`` → parent post's author.
* ``mention``    — the durable ``outbox`` attention-derive intent stream
  (``kind='attn-derive'``, ``reason='direct_mention'``): mentions carry no
  post column (SOC-5.2 — wire + input hash only), so the durable outbox
  stream is the edge source. The author is the intent's
  ``author_agent_id``; targets are ``mention_agent_ids``.
* ``reaction``   — ``post_reactions`` (current projection) → post author.
* ``stance_agree`` — pairs of agents sharing the same CURRENT stance
  position on the same target (one 0.5 edge per target, spec §7.1).
* ``citation``   — RESERVED: v1.1 forum citations target source
  *passages* (``post_citations.passage_id``), never peer posts, so there is
  no post→post citation edge source in the current schema. The type is
  reserved in the CHECK constraint for a future post-reference column.

INV-5 / T-SDX-24: posts belonging to a NON-TERMINAL child research run
(``runs.kind='research_protocol'``, state not done/completed/cancelled) are
excluded from every edge — child-run content enters the projection only
after publication (run terminal).

Edge weights (spec §7.1): reply 1.0, mention 0.5, reaction 0.25,
stance_agree 0.5 (per target). Self-edges are dropped.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.dynamics import EDGE_WEIGHTS
from agora.db.models import (
    Outbox,
    Post,
    PostReaction,
    SdxStance,
)

#: Outbox kind the attention processor consumes (the durable mention stream).
ATTENTION_DERIVE_KIND = "forum.attention.derive"

#: Terminal run states: content from these runs is "published" (INV-5).
TERMINAL_RUN_STATES = ("completed", "cancelled", "failed")
#: Child-run kind (research) whose non-terminal posts are excluded (INV-5).
CHILD_RUN_KIND = "research_protocol"


def _is_agent_id(value: object) -> bool:
    """True if ``value`` is a canonical agent id (a UUID string) — i.e. safe
    to bind into the ``SdxInteractionEdge.src_agent_id`` / ``dst_agent_id``
    UUID FK columns.

    The operator pseudo-author (the T4.3 "Operator notes" post,
    ``Post.author == "operator"``) is a bare String, NOT an agent UUID. An
    agent REPLYING TO (or reacting to) an operator nudge would otherwise
    yield an edge with ``"operator"`` as an endpoint, and the edge upsert
    binds endpoints into UUID columns -> ``invalid UUID 'operator'`` on
    EVERY worker tick. Because the whole dynamics pass runs in the worker's
    main tick loop (no per-room isolation), one such room crashed the worker
    process into a container-restart loop (2026-12-02, r7 forum round: an
    agent answered the round-1 nudge). The operator is a control actor, not
    a panel member — agent<->operator edges are not panel dynamics, so
    dropping them is correct, not a data loss.
    """
    try:
        if not isinstance(value, str):
            return False
        uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return False
    return True


@dataclass(frozen=True)
class EdgeInput:
    """One raw interaction observed in committed state."""

    src: str
    dst: str
    edge_type: str


@dataclass(frozen=True)
class DerivedEdge:
    """Current weighted edge: one per ``(src, dst, edge_type)``."""

    src: str
    dst: str
    edge_type: str
    weight: float


@dataclass
class RoomEdgeInputs:
    """Raw inputs for one room's edge projection (query-layer output)."""

    room_id: str
    edges: list[EdgeInput] = field(default_factory=list)
    #: Post (id, created_at iso) pairs — burst windows + activity gini.
    posts: list[tuple[str, str]] = field(default_factory=list)
    #: Per-thread post counts (attention HHI).
    posts_by_thread: dict[str, int] = field(default_factory=dict)
    #: Per-author post counts (activity gini).
    posts_by_author: dict[str, int] = field(default_factory=dict)


def derive_edges(inputs: list[EdgeInput]) -> list[DerivedEdge]:
    """Pure: raw inputs → current weighted edge list (spec §7.1).

    Accumulates weight per ``(src, dst, edge_type)``, drops self-edges and
    unknown edge types, sorts the result for deterministic comparison.
    """
    acc: dict[tuple[str, str, str], float] = {}
    for e in inputs:
        if e.src == e.dst:
            continue
        if e.edge_type not in EDGE_WEIGHTS:
            continue
        key = (e.src, e.dst, e.edge_type)
        acc[key] = acc.get(key, 0.0) + EDGE_WEIGHTS[e.edge_type]
    out = [
        DerivedEdge(src=src, dst=dst, edge_type=t, weight=round(w, 6))
        for (src, dst, t), w in acc.items()
        if w > 0
    ]
    out.sort(key=lambda d: (d.src, d.dst, d.edge_type))
    return out


async def extract_room_edges(session: AsyncSession, room_id: str) -> RoomEdgeInputs:
    """Query layer: read one room's committed state into edge inputs.

    INV-5: a post from a non-terminal child research run is excluded. We
    compute the set of EXCLUDED post ids (child run + non-terminal) and
    filter every source against it.
    """
    room_id_u = room_id

    # 1. Forum posts in the room (with thread + author + reply target).
    posts = (
        await session.execute(
            select(
                Post.id, Post.thread_id, Post.author, Post.reply_target, Post.run_id, Post.created_at
            ).where(Post.room_id == room_id_u)
        )
    ).all()

    # 2. Which post ids belong to a NON-TERMINAL child run (INV-5 exclusion).
    #    Plain text: the DB enum is the source of truth (the ORM enum is a
    #    strict subset — raw states like `cancelled` must not round-trip).
    child_run_ids = {
        str(r)
        for (r,) in (
            await session.execute(
                text(
                    "SELECT id FROM runs WHERE kind = :k"
                    " AND (state::text NOT IN ('completed', 'cancelled', 'failed'))"
                ).bindparams(k=CHILD_RUN_KIND)
            )
        ).all()
    }
    excluded_posts = {p.id for p in posts if str(p.run_id) in child_run_ids}

    # post id → author (for reply/citation edge resolution).
    author_of = {p.id: str(p.author) for p in posts if p.id not in excluded_posts}

    raw: list[EdgeInput] = []

    # --- reply edges: reply author → parent author (1.0) ---
    for p in posts:
        if p.id in excluded_posts or p.reply_target is None:
            continue
        dst = author_of.get(str(p.reply_target))
        src = str(p.author)
        if dst and src != dst and _is_agent_id(src) and _is_agent_id(dst):
            raw.append(EdgeInput(src=src, dst=dst, edge_type="reply"))

    # --- mention edges: durable outbox attn-derive intents (0.5) ---
    mentions = (
        (
            await session.execute(
                select(Outbox.payload).where(
                    Outbox.kind == ATTENTION_DERIVE_KIND,
                    Outbox.payload["room_id"].astext == room_id,
                )
            )
        )
        .scalars()
        .all()
    )
    for payload in mentions:
        if not isinstance(payload, dict):
            continue
        # Only direct_mention intents carry mention edges (reply edges ride
        # posts.reply_target; subscribed_update has no mention targets).
        if payload.get("reason") != "direct_mention":
            continue
        author = payload.get("author_agent_id")
        targets = payload.get("mention_agent_ids") or []
        if not author or not targets:
            continue
        src = str(author)
        for t in targets:
            t = str(t)
            if t != src:
                raw.append(EdgeInput(src=src, dst=t, edge_type="mention"))

    # --- reaction edges: reactor → post author (0.25) ---
    reactions = (
        await session.execute(
            select(PostReaction.post_id, PostReaction.agent_id).where(PostReaction.room_id == room_id_u)
        )
    ).all()
    for post_id, agent_id in reactions:
        if str(post_id) in excluded_posts:
            continue
        dst = author_of.get(str(post_id))
        src = str(agent_id)
        # Same UUID-guard as reply edges: a reaction to an OPERATOR post would
        # otherwise bind dst="operator" into the UUID dst_agent_id column.
        # (src is FK agents.id so it is always a real agent — the guard is
        # defensive symmetry, not a behaviour change.)
        if dst and src != dst and _is_agent_id(src) and _is_agent_id(dst):
            raw.append(EdgeInput(src=src, dst=dst, edge_type="reaction"))

    # --- stance_agree edges: same CURRENT position on a target (0.5/target) ---
    stances = (
        await session.execute(
            select(SdxStance.agent_id, SdxStance.target_kind, SdxStance.target_id, SdxStance.position).where(
                SdxStance.room_id == room_id_u
            )
        )
    ).all()
    by_target: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for agent_id, kind, tid, pos in stances:
        by_target.setdefault((str(kind), str(tid)), []).append((str(agent_id), str(pos)))
    for _key, members in by_target.items():
        by_pos: dict[str, list[str]] = {}
        for agent_id, pos in members:
            by_pos.setdefault(pos, []).append(agent_id)
        for pos_agents in by_pos.values():
            agents = sorted(set(pos_agents))
            for i, a in enumerate(agents):
                for b in agents[i + 1 :]:
                    if a != b:
                        raw.append(EdgeInput(src=a, dst=b, edge_type="stance_agree"))

    # --- metric side-inputs (only published posts) ---
    posts_rows: list[tuple[str, str]] = []
    posts_by_thread: dict[str, int] = {}
    posts_by_author: dict[str, int] = {}
    for p in posts:
        if p.id in excluded_posts:
            continue
        created = p.created_at.isoformat() if p.created_at is not None else ""
        posts_rows.append((str(p.id), created))
        if p.thread_id is not None:
            posts_by_thread[str(p.thread_id)] = posts_by_thread.get(str(p.thread_id), 0) + 1
        posts_by_author[str(p.author)] = posts_by_author.get(str(p.author), 0) + 1

    return RoomEdgeInputs(
        room_id=room_id,
        edges=raw,
        posts=posts_rows,
        posts_by_thread=posts_by_thread,
        posts_by_author=posts_by_author,
    )
