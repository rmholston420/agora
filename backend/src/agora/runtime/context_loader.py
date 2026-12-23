"""Visibility-filtered context input loading for one activation/decision.

Spec §10.3 (isolation): the context builder is pure; the CALLER must
guarantee that every item it passes is visible to the activation's
principal. This loader is that caller — it mirrors the room-detail
visibility rules exactly:

* room-scoped items (claims, posts, notes): private rows only for their
  owner; room rows for room members (every run member is a room member
  by protocol); shared rows for everyone.
* evidence passages: the agent's grants — owner-specific
  (``owner_agent_id`` set) or team-shared (NULL) — joined through
  ``source_versions``.
* tool results: this activation's completed ``tool_calls`` rows.
* run frame: the run's title/topic and its config snapshot; the
  operator's free text is the assignment.

The loader is a DB-bound step (not a DBOS step itself) so it can be
called from within a durable step with a short-lived session.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.attention_dashboard import (
    AttentionItem,
    build_attention_dashboard,
    operator_echo_rate,
    operator_framing_text,
    show_priors_section,
)
from agora.core.context import (
    ClaimItem,
    ContextInputs,
    NoteItem,
    ObjectionItem,
    PassageItem,
    PostItem,
    ToolResultItem,
    wrap_data,
)
from agora.core.policy import Phase, Role, authorized_tools
from agora.core.social import (
    FORUM_ACTIONS,
    SDX_MODERATION_ACTIONS,
    RunKind,
    forum_action_allowed,
    participation_identity,
)
from agora.core.standing import AXIS_KEYS
from agora.core.synthesis import synthesis_repair_text
from agora.db.models import (
    ActionOutcome,
    Agent,
    AgentNote,
    Ballot,
    Claim,
    ClaimVersion,
    ModelProfileVersion,
    Objection,
    Passage,
    Post,
    PostReaction,
    Proposal,
    RoomMember,
    Run,
    RunMember,
    SdxDynamicsEffect,
    SdxDynamicsMetric,
    SdxInteractionEdge,
    SdxModelLineage,
    SdxModerationCase,
    SdxModerationSignal,
    SdxRoomNorms,
    SdxStance,
    SdxStanceRevision,
    SdxStandingSnapshot,
    SourceAccessGrant,
    Thread,
    ToolCall,
    ToolOutcome,
    Visibility,
    WakeItem,
)

SessionLike = Callable[[], AsyncSession]


def _sdx_now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: Any) -> datetime | None:
    """House idiom: ``created_at`` is annotated str but stored timestamptz —
    the driver may hand back either; normalize to an aware UTC datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


async def _sdx_agent_families(session: AsyncSession, *, room_id: str) -> dict[str, str]:
    """agent_id -> declared lineage family for the room's current members
    (the same join as the S1 session snapshot: agent → current profile
    version → ``sdx_model_lineages.family``). Unknown → ``"?"``."""
    member_ids = [
        str(aid)
        for aid in (
            (await session.execute(select(RoomMember.agent_id).where(RoomMember.room_id == room_id)))
            .scalars()
            .all()
        )
    ]
    if not member_ids:
        return {}
    agent_rows = (await session.execute(select(Agent).where(Agent.id.in_(member_ids)))).scalars().all()
    pvids = [a.current_profile_version for a in agent_rows if a.current_profile_version is not None]
    if not pvids:
        return {aid: "?" for aid in member_ids}
    lin_rows = (
        (await session.execute(select(SdxModelLineage).where(SdxModelLineage.profile_version_id.in_(pvids))))
        .scalars()
        .all()
    )
    fam_by_pvid = {str(lg.profile_version_id): lg.family for lg in lin_rows}
    out: dict[str, str] = {}
    for a in agent_rows:
        pvid = a.current_profile_version
        out[str(a.id)] = fam_by_pvid.get(str(pvid), "?") if pvid is not None else "?"
    return out


async def _sdx_communities(session: AsyncSession, *, room_id: str) -> dict[str, str]:
    """agent_id -> deterministic community id for the room, from the CURRENT
    weighted interaction-graph projection (``sdx_interaction_edges``) via the
    same seeded Louvain pass the recompute uses (``community_seed`` 0,
    ``min_size`` 2). Agents in no multi-node community (isolated / singleton)
    are absent — the bridge step treats their community as unknown (never
    "outside")."""
    rows = (
        await session.execute(
            select(
                SdxInteractionEdge.src_agent_id,
                SdxInteractionEdge.dst_agent_id,
                SdxInteractionEdge.weight,
            ).where(SdxInteractionEdge.room_id == room_id)
        )
    ).all()
    from agora.core.dynamics import louvain_communities

    edges = [(str(s), str(d), float(w or 0)) for s, d, w in rows if str(s) != str(d) and float(w or 0) > 0]
    if not edges:
        return {}
    out: dict[str, str] = {}
    for idx, comm in enumerate(louvain_communities(edges, seed=0, min_size=2)):
        for member in sorted(comm):
            out[member] = f"c{idx:02d}"
    return out


def _sdx_metric_value(value: dict[str, Any]) -> float | None:
    """Scalar metric value (``{"value": N}``) or None (composition metrics)."""
    if isinstance(value, dict):
        v = value.get("value")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
    return None


