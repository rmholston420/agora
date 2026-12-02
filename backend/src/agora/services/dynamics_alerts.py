"""SDX §4.4/§6.5/§7.2-§7.3/§9.3 / ADR-SDX-007: the dynamics alert +
intervention engine.

Runs as a worker tick-loop pass AFTER ``dynamics_recompute`` (T3.3–T3.5). It
is a deterministic convergence of three surfaces over each candidate room's
CURRENT metric state (no model calls):

1. **Alerts** (``sdx_dynamics_alerts`` state rows). The pure evaluators in
   :mod:`agora.core.dynamics_alerts` decide which alert types are triggered
   by the room's latest metric snapshots + its reaction-ring groups. A
   triggered alert is upserted to ``open``; an ``open`` alert whose condition
   no longer holds is ``resolved``. ``dynamics.alert_opened`` /
   ``dynamics.alert_closed`` fire on state transitions (digest-scoped effect
   keys → idempotent under re-runs / worker restart, T-SDX-26/42).

2. **Interventions** (``sdx_dynamics_effects`` current-effect rows +
   ``sdx_intervention_applications`` immutable audit log). For each open
   alert, the room's approved ``sdx_intervention_policies`` (highest version)
   maps the alert to its interventions (spec §7.3) and gates which are
   enabled. ``applied`` is a function of the policy's ``evaluation_mode``
   (spec §9.3, T-SDX-23): ``off`` → applied, ``shadow`` → computed+logged
   ``would_apply`` (``applied=False``, no live effect), ``alternating`` →
   deterministic on/off per forum session from the recorded seed.
   ``dynamics.intervention_applied`` (+ ``dynamics.cooldown_applied`` for the
   burst cooldown) fire per decision.

The pure core keeps every threshold / ring / policy decision in
``core/dynamics_alerts.py`` (P3 pure-first); this module only does DB I/O and
the digest-scoped event emission. Flag-gated: with
``AGORA_FEATURE_SOCIAL_DYNAMICS`` off it is a no-op (spec §10.3).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.dynamics import FORMULA_VERSION
from agora.core.dynamics_alerts import (
    alternating_active,
    detect_reaction_rings,
    evaluate_lineage_scope,
    evaluate_room_alerts,
    evaluate_target_conformity,
    interventions_for_alert,
)
from agora.db.models import (
    Post,
    PostReaction,
    Room,
    SdxDynamicsAlert,
    SdxDynamicsEffect,
    SdxDynamicsMetric,
    SdxInterventionApplication,
    SdxInterventionPolicy,
    SdxStance,
    SystemState,
    WakeItem,
    WakeState,
)
from agora.services.dynamics_edges import CHILD_RUN_KIND
from agora.services.dynamics_recompute import (
    DYNAMICS_ACTOR,
    DYNAMICS_ADVISORY_KEY,
    SESSION_CLOSE_WINDOW,
    dynamics_session_recent,
)
from agora.services.mutations import (
    SYSTEM_STATE_ID,
    MutationRequest,
    MutationService,
)
from agora.settings import AgoraSettings

#: The default (no-policy) evaluation mode: interventions apply as configured.
DEFAULT_EVALUATION_MODE = "off"


@dataclass
class AlertReport:
    """One alert + intervention pass (assertable in tests)."""

    disabled: bool = False
    held: bool = False
    rooms: int = 0
    alerts_opened: int = 0
    alerts_resolved: int = 0
    interventions_logged: int = 0
    interventions_applied: int = 0


@dataclass
class _RoomCurrent:
    """One room's CURRENT metric state (latest snapshot per key) + ring
    groups — the input to the pure evaluators."""

    metrics: dict[str, dict[str, Any]] = field(default_factory=dict)
    metric_ids: dict[str, str] = field(default_factory=dict)
    ring_groups: tuple[frozenset[str], ...] = ()
    community_sizes: tuple[int, ...] = ()
    targets: dict[str, dict[str, Any]] = field(default_factory=dict)


def _digest(parts: tuple[Any, ...]) -> str:
    import hashlib
    import json

    raw = json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Query layer: the room's CURRENT metric state + ring input
# ---------------------------------------------------------------------------


async def _current_metrics(
    session: AsyncSession, room_id: str
) -> tuple[dict[str, dict[str, Any]], dict[str, str], dict[str, dict[str, Any]]]:
    """The room's LATEST metric snapshot per (scope, key) at the current
    formula version. Returns ``(metrics, metric_ids, targets)`` where
    ``metrics`` maps ``key`` (room scope) or ``target:<kind>:<id>:<sub>`` to
    the snapshot value, ``metric_ids`` maps the same key to the snapshot row
    id (for ``metric_snapshot_ids`` links), and ``targets`` groups target-scope
    metrics per ``<kind>:<id>`` (for the conformity evaluators)."""
    rows = (
        (
            await session.execute(
                select(SdxDynamicsMetric)
                .where(
                    SdxDynamicsMetric.room_id == room_id,
                    SdxDynamicsMetric.formula_version == FORMULA_VERSION,
                )
                .order_by(SdxDynamicsMetric.computed_at, SdxDynamicsMetric.id)
            )
        )
        .scalars()
        .all()
    )
    # Latest per (scope_kind, scope_id, metric_key): iterate in
    # computed_at,id order and let later rows overwrite.
    latest: dict[tuple[str, str, str], SdxDynamicsMetric] = {}
    for r in rows:
        latest[(r.scope_kind, r.scope_id, r.metric_key)] = r
    metrics: dict[str, dict[str, Any]] = {}
    metric_ids: dict[str, str] = {}
    targets: dict[str, dict[str, Any]] = {}
    for (scope_kind, scope_id, mkey), r in latest.items():
        if scope_kind == "room":
            metrics[mkey] = r.value or {}
            metric_ids[mkey] = str(r.id)
        elif scope_kind == "target":
            t = targets.setdefault(scope_id, {})
            t[mkey] = r.value or {}
            metric_ids[f"target:{scope_id}:{mkey}"] = str(r.id)
    return metrics, metric_ids, targets


async def _reaction_map(session: AsyncSession, room_id: str) -> dict[str, list[str]]:
    """reactor agent → [post authors it reacted to] (self excluded) — the
    spec §5.4 reaction-ring input. Published posts only (INV-5: a
    non-terminal child-run post is excluded)."""
    posts = (
        await session.execute(select(Post.id, Post.author, Post.run_id).where(Post.room_id == room_id))
    ).all()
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
    author_of = {str(p.id): str(p.author) for p in posts if str(p.run_id) not in child_run_ids}
    reactions = (
        await session.execute(
            select(PostReaction.post_id, PostReaction.agent_id).where(
                PostReaction.room_id == room_id, PostReaction.enabled.is_(True)
            )
        )
    ).all()
    out: dict[str, list[str]] = {}
    for post_id, agent_id in reactions:
        if str(post_id) not in author_of:
            continue
        dst = author_of[str(post_id)]
        src = str(agent_id)
        if src == dst:
            continue
        out.setdefault(src, []).append(dst)
    return {a: sorted(set(t)) for a, t in out.items()}


async def _community_sizes(session: AsyncSession, room_id: str) -> tuple[int, ...]:
    """Sizes of the room's interaction communities (the modularity alert's
    '>= 2 communities of >= 2 agents' gate, spec §7.2). Reuses the recompute
    graph: derive the current undirected edges from the projection and run
    the same seeded Louvain the metric pass uses (seed 0)."""
    from agora.core.dynamics import louvain_communities
    from agora.services.dynamics_edges import derive_edges, extract_room_edges

    inputs = await extract_room_edges(session, room_id)
    derived = derive_edges(inputs.edges)
    undirected: list[tuple[str, str, float]] = []
    seen: set[tuple[str, str]] = set()
    for e in derived:
        if e.src == e.dst:
            continue
        a, b = (e.src, e.dst) if e.src < e.dst else (e.dst, e.src)
        if (a, b) in seen:
            continue
        seen.add((a, b))
        undirected.append((a, b, 1.0))
    communities = louvain_communities(undirected, seed=0, min_size=2)
    return tuple(sorted((len(c) for c in communities), reverse=True))


async def _ring_groups(session: AsyncSession, room_id: str) -> tuple[frozenset[str], ...]:
    rmap = await _reaction_map(session, room_id)
    return tuple(detect_reaction_rings(rmap))


async def _target_compositions(session: AsyncSession, room_id: str) -> list[tuple[str, dict[str, Any]]]:
    """Spec §4.4 stance-cluster lineage composition per target: a
    ``target:<kind>:<id>`` with >= 3 agreeing agents of a single family is a
    ``low_lineage_diversity`` trigger. Returns (target_key, composition)."""
    stances = (
        await session.execute(
            select(SdxStance.agent_id, SdxStance.target_kind, SdxStance.target_id, SdxStance.position).where(
                SdxStance.room_id == room_id
            )
        )
    ).all()
    if not stances:
        return []
    fam_by_agent = await _member_families(session, room_id)
    by_target: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for agent_id, kind, tid, pos in stances:
        by_target.setdefault((str(kind), str(tid)), []).append((str(agent_id), str(pos)))
    out: list[tuple[str, dict[str, Any]]] = []
    for (kind, tid), members in by_target.items():
        by_pos: dict[str, list[str]] = {}
        for agent_id, pos in members:
            by_pos.setdefault(pos, []).append(agent_id)
        for _pos, agents in by_pos.items():
            agents = sorted(set(agents))
            if len(agents) < 3:
                continue
            fams = [fam_by_agent.get(a, "?") for a in agents]
            fams = [f for f in fams if f and f != "?"]
            n_raw = len(agents)
            n_family = len(set(fams)) if fams else 0
            # n_effective = the §4.4 λ formula (λ=0.25).
            lam = 0.25
            from collections import Counter

            fc = Counter(fams)
            n_eff = sum(1 + lam * (cnt - 1) for cnt in fc.values()) if fams else 0.0
            out.append(
                (
                    f"{kind}:{tid}",
                    {"n_raw": n_raw, "n_family": n_family, "n_effective": round(n_eff, 6)},
                )
            )
    return out


async def _member_families(session: AsyncSession, room_id: str) -> dict[str, str]:
    """agent_id → lineage family (reuses the recompute join)."""
    from agora.services.dynamics_recompute import _member_lineage_families

    return await _member_lineage_families(session, room_id)


async def _peak_burst_agent(session: AsyncSession, room_id: str) -> str | None:
    """The bursting agent (the room's per-agent 5-minute-window peak, spec
    §7.2): the agent with the highest posts-per-window max; the lowest agent
    id breaks ties (deterministic). ``None`` when the room has no posts — the
    burst-cooldown alert cannot fire then anyway (burst_score = 0)."""
    from agora.services.dynamics_recompute import _burst_posts, _burst_windows

    posts = await _burst_posts(session, room_id)
    by_agent: dict[str, list[datetime]] = {}
    for author, created in posts:
        by_agent.setdefault(author, []).append(created)
    best: tuple[int, str] | None = None
    for author in sorted(by_agent):
        per_agent_max, _median = _burst_windows([(author, c) for c in by_agent[author]])
        if not per_agent_max:
            continue
        peak = max(per_agent_max)
        if best is None or peak > best[0]:
            best = (peak, author)
    return best[1] if best is not None else None


# ---------------------------------------------------------------------------
# The pass
# ---------------------------------------------------------------------------


class DynamicsAlertEngine:
    """§4.4/§6.5/§7.2-§7.3/§9.3: the deterministic alert + intervention
    convergence pass (no model calls). Called by the worker tick-loop pass
    after ``dynamics_recompute.run_pass`` (T3.3–T3.5). Idempotent: alert
    state is a function of current metrics; events are digest-scoped; the
    intervention audit is unique-constrained."""

    def __init__(self, settings: AgoraSettings, session_factory: Any) -> None:
        self._settings = settings
        self._session_factory = session_factory

    async def run_pass(self, *, now: datetime | None = None, room_ids: set[str] | None = None) -> AlertReport:
        now = now or datetime.now(UTC)
        report = AlertReport()
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            report.disabled = True
            return report
        candidates = await self._candidates(session_factory=self._session_factory, now=now, room_ids=room_ids)
        mutations = MutationService(self._session_factory)
        for room_id, active_run_id in candidates:
            if room_ids is not None and room_id not in room_ids:
                continue
            state = await self._evaluate_room(
                self._session_factory,
                now=now,
                room_id=room_id,
                active_run_id=active_run_id,
            )
            report.rooms += 1
            for ev in state.opened_events:
                if await self._emit(mutations, room_id, ev, now):
                    report.alerts_opened += 1
            for ev in state.closed_events:
                await self._emit(mutations, room_id, ev, now)
                report.alerts_resolved += 1
            for ev in state.intervention_events:
                if await self._emit(mutations, room_id, ev, now):
                    if ev["event_type"] == "dynamics.intervention_applied" and ev["payload"].get("applied"):
                        report.interventions_applied += 1
                    report.interventions_logged += 1
        return report

    async def _candidates(
        self, *, session_factory: Any, now: datetime, room_ids: set[str] | None = None
    ) -> list[tuple[str, str | None]]:
        """Candidate rooms: the same forum/hybrid active-or-recently-closed
        set the recompute pass uses (spec §7.2, ADR-SDX-016), returning
        (room_id, active_run_id).

        §7.2 bound: only rooms with an ACTIVE session (nonterminal run) or a
        RECENTLY-CLOSED one (``ended_at`` within ``SESSION_CLOSE_WINDOW``).
        A cold room's alert state is frozen-consistent (its latest snapshots
        are unchanged, so the resolve check re-derives the same ``triggered``
        set), so skipping it opens/closes nothing. An explicit ``room_ids``
        override bypasses the recency gate (the recompute override + the
        integration tests seed rooms with no active run)."""
        async with session_factory() as session:
            try:
                await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": DYNAMICS_ADVISORY_KEY})
                system = (
                    await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
                ).scalar_one()
                if system.scheduling_hold or system.thermal_hold:
                    return []
                if room_ids is not None:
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
                else:
                    rows = (
                        await session.execute(
                            select(
                                Room.id,
                                Room.mode,
                                Room.archived_at,
                                Room.renewal_hold_reason,
                                Room.active_run_id,
                            ).where(
                                Room.mode.in_(["open_forum", "hybrid"]),
                                Room.archived_at.is_(None),
                                Room.renewal_hold_reason.is_(None),
                                dynamics_session_recent(now),
                            )
                        )
                    ).all()
                out: list[tuple[str, str | None]] = []
                for room_id, mode, archived_at, hold_reason, active_run_id in rows:
                    if str(mode) not in ("open_forum", "hybrid"):
                        continue
                    if archived_at is not None or hold_reason is not None:
                        continue
                    out.append((str(room_id), str(active_run_id) if active_run_id else None))
                return out
            except BaseException:
                await session.rollback()
                raise

    # --- one room ---------------------------------------------------------

    @dataclass
    class _RoomState:
        opened_events: list[dict[str, Any]] = field(default_factory=list)
        closed_events: list[dict[str, Any]] = field(default_factory=list)
        intervention_events: list[dict[str, Any]] = field(default_factory=list)

    async def _evaluate_room(
        self,
        session_factory: Any,
        *,
        now: datetime,
        room_id: str,
        active_run_id: str | None,
    ) -> _RoomState:
        state = self._RoomState()
        async with session_factory() as session:
            try:
                room = (
                    await session.execute(select(Room).where(Room.id == room_id).with_for_update())
                ).scalar_one_or_none()
                if room is None:
                    return state
                metrics, metric_ids, targets = await _current_metrics(session, room_id)
                rings = await _ring_groups(session, room_id)
                community_sizes = await _community_sizes(session, room_id)
                peak_agent = await _peak_burst_agent(session, room_id)
                policy = await self._current_policy(session, room_id)
                rules = policy.rules if policy else {}
                thresholds = {
                    k: float(v)
                    for k, v in (rules.get("thresholds") or {}).items()
                    if isinstance(v, (int, float))
                }
                open_types = {
                    str(a.alert_type)
                    for a in (
                        (
                            await session.execute(
                                select(SdxDynamicsAlert).where(
                                    SdxDynamicsAlert.room_id == room_id,
                                    SdxDynamicsAlert.status == "open",
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                }

                # --- 1. room-scope alerts ---
                triggered: dict[tuple[str, str], tuple[Any, tuple[str, ...]]] = {}
                for spec in evaluate_room_alerts(
                    metrics, thresholds=thresholds, community_sizes=community_sizes, ring_groups=rings
                ):
                    room_key = (spec.alert_type, spec.scope_id)
                    snap_ids = tuple(metric_ids.get(k, "") for k in spec.metric_keys if metric_ids.get(k))
                    triggered[room_key] = (spec, snap_ids)

                # --- 2. target-scope alerts (conformity + lineage) ---
                for tkey, tmetrics in targets.items():
                    t_spec = evaluate_target_conformity(tmetrics, target_key=tkey, thresholds=thresholds)
                    if t_spec is not None:
                        t_spec.scope_id = tkey
                        tsnaps = tuple(
                            metric_ids.get(f"target:{tkey}:{k}", "")
                            for k in t_spec.metric_keys
                            if metric_ids.get(f"target:{tkey}:{k}")
                        )
                        triggered[("conformity_suspected", tkey)] = (t_spec, tsnaps)
                for tkey, comp in await _target_compositions(session, room_id):
                    l_spec = evaluate_lineage_scope(comp, thresholds=thresholds)
                    if l_spec is not None:
                        l_spec.scope_id = tkey
                        triggered[("low_lineage_diversity", tkey)] = (l_spec, ())

                # --- 3. converge alert state rows ---
                existing = {
                    (str(a.alert_type), a.scope_id): a
                    for a in (
                        (
                            await session.execute(
                                select(SdxDynamicsAlert).where(SdxDynamicsAlert.room_id == room_id)
                            )
                        )
                        .scalars()
                        .all()
                    )
                }
                for (atype, scope_id), (spec, snap_ids) in triggered.items():
                    alert = existing.get((atype, scope_id))
                    if alert is None or alert.status != "open":
                        if alert is not None:  # re-open after resolve
                            alert.status = "open"
                            alert.opened_at = now
                            alert.closed_at = None
                            alert.recommendation = spec.recommendation
                            alert.metric_snapshot_ids = list(snap_ids)
                        else:
                            alert = SdxDynamicsAlert(
                                room_id=room_id,
                                alert_type=atype,
                                scope_kind=spec.scope_kind,
                                scope_id=scope_id,
                                metric_snapshot_ids=list(snap_ids),
                                status="open",
                                recommendation=spec.recommendation,
                            )
                            session.add(alert)
                            await session.flush()
                        existing[(atype, scope_id)] = alert
                        state.opened_events.append(
                            {
                                "event_type": "dynamics.alert_opened",
                                "effect_key": f"sdx:alert:opened:{str(alert.id)}",
                                "payload": {
                                    "room_id": room_id,
                                    "alert_id": str(alert.id),
                                    "alert_type": atype,
                                    "scope_kind": spec.scope_kind,
                                    "scope_id": scope_id,
                                    "metric_snapshot_ids": [str(x) for x in snap_ids if x],
                                },
                            }
                        )

                # --- 4. resolve alerts whose condition no longer holds ---
                for (atype, scope_id), alert in existing.items():
                    if alert.status != "open":
                        continue
                    if (atype, scope_id) in triggered:
                        continue
                    alert.status = "resolved"
                    alert.closed_at = now
                    # Deactivate any live effect this alert still owns (spec
                    # §7.3: the effect surface is the CURRENT state — once the
                    # condition clears, nothing may stay active).
                    await session.execute(
                        update(SdxDynamicsEffect)
                        .where(
                            SdxDynamicsEffect.room_id == room_id,
                            SdxDynamicsEffect.alert_id == alert.id,
                            SdxDynamicsEffect.active.is_(True),
                        )
                        .values(active=False, updated_at=now)
                    )
                    state.closed_events.append(
                        {
                            "event_type": "dynamics.alert_closed",
                            "effect_key": f"sdx:alert:resolved:{str(alert.id)}:{now.isoformat()}",
                            "payload": {
                                "room_id": room_id,
                                "alert_id": str(alert.id),
                                "status": "resolved",
                            },
                        }
                    )
                await session.flush()

                # --- 5. interventions (per open alert) ---
                mode = policy.evaluation_mode if policy else DEFAULT_EVALUATION_MODE
                pversion = policy.version if policy else 0
                seed = policy.seed if policy else ""
                session_index = _session_index(active_run_id)
                active = alternating_active(mode, seed, room_id, session_index)
                # The set of open alert TYPES (the modularity gate needs to know
                # whether lineage_homophily is also open, spec §7.3).
                open_types_now = open_types | {atype for atype, _sid in triggered}
                for trig in list(triggered):
                    trig_type, trig_scope = trig
                    for key in interventions_for_alert(trig_type, open_types_now, rules):
                        await self._apply_intervention(
                            session,
                            state=state,
                            now=now,
                            room_id=room_id,
                            atype=trig_type,
                            scope_id=trig_scope,
                            intervention_key=key,
                            alert_id=str(existing.get((trig_type, trig_scope), _NoneAlert()).id)
                            if (trig_type, trig_scope) in existing
                            else None,
                            policy_version=pversion,
                            mode=mode,
                            applied=active,
                            active_run_id=active_run_id,
                            session_index=session_index,
                            metrics=metrics,
                            targets=targets,
                            rules=rules,
                            peak_burst_agent=peak_agent,
                        )
                await session.commit()
            except BaseException:
                await session.rollback()
                raise
        return state

    async def _current_policy(self, session: AsyncSession, room_id: str) -> SdxInterventionPolicy | None:
        return (
            await session.execute(
                select(SdxInterventionPolicy)
                .where(SdxInterventionPolicy.room_id == room_id)
                .order_by(SdxInterventionPolicy.version.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

    async def _apply_intervention(
        self,
        session: AsyncSession,
        *,
        state: _RoomState,
        now: datetime,
        room_id: str,
        atype: str,
        scope_id: str,
        intervention_key: str,
        alert_id: str | None,
        policy_version: int,
        mode: str,
        applied: bool,
        active_run_id: str | None,
        session_index: int,
        metrics: dict[str, dict[str, Any]],
        targets: dict[str, dict[str, Any]],
        rules: dict[str, Any],
        peak_burst_agent: str | None,
    ) -> None:
        targets_payload = _intervention_targets(
            intervention_key, atype, scope_id, metrics, targets, rules, peak_burst_agent
        )
        effect_kind = _EFFECT_KIND.get(intervention_key)
        # current-effect surface (only for live-effect keys)
        if effect_kind is not None:
            # spec §7.3: the burst cooldown lasts "for the rest of the session"
            # — bound it at the session-close window so the surface is CURRENT
            # state that expires without a manual resolve (the scheduler gate
            # reads expires_at).
            expires_at = now + SESSION_CLOSE_WINDOW if intervention_key == "burst_cooldown" else None
            stmt = pg_insert(SdxDynamicsEffect).values(
                room_id=room_id,
                effect_kind=effect_kind,
                target_id=targets_payload.get("agent_id"),
                value=targets_payload,
                active=applied,
                policy_version=policy_version,
                alert_id=alert_id,
                session_run_id=active_run_id,
                expires_at=expires_at,
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=["room_id", "effect_kind", "target_key"],
                set_={
                    "value": stmt.excluded.value,
                    "active": stmt.excluded.active,
                    "policy_version": stmt.excluded.policy_version,
                    "alert_id": stmt.excluded.alert_id,
                    "session_run_id": stmt.excluded.session_run_id,
                    "expires_at": stmt.excluded.expires_at,
                    "updated_at": func.now(),
                },
            )
            await session.execute(stmt)
        # immutable audit log (unique-constrained → idempotent)
        # NB: ``alert_id`` / ``session_id`` are nullable UUIDs. ``.is_()``
        # renders ``col IS $N`` with a bind param, which Postgres rejects —
        # use ``==`` for non-None values and ``is_(None)`` for None.
        alert_pred = (
            SdxInterventionApplication.alert_id.is_(None)
            if alert_id is None
            else SdxInterventionApplication.alert_id == alert_id
        )
        session_pred = (
            SdxInterventionApplication.session_id.is_(None)
            if active_run_id is None
            else SdxInterventionApplication.session_id == active_run_id
        )
        exists = (
            await session.execute(
                select(SdxInterventionApplication.id).where(
                    SdxInterventionApplication.room_id == room_id,
                    SdxInterventionApplication.policy_version == policy_version,
                    alert_pred,
                    SdxInterventionApplication.intervention_key == intervention_key,
                    session_pred,
                )
            )
        ).first()
        if exists is None:
            session.add(
                SdxInterventionApplication(
                    room_id=room_id,
                    policy_version=policy_version,
                    alert_id=alert_id,
                    intervention_key=intervention_key,
                    applied=applied,
                    targets=targets_payload,
                    session_id=active_run_id,
                )
            )
            await session.flush()
        # the durable event (digest-scoped → idempotent)
        state.intervention_events.append(
            {
                "event_type": "dynamics.intervention_applied",
                "effect_key": (
                    f"sdx:intervention:{room_id}:{policy_version}:{alert_id or '-'}"
                    f":{intervention_key}:{session_index}"
                ),
                "payload": {
                    "room_id": room_id,
                    "policy_version": max(policy_version, 1),
                    "alert_id": alert_id,
                    "intervention_key": intervention_key,
                    "applied": applied,
                    "evaluation_mode": mode,
                },
            }
        )
        if intervention_key == "burst_cooldown" and applied and active_run_id:
            agent_id = targets_payload.get("agent_id")
            if agent_id:
                burst = float((metrics.get("burst_score") or {}).get("value", 0.0))
                state.intervention_events.append(
                    {
                        "event_type": "dynamics.cooldown_applied",
                        "effect_key": (f"sdx:cooldown:{room_id}:{agent_id}:{active_run_id or '-'}"),
                        "payload": {
                            "room_id": room_id,
                            "agent_id": agent_id,
                            "session_run_id": active_run_id,
                            "burst_score": burst,
                        },
                    }
                )
        # T-SDX-18: ``assign_dissent`` is a WAKE item, not an effect row
        # (``_EFFECT_KIND`` maps it to None). The dissenter is woken ONCE per
        # (room, scope) — a coalesced ``scheduled`` wake the T3.6 scheduler
        # claims with its normal budget/hold gates. Only when the policy
        # actually APPLIED the intervention (off/shadow/alternating-off never
        # create wakes — T-SDX-23) and the room has a live forum session.
        if intervention_key == "assign_dissent" and applied and active_run_id:
            await self._create_dissent_wake(session, room_id=room_id, run_id=active_run_id, scope_id=scope_id)

    async def _create_dissent_wake(
        self,
        session: AsyncSession,
        *,
        room_id: str,
        run_id: str,
        scope_id: str,
    ) -> str | None:
        """T-SDX-18 (``assign_dissent``): the coalesced dissent wake.

        A different-family dissenter is woken ONCE per (room, scope): the
        stable ``ref_assignment`` (:func:`coalesced_wake_ref`) means a repeat
        intervention on the same scope finds the existing pending/claimed
        wake and no-ops. The wake is reason ``scheduled`` so the EXISTING
        T3.6 scheduler claims it — all budgets, holds, cooldowns and the
        one-active-per-room-agent invariant are re-checked at CLAIM time,
        which is exactly the spec's "wake respects budgets and holds".
        Returns the dissenter's agent id (or None when no eligible member)."""
        from collections import Counter

        from agora.core.attention_dashboard import coalesced_wake_ref, select_dissent_target
        from agora.runtime.social_scheduler import SCHEDULED_REASON, attention_wake_priority
        from agora.services.dynamics_recompute import _member_lineage_families

        families = await _member_lineage_families(session, room_id)
        known = {aid: fam for aid, fam in families.items() if fam and fam != "?"}
        if not known:
            return None
        # The conforming target's majority family: the stance-holders on the
        # (kind:id) scope, weighted by count (lowest family id breaks ties).
        # The dissenter is from a DIFFERENT family than that majority.
        kind, _, tid = scope_id.partition(":")
        majority_family: str | None = None
        if kind and tid:
            stance_agents = list(
                (
                    await session.execute(
                        select(SdxStance.agent_id).where(
                            SdxStance.room_id == room_id,
                            SdxStance.target_kind == kind,
                            SdxStance.target_id == tid,
                        )
                    )
                )
                .scalars()
                .all()
            )
            fams = [known.get(str(a)) for a in stance_agents]
            fams = [f for f in fams if f is not None]
            if fams:
                majority_family = sorted(Counter(fams).items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        cands = [{"agent_id": aid, "family": fam} for aid, fam in sorted(known.items())]
        chosen = select_dissent_target(majority_family, cands)
        if chosen is None:
            return None
        agent_id = str(chosen["agent_id"])
        ref = coalesced_wake_ref("dissent", room_id, agent_id, scope_id)
        existing = (
            await session.execute(
                select(WakeItem.id).where(
                    WakeItem.room_id == room_id,
                    WakeItem.run_id == run_id,
                    WakeItem.agent_id == agent_id,
                    WakeItem.reason == SCHEDULED_REASON,
                    WakeItem.ref_assignment == ref,
                    WakeItem.state.in_([WakeState.pending, WakeState.claimed]),
                )
            )
        ).first()
        if existing is not None:
            return agent_id  # already woken for this scope — coalesced, once
        session.add(
            WakeItem(
                room_id=room_id,
                run_id=run_id,
                agent_id=agent_id,
                reason=SCHEDULED_REASON,
                ref_assignment=ref,
                priority=attention_wake_priority("topical_discovery"),
                session_run_id=run_id,
            )
        )
        return agent_id

    async def _emit(
        self, mutations: MutationService, room_id: str, ev: dict[str, Any], now: datetime
    ) -> bool:
        # NB: the mutation input is hashed for idempotency — it must be a
        # DETERMINISTIC fingerprint of the effect (no wall clock), or a re-pass
        # on unchanged state sees a hash mismatch → idempotency_conflict
        # instead of a clean replay (T-SDX-42). The effect_key already scopes
        # the event; the payload is the durable, stable fingerprint.
        result = await mutations.execute(
            MutationRequest(
                room_id=room_id,
                effect_key=ev["effect_key"],
                input=dict(ev["payload"]),
                actor_type="system",
                actor_id=DYNAMICS_ACTOR,
                event_type=ev["event_type"],
                payload=ev["payload"],
            )
        )
        return result is not None and not getattr(result, "replayed", False)


class _NoneAlert:
    id = None


def _session_index(active_run_id: str | None) -> int:
    """Deterministic per-forum-session index (the alternating A/B key). The
    active run id is stable for the session lifetime; a hash of it gives a
    stable small integer (the spec's 'per forum session' key)."""
    if not active_run_id:
        return 0
    import hashlib

    return int.from_bytes(hashlib.sha256(active_run_id.encode()).digest()[:4], "big") % 1000


#: intervention_key → the live-effect surface row kind (None = log-only,
#: e.g. inform / show_priors / extend_ballot have no sdx_dynamics_effects row).
_EFFECT_KIND: dict[str, str | None] = {
    "hub_item_cap": "hub_cap",
    "bridge_quota": "bridge_quota",
    "cross_family_pairing": "cross_family_pairing",
    "scout_wake": "scout_wake",
    "burst_cooldown": "cooldown",
    "fair_share": "fair_share",
    "inform": None,
    "assign_dissent": None,  # the dissent wake is a coalesced wake item, not an effect row
    "show_priors": None,
    "extend_ballot": None,
}


def _intervention_targets(
    intervention_key: str,
    atype: str,
    scope_id: str,
    metrics: dict[str, dict[str, Any]],
    targets: dict[str, dict[str, Any]],
    rules: dict[str, Any],
    peak_burst_agent: str | None = None,
) -> dict[str, Any]:
    """The deterministic target set for one intervention (the
    ``sdx_intervention_applications.targets`` payload + the live-effect
    ``value``)."""
    if intervention_key == "hub_item_cap":
        return {"cap": float(rules.get("hub_item_cap", 0.4))}
    if intervention_key == "bridge_quota":
        return {"quota": int(rules.get("bridge_quota", 1)), "of": 5}
    if intervention_key in ("cross_family_pairing", "fair_share"):
        return {"active": True}
    if intervention_key == "scout_wake":
        n = int((metrics.get("neglected_questions") or {}).get("value", 0))
        return {"digest_count": n}
    if intervention_key == "burst_cooldown":
        # The spec binds the cooldown to THE bursting agent (the room's
        # per-agent 5-minute-window peak, §7.2/§7.3). The engine resolves it
        # deterministically from committed posts (peak count; lowest agent id
        # breaks ties) so the event + effect carry the real agent id.
        return {
            "agent_id": peak_burst_agent,
            "burst_score": float((metrics.get("burst_score") or {}).get("value", 0.0)),
        }
    if intervention_key == "assign_dissent":
        return {"target": scope_id}
    if intervention_key == "show_priors":
        return {"target": scope_id}
    if intervention_key == "extend_ballot":
        return {"target": scope_id}
    return {}
