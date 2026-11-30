"""SDX Phase S3 §13/T3.4 integration: the operator intervention-policy +
dynamics observability service (``agora.services.dynamics_policy``) against
the compose PostgreSQL on 127.0.0.1:5435 (integration marker).

The pure evaluators live in tests/unit/test_sdx_s3_alerts.py and the engine's
DB-wired seams in tests/integration/test_sdx_s3_alerts.py; this file exercises
the NEW operator-facing surface — the thing the G3 gate ("Initial intervention
policy per room") directly requires:

  * T3.4 — approving a NEW intervention-policy version is append-only (v1 →
    v2), rejects an unknown evaluation mode and an unknown intervention key,
    and emits the ``sdx.policy.approved`` event.
  * §13 reads — ``/dynamics/summary`` (latest metrics + open alerts + active
    effects + the policy), ``/dynamics/metrics`` (the time-series envelope with
    ``next_cursor``/``has_more``), ``/dynamics/alerts`` (lifecycle filter), and
    ``/dynamics/graph`` (nodes colored by family + outlined by role, weighted
    typed edges, the Louvain community partition).
  * alert triage — ``ack`` acknowledges (keeps the alert open) and ``resolve``
    closes it + deactivates any live effect the alert still owns (spec §7.3).
  * the single switch — every read + mutation returns ``mode_not_enabled`` when
    ``AGORA_FEATURE_SOCIAL_DYNAMICS`` is off (spec §10.3).
"""

from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import select, text

from agora.core.errors import DomainError, ErrorCode
from agora.core.ids import new_id
from agora.db.models import (
    Event,
    ProtocolRole,
    RoomMember,
    SdxDynamicsAlert,
    SdxDynamicsEffect,
    SdxDynamicsMetric,
    SdxInteractionEdge,
)
from agora.services.dynamics_policy import DynamicsPolicyService
from agora.services.dynamics_recompute import FORMULA_VERSION
from tests.integration.test_sdx_s3_alerts import (
    _aid,
    _digest,
    _mk_agent,
    _mk_forum_room,
)
from tests.integration.test_sdx_s3_dynamics import _settings


@pytest.fixture(scope="module")
def engine():
    from agora.db.session import make_engine

    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    from agora.db.session import make_session_factory

    return make_session_factory(engine)


def _svc(session_factory, *, sdx: bool = True) -> DynamicsPolicyService:
    return DynamicsPolicyService(session_factory, _settings(sdx=sdx))


def _req(session_factory):
    """Duck-typed FastAPI Request (the service reads request.app)."""

    class _App:
        pass

    app = _App()
    app.state = _App()
    app.state.session_factory = session_factory

    class _R:
        pass

    r = _R()
    r.app = app
    return r


async def _cleanup(session_factory, room_id: str) -> None:
    async with session_factory() as s:
        await s.execute(text("DELETE FROM agora.posts WHERE room_id = :r"), {"r": room_id})
        await s.execute(
            text("DELETE FROM agora.sdx_intervention_applications WHERE room_id = :r"),
            {"r": room_id},
        )
        await s.execute(text("DELETE FROM agora.sdx_dynamics_effects WHERE room_id = :r"), {"r": room_id})
        await s.execute(text("DELETE FROM agora.sdx_dynamics_alerts WHERE room_id = :r"), {"r": room_id})
        await s.execute(text("DELETE FROM agora.sdx_dynamics_metrics WHERE room_id = :r"), {"r": room_id})
        await s.execute(
            text("DELETE FROM agora.sdx_intervention_policies WHERE room_id = :r"), {"r": room_id}
        )
        # effect_receipts.primary_event_id → events is a NO ACTION FK: the
        # command receipts (policy approval / alert-ack) must go before the
        # events they reference.
        await s.execute(
            text(
                "DELETE FROM agora.effect_receipts WHERE primary_event_id IN "
                "(SELECT id FROM agora.events WHERE room_id = :r)"
            ),
            {"r": room_id},
        )
        await s.execute(text("DELETE FROM agora.events WHERE room_id = :r"), {"r": room_id})
        await s.execute(text("DELETE FROM agora.rooms WHERE id = :r"), {"r": room_id})
        await s.commit()


# ---------------------------------------------------------------------------
# T3.4 — intervention policy is append-only, validated, event-emitting
# ---------------------------------------------------------------------------