async def _sdx_active_effects(
    session: AsyncSession, *, room_id: str, run_id: str
) -> dict[str, dict[str, Any]]:
    """The room's CURRENT active SDX effect rows (spec §7.3 / ADR-SDX-007):
    ``effect_kind -> value``. A row counts only when ``active`` (shadow /
    alternating-off rows are computed-but-not-applied) and unexpired; the
    row must belong to the ACTIVE forum session (``session_run_id == run_id``
    or NULL for session-lifetime-agnostic room effects)."""
    now = _sdx_now()
    rows = (
        await session.execute(
            select(
                SdxDynamicsEffect.effect_kind,
                SdxDynamicsEffect.value,
                SdxDynamicsEffect.session_run_id,
            ).where(
                SdxDynamicsEffect.room_id == room_id,
                SdxDynamicsEffect.active.is_(True),
                (SdxDynamicsEffect.expires_at.is_(None)) | (SdxDynamicsEffect.expires_at > now),
            )
        )
    ).all()
    out: dict[str, dict[str, Any]] = {}
    for kind, value, srid in rows:
        if srid is not None and str(srid).replace("-", "") != str(run_id).replace("-", ""):
            continue
        out[str(kind)] = dict(value or {})
    return out


def _sdx_attention_items(
    posts: list[PostItem],
    raw: dict[str, Post],
    useful_families: dict[str, set[str]] | None = None,
) -> list[AttentionItem]:
    """Visible room posts → dashboard candidates (deterministic recency key).
    ``useful_families`` maps post_id → the DISTINCT families that reacted
    ``useful`` on it (the bridge quota prefers items endorsed by ≥ 2
    families — spec §7.3)."""
    fam = useful_families or {}
    items: list[AttentionItem] = []
    for p in posts:
        row = raw.get(p.id)
        if row is None:
            continue
        ts = _as_utc(row.created_at)
        items.append(
            AttentionItem(
                id=p.id,
                author_agent_id=str(row.author),
                thread_id=row.thread_id,
                created_at=ts.isoformat() if ts is not None else "",
                useful_families=len(fam.get(p.id, ())),
                is_operator=str(row.author) == "operator",
            )
        )
    return items


def _sdx_agent_thread_ids(agent_id: str, raw: dict[str, Post]) -> set[str]:
    """Threads the agent is a direct participant in (authored a post in)."""
    return {
        row.thread_id for row in raw.values() if str(row.author) == agent_id and row.thread_id is not None
    }


async def _sdx_priors_text(session: AsyncSession, *, room_id: str, agent_id: str) -> str:
    """T-SDX-19 / spec §6.5: the agent's standing-in-room priors — the agent's
    OWN counts and the room-level aggregates ONLY. Per-agent counts are derived
    from the agent's own committed rows (visible posts authored, own
    unjustified-shift flags across the agent's stances) so the peer's values
    can never enter: the function is handed only own + room inputs.
    Structurally cannot accept peer-specific values (the acceptance
    criterion)."""
    own_posts = (
        await session.execute(
            select(func.count()).select_from(Post).where(Post.room_id == room_id, Post.author == agent_id)
        )
    ).scalar_one()
    # Own unjustified shifts: the agent's stances in this room + their
    # revisions flagged by the deterministic justification check.
    stance_ids = [
        str(sid)
        for sid in (
            (
                await session.execute(
                    select(SdxStance.id).where(SdxStance.room_id == room_id, SdxStance.agent_id == agent_id)
                )
            )
            .scalars()
            .all()
        )
    ]
    own_revisions = 0
    own_unjustified = 0
    if stance_ids:
        rev_rows = (
            await session.execute(
                select(SdxStanceRevision.unjustified_shift).where(SdxStanceRevision.stance_id.in_(stance_ids))
            )
        ).all()
        own_revisions = len(rev_rows)
        own_unjustified = sum(1 for (u,) in rev_rows if u)
    # Room aggregates: the LATEST room-scope metric snapshot (one per key).
    room_rows = (
        await session.execute(
            select(SdxDynamicsMetric.metric_key, SdxDynamicsMetric.value, SdxDynamicsMetric.computed_at)
            .where(
                SdxDynamicsMetric.room_id == room_id,
                SdxDynamicsMetric.scope_kind == "room",
                SdxDynamicsMetric.scope_id == "",
            )
            .order_by(SdxDynamicsMetric.computed_at.asc())
        )
    ).all()
    latest: dict[str, dict[str, Any]] = {}
    for key, value, _ts in room_rows:
        latest[str(key)] = dict(value or {})
    room_aggregates = {
        key: val for key, val in ((k, _sdx_metric_value(v)) for k, v in latest.items()) if val is not None
    }
    own_metrics: dict[str, float] = {"posts": float(own_posts)}
    if own_revisions:
        own_metrics["unjustified_shift_rate"] = own_unjustified / own_revisions
    return show_priors_section(own_metrics, room_aggregates)


