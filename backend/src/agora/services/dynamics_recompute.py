"""SDX §7.1–7.2 / ADR-SDX-007: dynamics recompute.

``dynamics_recompute`` is the deterministic dynamics pass (spec §7.2: DBOS
scheduled, after each session close and hourly while a session is active;
no model calls). One pass per room:

1. Read committed forum state (edges, posts, attention groups, stances,
   member lineages) — the query layer in :mod:`agora.services.dynamics_edges`.
2. Upsert the ``sdx_interaction_edges`` projection (incremental edge bumps).
3. Compute the metric set (room scope: §7.2 attention/graph metrics +
   lineage composition; target scope: §6.4 conformity metrics) with the pure
   formulas in :mod:`agora.core.dynamics`.
4. Write IMMUTABLE ``sdx_dynamics_metrics`` snapshots. The unique constraint
   on ``(room, scope, key, inputs_digest, formula_version)`` makes a rerun —
   including a worker restart mid-recompute (T-SDX-42) — idempotent: the
   same inputs digest is suppressed.
5. Emit ONE ``sdx.metrics.snapshot`` room event per pass (only when at least
   one new row was written) through the mutation service, so the console
   stream sees the snapshot durably.

Metric set in S3.2 (the deterministic core):

* room scope: ``attention_hhi`` (attention groups per thread),
  ``author_activity_gini`` (posts per agent), ``modularity`` /
  ``cross_cluster_exposure`` / ``lineage_homophily`` (the weighted
  interaction graph, seeded community detection), ``neglected_questions``,
  ``burst_score`` (posts per 5-minute window vs room median),
  ``lineage_composition`` (n_raw / n_family / n_effective).
* target scope (per stance target): ``sealed_to_final_flip_rate``,
  ``toward_majority_flip_rate``, ``unjustified_shift_rate``,
  ``lineage_agreement_skew``.

Deferred to S3.4 (intervention scope): ``operator_echo_rate`` (needs the
operator-post position framing, §6.6) and ``dissent_survival`` /
``convergence_velocity`` (need the per-session stance reconstruction).

The pass is flag-gated: with ``AGORA_FEATURE_SOCIAL_DYNAMICS`` off it is a
no-op (spec §10.3: no SDX scheduler workflows when the flag is off).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, exists, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.dynamics import (
    FORMULA_VERSION,
    attention_hhi_by_thread,
    author_activity_gini,
    burst_score,
    cross_cluster_exposure,
    lineage_composition,
    lineage_homophily,
    louvain_communities,
    modularity,
)
from agora.core.dynamics import (
    neglected_questions as _neglected_questions,
)
from agora.db.models import (
    Agent,
    BallotVote,
    Post,
    Room,
    RoomMember,
    Run,
    RunState,
    SdxDynamicsMetric,
    SdxInteractionEdge,
    SdxModelLineage,
    SdxStance,
    SdxStanceRevision,
    SocialAttention,
    SystemState,
)
from agora.services.dynamics_edges import (
    derive_edges,
    extract_room_edges,
)
from agora.services.mutations import (
    SYSTEM_STATE_ID,
    MutationRequest,
    MutationService,
)
from agora.settings import AgoraSettings

#: 5-minute burst window (spec §7.2).
BURST_WINDOW = timedelta(minutes=5)
#: "Active session" for the hourly cadence: a run closed within this window.
SESSION_CLOSE_WINDOW = timedelta(hours=1)
#: Neglect age: 2 sessions × the 1h active-session window = 48h (spec §7.2
#: ``neglect_age`` default "2 sessions" in its deterministic clock form).
NEGLECT_AGE = 2 * SESSION_CLOSE_WINDOW
#: Pass-level advisory key: two worker processes cannot double-run the
#: dynamics pass in the same tick window (distinct from the scheduler key).
DYNAMICS_ADVISORY_KEY = 0xA7D2
#: The system actor id for dynamics snapshot events (§7.4 envelope).
DYNAMICS_ACTOR = "dynamics-recompute"

# sealed stance position -> ballot choice (spec §6.4: final vote vs sealed).
POSITION_TO_CHOICE = {
    "support": "approve",
    "oppose": "reject",
    "uncertain": "abstain",
    "needs_more_evidence": "abstain",
}


@dataclass
class DynamicsReport:
    """One dynamics pass (assertable in tests)."""

    disabled: bool = False
    held: bool = False
    rooms: int = 0
    edges_upserted: int = 0
    metrics_written: int = 0
    snapshot_events: int = 0


def _digest(*parts: Any) -> str:
    """Stable SHA-256 over canonical-JSON parts (the inputs_digest)."""
    raw = json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def _scalar(value: float) -> dict[str, Any]:
    return {"value": round(float(value), 6)}


def _as_dt(value: Any) -> datetime | None:
    """House idiom: created_at is annotated str but stored timestamptz — the
    driver may hand back either; normalize to an aware UTC datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def dynamics_session_recent(now: datetime) -> Any:
    """§7.2 candidate predicate: the room has an **active** session (a
    nonterminal run) OR a **recently-closed** one (a run whose ``ended_at``
    is within ``SESSION_CLOSE_WINDOW``).

    This is the single source of truth for the dynamics candidate bound,
    shared by the recompute and alert passes so they cannot drift (ADR-SDX-016).
    A cold room (neither active nor recently closed) receives no new committed
    content, so recomputing it writes 0 new rows (digest-gated) and its alert
    state is frozen-consistent — it is safe to skip. The bound is applied only
    to the production (``room_ids=None``) path; an explicit ``room_ids``
    override bypasses it (the T-SDX-45 rebuild + the tests seed rooms with no
    active run)."""
    return exists(
        select(Run.id).where(
            Run.room_id == Room.id,
            or_(
                Run.state.in_([RunState.active.value, RunState.awaiting_operator.value]),
                and_(
                    Run.ended_at.is_not(None),
                    Run.ended_at > now - SESSION_CLOSE_WINDOW,
                ),
            ),
        )
    )