async def test_approve_policy_append_only_v1_then_v2(session_factory):
    room = await _mk_forum_room(session_factory)
    svc = _svc(session_factory)
    req = _req(session_factory)
    try:
        rules = {"enabled_interventions": ["burst_cooldown", "hub_item_cap"], "thresholds": {}}
        r1 = await svc.approve_policy(
            room_id=room,
            rules=rules,
            evaluation_mode="off",
            seed="",
            key=uuid.uuid4().hex,
            req_hash="h1",
        )
        assert not isinstance(r1, DomainError)
        assert r1["version"] == 1
        assert r1["role_key"] == "intervention_policy"

        # A wording/threshold change is a NEW version, never an edit (§7.3).
        rules2 = dict(rules)
        rules2["thresholds"] = {"burst_score": 0.9}
        r2 = await svc.approve_policy(
            room_id=room,
            rules=rules2,
            evaluation_mode="shadow",
            seed="",
            key=uuid.uuid4().hex,
            req_hash="h2",
        )
        assert not isinstance(r2, DomainError)
        assert r2["version"] == 2

        listed = await svc.list_policies(req, room)
        assert listed["current_version"] == 2
        assert [p["version"] for p in listed["policies"]] == [2, 1]  # newest first
        assert listed["policies"][0]["evaluation_mode"] == "shadow"
        assert listed["policies"][0]["rules"]["thresholds"] == {"burst_score": 0.9}

        # The durable trail: two sdx.policy.approved events for this room.
        async with session_factory() as s:
            evs = (
                (
                    await s.execute(
                        select(Event).where(
                            Event.room_id == room,
                            Event.event_type == "sdx.policy.approved",
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert len(evs) == 2
    finally:
        await _cleanup(session_factory, room)


async def test_approve_policy_rejects_bad_mode_and_unknown_key(session_factory):
    room = await _mk_forum_room(session_factory)
    svc = _svc(session_factory)
    try:
        bad_mode = await svc.approve_policy(
            room_id=room,
            rules={},
            evaluation_mode="chaos",
            seed="",
            key=uuid.uuid4().hex,
            req_hash="x1",
        )
        assert isinstance(bad_mode, DomainError)
        assert bad_mode.code == ErrorCode.validation_error

        unknown = await svc.approve_policy(
            room_id=room,
            rules={"enabled_interventions": ["teleport_agents"]},
            evaluation_mode="off",
            seed="",
            key=uuid.uuid4().hex,
            req_hash="x2",
        )
        assert isinstance(unknown, DomainError)
        assert unknown.code == ErrorCode.validation_error

        # alternating requires a seed.
        no_seed = await svc.approve_policy(
            room_id=room,
            rules={},
            evaluation_mode="alternating",
            seed="",
            key=uuid.uuid4().hex,
            req_hash="x3",
        )
        assert isinstance(no_seed, DomainError)
        assert no_seed.code == ErrorCode.validation_error

        # nothing was written
        listed = await svc.list_policies(_req(session_factory), room)
        assert listed["policies"] == []
    finally:
        await _cleanup(session_factory, room)


# ---------------------------------------------------------------------------
# §13 reads — summary / metrics / alerts / graph
# ---------------------------------------------------------------------------


async def _seed_alert_with_effect(session_factory, room: str, agent: str) -> str:
    """Open a real alert row + an ACTIVE effect it owns (so resolve can flip it)."""
    aid = _aid()
    digest = _digest()
    metric_id = _aid()
    async with session_factory() as s:
        s.add(
            SdxDynamicsMetric(
                id=metric_id,
                room_id=room,
                scope_kind="room",
                scope_id="",
                metric_key="burst_score",
                value={"value": 0.95},
                inputs_digest=digest,
                formula_version=FORMULA_VERSION,
            )
        )
        s.add(
            SdxDynamicsAlert(
                id=aid,
                room_id=room,
                alert_type="flooder_burst",
                scope_kind="room",
                scope_id="",
                metric_snapshot_ids=[metric_id],
                status="open",
                recommendation="throttle the bursting agent",
            )
        )
        s.add(
            SdxDynamicsEffect(
                room_id=room,
                effect_kind="cooldown",
                target_id=agent,
                value={"peak": 0.95},
                active=True,
                policy_version=1,
                alert_id=aid,
            )
        )
        await s.commit()
    return aid


async def test_summary_reports_metrics_alerts_effects_and_policy(session_factory):
    room = await _mk_forum_room(session_factory)
    svc = _svc(session_factory)
    req = _req(session_factory)
    agent = await _mk_agent(session_factory)
    alert_id = await _seed_alert_with_effect(session_factory, room, agent)
    try:
        # a policy so summary reports it
        await svc.approve_policy(
            room_id=room,
            rules={"enabled_interventions": ["burst_cooldown"]},
            evaluation_mode="off",
            seed="",
            key=uuid.uuid4().hex,
            req_hash="p",
        )
        out = await svc.summary(req, room)
        assert out["room_id"] == room
        # scalar metric unwrapped to its value
        assert out["metrics"]["burst_score"] == 0.95
        # the open alert is listed
        assert [a["alert_type"] for a in out["open_alerts"]] == ["flooder_burst"]
        assert out["open_alerts"][0]["id"] == alert_id
        # the active effect (kind "cooldown", bound to the bursting agent)
        assert out["active_effects"][0]["effect_kind"] == "cooldown"
        assert out["active_effects"][0]["target_id"] == agent
        assert out["active_effects"][0]["policy_version"] == 1
        # the policy
        assert out["intervention_policy"]["version"] == 1
        assert out["intervention_policy"]["evaluation_mode"] == "off"
    finally:
        await _cleanup(session_factory, room)


async def test_metrics_series_envelope_and_keyset_cursor(session_factory):
    room = await _mk_forum_room(session_factory)
    svc = _svc(session_factory)
    req = _req(session_factory)
    try:
        # three room-scope snapshots of the SAME metric key (distinct digests).
        # Seed with new_id() (UUID7, time-ordered) — the house id — so the
        # id-DESC pagination returns them in insertion (time) order, exactly as
        # production rows do.
        for val in (0.1, 0.2, 0.3):
            mid = new_id()
            async with session_factory() as s:
                s.add(
                    SdxDynamicsMetric(
                        id=mid,
                        room_id=room,
                        scope_kind="room",
                        scope_id="",
                        metric_key="attention_hhi",
                        value={"value": val},
                        inputs_digest=_digest(),
                        formula_version=FORMULA_VERSION,
                    )
                )
                await s.commit()
            await asyncio.sleep(0.005)  # distinct UUID7 ms stamps → id DESC = time DESC
        page1 = await svc.metrics(req, room, metric="attention_hhi", scope=None, limit=2, cursor=None)
        assert page1["has_more"] is True
        assert len(page1["items"]) == 2
        assert page1["next_cursor"] is not None
        # newest-first: value desc (0.3, 0.2, 0.1)
        assert page1["items"][0]["value"] == 0.3
        assert page1["items"][0]["metric_key"] == "attention_hhi"

        page2 = await svc.metrics(
            req,
            room,
            metric="attention_hhi",
            scope=None,
            limit=2,
            cursor=page1["next_cursor"],
        )
        assert page2["has_more"] is False
        assert [it["value"] for it in page2["items"]] == [0.1]

        # a scope filter narrows the series
        scope_out = await svc.metrics(req, room, metric=None, scope="nope", limit=50, cursor=None)
        assert scope_out["items"] == []
    finally:
        await _cleanup(session_factory, room)


async def test_alerts_list_and_status_filter(session_factory):
    room = await _mk_forum_room(session_factory)
    svc = _svc(session_factory)
    req = _req(session_factory)
    agent = await _mk_agent(session_factory)
    await _seed_alert_with_effect(session_factory, room, agent)
    try:
        all_out = await svc.alerts(req, room, status=None)
        assert len(all_out["items"]) == 1
        assert all_out["items"][0]["status"] == "open"

        open_out = await svc.alerts(req, room, status="open")
        assert len(open_out["items"]) == 1
        resolved_out = await svc.alerts(req, room, status="resolved")
        assert resolved_out["items"] == []

        # a bad status is a stable validation error (no crash)
        with pytest.raises(DomainError) as exc:
            await svc.alerts(req, room, status="bogus")
        assert exc.value.code == ErrorCode.validation_error
    finally:
        await _cleanup(session_factory, room)


async def test_graph_nodes_edges_and_community(session_factory):
    room = await _mk_forum_room(session_factory)
    svc = _svc(session_factory)
    req = _req(session_factory)
    a, b, c = (
        await _mk_agent(session_factory),
        await _mk_agent(session_factory),
        await _mk_agent(session_factory),
    )
    try:
        # three members with real Agent rows (graph nodes join room_members)
        for aid in (a, b, c):
            async with session_factory() as s:
                s.add(
                    RoomMember(id=_aid(), room_id=room, agent_id=aid, protocol_role=ProtocolRole.investigator)
                )
                await s.commit()
        # edges: a→b reply, b→c reply (a path a-b-c)
        for src, dst in [(a, b), (b, c)]:
            async with session_factory() as s:
                s.add(
                    SdxInteractionEdge(
                        room_id=room,
                        src_agent_id=src,
                        dst_agent_id=dst,
                        edge_type="reply",
                        weight=1.0,
                    )
                )
                await s.commit()
        out = await svc.graph(req, room)
        ids = {n["id"] for n in out["nodes"]}
        assert {a, b, c} <= ids
        # two undirected edges
        assert len(out["edges"]) == 2
        # communities: a-b-c is one connected component of size 3 (>= min_size)
        assert out["communities"]
        big = max(out["communities"], key=len)
        assert {a, b, c} <= set(big)
        # every node carries a community attribute (int) or None
        for n in out["nodes"]:
            assert "community" in n
    finally:
        await _cleanup(session_factory, room)


# ---------------------------------------------------------------------------
# alert triage — ack keeps open, resolve closes + deactivates the effect
# ---------------------------------------------------------------------------


async def test_ack_and_resolve_alert_lifecycle(session_factory):
    room = await _mk_forum_room(session_factory)
    svc = _svc(session_factory)
    agent = await _mk_agent(session_factory)
    alert_id = await _seed_alert_with_effect(session_factory, room, agent)
    try:
        # acknowledge: status → acknowledged, effect stays active
        ack = await svc.ack_alert(
            room_id=room,
            alert_id=alert_id,
            action="acknowledge",
            key=uuid.uuid4().hex,
            req_hash="a1",
        )
        assert not isinstance(ack, DomainError)
        assert ack["status"] == "acknowledged"
        async with session_factory() as s:
            eff = (
                (
                    await s.execute(
                        select(SdxDynamicsEffect.active).where(
                            SdxDynamicsEffect.room_id == room,
                            SdxDynamicsEffect.alert_id == alert_id,
                        )
                    )
                )
                .scalars()
                .first()
            )
        assert eff is True  # ack does not clear the effect

        # resolve: status → resolved + effect deactivated (spec §7.3)
        res = await svc.ack_alert(
            room_id=room,
            alert_id=alert_id,
            action="resolve",
            key=uuid.uuid4().hex,
            req_hash="a2",
        )
        assert not isinstance(res, DomainError)
        assert res["status"] == "resolved"
        async with session_factory() as s:
            alert = (
                (await s.execute(select(SdxDynamicsAlert).where(SdxDynamicsAlert.id == alert_id)))
                .scalars()
                .first()
            )
            eff = (
                (
                    await s.execute(
                        select(SdxDynamicsEffect.active).where(
                            SdxDynamicsEffect.room_id == room,
                            SdxDynamicsEffect.alert_id == alert_id,
                        )
                    )
                )
                .scalars()
                .first()
            )
        assert alert.status == "resolved"
        assert alert.closed_at is not None
        assert eff is False  # resolve deactivates the effect it owns

        # an invalid action is a stable validation error
        bad = await svc.ack_alert(
            room_id=room,
            alert_id=alert_id,
            action="yell",
            key=uuid.uuid4().hex,
            req_hash="a3",
        )
        assert isinstance(bad, DomainError)
        assert bad.code == ErrorCode.validation_error
    finally:
        await _cleanup(session_factory, room)


# ---------------------------------------------------------------------------
# the single switch — flag off → mode_not_enabled on every surface
# ---------------------------------------------------------------------------


async def test_flag_off_is_the_single_switch(session_factory):
    room = await _mk_forum_room(session_factory)
    off = _svc(session_factory, sdx=False)
    req = _req(session_factory)
    try:
        for coro in (
            off.summary(req, room),
            off.list_policies(req, room),
            off.alerts(req, room, status=None),
            off.graph(req, room),
            off.metrics(req, room, metric=None, scope=None, limit=10, cursor=None),
        ):
            with pytest.raises(DomainError) as exc:
                await coro
            assert exc.value.code == ErrorCode.mode_not_enabled
        # mutations return (not raise) mode_not_enabled
        mut = await off.approve_policy(
            room_id=room,
            rules={},
            evaluation_mode="off",
            seed="",
            key=uuid.uuid4().hex,
            req_hash="z",
        )
        assert isinstance(mut, DomainError)
        assert mut.code == ErrorCode.mode_not_enabled
        ack = await off.ack_alert(
            room_id=room,
            alert_id=_aid(),
            action="resolve",
            key=uuid.uuid4().hex,
            req_hash="z2",
        )
        assert isinstance(ack, DomainError)
        assert ack.code == ErrorCode.mode_not_enabled
    finally:
        await _cleanup(session_factory, room)
