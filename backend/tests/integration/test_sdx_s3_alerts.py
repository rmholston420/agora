"""SDX Phase S3 T3.3/T3.4/T3.5 integration: the dynamics alert + intervention
engine (``agora.services.dynamics_alerts``) against the compose PostgreSQL on
127.0.0.1:5435 (integration marker).

Pure evaluators are covered by tests/unit/test_sdx_s3_alerts.py; this file
exercises the DB-wired seams:

  * T-SDX-21 — ``hub`` scenario: an attention_hhi metric snapshot opens the
    alert (state row + metric_snapshot_ids link + ``dynamics.alert_opened``
    event) and the ``hub_item_cap`` intervention lands on the current-effect
    surface (``sdx_dynamics_effects``) + the immutable audit log.
  * T-SDX-26 — ``flooder`` scenario: a burst_score snapshot opens the alert;
    the burst_cooldown effect row carries the REAL bursting agent id (resolved
    from the room's committed posts) + the session run id; the audit log row
    records applied=True (mode ``off``).
  * T-SDX-38 — ``reaction_ring`` scenario: mutual reactions between 3 agents
    (through the real recompute edge projection) open the reaction_ring alert.
  * T-SDX-23 — ``shadow`` mode: the intervention is computed + logged with
    applied=False (would_apply) and the current-effect surface is INACTIVE —
    nothing changes.
  * T3.5 — ``alternating`` mode: the applied flag follows the deterministic
    seed/room/session parity exactly (asserted against the pure function).
  * T-SDX-42 — idempotency: a second engine pass on unchanged state opens no
    new alert and emits no duplicate event (digest-scoped effect keys).
  * Alert lifecycle: when the triggering metric drops below threshold the
    alert resolves (``dynamics.alert_closed``) and the current-effect surface
    flips to inactive.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from agora.core.dynamics_alerts import alternating_active
from agora.db.models import (
    Activation,
    Agent,
    Event,
    ModelProfile,
    ModelProfileVersion,
    Post,
    PostReaction,
    ProtocolRole,
    Room,
    RoomMember,
    Run,
    SdxDynamicsAlert,
    SdxDynamicsEffect,
    SdxDynamicsMetric,
    SdxInterventionApplication,
    SdxInterventionPolicy,
    SdxModelLineage,
    SdxStance,
    SystemState,
    WakeItem,
    WakeState,
)
from agora.services.dynamics_alerts import DynamicsAlertEngine
from agora.services.dynamics_recompute import FORMULA_VERSION
from tests.integration.test_sdx_s3_dynamics import _settings, _svc


@pytest.fixture(scope="module")
def engine():
    from agora.db.session import make_engine

    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    from agora.db.session import make_session_factory

    return make_session_factory(engine)


def _digest() -> str:
    return (uuid.uuid4().hex + uuid.uuid4().hex)[:64]


def _aid() -> str:
    return str(uuid.uuid4())


async def _mk_forum_room(session_factory) -> str:
    rid = _aid()
    async with session_factory() as s:
        s.add(Room(id=rid, title=f"sdxs3a-{_aid()[:8]}", mode="open_forum"))
        await s.commit()
    return rid


async def _mk_agent(session_factory, room_id: str | None = None) -> str:
    """A real agents row (post_reactions.agent_id is an FK to agents)."""
    aid = _aid()
    handle = f"sdxs3a-{aid[:12]}"
    async with session_factory() as s:
        s.add(
            Agent(
                id=aid,
                handle=handle,
                display_name=handle,
                default_role=ProtocolRole.investigator,
                tool_permissions={},
                enabled=True,
            )
        )
        await s.commit()
    return aid


async def _seed_metric(
    session_factory,
    room_id: str,
    key: str,
    value: dict,
    *,
    digest: str | None = None,
    scope_kind: str = "room",
    scope_id: str = "",
) -> str:
    mid = _aid()
    async with session_factory() as s:
        s.add(
            SdxDynamicsMetric(
                id=mid,
                room_id=room_id,
                scope_kind=scope_kind,
                scope_id=scope_id,
                metric_key=key,
                value=value,
                inputs_digest=digest or _digest(),
                formula_version=FORMULA_VERSION,
            )
        )
        await s.commit()
    return mid


async def _mk_run(session_factory, room_id: str, *, state: str = "active") -> str:
    rid = _aid()
    async with session_factory() as s:
        s.add(
            Run(
                id=rid,
                room_id=room_id,
                state=state,  # type: ignore[arg-type]
                phase="INDEPENDENT",
                kind="research_protocol",
                config_snapshot={},
                budget={},
            )
        )
        await s.commit()
    return rid


async def _set_active_run(session_factory, room_id: str, run_id: str) -> None:
    async with session_factory() as s:
        await s.execute(
            text("UPDATE rooms SET active_run_id = :r WHERE id = :id"),
            {"r": run_id, "id": room_id},
        )
        await s.commit()


async def _mk_post_at(session_factory, room_id: str, author: str, at: datetime) -> str:
    pid = _aid()
    async with session_factory() as s:
        s.add(
            Post(
                id=pid,
                room_id=room_id,
                author=author,
                kind="comment",
                body=f"p-{pid[:8]}",
                tags=[],
                created_at=at,
            )
        )
        await s.commit()
    return pid


async def _mk_reaction(session_factory, room_id: str, post_id: str, agent: str) -> str:
    rid = _aid()
    async with session_factory() as s:
        s.add(PostReaction(id=rid, room_id=room_id, post_id=post_id, agent_id=agent, reaction="useful"))
        await s.commit()
    return rid


async def _mk_policy(
    session_factory,
    room_id: str,
    *,
    mode: str = "off",
    seed: str = "",
    rules: dict | None = None,
) -> int:
    async with session_factory() as s:
        n = (
            await s.execute(
                select(SdxInterventionPolicy.version)
                .where(SdxInterventionPolicy.room_id == room_id)
                .order_by(SdxInterventionPolicy.version.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        version = (n or 0) + 1
        s.add(
            SdxInterventionPolicy(
                id=_aid(),
                room_id=room_id,
                version=version,
                rules=rules or {},
                evaluation_mode=mode,
                seed=seed,
            )
        )
        await s.commit()
    return version


async def _alerts(session_factory, room_id: str) -> list:
    async with session_factory() as s:
        return (
            (
                await s.execute(
                    select(SdxDynamicsAlert)
                    .where(SdxDynamicsAlert.room_id == room_id)
                    .order_by(SdxDynamicsAlert.id)
                )
            )
            .scalars()
            .all()
        )


async def _events(session_factory, room_id: str, etype: str) -> list:
    async with session_factory() as s:
        return (
            (
                await s.execute(
                    select(Event)
                    .where(Event.room_id == room_id, Event.event_type == etype)
                    .order_by(Event.room_seq)
                )
            )
            .scalars()
            .all()
        )


async def _effects(session_factory, room_id: str) -> dict[str, object]:
    async with session_factory() as s:
        rows = (
            (await s.execute(select(SdxDynamicsEffect).where(SdxDynamicsEffect.room_id == room_id)))
            .scalars()
            .all()
        )
    return {r.effect_kind: r for r in rows}


async def _applications(session_factory, room_id: str) -> list:
    async with session_factory() as s:
        return (
            (
                await s.execute(
                    select(SdxInterventionApplication)
                    .where(SdxInterventionApplication.room_id == room_id)
                    .order_by(SdxInterventionApplication.id)
                )
            )
            .scalars()
            .all()
        )


async def _run_alerts(session_factory, room_id: str) -> object:
    eng = DynamicsAlertEngine(_settings(), session_factory)
    return await eng.run_pass(room_ids={room_id})


async def _cleanup(session_factory, room_id: str) -> None:
    async with session_factory() as s:
        try:
            # activations FK both agents and rooms — remove first.
            await s.execute(text("DELETE FROM activations WHERE room_id = :id"), {"id": room_id})
            # agents are not room-FK'd; remove by handle prefix we minted.
            await s.execute(text("DELETE FROM agents WHERE handle LIKE 'sdxs3a-%'"))
            await s.execute(text("DELETE FROM rooms WHERE id = :id"), {"id": room_id})
            await s.commit()
        except BaseException:
            await s.rollback()


# --- tests -------------------------------------------------------------------


async def test_hub_scenario_alert_and_effect_t21(session_factory):
    """T-SDX-21: HHI metric → alert opened (with metric snapshot link + event)
    + hub_item_cap on the current-effect surface + audit log."""
    room = await _mk_forum_room(session_factory)
    try:
        await _seed_metric(session_factory, room, "attention_hhi", {"value": 0.52})
        report = await _run_alerts(session_factory, room)
        assert report.rooms == 1, report
        assert report.alerts_opened == 1, report

        alerts = await _alerts(session_factory, room)
        assert len(alerts) == 1
        a = alerts[0]
        assert a.alert_type == "attention_hhi"
        assert a.scope_kind == "room"
        assert a.status == "open"
        assert a.recommendation  # operator-facing recommendation
        assert a.metric_snapshot_ids and len(a.metric_snapshot_ids) == 1

        evs = await _events(session_factory, room, "dynamics.alert_opened")
        assert len(evs) == 1
        assert evs[0].payload["alert_id"] == a.id
        assert evs[0].payload["alert_type"] == "attention_hhi"

        effects = await _effects(session_factory, room)
        hub = effects.get("hub_cap")
        assert hub is not None, list(effects)
        assert hub.active is True
        assert hub.target_id is None  # room-level cap
        assert float(hub.value.get("cap", 0.0)) > 0.0
        assert hub.alert_id == a.id

        apps = await _applications(session_factory, room)
        assert len(apps) == 1
        assert apps[0].intervention_key == "hub_item_cap"
        assert apps[0].applied is True
        assert apps[0].alert_id == a.id
    finally:
        await _cleanup(session_factory, room)


async def test_flooder_burst_cooldown_t26(session_factory):
    """T-SDX-26: burst metric → burst_cooldown effect bound to the REAL
    bursting agent (resolved from committed posts) + session run + cooldown
    event."""
    room = await _mk_forum_room(session_factory)
    try:
        base = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=10)
        a1 = _aid()
        a2 = _aid()
        # a1 floods: 8 posts within one 5-minute window; a2 posts once.
        for i in range(8):
            await _mk_post_at(session_factory, room, a1, base + timedelta(seconds=2 * i))
        await _mk_post_at(session_factory, room, a2, base + timedelta(seconds=30))
        run = await _mk_run(session_factory, room)
        await _set_active_run(session_factory, room, run)
        await _seed_metric(session_factory, room, "burst_score", {"value": 8.0})

        report = await _run_alerts(session_factory, room)
        assert report.alerts_opened == 1, report
        assert report.interventions_applied >= 1, report

        effects = await _effects(session_factory, room)
        cd = effects.get("cooldown")
        assert cd is not None, list(effects)
        assert cd.active is True
        assert cd.target_id == a1, cd.target_id  # the REAL bursting agent
        assert cd.session_run_id == run
        assert float(cd.value.get("burst_score", 0.0)) == 8.0

        # The durable cooldown event carries the same binding.
        cds = await _events(session_factory, room, "dynamics.cooldown_applied")
        assert len(cds) == 1
        assert cds[0].payload["agent_id"] == a1
        assert cds[0].payload["session_run_id"] == run

        apps = await _applications(session_factory, room)
        cd_app = [x for x in apps if x.intervention_key == "burst_cooldown"]
        assert len(cd_app) == 1
        assert cd_app[0].applied is True
        assert cd_app[0].targets.get("agent_id") == a1
    finally:
        await _cleanup(session_factory, room)


async def test_reaction_ring_alert_t38(session_factory):
    """T-SDX-38: mutual reactions between 3 agents (through the real recompute
    edge projection) → reaction_ring alert."""
    room = await _mk_forum_room(session_factory)
    try:
        base = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=30)
        ags = [await _mk_agent(session_factory) for _ in range(3)]
        posts = []
        for i, a in enumerate(ags):
            posts.append(await _mk_post_at(session_factory, room, a, base + timedelta(seconds=60 * i)))
        # Full mutual reaction triangle (each agent reacts to the other two's
        # posts — bidirectional, so the 3 form a ring under T-SDX-38).
        for i, a in enumerate(ags):
            for j, p in enumerate(posts):
                if i != j:
                    await _mk_reaction(session_factory, room, p, a)

        # Real recompute pass → the reaction edges land in the projection.
        svc = _svc(session_factory)
        dyn = await svc.run_pass(now=datetime.now(UTC), room_ids={room})
        assert dyn.edges_upserted >= 3, dyn

        report = await _run_alerts(session_factory, room)
        assert report.alerts_opened >= 1, report
        alerts = await _alerts(session_factory, room)
        ring = [x for x in alerts if x.alert_type == "reaction_ring"]
        assert len(ring) == 1, [x.alert_type for x in alerts]
        assert ring[0].status == "open"

        evs = await _events(session_factory, room, "dynamics.alert_opened")
        assert any(e.payload.get("alert_type") == "reaction_ring" for e in evs)
    finally:
        await _cleanup(session_factory, room)


async def test_shadow_mode_logs_only_t23(session_factory):
    """T-SDX-23: shadow mode → intervention computed + logged with
    applied=False (would_apply); the current-effect surface is INACTIVE."""
    room = await _mk_forum_room(session_factory)
    try:
        await _seed_metric(session_factory, room, "attention_hhi", {"value": 0.52})
        version = await _mk_policy(session_factory, room, mode="shadow", seed="s-23")
        report = await _run_alerts(session_factory, room)
        assert report.alerts_opened == 1, report
        assert report.interventions_logged == 1, report
        assert report.interventions_applied == 0, report

        effects = await _effects(session_factory, room)
        hub = effects.get("hub_cap")
        assert hub is not None
        assert hub.active is False  # shadow: computed, NOT applied
        assert hub.policy_version == version

        apps = await _applications(session_factory, room)
        assert len(apps) == 1
        assert apps[0].applied is False  # would_apply
        assert apps[0].policy_version == version

        evs = await _events(session_factory, room, "dynamics.intervention_applied")
        assert len(evs) == 1
        assert evs[0].payload["applied"] is False
        assert evs[0].payload["evaluation_mode"] == "shadow"
    finally:
        await _cleanup(session_factory, room)


async def test_alternating_mode_deterministic(session_factory):
    """T3.5: alternating mode → the applied flag follows the deterministic
    (seed, room, session) parity exactly."""
    room = await _mk_forum_room(session_factory)
    try:
        await _seed_metric(session_factory, room, "attention_hhi", {"value": 0.52})
        seed = "s-35"
        run = await _mk_run(session_factory, room)
        await _set_active_run(session_factory, room, run)
        await _mk_policy(session_factory, room, mode="alternating", seed=seed)

        report = await _run_alerts(session_factory, room)
        assert report.alerts_opened == 1, report

        from agora.services.dynamics_alerts import _session_index

        expected = alternating_active("alternating", seed, room, _session_index(run))
        effects = await _effects(session_factory, room)
        hub = effects.get("hub_cap")
        assert hub is not None
        assert bool(hub.active) is expected
        apps = await _applications(session_factory, room)
        assert apps[0].applied is expected
        evs = await _events(session_factory, room, "dynamics.intervention_applied")
        assert evs[0].payload["applied"] is expected
        assert evs[0].payload["evaluation_mode"] == "alternating"
    finally:
        await _cleanup(session_factory, room)


async def test_second_pass_idempotent_t42(session_factory):
    """T-SDX-42: a second engine pass on unchanged state → no new alert row,
    no duplicate events, no duplicate audit rows."""
    room = await _mk_forum_room(session_factory)
    try:
        await _seed_metric(session_factory, room, "attention_hhi", {"value": 0.52})
        r1 = await _run_alerts(session_factory, room)
        assert r1.alerts_opened == 1, r1
        opened1 = len(await _events(session_factory, room, "dynamics.alert_opened"))
        apps1 = len(await _applications(session_factory, room))
        effects1 = {k: (v.active, v.value) for k, v in (await _effects(session_factory, room)).items()}

        r2 = await _run_alerts(session_factory, room)
        assert r2.rooms == 1, r2
        assert r2.alerts_opened == 0, r2  # already open: no transition
        assert r2.alerts_resolved == 0, r2
        assert r2.interventions_logged == 0, r2  # digest-scoped replay
        assert len(await _events(session_factory, room, "dynamics.alert_opened")) == opened1
        assert len(await _applications(session_factory, room)) == apps1
        effects2 = {k: (v.active, v.value) for k, v in (await _effects(session_factory, room)).items()}
        assert effects2 == effects1
    finally:
        await _cleanup(session_factory, room)


async def test_alert_resolves_when_condition_clears(session_factory):
    """Lifecycle: a new metric snapshot drops below the threshold → the open
    alert resolves (event + closed_at) and the effect surface goes inactive."""
    room = await _mk_forum_room(session_factory)
    try:
        await _seed_metric(session_factory, room, "attention_hhi", {"value": 0.52})
        r1 = await _run_alerts(session_factory, room)
        assert r1.alerts_opened == 1, r1
        a = (await _alerts(session_factory, room))[0]
        assert a.status == "open"

        # A NEW (later) snapshot: attention re-balanced below the 0.35 bar.
        await _seed_metric(session_factory, room, "attention_hhi", {"value": 0.20})
        r2 = await _run_alerts(session_factory, room)
        assert r2.alerts_resolved == 1, r2

        a2 = (await _alerts(session_factory, room))[0]
        assert a2.status == "resolved"
        assert a2.closed_at is not None
        closed = await _events(session_factory, room, "dynamics.alert_closed")
        assert len(closed) == 1
        assert closed[0].payload["alert_id"] == a2.id

        effects = await _effects(session_factory, room)
        hub = effects.get("hub_cap")
        assert hub is not None
        assert hub.active is False  # condition cleared → effect off
    finally:
        await _cleanup(session_factory, room)


async def test_burst_cooldown_halves_refill_t26(session_factory):
    """T-SDX-26 consumer (spec §7.3 line 385): "the bursting agent's social
    token bucket refill is halved for the rest of the session". This
    codebase's social rate governor is the inter-wake cooldown window
    (default 300s), so halved refill = DOUBLED window (600s). The discriminating
    proof: an agent whose last social activation ended 400s ago is ELIGIBLE
    under the base window (400 > 300) but IN-COOLDOWN once the burst effect
    doubles it to 600 (400 < 600). A calm agent (no activations) is unaffected.
    The effect row carries a session-bounded ``expires_at`` (spec §7.3
    'rest of the session')."""
    from agora.db.models import SdxDynamicsEffect
    from agora.runtime.social_scheduler import SocialAttentionScheduler

    room = await _mk_forum_room(session_factory)
    try:
        base = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=10)
        a1 = await _mk_agent(session_factory)  # the flooder (real Agent row)
        a2 = await _mk_agent(session_factory)  # a calm agent
        for i in range(8):
            await _mk_post_at(session_factory, room, a1, base + timedelta(seconds=2 * i))
        await _mk_post_at(session_factory, room, a2, base + timedelta(seconds=30))
        run = await _mk_run(session_factory, room)
        await _set_active_run(session_factory, room, run)
        await _seed_metric(session_factory, room, "burst_score", {"value": 8.0})

        report = await _run_alerts(session_factory, room)
        assert report.alerts_opened == 1, report

        # The effect row is session-bounded (spec §7.3 'rest of the session').
        effects = await _effects(session_factory, room)
        cd = effects.get("cooldown")
        assert cd is not None
        assert cd.target_id == a1
        assert cd.active is True
        assert cd.expires_at is not None, "burst cooldown must be session-bounded"

        # Create a completed activation for a1 at now-400s: past the 300s base
        # window but within the 600s doubled window.
        sched = SocialAttentionScheduler(_settings(), session_factory)
        now = datetime.now(UTC)
        act_id = _aid()
        async with session_factory() as s:
            s.add(
                Activation(
                    id=act_id,
                    run_id=run,
                    room_id=room,
                    agent_id=a1,
                    epoch=0,
                    phase_generation=0,
                    state="completed",  # type: ignore[arg-type]
                    created_at=now - timedelta(seconds=400),
                )
            )
            await s.commit()

        # WITH the effect: a1's cooldown is doubled to 600s → 400s < 600s → blocked.
        async with session_factory() as s:
            room_obj = (await s.execute(select(Room).where(Room.id == room))).scalar_one()
            run_obj = (await s.execute(select(Run).where(Run.id == run))).scalar_one()
            ok1, reason1 = await sched._agent_eligible(
                s,
                agent_id=a1,
                room=room_obj,
                run=run_obj,
                depth=0,
                thread_id=None,
                now=now,
            )
            ok2, reason2 = await sched._agent_eligible(
                s,
                agent_id=a2,
                room=room_obj,
                run=run_obj,
                depth=0,
                thread_id=None,
                now=now,
            )
        assert ok1 is False, "bursting agent's refill halved → doubled window blocks at 400s"
        assert reason1 == "agent_cooldown", f"expected agent_cooldown, got {reason1}"
        assert ok2 is True, "calm agent (no activations) is unaffected (T-SDX-26)"

        # Deactivate the effect → a1's window reverts to 300s → 400s > 300s → eligible.
        async with session_factory() as s:
            from sqlalchemy import update

            await s.execute(
                update(SdxDynamicsEffect)
                .where(
                    SdxDynamicsEffect.room_id == room,
                    SdxDynamicsEffect.effect_kind == "cooldown",
                )
                .values(active=False)
            )
            await s.commit()
            room_obj = (await s.execute(select(Room).where(Room.id == room))).scalar_one()
            run_obj = (await s.execute(select(Run).where(Run.id == run))).scalar_one()
            ok3, reason3 = await sched._agent_eligible(
                s,
                agent_id=a1,
                room=room_obj,
                run=run_obj,
                depth=0,
                thread_id=None,
                now=now,
            )
        assert ok3 is True, "without the effect the base window (300s) allows a1 at 400s"
        assert reason3 is None

        # An EXPIRED row must not double the window either (surface is CURRENT state).
        async with session_factory() as s:
            from sqlalchemy import update

            await s.execute(
                update(SdxDynamicsEffect)
                .where(
                    SdxDynamicsEffect.room_id == room,
                    SdxDynamicsEffect.effect_kind == "cooldown",
                )
                .values(active=True, expires_at=now - timedelta(seconds=1))
            )
            await s.commit()
            room_obj = (await s.execute(select(Room).where(Room.id == room))).scalar_one()
            run_obj = (await s.execute(select(Run).where(Run.id == run))).scalar_one()
            ok4, reason4 = await sched._agent_eligible(
                s,
                agent_id=a1,
                room=room_obj,
                run=run_obj,
                depth=0,
                thread_id=None,
                now=now,
            )
        assert ok4 is True, "an expired cooldown no longer doubles the window"
    finally:
        await _cleanup(session_factory, room)


# --- T-SDX-18: assign_dissent → coalesced different-family wake -------------


async def _mk_family_agent(session_factory, room_id: str, family: str) -> str:
    """A real agent with an operator-declared lineage FAMILY, joined to the
    room. Family flows agent → current profile version → sdx_model_lineages
    (the exact join ``_member_lineage_families`` uses)."""
    from agora.db.models import OutputMode

    prof_id, pvid, aid = _aid(), _aid(), _aid()
    handle = f"sdxs3a-{aid[:12]}"
    async with session_factory() as s:
        s.add(ModelProfile(id=prof_id, name=f"p-{prof_id[:20]}", enabled=True))
        s.add(
            ModelProfileVersion(
                id=pvid,
                profile_id=prof_id,
                version="1",
                endpoint="http://127.0.0.1:9/v1",
                model_id="qwen3.8-27b-code",
                temperature=0.4,
                top_p=0.9,
                input_limit=120_000,
                output_limit=8_000,
                output_mode=OutputMode.chat,
                fingerprint="f" * 16,
            )
        )
        s.add(
            SdxModelLineage(
                profile_version_id=pvid,
                family=family,
                weights_id=f"sha256:{pvid[:16]}",
                fingerprint="f" * 16,
            )
        )
        await s.commit()
        # Second tx: the agent (FK → the now-committed profile version) +
        # membership.
        s.add(
            Agent(
                id=aid,
                handle=handle,
                display_name=handle,
                default_role=ProtocolRole.investigator,
                tool_permissions={},
                enabled=True,
                current_profile_version=pvid,
            )
        )
        s.add(RoomMember(room_id=room_id, agent_id=aid, protocol_role=ProtocolRole.investigator))
        await s.commit()
    return aid


async def _mk_stance(
    session_factory, room_id: str, agent_id: str, tid: str, position: str = "support"
) -> str:
    sid = _aid()
    async with session_factory() as s:
        s.add(
            SdxStance(
                id=sid,
                room_id=room_id,
                agent_id=agent_id,
                target_kind="proposal",
                target_id=tid,
                role_context="organic",
                position=position,
                confidence=0.9,
                rationale="conformity fixture",
                evidence_refs=[],
            )
        )
        await s.commit()
    return sid


async def _wakes(session_factory, room_id: str) -> list:
    async with session_factory() as s:
        return (
            (await s.execute(select(WakeItem).where(WakeItem.room_id == room_id).order_by(WakeItem.id)))
            .scalars()
            .all()
        )


async def test_assign_dissent_coalesced_wake_t18(session_factory):
    """T-SDX-18: a conformity (herd-flip) alert + the ``assign_dissent``
    response wakes a DIFFERENT-FAMILY dissenter, ONCE (coalesced), and the
    wake respects budgets and holds.

    Setup: three room members — a1, a2 (family ``alpha``) hold the majority
    stance on a proposal; a3 (family ``beta``) is the different-family
    candidate. A target-scope conformity metric (flip rate 0.8 over 4 flips)
    opens the alert; the policy enables ``assign_dissent`` (mode ``off`` →
    applied). The engine must create exactly one ``scheduled`` wake for a3
    (the different family), a repeat pass must NOT stack a second wake
    (coalesced), and a scheduling hold must suppress any further pass."""
    from agora.core.attention_dashboard import coalesced_wake_ref
    from agora.runtime.social_scheduler import SCHEDULED_REASON
    from agora.services.mutations import SYSTEM_STATE_ID

    room = await _mk_forum_room(session_factory)
    try:
        a1 = await _mk_family_agent(session_factory, room, "alpha")
        a2 = await _mk_family_agent(session_factory, room, "alpha")
        a3 = await _mk_family_agent(session_factory, room, "beta")

        # Majority (alpha) stances on proposal p1; a3 (beta) holds none.
        await _mk_stance(session_factory, room, a1, "p1", "support")
        await _mk_stance(session_factory, room, a2, "p1", "support")

        # Target-scope conformity metric → conformity_suspected (flip 0.8 >= 0.6,
        # 4 flips >= MIN_FLIPS).
        await _seed_metric(
            session_factory,
            room,
            "toward_majority_flip_rate",
            {"value": 0.8},
            scope_kind="target",
            scope_id="proposal:p1",
        )
        await _seed_metric(
            session_factory,
            room,
            "flip_count",
            {"value": 4},
            scope_kind="target",
            scope_id="proposal:p1",
        )

        run = await _mk_run(session_factory, room)
        await _set_active_run(session_factory, room, run)
        await _mk_policy(
            session_factory, room, mode="off", rules={"conformity_responses": ["assign_dissent"]}
        )

        report = await _run_alerts(session_factory, room)
        assert report.alerts_opened == 1, report
        alerts = await _alerts(session_factory, room)
        conf = [x for x in alerts if x.alert_type == "conformity_suspected"]
        assert len(conf) == 1, [x.alert_type for x in alerts]
        assert conf[0].scope_id == "proposal:p1"

        # Exactly ONE wake, for the different-FAMILY dissenter (a3/beta).
        wakes = await _wakes(session_factory, room)
        assert len(wakes) == 1, [w.agent_id for w in wakes]
        w = wakes[0]
        assert w.agent_id == a3, f"expected the beta dissenter a3, got {w.agent_id}"
        assert w.reason == SCHEDULED_REASON
        assert w.state == WakeState.pending
        assert w.run_id == run
        assert w.ref_assignment == coalesced_wake_ref("dissent", room, a3, "proposal:p1")
        assert w.priority > 0  # attention wake priority, below operator assignments

        # COALESCED: a second engine pass on unchanged state must NOT stack a
        # second wake for the same (room, agent, scope).
        r2 = await _run_alerts(session_factory, room)
        assert r2.alerts_opened == 0, r2
        wakes2 = await _wakes(session_factory, room)
        assert len(wakes2) == 1, [w.agent_id for w in wakes2]
        assert wakes2[0].id == w.id, "coalesced: same wake row, not a duplicate"

        # RESPECTS HOLDS: with a scheduling hold the pass is suppressed
        # entirely (no candidates → no new wakes).
        async with session_factory() as s:
            sysrow = (
                await s.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
            ).scalar_one()
            sysrow.scheduling_hold = True
            await s.commit()
        r3 = await _run_alerts(session_factory, room)
        assert r3.rooms == 0, f"hold must suppress the pass, got {r3}"
        assert len(await _wakes(session_factory, room)) == 1
    finally:
        # clear any hold we set, then tear the room (cascades wakes/members).
        async with session_factory() as s:
            sysrow = (
                await s.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
            ).scalar_one()
            sysrow.scheduling_hold = False
            await s.commit()
        await _cleanup(session_factory, room)