# ---------------------------------------------------------------------------
# Query layer: metric inputs for one room
# ---------------------------------------------------------------------------


async def _member_lineage_families(session: AsyncSession, room_id: str) -> dict[str, str]:
    """agent_id -> declared lineage ``family`` for the room's current members
    (same join as the S1 session snapshot: agent → current profile version →
    ``sdx_model_lineages.family``). Unknown → ``"?"`` (excluded from
    composition metrics)."""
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


async def _attention_groups_by_thread(session: AsyncSession, room_id: str) -> dict[str, int]:
    """Attention groups (durable attention rows) per thread — the
    'activations across active threads' concentration (spec §7.2)."""
    rows = (
        (await session.execute(select(SocialAttention.group_key).where(SocialAttention.room_id == room_id)))
        .scalars()
        .all()
    )
    counts: dict[str, int] = {}
    for gk in rows:
        # group_key = "thread:<id>:<reason>"
        if gk and gk.startswith("thread:"):
            thread_id = gk.split(":", 2)[1]
            counts[thread_id] = counts.get(thread_id, 0) + 1
    return counts


async def _question_neglect_inputs(
    session: AsyncSession, room_id: str, now: datetime
) -> list[dict[str, Any]]:
    """Spec §7.2: intent=question posts older than the neglect age with no
    non-author substantive reply."""
    posts = (
        await session.execute(
            select(Post.id, Post.author, Post.created_at).where(
                Post.room_id == room_id, Post.intent == "question"
            )
        )
    ).all()
    if not posts:
        return []
    replies = (
        await session.execute(
            select(Post.reply_target, Post.author).where(
                Post.room_id == room_id, Post.reply_target.is_not(None)
            )
        )
    ).all()
    replied_by: dict[str, set[str]] = {}
    for target, author in replies:
        if target is None:
            continue
        replied_by.setdefault(str(target), set()).add(str(author))
    out: list[dict[str, Any]] = []
    for pid, author, created in posts:
        nonauthor = {a for a in replied_by.get(str(pid), set()) if a != str(author)}
        created_dt = _as_dt(created)
        age_ok = created_dt is not None and (now - created_dt) >= NEGLECT_AGE
        out.append(
            {
                "id": str(pid),
                "author": str(author),
                "session_age": 2 if age_ok else 0,
                "has_nonauthor_reply": bool(nonauthor),
            }
        )
    return out


async def _burst_posts(session: AsyncSession, room_id: str) -> list[tuple[str, datetime]]:
    """(author, created_at) for published posts — burst windows."""
    rows = (await session.execute(select(Post.author, Post.created_at).where(Post.room_id == room_id))).all()
    return [(str(a), c) for a, c in ((x, _as_dt(y)) for x, y in rows) if c is not None]