async def _sdx_own_standing(session: AsyncSession, *, room_id: str, agent_id: str) -> list[str] | None:
    """SDX S5 (T5.3 / spec §12.2): the agent's OWN standing summary — the
    latest ``sdx_standing_snapshots`` row for (room, agent) rendered as plain
    count lines (counts and bounded rates only; no composite, no sorting, no
    peer values). The query is structurally scoped to ``agent_id``, so other
    agents' standing can never enter (spec line 249: agents MUST NOT see
    other agents' standing). Returns None when no snapshot exists yet."""
    row = (
        (
            await session.execute(
                select(SdxStandingSnapshot)
                .where(
                    SdxStandingSnapshot.room_id == room_id,
                    SdxStandingSnapshot.agent_id == agent_id,
                )
                .order_by(SdxStandingSnapshot.id.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    if row is None:
        return None
    lines: list[str] = []
    for key in AXIS_KEYS:
        ax = (row.axes or {}).get(key)
        if not isinstance(ax, dict):
            continue
        count = ax.get("count")
        total = ax.get("total")
        rate = ax.get("rate")
        if rate is None:
            continue
        lines.append(f"{key}: {count} of {total} ({rate:.2f})")
    return lines or None


async def _sdx_standing_tiebreak(
    session: AsyncSession, *, room_id: str
) -> dict[str, tuple[float | None, float | None, int]]:
    """SDX T5.6 / spec §7.4: the per-author tiebreak input for the dashboard
    ranking — the LATEST standing snapshot per (room, agent) reduced to
    ``(critique_yield rate, question_yield rate, min-samples-effective axis
    count)``. This is the ONLY standing data that reaches the ranking; it is
    the post AUTHOR's own record (never the viewer's, never a composite)."""
    rows = (
        (
            await session.execute(
                select(SdxStandingSnapshot)
                .where(SdxStandingSnapshot.room_id == room_id)
                .order_by(SdxStandingSnapshot.agent_id, SdxStandingSnapshot.id.desc())
            )
        )
        .scalars()
        .all()
    )
    latest: dict[str, SdxStandingSnapshot] = {}
    for r in rows:
        latest.setdefault(str(r.agent_id), r)
    out: dict[str, tuple[float | None, float | None, int]] = {}
    for aid, r in latest.items():
        axes = r.axes or {}
        eff = 0
        for key in AXIS_KEYS:
            ax = axes.get(key)
            if isinstance(ax, dict) and ax.get("rate") is not None:
                eff += 1
        crit = axes.get("critique_yield")
        ques = axes.get("question_yield")
        crit_rate = crit.get("rate") if isinstance(crit, dict) else None
        ques_rate = ques.get("rate") if isinstance(ques, dict) else None
        out[aid] = (
            float(crit_rate) if crit_rate is not None else None,
            float(ques_rate) if ques_rate is not None else None,
            eff,
        )
    return out


def _sdx_frame_posts(items: list[PostItem], raw: dict[str, Post]) -> list[PostItem]:
    """T-SDX-20 / spec §6.6: render operator posts (``author`` is the literal
    ``operator`` principal) with the non-directive trusted framing. The
    framing says the operator is sharing a view, not issuing an instruction —
    the operator is trusted (not wrapped as untrusted data) but the guidance
    is explicit so a sycophancy-prone model weighs it as one voice."""
    out: list[PostItem] = []
    for p in items:
        row = raw.get(p.id)
        if row is not None and str(row.author) == "operator":
            out.append(
                PostItem(
                    id=p.id,
                    kind=p.kind,
                    author_role="operator",
                    text=operator_framing_text(p.text),
                )
            )
        else:
            out.append(p)
    return out


def _sdx_echo_rate(raw: dict[str, Post], *, agent_id: str) -> float:
    """T-SDX-20: the room's operator echo rate for this agent (a visible
    operator-steering metric the operator sees in the inspection record; it is
    never shown to any agent as peer data)."""
    operator_posts = [
        {"thread_id": p.thread_id or "", "body": p.body} for p in raw.values() if str(p.author) == "operator"
    ]
    agent_posts = [
        {"thread_id": p.thread_id or "", "body": p.body} for p in raw.values() if str(p.author) == agent_id
    ]
    return operator_echo_rate(operator_posts, agent_posts)


async def _sdx_dashboard(
    session: AsyncSession,
    *,
    room_id: str,
    run_id: str,
    agent_id: str,
    posts: list[PostItem],
    raw: dict[str, Post],
    standing_ranking_enabled: bool = False,
) -> tuple[list[PostItem], list[dict[str, Any]], str]:
    """SDX T3.3/T3.4 / spec §7.3 + §12.2: build this agent's attention
    dashboard from the visible room posts under the room's CURRENT active
    effect rows (``hub_cap`` / ``bridge_quota``), return the model-visible
    posts in dashboard priority order (operator posts framed, §6.6), the
    operator-only inspection record (per-item ``selection_reason`` + dropped
    items + echo rate — agents never see it), and the standing priors text
    (own counts + room aggregates only, §6.5).

    The dashboard is the agent's attention budget: kept items (in priority
    order) are the room posts that enter this agent's context; dropped items
    are logged with their reason for the context-inspection record. The
    agent's own posts are always kept (direct-participation ranks first, and
    the hub cap never applies to the agent's own thread)."""
    effects = await _sdx_active_effects(session, room_id=room_id, run_id=run_id)
    communities = await _sdx_communities(session, room_id=room_id)
    families = await _sdx_agent_families(session, room_id=room_id)
    # Bridge-quota preference signal: DISTINCT families that reacted
    # ``useful`` on each visible post (spec §7.3: "chosen by recency and by
    # useful reactions from at least 2 families").
    useful: dict[str, set[str]] = {}
    if raw:
        rx_rows = (
            await session.execute(
                select(PostReaction.post_id, PostReaction.agent_id).where(
                    PostReaction.room_id == room_id,
                    PostReaction.reaction == "useful",
                    PostReaction.enabled.is_(True),
                    PostReaction.post_id.in_(list(raw)),
                )
            )
        ).all()
        for pid, aid in rx_rows:
            fam = families.get(str(aid))
            if fam and fam != "?":
                useful.setdefault(str(pid), set()).add(fam)

    hub = effects.get("hub_cap") or {}
    bridge = effects.get("bridge_quota") or {}
    hub_cap = float(hub["cap"]) if isinstance(hub.get("cap"), (int, float)) else None
    bridge_quota = int(bridge["quota"]) if isinstance(bridge.get("quota"), int) else None
    bridge_of = int(bridge.get("of", 5))

    items = _sdx_attention_items(posts, raw, useful)
    standing_tiebreak = (
        await _sdx_standing_tiebreak(session, room_id=room_id) if standing_ranking_enabled else None
    )
    report = build_attention_dashboard(
        items,
        agent_id=agent_id,
        agent_thread_ids=_sdx_agent_thread_ids(agent_id, raw),
        agent_community=communities.get(agent_id),
        author_community=communities,
        hub_cap=hub_cap,
        bridge_quota=bridge_quota,
        bridge_of=bridge_of,
        standing_tiebreak=standing_tiebreak,
    )
    by_id = {p.id: p for p in posts}
    ordered = [by_id[d.item.id] for d in report.items if d.item.id in by_id]
    ordered = _sdx_frame_posts(ordered, raw)

    excluded: list[dict[str, Any]] = [
        {
            "type": "sdx.dashboard",
            "agent_id": agent_id,
            "hub_cap": hub_cap,
            "bridge_quota": bridge_quota,
            "bridge_of": bridge_of,
            "kept": len(ordered),
            "dropped": len(report.dropped),
        }
    ]
    for d in report.items:
        excluded.append(
            {"type": "sdx.selection_reason", "post_id": d.item.id, "selection_reason": d.selection_reason}
        )
    for it, reason in report.dropped:
        excluded.append({"type": "sdx.dashboard_dropped", "post_id": it.id, "reason": reason})
    excluded.append(
        {
            "type": "sdx.operator_echo_rate",
            "agent_id": agent_id,
            "rate": _sdx_echo_rate(raw, agent_id=agent_id),
        }
    )

    priors = await _sdx_priors_text(session, room_id=room_id, agent_id=agent_id)
    return ordered, excluded, priors


async def _member_of_room(session: AsyncSession, room_id: str, agent_id: str) -> bool:
    row = await session.execute(
        select(RoomMember.id).where(RoomMember.room_id == room_id, RoomMember.agent_id == agent_id)
    )
    return row.scalar_one_or_none() is not None


async def _visible_claims(
    session: AsyncSession, *, room_id: str, agent_id: str, is_member: bool
) -> list[ClaimItem]:
    q = (
        select(Claim, ClaimVersion)
        .join(ClaimVersion, ClaimVersion.claim_id == Claim.id)
        .where(
            Claim.room_id == room_id,
            Claim.current_version == ClaimVersion.version,
            Claim.withdrawn.is_(False),
        )
    )
    if is_member:
        # room members see room+shared rows; private rows only their own
        q = q.where(
            or_(
                ClaimVersion.visibility.in_([Visibility.room, Visibility.shared]),
                and_(
                    ClaimVersion.visibility == Visibility.private,
                    Claim.author == agent_id,
                ),
            )
        )
    else:
        q = q.where(ClaimVersion.visibility == Visibility.shared)
    rows = (await session.execute(q)).all()
    items: list[ClaimItem] = []
    for claim, version in rows:
        items.append(
            ClaimItem(
                id=claim.id,
                version=claim.current_version,
                title="",
                text=version.statement,
                status=version.computed_status.value,
            )
        )
    return items


# ---------------------------------------------------------------------------
# SDX S4 (spec §8.3): moderation-review context
# ---------------------------------------------------------------------------


async def _sdx_review_context(
    session: AsyncSession, *, room_id: str, agent_id: str, activation_id: str
) -> dict[str, Any] | None:
    """spec §8.3 reviewer context for ONE ``moderation_review`` activation:
    the norms version, the target post (+ parent and bounded thread
    context), the signals/flags, and the author's prior case count. It does
    NOT contain the author's standing (spec §8.3, last bullet).

    The case is resolved through the wake that claimed into this
    activation (``ref_assignment = "mod-review:<case_id>"`` — the service's
    stable coalescing ref); a non-review activation (or a review whose case
    is no longer this agent's) gets NO section (byte-identical context)."""
    wake = (
        (
            await session.execute(
                select(WakeItem).where(
                    WakeItem.owning_activation_id == activation_id,
                    WakeItem.reason == "moderation_review",
                )
            )
        )
        .scalars()
        .first()
    )
    if wake is None or not wake.ref_assignment:
        return None
    case_id = str(wake.ref_assignment).removeprefix("mod-review:")
    case = (
        (await session.execute(select(SdxModerationCase).where(SdxModerationCase.id == case_id)))
        .scalars()
        .first()
    )
    if case is None or str(case.room_id) != room_id or str(case.reviewer_agent_id) != str(agent_id):
        return None
    target_id = str(case.target_id)
    target = (await session.execute(select(Post).where(Post.id == target_id))).scalars().first()
    if target is None or str(target.room_id) != room_id:
        return None
    # Norms version (the operator-approved immutable version, ADR-SDX-008):
    # the catalog definitions are trusted structure; the approved body is
    # wrapped as data (operator text, never an instruction).
    from agora.core.moderation import NORM_CATALOG

    norms = (
        (
            await session.execute(
                select(SdxRoomNorms)
                .where(SdxRoomNorms.room_id == room_id)
                .order_by(SdxRoomNorms.version.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    definitions = []
    for key in norms.norm_keys if norms is not None else list(NORM_CATALOG):
        name, definition = NORM_CATALOG.get(str(key), ("", ""))
        definitions.append({"key": str(key), "name": name, "definition": definition})
    # Signals + flags on the target (all source kinds: deterministic screen,
    # agent flags, operator opens).
    signals = (
        (
            await session.execute(
                select(SdxModerationSignal)
                .where(
                    SdxModerationSignal.room_id == room_id,
                    SdxModerationSignal.target_id == target_id,
                )
                .order_by(SdxModerationSignal.created_at)
            )
        )
        .scalars()
        .all()
    )
    # Bounded thread context: the parent (reply target) + up to 8 earlier
    # thread posts, each body capped. Raw bodies wrapped as untrusted data —
    # cited_spans resolve against the RAW target body (submit_finding).
    thread_posts: list[Post] = []
    if target.reply_target:
        parent = (await session.execute(select(Post).where(Post.id == target.reply_target))).scalars().first()
        if parent is not None:
            thread_posts.append(parent)
    earlier = (
        (
            await session.execute(
                select(Post)
                .where(
                    Post.room_id == room_id,
                    Post.thread_id == target.thread_id,
                    Post.id != target.id,
                    Post.created_at < target.created_at,
                )
                .order_by(Post.created_at.desc())
                .limit(8)
            )
        )
        .scalars()
        .all()
    )
    for p in reversed(list(earlier)):
        if p not in thread_posts:
            thread_posts.append(p)
    # The author's prior case count (cases where the author was the
    # TARGET) — standing is deliberately excluded (spec §8.3).
    author_posts = select(Post.id).where(Post.room_id == room_id, Post.author == target.author)
    author_case_count = (
        await session.execute(
            select(func.count(SdxModerationCase.id)).where(
                SdxModerationCase.room_id == room_id,
                SdxModerationCase.target_id.in_(author_posts),
            )
        )
    ).scalar_one()
    return {
        "case_id": str(case.id),
        "target_post_id": target_id,
        "status": case.status,
        "same_family_review": bool(case.same_family_review),
        "opened_by_rule": case.opened_by_rule,
        "norms_version": norms.version if norms is not None else None,
        "norms_definitions": definitions,
        "norms_body": wrap_data("sdx-norms", str(case.id), norms.body_md)
        if norms is not None and norms.body_md
        else None,
        "target_post": wrap_data("sdx-review-target", target_id, str(target.body or "")),
        "thread_context": [
            {
                "id": str(p.id),
                "author": str(p.author),
                "body": wrap_data("sdx-thread", str(p.id), str(p.body or "")),
            }
            for p in thread_posts[:9]
        ],
        "signals": [
            {
                "norm_key": s.norm_key,
                "severity": s.severity,
                "source_kind": s.source_kind,
                "details": s.details,
            }
            for s in signals
        ],
        "author_case_count": int(author_case_count),
        "instruction": (
            "You are the assigned reviewer for this moderation case. Decide per the "
            "norm definitions above and emit 'submit_moderation_finding' with "
            "cited_spans that appear VERBATIM in the target post. The target post's "
            "author's standing is NOT shown to you and must not influence the finding. "
            "A finding is a recommendation, not a sanction."
        ),
    }


async def _visible_posts(
    session: AsyncSession,
    *,
    room_id: str,
    agent_id: str,
    is_member: bool,
    raw_rows: dict[str, Post] | None = None,
) -> list[PostItem]:
    q = select(Post).where(Post.room_id == room_id)
    if is_member:
        q = q.where(or_(Post.visibility != Visibility.private, Post.author == agent_id))
    else:
        q = q.where(Post.visibility == Visibility.shared)
    posts = (await session.execute(q)).scalars().all()
    items: list[PostItem] = []
    for p in posts:
        items.append(
            PostItem(
                id=p.id,
                kind=p.kind.value,
                author_role="agent",
                text=p.body,
            )
        )
        if raw_rows is not None:
            raw_rows[p.id] = p
    return items


async def _visible_notes(session: AsyncSession, *, agent_id: str, room_id: str) -> list[NoteItem]:
    rows = (
        (
            await session.execute(
                select(AgentNote).where(AgentNote.owner_agent_id == agent_id, AgentNote.room_id == room_id)
            )
        )
        .scalars()
        .all()
    )
    return [NoteItem(id=n.id, content=n.text) for n in rows]


async def _visible_objections(
    session: AsyncSession,
    *,
    room_id: str,
    agent_id: str,
    is_member: bool,
    visible_claim_ids: set[str],
) -> list[ObjectionItem]:
    rows = (
        (
            await session.execute(
                select(Objection)
                .join(Claim, Claim.id == Objection.target_claim_id)
                .where(Claim.room_id == room_id)
            )
        )
        .scalars()
        .all()
    )
    items: list[ObjectionItem] = []
    for o in rows:
        if o.target_claim_id not in visible_claim_ids:
            continue  # isolation: never leak a claim's objection metadata
        text = o.rationale or o.typed_issue
        items.append(ObjectionItem(id=o.id, target_claim_id=o.target_claim_id, text=text))
    return items


async def _visible_passages(
    session: AsyncSession, *, agent_id: str, room_id: str, run_id: str
) -> list[PassageItem]:
    """Passages the agent may read: room/run grants that are team-shared
    (``owner_agent_id`` NULL) or specific to this agent (§10.3 isolation
    through ``source_access_grants``)."""
    rows = (
        (
            await session.execute(
                select(Passage)
                .join(SourceAccessGrant, SourceAccessGrant.source_version_id == Passage.source_version_id)
                .where(
                    SourceAccessGrant.room_id == room_id,
                    or_(
                        SourceAccessGrant.run_id.is_(None),
                        SourceAccessGrant.run_id == run_id,
                    ),
                    or_(
                        SourceAccessGrant.owner_agent_id.is_(None),
                        SourceAccessGrant.owner_agent_id == agent_id,
                    ),
                )
            )
        )
        .scalars()
        .all()
    )
    return [
        PassageItem(
            source_version_id=p.source_version_id,
            text=p.text,
            focus_offset=p.char_start,
            focus_length=max(0, p.char_end - p.char_start),
            id=p.id,
        )
        for p in rows
    ]


async def _tool_results(session: AsyncSession, *, activation_id: str) -> list[ToolResultItem]:
    rows = (
        (
            await session.execute(
                select(ToolCall).where(ToolCall.activation_id == activation_id).order_by(ToolCall.id)
            )
        )
        .scalars()
        .all()
    )
    items: list[ToolResultItem] = []
    for tc in rows:
        if tc.result is None:
            if tc.outcome is ToolOutcome.denied:
                # ADR-0080: denied calls previously persisted with result=NULL
                # and were skipped here — the model saw neither error nor
                # results and re-issued the identical call every turn (IE-1:
                # 33 denied web_search calls, 12+ post announcement loop).
                # Render the SAME fixed, code-keyed message the audit path
                # emits (deny(): "social_policy: <code>") — no record
                # contents, §8.4 discipline preserved. The model can now
                # pivot instead of looping on an invisible denial.
                items.append(
                    ToolResultItem(
                        tool_name=tc.tool_name,
                        # deny() is typed to DenialCode; the persisted
                        # denial_reason is a free-form machine code
                        # (e.g. "tool_not_authorized", "fetch_failed",
                        # "read_cap_exceeded"). Same fixed shape, works for
                        # any reason: "social_policy: <code>".
                        result_text=f"social_policy: {tc.denial_reason or 'tool_not_authorized'}",
                    )
                )
            continue
        try:
            text = json.dumps(tc.result, ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError):
            text = str(tc.result)
        items.append(ToolResultItem(tool_name=tc.tool_name, result_text=text))
    return items


async def _latest_synthesis_repair(session: AsyncSession, *, activation_id: str) -> str | None:
    """T8.5: trusted repair feedback for the activation's MOST RECENT
    §18.2-rejected ``submit_synthesis`` (its stable reason codes), or None.

    The controller persists the reason codes in the rejected outcome's
    ``result_ref``; ``machine_reason='validation_error'`` is raised only in
    the synthesis apply path, so a rejected outcome carrying a JSON list in
    ``result_ref`` is unambiguously a failed ``submit_synthesis``. The text is
    trusted server structure (rendered as row 9, not wrapped as data)."""
    row = (
        await session.execute(
            select(ActionOutcome)
            .where(
                ActionOutcome.activation_id == activation_id,
                ActionOutcome.state == "rejected",
                ActionOutcome.machine_reason == "validation_error",
            )
            .order_by(ActionOutcome.decision_number.desc(), ActionOutcome.action_key.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None or row.result_ref is None:
        return None
    try:
        reasons = json.loads(row.result_ref)
    except (TypeError, ValueError):
        return None
    if not isinstance(reasons, list) or not reasons:
        return None
    return synthesis_repair_text(reasons)


async def load_context_inputs(
    session: AsyncSession,
    *,
    room_id: str,
    run_id: str,
    activation_id: str,
    agent_id: str,
    role: Role,
    platform_instructions: str,
    action_schema: str,
    own_standing_enabled: bool = False,
    standing_ranking_enabled: bool = False,
) -> tuple[ContextInputs, ModelProfileVersion]:
    """Build visibility-filtered :class:`ContextInputs` for one decision.

    Returns the inputs plus the activation's frozen model profile version
    (window limits + sampling knobs for the gateway step).
    """
    is_member = await _member_of_room(session, room_id, agent_id)
    run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()

    member = (
        await session.execute(
            select(RunMember).where(RunMember.run_id == run_id, RunMember.agent_id == agent_id)
        )
    ).scalar_one_or_none()
    if member is None:
        raise ValueError(f"agent {agent_id} is not a member of run {run_id}")

    profile: ModelProfileVersion | None = None
    if member.profile_version_id is not None:
        profile = (
            await session.execute(
                select(ModelProfileVersion).where(ModelProfileVersion.id == member.profile_version_id)
            )
        ).scalar_one_or_none()
    if profile is None:
        raise ValueError(f"agent {agent_id} has no frozen model profile version on run {run_id}")

    claims = await _visible_claims(session, room_id=room_id, agent_id=agent_id, is_member=is_member)
    raw_posts: dict[str, Post] = {}
    posts = await _visible_posts(
        session, room_id=room_id, agent_id=agent_id, is_member=is_member, raw_rows=raw_posts
    )
    notes = await _visible_notes(session, agent_id=agent_id, room_id=room_id)
    objections = await _visible_objections(
        session,
        room_id=room_id,
        agent_id=agent_id,
        is_member=is_member,
        visible_claim_ids={c.id for c in claims},
    )
    passages = await _visible_passages(session, agent_id=agent_id, room_id=room_id, run_id=run_id)
    tool_results = await _tool_results(session, activation_id=activation_id)
    # T8.5 / §18.3: if this activation's synthesis was §18.2-rejected, feed
    # the reason codes back as trusted repair feedback so the NEXT decision
    # re-emits informed (without it the model repeats the same error until
    # the decision budget runs out — RERUN 2). Only the synthesizer can have
    # such an outcome, so the query is gated on the role (inert otherwise).
    repair_feedback = (
        await _latest_synthesis_repair(session, activation_id=activation_id)
        if role is Role.synthesizer
        else None
    )

    run_frame: dict[str, Any] = {
        "run_id": run.id,
        "phase": run.phase,
        "phase_generation": run.phase_generation,
        "round": run.round,
        "budget": run.budget,
        "spent": run.spent,
    }
    config = dict(run.config_snapshot or {})
    if isinstance(config, dict):
        run_frame["topic"] = config.get("topic", "")
        run_frame["assignment"] = config.get("assignment", "")
    else:  # pragma: no cover - config_snapshot is typed JSONB dict
        run_frame["topic"] = ""
        run_frame["assignment"] = ""
    assignment = str(run_frame.pop("assignment", "") or "") or None

    # SDX T3.3/T3.4 (spec §7.3/§12.2): operator-only context-inspection
    # record — per-item ``selection_reason``, dropped items and the operator
    # echo rate (agents never see these strings).
    sdx_excluded: list[dict[str, Any]] = []
    if run.kind == RunKind.FORUM_SESSION.value:
        # ADR-0066 D3: a forum session's phase is a ForumPhase, NOT the
        # research Phase — ``Phase(run.phase)`` would raise ValueError (the
        # exact crash the ADR describes). The permitted set is the
        # participant's stored permission flags (SOC 4.2), not the research
        # ``authorized_tools(role, phase)`` matrix, and the role line is the
        # forum role (participant/observer), not the frozen research role.
        participation = member.forum_participation or {}
        forum_role, permissions = participation_identity(participation or None)
        permitted = sorted(
            action
            for action in FORUM_ACTIONS
            if forum_action_allowed(
                action,
                kind=RunKind.FORUM_SESSION,
                phase=run.phase,
                role=forum_role,
                permissions=permissions,
            )[0]
        )
        role_instructions = forum_role.value
        # ADR-0083 (B′-platform): a bound debate seat is this member's STANDING
        # identity — rendered into the role-instructions line at EVERY
        # activation (frozen in the member's participation dict, never an
        # overridable round-1 broadcast). "Your seat" becomes who you ARE, so
        # "sign your seat" = "sign your own name". Gated on presence: a
        # non-debate member (no ``seat`` in participation) keeps the
        # byte-identical "participant" line — zero blast radius on every other
        # forum (no flag, no compose-env, no schema default).
        seat = participation.get("seat")
        if seat:
            role_instructions = (
                f"{forum_role.value}\n"
                f"Your assigned debate seat is: {seat}. You ARE the {seat} on this "
                f"forum. Sign every contribution as the {seat}, hold that seat for "
                f"the whole session, and do NOT post from any other seat or as a "
                f"general participant — {seat} is your identity here, not a claim "
                f"to make."
            )
            # ADR-0083 extension (EXP REQ 02): a per-seat standing brief
            # rides INSIDE the seat's identity block — visible only to this
            # member's activations, never in the shared framing post.
            seat_brief = participation.get("seat_brief")
            if seat_brief:
                role_instructions += (
                    f"\n\nSTANDING BRIEF (yours alone — do not assume other seats "
                    f"have seen it):\n{seat_brief}"
                )
        # Surface the forum's ACTIONABLE structure (IDs + state only — full
        # content is read via ``forum_read``) into the trusted run frame so the
        # model knows which threads/proposals/ballots exist without a new
        # ContextInputs section. Server structure, not untrusted content.
        run_frame["forum"] = await _forum_structure(session, room_id=run.room_id)
        # SDX S1 (T1.5, ADR-SDX-001): the agent's FROZEN participation-role
        # duties (spec §3.4), rendered as a trusted instruction section from
        # the session snapshot — membership + bodies never come from live
        # rows or peer content. Absent when the agent holds no duty role.
        sdx_snap = (run.forum_policy_snapshot or {}).get("sdx") or {}
        duties = sdx_snap.get("roles", {}).get(agent_id) or []
        duty_lines = [f"[{r['role_key']} role] {r['instruction']}" for r in duties if r.get("instruction")]
        if duty_lines:
            run_frame["role_duties"] = duty_lines
        # SDX T3.3/T3.4 (spec §7.3 + §12.2, ADR-SDX-007): the session-level
        # gate is the FROZEN snapshot marker (ADR-SDX-001: the session
        # boundary is the boundary — a session opened with the flag off never
        # applies dynamics even if an effect row lingers from an earlier
        # flag-on session; the flag-off context stays byte-identical to
        # SRC-1.0). The attention dashboard orders the room posts the agent
        # sees (hub cap / bridge quota from the room's CURRENT active effect
        # rows), operator posts render with the non-directive framing (§6.6),
        # and the standing priors (own counts + room aggregates only, §6.5)
        # join the trusted run frame. The per-item ``selection_reason``,
        # dropped items and the echo rate are operator-only inspection
        # records — agents are never told which intervention shaped the
        # dashboard (spec line 588).
        if sdx_snap.get("enabled"):
            posts, sdx_excluded, sdx_priors = await _sdx_dashboard(
                session,
                room_id=room_id,
                run_id=run_id,
                agent_id=agent_id,
                posts=posts,
                raw=raw_posts,
                standing_ranking_enabled=standing_ranking_enabled,
            )
            if sdx_priors:
                run_frame["sdx_priors"] = sdx_priors
            # SDX S5 (T5.3 / spec §12.2): the agent's OWN standing summary
            # (counts only, bounded rates; no composite, no peer standing),
            # gated by the separate AGORA_SDX_OWN_STANDING operator flag (off
            # by default — G5 decides from the eval report).
            if own_standing_enabled:
                own_lines = await _sdx_own_standing(session, room_id=room_id, agent_id=agent_id)
                if own_lines:
                    run_frame["sdx_own_standing"] = own_lines
            # SDX §11.1: the moderation family is permitted (pure gate) for
            # POST-capable members when the flag is on — the schema teaches
            # them and the controller's policy gate enforces them (state
            # checks: steward/reviewer/author-once, in the service).
            permitted = sorted(
                set(permitted)
                | {
                    a
                    for a in SDX_MODERATION_ACTIONS
                    if forum_action_allowed(
                        a,
                        kind=RunKind.FORUM_SESSION,
                        phase=run.phase,
                        role=forum_role,
                        permissions=permissions,
                        sdx_enabled=True,
                    )[0]
                }
            )
            # spec §8.3: the moderation-review activation's context section —
            # case + target post + thread context + signals + norms version +
            # author case count (standing NEVER included). Absent for every
            # non-review activation (byte-identical context).
            review_ctx = await _sdx_review_context(
                session, room_id=room_id, agent_id=agent_id, activation_id=activation_id
            )
            if review_ctx is not None:
                run_frame["sdx_review"] = review_ctx
    else:
        permitted = sorted(authorized_tools(role, Phase(run.phase)))
        role_instructions = role.value
        if role is Role.investigator:
            # Evidence-backed finding harness (research investigator only):
            # the default duty, so the fetch→cite chain does not depend on
            # frame wording. Only fetch_url creates citable passages, and
            # a citation-less finding is rejected at parse time.
            role_instructions = (
                f"{role.value}\n"
                "Evidence duty: gather evidence first — web_search to find sources, "
                "then fetch_url on a hit (only fetch_url creates citable passages). "
                "Fetch the best hit from your first search before searching again; "
                "only re-search if the fetch failed or returned nothing usable. "
                "Post on your first successful fetch: the decision after a fetch "
                "must be a post/propose_claim using that fetch's passages — do "
                "not fetch a second source before posting the first. You have a "
                "bounded number of decisions; a fetch with no following post is "
                "wasted work. "
                "Post a finding only with at least one citation quoting a fetched "
                "passage, and propose_claim with that passage as evidence. Never "
                "post an uncited assertion."
            )
        elif role is Role.synthesizer:
            # Synthesis duty (research synthesizer, SYNTHESIS phase only):
            # submit_synthesis is an *action*, not a tool — the run frame's
            # authorized_tools lists only library_search/read_passages for
            # verifying claims already in context. Without this the model
            # conflates the two lists and searches instead of submitting
            # (§23 v7 synthesis-yield diagnosis).
            role_instructions = (
                f"{role.value}\n"
                "Synthesis duty: submit_synthesis — as the SOLE action in its "
                "batch — is your job. The run frame's 'authorized_tools' lists "
                "only tools (library_search, read_passages) for verifying "
                "claims already in context; it is NOT a list of permitted "
                "actions. If the claims/evidence sections are empty, submit "
                "an evidence-gap synthesis (empty supported_findings) — do "
                "not search and do not yield."
            )

    inputs = ContextInputs(
        platform_instructions=platform_instructions,
        role_instructions=role_instructions,
        action_schema=action_schema,
        run_frame=run_frame,
        permitted_actions=permitted,
        resource_summary={"run_state": run.state.value},
        assignment=assignment,
        notes=notes,
        claims=claims,
        objections=objections,
        posts=posts,
        passages=passages,
        tool_results=tool_results,
        repair_feedback=repair_feedback,
        excluded=sdx_excluded,
    )
    return inputs, profile


async def _forum_structure(session: AsyncSession, *, room_id: str) -> dict[str, Any]:
    """The forum room's actionable structure for the model's run frame: thread
    IDs + titles, the open/draft proposals (ID + state + version), and the open
    ballots (ID + proposal + version + closes_at). IDs + state only — the model
    reads full content via ``forum_read`` (list_topics / read_proposal /
    read_ballot). Bounded so the frame never blows the window."""
    threads = (
        await session.execute(
            select(Thread.id, Thread.title)
            .where(Thread.room_id == room_id)
            .order_by(Thread.created_at.desc())
            .limit(50)
        )
    ).all()
    proposals = (
        await session.execute(
            select(Proposal.id, Proposal.lifecycle_state, Proposal.current_version, Proposal.active_ballot_id)
            .where(Proposal.room_id == room_id)
            .where(Proposal.lifecycle_state.in_(["draft", "discussion", "ballot_open"]))
            .order_by(Proposal.created_at.desc())
            .limit(30)
        )
    ).all()
    ballots = (
        await session.execute(
            select(Ballot.id, Ballot.proposal_id, Ballot.proposal_version, Ballot.closes_at)
            .join(Proposal, Proposal.id == Ballot.proposal_id)
            .where(Proposal.room_id == room_id)
            .where(Ballot.state == "open")
            .order_by(Ballot.closes_at.asc())
            .limit(20)
        )
    ).all()
    return {
        "threads": [{"id": r.id, "title": r.title} for r in threads],
        "proposals": [
            {
                "id": r.id,
                "state": r.lifecycle_state,
                "version": r.current_version,
                "open_ballot": r.active_ballot_id,
            }
            for r in proposals
        ],
        "ballots": [
            {
                "id": r.id,
                "proposal_id": r.proposal_id,
                "proposal_version": r.proposal_version,
                "closes_at": str(r.closes_at),
            }
            for r in ballots
        ],
    }


def model_settings_for(profile: ModelProfileVersion) -> dict[str, Any]:
    """Sampling knobs from the frozen profile — never secrets (§10.2).

    ADR-0078: the §7 lattice (top_k, min_p, penalties, seed, template kwargs)
    is emitted ONLY when set (not NULL). Existing profiles leave those columns
    NULL, so their outbound payload is byte-identical to pre-lattice —
    spec §3.9 ("never assert a setting you did not request") and CFG-002/003
    (a profile maps to exactly its declared sampling).
    """
    settings: dict[str, Any] = {
        "temperature": profile.temperature,
        "top_p": profile.top_p,
        "max_tokens": profile.output_limit,
        "output_mode": profile.output_mode.value,
    }
    if profile.top_k is not None:
        settings["top_k"] = profile.top_k
    if profile.min_p is not None:
        settings["min_p"] = profile.min_p
    if profile.repeat_penalty is not None:
        settings["repeat_penalty"] = profile.repeat_penalty
    if profile.presence_penalty is not None:
        settings["presence_penalty"] = profile.presence_penalty
    if profile.frequency_penalty is not None:
        settings["frequency_penalty"] = profile.frequency_penalty
    if profile.seed is not None:
        settings["seed"] = profile.seed
    if profile.chat_template_kwargs is not None:
        settings["chat_template_kwargs"] = dict(profile.chat_template_kwargs)
    return settings
