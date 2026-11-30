"""SDX Phase S3 T3.4 / §13 — operator intervention-policy + dynamics
observability service (ADR-SDX-007).

Two operator-facing concerns, both flag-gated by
``AGORA_FEATURE_SOCIAL_DYNAMICS`` (default off):

  * **Intervention policies** (``sdx_intervention_policies``) — append-only,
    immutable versions. Approving a NEW version is an operator mutation that
    rides the idempotency machinery and emits ``sdx.policy.approved`` (the
    catalog family that already exists for role-rotation / norms policies —
    spec §11.3). The engine reads the HIGHEST version each pass.
  * **Dynamics observability** (§9.1 dashboard, §13 reads) — the current
    metric snapshots, the open-alert list, and the interaction graph
    (nodes + edges with family / role + community attributes).

The service owns its own ``MutationService`` transaction for the policy +
alert-ack effects (the house pattern, matching ``RoleService.assign``) so the
API layer is a thin preamble → service → receipt wrapper.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from agora.api import common
from agora.core.dynamics import louvain_communities
from agora.core.errors import DomainError, ErrorCode
from agora.db.models import (
    Agent,
    Room,
    RoomMember,
    SdxDynamicsAlert,
    SdxDynamicsEffect,
    SdxDynamicsMetric,
    SdxInteractionEdge,
    SdxInterventionPolicy,
)
from agora.db.session import session_scope
from agora.services.dynamics_recompute import _member_lineage_families
from agora.services.mutations import MutationRequest, MutationService
from agora.settings import AgoraSettings

#: The A/B evaluation modes (spec §9.3). ``off`` = apply as configured;
#: ``shadow`` = compute + log would_apply only; ``alternating`` = per-session
#: deterministic on/off from the recorded seed.
EVALUATION_MODES = frozenset({"off", "shadow", "alternating"})

#: The alert statuses the operator list can filter on (spec §14.1).
ALERT_STATUSES = frozenset({"open", "acknowledged", "resolved", "expired"})

#: Intervention keys an operator may enable in a policy's ``rules`` (spec
#: §7.3 / T3.4). Unknown keys are rejected (no silent typos).
KNOWN_INTERVENTION_KEYS = frozenset(
    {
        "inform",
        "assign_dissent",
        "show_priors",
        "extend_ballot",
        "hub_item_cap",
        "bridge_quota",
        "cross_family_pairing",
        "scout_wake",
        "burst_cooldown",
        "fair_share",
    }
)


def _not_enabled() -> DomainError:
    return DomainError(ErrorCode.mode_not_enabled, "AGORA_FEATURE_SOCIAL_DYNAMICS is off")


def _validation(message: str, details: dict[str, Any] | None = None) -> DomainError:
    return DomainError(ErrorCode.validation_error, message, details=details)


def _iso(v: Any) -> str | None:
    """Render an ORM datetime (stored in a ``Mapped[str]`` column — house
    idiom) as an ISO string, or pass strings / None through."""
    if v is None:
        return None
    return v.isoformat() if isinstance(v, datetime) else str(v)


def _value(v: Any) -> Any:
    """Unwrap the scalar ``{"value": n}`` metric shape to ``n`` for the API
    (composition metrics keep their full structure)."""
    if isinstance(v, dict) and set(v.keys()) == {"value"}:
        return v["value"]
    return v


class DynamicsPolicyService:
    """Operator-facing SDX dynamics: intervention policies + observability."""

    def __init__(self, session_factory: Any, settings: AgoraSettings) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._mutations = MutationService(session_factory)

    # --- intervention policies -------------------------------------------------

    async def list_policies(self, request: Any, room_id: str) -> dict[str, Any]:
        """§13: list the room's intervention-policy versions (newest first).
        Reads are flag-gated: off → ``mode_not_enabled`` (the flag is the
        single switch, spec §10.3)."""
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            raise _not_enabled()
        async with session_scope(request.app.state.session_factory) as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                raise common.not_found_http("room")
            rows = (
                (
                    await session.execute(
                        select(SdxInterventionPolicy)
                        .where(SdxInterventionPolicy.room_id == room_id)
                        .order_by(SdxInterventionPolicy.version.desc())
                    )
                )
                .scalars()
                .all()
            )
            return {
                "room_id": room_id,
                "current_version": rows[0].version if rows else None,
                "policies": [
                    {
                        "version": r.version,
                        "rules": r.rules,
                        "evaluation_mode": r.evaluation_mode,
                        "seed": r.seed,
                        "approved_by_operator_at": _iso(r.approved_by_operator_at),
                        "created_at": _iso(r.created_at),
                    }
                    for r in rows
                ],
            }

    async def approve_policy(
        self,
        *,
        room_id: str,
        rules: dict[str, Any],
        evaluation_mode: str,
        seed: str,
        key: str,
        req_hash: str,
    ) -> dict[str, Any] | DomainError:
        """§13 / T3.4: the operator approves a NEW intervention-policy version
        (append-only, never an edit — spec §7.3: "changes are a NEW version").
        Emits ``sdx.policy.approved`` and returns the created version."""
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            return _not_enabled()
        # Validate the shape BEFORE opening the transaction (cheap, no lock).
        if evaluation_mode not in EVALUATION_MODES:
            return _validation(
                "evaluation_mode must be one of off|shadow|alternating",
                details={"evaluation_mode": evaluation_mode},
            )
        if evaluation_mode == "alternating" and not seed:
            return _validation("alternating mode requires a non-empty seed")
        enabled = rules.get("enabled_interventions")
        if enabled is not None:
            unknown = [k for k in enabled if k not in KNOWN_INTERVENTION_KEYS]
            if unknown:
                return _validation(
                    "unknown intervention key(s) in enabled_interventions",
                    details={"unknown": unknown},
                )
        holder: dict[str, Any] = {}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise common.not_found_http("room")
            top = (
                await session.execute(
                    select(func.max(SdxInterventionPolicy.version)).where(
                        SdxInterventionPolicy.room_id == room_id
                    )
                )
            ).scalar_one()
            version = int(top or 0) + 1
            policy = SdxInterventionPolicy(
                room_id=room.id,
                version=version,
                rules=rules,
                evaluation_mode=evaluation_mode,
                seed=seed,
                approved_by_operator_at=datetime.now(UTC),
            )
            session.add(policy)
            await session.flush()
            holder.update(
                {
                    "room_id": room.id,
                    "role_key": "intervention_policy",
                    "version": version,
                    "evaluation_mode": evaluation_mode,
                    "accepted": True,
                }
            )

        result = await self._mutations.execute(
            MutationRequest(
                room_id=room_id,
                effect_key=f"sdx.intervention_policy:{room_id}:{key}",
                input={
                    "sdx.intervention_policy": {
                        "room_id": room_id,
                        "rules": rules,
                        "evaluation_mode": evaluation_mode,
                        "seed": seed,
                    }
                },
                actor_type="operator",
                actor_id="operator",
                event_type="sdx.policy.approved",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    # --- dynamics observability (§9.1 / §13 reads) -----------------------------

    async def summary(self, request: Any, room_id: str) -> dict[str, Any]:
        """§13 ``/dynamics/summary``: current room-scope metrics, the open
        alerts, the active effects, and the lineage composition. Reads the
        LATEST snapshot per metric key (the immutable rows are never updated
        — one row per inputs digest)."""
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            raise _not_enabled()
        async with session_scope(request.app.state.session_factory) as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                raise common.not_found_http("room")
            metrics = await self._latest_metrics(session, room_id)
            alerts = (
                (
                    await session.execute(
                        select(SdxDynamicsAlert)
                        .where(
                            SdxDynamicsAlert.room_id == room_id,
                            SdxDynamicsAlert.status == "open",
                        )
                        .order_by(SdxDynamicsAlert.opened_at.desc())
                    )
                )
                .scalars()
                .all()
            )
            active_effects = (
                (
                    await session.execute(
                        select(SdxDynamicsEffect).where(
                            SdxDynamicsEffect.room_id == room_id,
                            SdxDynamicsEffect.active == True,  # noqa: E712 — column == bool
                        )
                    )
                )
                .scalars()
                .all()
            )
            policy = (
                (
                    await session.execute(
                        select(SdxInterventionPolicy)
                        .where(SdxInterventionPolicy.room_id == room_id)
                        .order_by(SdxInterventionPolicy.version.desc())
                        .limit(1)
                    )
                )
                .scalars()
                .first()
            )
            return {
                "room_id": room_id,
                "metrics": {k: _value(v) for k, v in metrics.items()},
                "lineage_composition": _value(metrics.get("lineage_composition")),
                "open_alerts": [
                    {
                        "id": a.id,
                        "alert_type": a.alert_type,
                        "scope_kind": a.scope_kind,
                        "scope_id": a.scope_id,
                        "recommendation": a.recommendation,
                        "metric_snapshot_ids": [str(x) for x in (a.metric_snapshot_ids or [])],
                        "opened_at": _iso(a.opened_at),
                    }
                    for a in alerts
                ],
                "active_effects": [
                    {
                        "effect_kind": e.effect_kind,
                        "target_id": e.target_id,
                        "value": e.value,
                        "policy_version": e.policy_version,
                        "expires_at": _iso(e.expires_at),
                    }
                    for e in active_effects
                ],
                "intervention_policy": (
                    {
                        "version": policy.version,
                        "evaluation_mode": policy.evaluation_mode,
                        "seed": policy.seed,
                    }
                    if policy
                    else None
                ),
            }

    async def metrics(
        self,
        request: Any,
        room_id: str,
        *,
        metric: str | None,
        scope: str | None,
        limit: int,
        cursor: str | None,
    ) -> dict[str, Any]:
        """§13 ``/dynamics/metrics``: the metric time series (the immutable
        snapshot rows, newest first). ``metric`` / ``scope`` narrow the
        series; ``cursor`` is an opaque snapshot row id (house §16.2 envelope:
        default 50, max 500, ``next_cursor`` / ``has_more``)."""
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            raise _not_enabled()
        limit = max(1, min(limit, 500))
        async with session_scope(request.app.state.session_factory) as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                raise common.not_found_http("room")
            stmt = select(SdxDynamicsMetric).where(SdxDynamicsMetric.room_id == room_id)
            if metric:
                stmt = stmt.where(SdxDynamicsMetric.metric_key == metric)
            if scope:
                stmt = stmt.where(SdxDynamicsMetric.scope_kind == scope)
            if cursor:
                # UUID7 ids are time-ordered (high bits = ms timestamp), so the
                # house id-cursor works: ``id < cursor`` = strictly older rows.
                stmt = stmt.where(SdxDynamicsMetric.id < cursor)
            stmt = stmt.order_by(SdxDynamicsMetric.id.desc()).limit(limit + 1)
            rows = (await session.execute(stmt)).scalars().all()
        has_more = len(rows) > limit
        out_rows = rows[:limit]
        return {
            "room_id": room_id,
            "metric": metric,
            "scope": scope,
            "limit": limit,
            "items": [
                {
                    "id": r.id,
                    "metric_key": r.metric_key,
                    "scope_kind": r.scope_kind,
                    "scope_id": r.scope_id,
                    "value": _value(r.value),
                    "inputs_digest": r.inputs_digest,
                    "formula_version": r.formula_version,
                    "computed_at": _iso(r.computed_at),
                }
                for r in out_rows
            ],
            "next_cursor": out_rows[-1].id if (has_more and out_rows) else None,
            "has_more": has_more,
        }

    async def alerts(self, request: Any, room_id: str, status: str | None) -> dict[str, Any]:
        """§13 ``/dynamics/alerts``: the room's alert list (all statuses by
        default, ``status`` filters to one). Newest first; the durable audit
        trail is the ``dynamics.alert_opened/closed`` event stream."""
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            raise _not_enabled()
        async with session_scope(request.app.state.session_factory) as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                raise common.not_found_http("room")
            stmt = select(SdxDynamicsAlert).where(SdxDynamicsAlert.room_id == room_id)
            if status:
                if status not in ALERT_STATUSES:
                    raise common.validation_http(
                        "status must be one of open|acknowledged|resolved|expired",
                        details={"status": status},
                    )
                stmt = stmt.where(SdxDynamicsAlert.status == status)
            rows = (
                (
                    await session.execute(
                        stmt.order_by(SdxDynamicsAlert.opened_at.desc(), SdxDynamicsAlert.id.desc())
                    )
                )
                .scalars()
                .all()
            )
            return {
                "room_id": room_id,
                "items": [
                    {
                        "id": a.id,
                        "alert_type": a.alert_type,
                        "scope_kind": a.scope_kind,
                        "scope_id": a.scope_id,
                        "status": a.status,
                        "recommendation": a.recommendation,
                        "metric_snapshot_ids": [str(x) for x in (a.metric_snapshot_ids or [])],
                        "opened_at": _iso(a.opened_at),
                        "closed_at": _iso(a.closed_at),
                    }
                    for a in rows
                ],
            }

    async def ack_alert(
        self,
        *,
        room_id: str,
        alert_id: str,
        action: str,
        key: str,
        req_hash: str,
    ) -> dict[str, Any] | DomainError:
        """§13 ``/dynamics/alerts/{id}:ack`` — acknowledge or resolve an alert
        (operator). The state row is the CURRENT alert status; the durable
        trail is the event stream. Resolving deactivates any live effect the
        alert still owns (spec §7.3)."""
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            return _not_enabled()
        if action not in ("acknowledge", "resolve"):
            return _validation(
                "action must be acknowledge|resolve", details={"action": action}
            )
        holder: dict[str, Any] = {}

        async def apply(session: AsyncSession) -> None:
            alert = (
                await session.execute(
                    select(SdxDynamicsAlert)
                    .where(SdxDynamicsAlert.id == alert_id, SdxDynamicsAlert.room_id == room_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if alert is None:
                raise common.not_found_http("alert")
            now = datetime.now(UTC)
            if action == "acknowledge":
                alert.status = "acknowledged"
            else:  # resolve
                alert.status = "resolved"
                # house idiom: closed_at is a DateTime column typed Mapped[str]
                # (the engine's resolve path assigns the same datetime).
                alert.closed_at = now  # type: ignore[assignment]
                await session.execute(
                    update(SdxDynamicsEffect)
                    .where(
                        SdxDynamicsEffect.room_id == room_id,
                        SdxDynamicsEffect.alert_id == alert.id,
                        SdxDynamicsEffect.active == True,  # noqa: E712
                    )
                    .values(active=False, updated_at=now)
                )
            holder.update(
                {
                    "room_id": room_id,
                    "alert_id": alert.id,
                    "alert_type": alert.alert_type,
                    "status": alert.status,
                    "accepted": True,
                }
            )

        result = await self._mutations.execute(
            MutationRequest(
                room_id=room_id,
                effect_key=f"sdx.alert.{action}:{room_id}:{alert_id}:{key}",
                input={"sdx.alert": {"room_id": room_id, "alert_id": alert_id, "action": action}},
                actor_type="operator",
                actor_id="operator",
                event_type="dynamics.alert_closed" if action == "resolve" else "dynamics.alert_opened",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    async def graph(self, request: Any, room_id: str) -> dict[str, Any]:
        """§13 ``/dynamics/graph``: the interaction graph — nodes (agents,
        colored by family + outlined by role) and edges (weighted, typed),
        with the Louvain community attribute. Pure read over the projection
        (no model, no recompute — the worker pass owns the projection)."""
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            raise _not_enabled()
        async with session_scope(request.app.state.session_factory) as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            if room is None:
                raise common.not_found_http("room")
            family_of = await _member_lineage_families(session, room_id)
            node_rows = (
                await session.execute(
                    select(Agent.id, Agent.handle, Agent.display_name, RoomMember.protocol_role)
                    .join(RoomMember, RoomMember.agent_id == Agent.id)
                    .where(RoomMember.room_id == room_id)
                    .distinct()
                )
            ).all()
            nodes: list[dict[str, Any]] = [
                {
                    "id": str(aid),
                    "handle": handle,
                    "display_name": display,
                    "family": family_of.get(str(aid), "?"),
                    "role": str(role),
                }
                for aid, handle, display, role in node_rows
            ]
            edges = (
                await session.execute(
                    select(
                        SdxInteractionEdge.src_agent_id,
                        SdxInteractionEdge.dst_agent_id,
                        SdxInteractionEdge.edge_type,
                        SdxInteractionEdge.weight,
                    ).where(SdxInteractionEdge.room_id == room_id)
                )
            ).all()
            # Communities: reuse the deterministic Louvain on the edge set so
            # the API and the metric snapshot agree (same seed / min_size).
            undirected: list[tuple[str, str, float]] = []
            seen: set[tuple[str, str]] = set()
            for s, d, _t, w in edges:
                if s == d:
                    continue
                a, b = (s, d) if s < d else (d, s)
                if (a, b) in seen:
                    continue
                seen.add((a, b))
                undirected.append((a, b, float(w)))
            comms = louvain_communities(undirected, seed=0, min_size=2)
            node_community: dict[str, int] = {}
            for i, c in enumerate(comms):
                for member in c:
                    node_community[str(member)] = i
            for n in nodes:
                n["community"] = node_community.get(n["id"])
            return {
                "room_id": room_id,
                "nodes": nodes,
                "edges": [
                    {
                        "src": str(s),
                        "dst": str(d),
                        "type": t,
                        "weight": float(w),
                    }
                    for s, d, t, w in edges
                ],
                "communities": [[str(m) for m in c] for c in comms],
            }

    # --- helpers ---------------------------------------------------------------

    async def _latest_metrics(self, session: AsyncSession, room_id: str) -> dict[str, Any]:
        """The LATEST room-scope snapshot value per metric key (one row per
        inputs digest; the newest per key is the "current" value)."""
        rows = (
            (
                await session.execute(
                    select(SdxDynamicsMetric).where(
                        SdxDynamicsMetric.room_id == room_id,
                        SdxDynamicsMetric.scope_kind == "room",
                    )
                )
            )
            .scalars()
            .all()
        )
        latest: dict[str, tuple[Any, Any, Any]] = {}  # key -> (value, id, computed_at)
        for r in rows:
            cur = latest.get(r.metric_key)
            if cur is None or (r.computed_at, r.id) > (cur[2], cur[1]):
                latest[r.metric_key] = (r.value, r.id, r.computed_at)
        # raw metric value per key; the caller applies _value() to unwrap the
        # scalar {"value": n} shape (composition metrics keep their structure).
        return {k: v[0] for k, v in latest.items()}