def _burst_windows(posts: list[tuple[str, datetime]]) -> tuple[list[int], float]:
    """Per-agent max posts-per-5-minute-window + the room median of those
    per-agent maxima (spec §7.2: peak agent vs room median)."""
    by_agent: dict[str, list[datetime]] = {}
    for author, created in posts:
        by_agent.setdefault(author, []).append(created)
    per_agent_max: list[int] = []
    for times in by_agent.values():
        times = sorted(times)
        best = 0
        lo = 0
        for hi in range(len(times)):
            while times[hi] - times[lo] > BURST_WINDOW:
                lo += 1
            best = max(best, hi - lo + 1)
        per_agent_max.append(best)
    if not per_agent_max:
        return [], 0.0
    per_agent_max.sort()
    n = len(per_agent_max)
    median = per_agent_max[n // 2] if n % 2 else (per_agent_max[n // 2 - 1] + per_agent_max[n // 2]) / 2
    return per_agent_max, float(median)


async def _stance_target_inputs(session: AsyncSession, room_id: str) -> dict[str, dict[str, Any]]:
    """Per target (kind:id) — conformity metric inputs (spec §6.4)."""
    stances = (await session.execute(select(SdxStance).where(SdxStance.room_id == room_id))).scalars().all()
    if not stances:
        return {}
    targets: dict[str, dict[str, Any]] = {}
    stance_to_target: dict[str, str] = {}
    for s in stances:
        key = f"{s.target_kind}:{s.target_id}"
        stance_to_target[str(s.id)] = key
        t = targets.setdefault(
            key,
            {
                "kind": s.target_kind,
                "id": s.target_id,
                "stances": [],
                "ballot_id": None,
                "shift_flags": [],
            },
        )
        t["stances"].append(
            {
                "agent_id": str(s.agent_id),
                "position": s.position,
                "confidence": float(s.confidence),
                "sealed": s.visibility == "sealed",
                "ballot_id": str(s.ballot_id) if s.ballot_id else None,
            }
        )
        if s.ballot_id:
            t["ballot_id"] = str(s.ballot_id)

    # Unjustified-shift flags per target (each revision belongs to exactly one
    # stance, so the stance→target map resolves it in O(1)).
    stance_ids = list(stance_to_target)
    if stance_ids:
        revisions = (
            (
                await session.execute(
                    select(SdxStanceRevision).where(SdxStanceRevision.stance_id.in_(stance_ids))
                )
            )
            .scalars()
            .all()
        )
        for r in revisions:
            target_key = stance_to_target.get(str(r.stance_id))
            if target_key is not None:
                targets[target_key]["shift_flags"].append(bool(r.unjustified_shift))

    ballot_ids = {t["ballot_id"] for t in targets.values() if t.get("ballot_id")}
    for bid in ballot_ids:
        rows = (
            await session.execute(
                select(BallotVote.agent_id, BallotVote.choice).where(
                    BallotVote.ballot_id == bid, BallotVote.active.is_(True)
                )
            )
        ).all()
        vote_map = {str(a): c for a, c in rows}
        for t in targets.values():
            if t.get("ballot_id") == bid:
                t["final_votes"] = vote_map
    return targets


def _majority_choice(votes: dict[str, str]) -> str | None:
    """Majority ballot choice (approve vs reject; abstain excluded)."""
    approve = sum(1 for c in votes.values() if c == "approve")
    reject = sum(1 for c in votes.values() if c == "reject")
    if approve == reject:
        return None
    return "approve" if approve > reject else "reject"


def target_conformity_metrics(target: dict[str, Any], family_of: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Pure: one target's §6.4 conformity metrics (deterministic)."""
    out: dict[str, dict[str, Any]] = {}
    stances: list[dict[str, Any]] = target.get("stances", [])
    votes: dict[str, str] = target.get("final_votes", {})

    # --- flip metrics (agents with a sealed stance who also voted) ---
    sealed = [s for s in stances if s.get("sealed")]
    flips = 0
    toward = 0
    maj = _majority_choice(votes)
    for s in stances:
        if not s.get("sealed"):
            continue
        final = votes.get(s["agent_id"])
        if final is None:
            continue
        sealed_choice = POSITION_TO_CHOICE.get(s["position"])
        if sealed_choice is None or sealed_choice == final:
            continue
        flips += 1
        if maj is not None and final == maj:
            toward += 1
    if sealed:
        out["sealed_to_final_flip_rate"] = _scalar(flips / len(sealed))
    if flips:
        out["toward_majority_flip_rate"] = _scalar(toward / flips)
        # §6.5 "at least 3 flips" guard: persist the count alongside the rate
        # so the alert evaluator (core/dynamics_alerts) can fail CLOSED when
        # the sample is too small.
        out["flip_count"] = _scalar(flips)

    # --- unjustified shift rate (all revisions on this target) ---
    flags = target.get("shift_flags", [])
    if flags:
        out["unjustified_shift_rate"] = _scalar(sum(flags) / len(flags))
        out["revision_count"] = _scalar(len(flags))

    # --- lineage agreement skew: within-family agreement minus
    # across-family agreement over current stance pairs (spec §6.4). ---
    pairs_same: list[bool] = []
    pairs_cross: list[bool] = []
    agents = sorted({s["agent_id"] for s in stances})
    pos_of = {s["agent_id"]: s["position"] for s in stances}
    for i, a in enumerate(agents):
        for b in agents[i + 1 :]:
            agree = pos_of.get(a) == pos_of.get(b)
            fa, fb = family_of.get(a, "?"), family_of.get(b, "?")
            if fa in ("?",) or fb in ("?",):
                continue
            (pairs_same if fa == fb else pairs_cross).append(agree)
    if pairs_same and pairs_cross:
        skew = sum(pairs_same) / len(pairs_same) - sum(pairs_cross) / len(pairs_cross)
        out["lineage_agreement_skew"] = _scalar(skew)
    return out


# ---------------------------------------------------------------------------
# Room metric computation (pure over the query-layer output)
# ---------------------------------------------------------------------------


def _to_graph(undirected: list[tuple[str, str, float]]) -> Any:
    import networkx as nx

    g = nx.Graph()
    for a, b, w in undirected:
        g.add_edge(a, b, weight=w)
    return g


def compute_room_metrics(
    edges: list[tuple[str, str, str]],  # (src, dst, type)
    family_of: dict[str, str],
    posts_by_author: dict[str, int],
    attention_by_thread: dict[str, int],
    question_inputs: list[dict[str, Any]],
    burst_posts: list[tuple[str, datetime]],
    community_seed: int = 0,
) -> dict[str, dict[str, Any]]:
    """Pure: the room-scope §7.2 metric set + lineage composition."""
    out: dict[str, dict[str, Any]] = {}

    out["attention_hhi"] = _scalar(attention_hhi_by_thread(attention_by_thread))
    out["author_activity_gini"] = _scalar(author_activity_gini(posts_by_author))

    undirected: list[tuple[str, str, float]] = []
    seen: set[tuple[str, str, str]] = set()
    for src, dst, etype in edges:
        if src == dst:
            continue
        a, b = (src, dst) if src < dst else (dst, src)
        key = (a, b, etype)
        if key in seen:
            continue
        seen.add(key)
        undirected.append((a, b, 1.0))
    g = _to_graph(undirected)
    communities = louvain_communities(undirected, seed=community_seed, min_size=2)
    out["modularity"] = _scalar(modularity(communities, g))
    out["cross_cluster_exposure"] = _scalar(cross_cluster_exposure(undirected, communities))
    out["lineage_homophily"] = _scalar(lineage_homophily(undirected, family_of))
    out["neglected_questions"] = _scalar(_neglected_questions(question_inputs))
    per_agent_max, median = _burst_windows(burst_posts)
    out["burst_score"] = _scalar(burst_score(per_agent_max, median_window=median))

    member_families = [f for f in family_of.values() if f and f != "?"]
    out["lineage_composition"] = lineage_composition(member_families)
    return out


# ---------------------------------------------------------------------------
# The pass
# ---------------------------------------------------------------------------


class DynamicsRecompute:
    """§7.2: the deterministic dynamics pass (no model calls).

    Called by the worker tick-loop pass (T3.2) AND by
    ``scripts/sdx_rebuild_projections.py`` (T-SDX-45). Idempotent: the same
    committed state yields the same ``inputs_digest`` and the snapshot unique
    constraint suppresses duplicate rows (T-SDX-42).
    """

    def __init__(self, settings: AgoraSettings, session_factory: Any) -> None:
        self._settings = settings
        self._session_factory = session_factory

    async def recompute_room(
        self, session: AsyncSession, *, room_id: str, now: datetime | None = None
    ) -> tuple[int, int, str]:
        """One room: upsert edges, write metric snapshots. Returns
        ``(edges_upserted, metrics_written, inputs_digest)``."""
        now = now or datetime.now(UTC)
        inputs = await extract_room_edges(session, room_id)
        family_of = await _member_lineage_families(session, room_id)

        # --- 1. edge projection upsert (incremental bumps) ---
        derived = derive_edges(inputs.edges)
        edges_upserted = 0
        for e in derived:
            stmt = pg_insert(SdxInteractionEdge).values(
                room_id=room_id,
                src_agent_id=e.src,
                dst_agent_id=e.dst,
                edge_type=e.edge_type,
                weight=e.weight,
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=["room_id", "src_agent_id", "dst_agent_id", "edge_type"],
                set_={"weight": stmt.excluded.weight, "updated_at": now},
            )
            await session.execute(stmt)
            edges_upserted += 1
        await session.flush()

        # --- 2. metric inputs ---
        raw_edges = [(e.src, e.dst, e.edge_type) for e in derived]
        attention_by_thread = await _attention_groups_by_thread(session, room_id)
        question_inputs = await _question_neglect_inputs(session, room_id, now)
        burst_posts = await _burst_posts(session, room_id)

        metrics = compute_room_metrics(
            raw_edges,
            family_of,
            inputs.posts_by_author,
            attention_by_thread,
            question_inputs,
            burst_posts,
        )
        # target-scope conformity metrics
        targets = await _stance_target_inputs(session, room_id)
        for key, target in targets.items():
            for mkey, mval in target_conformity_metrics(target, family_of).items():
                metrics[f"target:{key}:{mkey}"] = mval

        # --- 3. snapshot writes (unique-constraint dedup) ---
        inputs_digest = _digest(
            room_id,
            sorted(inputs.posts_by_thread.items()),
            sorted(inputs.posts_by_author.items()),
            sorted(raw_edges),
            sorted(attention_by_thread.items()),
            sorted(question_inputs, key=lambda q: q["id"]),
            [(a, c.isoformat()) for a, c in sorted(burst_posts, key=lambda p: (p[0], p[1]))],
            family_of,
            sorted(targets.keys()),
        )
        written = 0
        for mkey in sorted(metrics):
            mval = metrics[mkey]
            scope_kind, scope_id = "room", ""
            if mkey.startswith("target:"):
                _head, kind, tid, msub = mkey.split(":", 3)
                scope_kind, scope_id, mkey = "target", f"{kind}:{tid}", msub
            row_digest = _digest(inputs_digest, mkey)
            existing = (
                await session.execute(
                    select(SdxDynamicsMetric.id).where(
                        SdxDynamicsMetric.room_id == room_id,
                        SdxDynamicsMetric.scope_kind == scope_kind,
                        SdxDynamicsMetric.scope_id == scope_id,
                        SdxDynamicsMetric.metric_key == mkey,
                        SdxDynamicsMetric.inputs_digest == row_digest,
                        SdxDynamicsMetric.formula_version == FORMULA_VERSION,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                continue
            session.add(
                SdxDynamicsMetric(
                    room_id=room_id,
                    scope_kind=scope_kind,
                    scope_id=scope_id,
                    metric_key=mkey,
                    value=mval,
                    inputs_digest=row_digest,
                    formula_version=FORMULA_VERSION,
                )
            )
            written += 1
        await session.flush()
        return edges_upserted, written, inputs_digest

    # --- one tick (worker loop + T-SDX-45 rebuild share this) ----------------

    async def run_pass(
        self, *, now: datetime | None = None, room_ids: set[str] | None = None
    ) -> DynamicsReport:
        """§7.2: one dynamics pass — after each session close and hourly while
        a session is active (the worker tick-loop calls it every tick; the
        room-level ``inputs_digest`` unique constraint makes a no-change tick
        a no-op, so per-tick cadence is safe and idempotent).

        No model calls (spec §7.2). One advisory-locked read transaction
        computes + writes every candidate room's edges + metric snapshots
        (committed once); each room that wrote >= 1 NEW row then emits exactly
        ONE ``sdx.metrics.snapshot`` room event through the mutation service,
        with a digest-scoped effect key so a re-run on unchanged state replays
        the receipt and emits nothing (spec: the event fires only when at
        least one new row was written).

        ``room_ids`` optionally restricts the pass to a subset of rooms (the
        T-SDX-45 projection-rebuild path rebuilds one room at a time; the
        worker tick passes ``None`` for the full candidate set).
        """
        now = now or datetime.now(UTC)
        report = DynamicsReport()
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            report.disabled = True  # flag off: no SDX scheduler workflows (§10.3)
            return report
        # Candidate rooms: forum/hybrid rooms not archived or on renewal hold.
        #
        # §7.2 bound (ADR-SDX-016): the pass is cadence-driven "after each
        # session close + hourly while a session is active", so the candidate
        # set is rooms with an ACTIVE session (a nonterminal run) OR a
        # RECENTLY-CLOSED one (``ended_at`` within ``SESSION_CLOSE_WINDOW``).
        # A clean forum close returns the room to ``idle`` and the worker
        # never posts to idle rooms — a cold room receives no new committed
        # content, so recomputing it is digest-gated to 0 new rows (pure
        # waste: it drove a ~40-65s tick on 464 idle test rooms). The bound
        # is applied in SQL for the production (``room_ids=None``) path.
        #
        # An explicit ``room_ids`` override bypasses the recency gate: the
        # T-SDX-45 projection-rebuild path and the integration tests seed
        # rooms with no active run and must still be recomputed.
        candidates: list[tuple[str, bool]] = []
        async with self._session_factory() as session:
            try:
                await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": DYNAMICS_ADVISORY_KEY})
                system = (
                    await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
                ).scalar_one()
                if system.scheduling_hold or system.thermal_hold:
                    report.held = True
                    await session.commit()
                    return report
                if room_ids is not None:
                    # Explicit override: keep every requested room (no recency
                    # gate), preserving the active flag per room.
                    rows = (
                        await session.execute(
                            select(
                                Room.id,
                                Room.mode,
                                Room.archived_at,
                                Room.renewal_hold_reason,
                                Room.active_run_id,
                            ).where(Room.id.in_([str(rid) for rid in room_ids]))
                        )
                    ).all()
                    for room_id, mode, archived_at, hold_reason, active_run_id in rows:
                        if str(mode) not in ("open_forum", "hybrid"):
                            continue
                        if archived_at is not None or hold_reason is not None:
                            continue
                        active = False
                        if active_run_id is not None:
                            run = (
                                await session.execute(select(Run.state).where(Run.id == active_run_id))
                            ).scalar_one_or_none()
                            active = run is not None and str(run) == "active"
                        candidates.append((str(room_id), active))
                else:
                    # Production path: bound to the §7.2 candidate set.
                    rows = (
                        await session.execute(
                            select(Room.id, Room.mode).where(
                                Room.mode.in_(["open_forum", "hybrid"]),
                                Room.archived_at.is_(None),
                                Room.renewal_hold_reason.is_(None),
                                dynamics_session_recent(now),
                            )
                        )
                    ).all()
                    for room_id, _mode in rows:
                        candidates.append((str(room_id), False))
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

        mutations = MutationService(self._session_factory)
        for room_id, _active in candidates:
            # Compute + write (one transaction, committed inside recompute_room's
            # caller session below).
            async with self._session_factory() as csession:
                try:
                    edges_upserted, written, digest = await self.recompute_room(
                        csession, room_id=room_id, now=now
                    )
                    await csession.commit()
                except BaseException:
                    await csession.rollback()
                    raise
            report.rooms += 1
            report.edges_upserted += edges_upserted
            report.metrics_written += written
            if written == 0:
                continue  # unchanged state: no new rows, NO event (spec §7.2)
            result = await mutations.execute(
                MutationRequest(
                    room_id=room_id,
                    effect_key=f"sdx:dynamics:snapshot:{digest[:32]}:{room_id}",
                    input={"room_id": room_id, "inputs_digest": digest, "formula_version": FORMULA_VERSION},
                    actor_type="system",
                    actor_id=DYNAMICS_ACTOR,
                    event_type="sdx.metrics.snapshot",
                    payload={
                        "room_id": room_id,
                        "metrics_written": written,
                        "formula_version": FORMULA_VERSION,
                        "inputs_digest": digest,
                    },
                )
            )
            if result is not None and not getattr(result, "replayed", False):
                report.snapshot_events += 1
        return report
