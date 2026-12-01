"""SDX Phase S3 T3.4 — scheduler CONSUMERS of the wake-selection interventions
(spec §7.3) against the compose PostgreSQL on 127.0.0.1:5435 (integration
marker).

The pure evaluators (``cross_family_first`` / ``fair_share_bonus``) are covered
by tests/unit/test_sdx_s3_dashboard.py. This file exercises the DB-wired seams
in ``agora.runtime.social_scheduler`` — the place where a committed forum event
turns into an ordered recipient list and a ``scheduled`` wake:

  * cross_family_pairing — the NON-primary recipient tier is re-ordered to
    prefer an agent from a DIFFERENT family than the author (direct reply /
    mention targets are a MUST and are never touched).
  * fair_share — a fairness bonus promotes below-median-activation-share
    agents ahead of above-median ones (extends SRC-1.0 starvation protection).
  * scout_wake — a room under an ACTIVE neglected-questions effect wakes its
    current ``scout`` role-holder ONCE (coalesced), reason ``scheduled``, so the
    existing T3.6 scheduler claims it with its normal budget/hold gates.

Each consumer is gated on the ACTIVE (applied) current-effect surface
(``sdx_dynamics_effects``): a shadow (``active=False``), an expired, or an
absent row changes NOTHING (T-SDX-23), and the whole pass is a no-op when the
feature flag is off.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text

from agora.db.models import (
    Activation,
    Agent,
    ModelProfile,
    ModelProfileVersion,
    OutputMode,
    ProtocolRole,
    Room,
    RoomMember,
    Run,
    SdxDynamicsEffect,
    SdxModelLineage,
    SdxRoleAssignment,
    SystemState,
    WakeItem,
    WakeState,
)
from agora.services.forum_sessions import FORUM_SESSION_KIND
from agora.services.mutations import SYSTEM_STATE_ID
from tests.integration.test_sdx_s3_dynamics import _settings


@pytest.fixture(scope="module")
def engine():
    from agora.db.session import make_engine

    return make_engine(_settings())


@pytest.fixture(scope="module")
def session_factory(engine):
    from agora.db.session import make_session_factory

    return make_session_factory(engine)


def _aid() -> str:
    return str(uuid.uuid4())


async def _mk_forum_room(session_factory) -> str:
    rid = _aid()
    async with session_factory() as s:
        s.add(Room(id=rid, title=f"sdxs3c-{_aid()[:8]}", mode="open_forum"))
        await s.commit()
    return rid


async def _mk_family_agent(session_factory, room_id: str, family: str) -> str:
    """A real agent with an operator-declared lineage FAMILY, joined to the
    room. Family flows agent → current profile version → sdx_model_lineages
    (the exact join ``_member_lineage_families`` uses)."""
    prof_id, pvid, aid = _aid(), _aid(), _aid()
    handle = f"sdxs3c-{aid[:12]}"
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


async def _mk_forum_run(session_factory, room_id: str) -> str:
    """An ACTIVE FORUM_SESSION run, set as the room's active run."""
    rid = _aid()
    async with session_factory() as s:
        s.add(
            Run(
                id=rid,
                room_id=room_id,
                state="active",  # type: ignore[arg-type]
                phase="FORUM",
                kind=FORUM_SESSION_KIND,
                config_snapshot={},
                budget={},
                forum_policy_snapshot={"sdx": {"enabled": True, "roles": {}, "lineages": {}}},
            )
        )
        await s.flush()
        await s.execute(
            text("UPDATE rooms SET active_run_id = :r WHERE id = :id"),
            {"r": rid, "id": room_id},
        )
        await s.commit()
    return rid


async def _seed_effect(
    session_factory, room_id: str, kind: str, *, value: dict | None = None, active: bool = True
) -> None:
    async with session_factory() as s:
        s.add(
            SdxDynamicsEffect(
                room_id=room_id,
                effect_kind=kind,
                target_id=None,
                value=value or {"active": True},
                active=active,
                policy_version=1,
            )
        )
        await s.commit()


async def _mk_activation(session_factory, room_id: str, run_id: str, agent_id: str) -> None:
    """One completed activation (the durable record the fair-share split reads)."""
    async with session_factory() as s:
        s.add(
            Activation(
                id=_aid(),
                run_id=run_id,
                room_id=room_id,
                agent_id=agent_id,
                epoch=0,
                phase_generation=0,
                state="completed",  # type: ignore[arg-type]
                created_at=datetime.now(UTC) - timedelta(minutes=30),
            )
        )
        await s.commit()


async def _mk_scout_role(session_factory, room_id: str, agent_id: str) -> None:
    async with session_factory() as s:
        s.add(
            SdxRoleAssignment(
                room_id=room_id,
                agent_id=agent_id,
                role_key="scout",
                role_version=1,
                starts_at=datetime.now(UTC) - timedelta(hours=1),
                assigned_by_kind="operator",
                assigned_by_ref="test",
            )
        )
        await s.commit()


async def _wakes(session_factory, room_id: str) -> list:
    async with session_factory() as s:
        return (
            (await s.execute(select(WakeItem).where(WakeItem.room_id == room_id).order_by(WakeItem.id)))
            .scalars()
            .all()
        )


async def _cleanup(session_factory, room_id: str) -> None:
    async with session_factory() as s:
        try:
            await s.execute(text("DELETE FROM activations WHERE room_id = :id"), {"id": room_id})
            await s.execute(text("DELETE FROM agents WHERE handle LIKE 'sdxs3c-%'"))
            await s.execute(text("DELETE FROM rooms WHERE id = :id"), {"id": room_id})
            await s.commit()
        except BaseException:
            await s.rollback()


def _scheduler(session_factory):
    from agora.runtime.social_scheduler import SocialAttentionScheduler

    return SocialAttentionScheduler(_settings(), session_factory)


# --- cross_family_pairing -----------------------------------------------------


async def test_cross_family_pairing_prefers_different_family(session_factory):
    """§7.3: "Wake selection for replies ... prefers an eligible agent from a
    different family than the author, when one has remaining allowance."

    Author a1 is family ``alpha``; the non-primary tail is [a2(alpha), a3(beta)].
    With an ACTIVE cross_family_pairing effect the different-family agent a3
    must be promoted ahead of the same-family a2. The direct reply target
    (primary) is never touched."""
    from agora.core.attention_dashboard import cross_family_first

    room = await _mk_forum_room(session_factory)
    try:
        a1 = await _mk_family_agent(session_factory, room, "alpha")  # author
        a2 = await _mk_family_agent(session_factory, room, "alpha")
        a3 = await _mk_family_agent(session_factory, room, "beta")
        run = await _mk_forum_run(session_factory, room)
        await _seed_effect(session_factory, room, "cross_family_pairing")

        # Sanity: the pure core does exactly this reorder given the families.
        cands = [
            {"agent_id": a2, "family": "alpha", "remaining": 1},
            {"agent_id": a3, "family": "beta", "remaining": 1},
        ]
        assert [c["agent_id"] for c in cross_family_first("alpha", cands, active=True)] == [a3, a2]

        # The live consumer reorders the NON-primary tail the same way.
        sched = _scheduler(session_factory)
        async with session_factory() as s:
            run_obj = (await s.execute(select(Run).where(Run.id == run))).scalar_one()
            ordered = [a2, a3]  # a2 (alpha) listed first in the base order
            out = await sched._sdx_reorder_recipients(s, room, run_obj, a1, ordered, primary_count=0)
        assert out == [a3, a2], f"different-family agent must lead the tail, got {out}"

        # The primary (direct reply) is preserved even when it is same-family.
        async with session_factory() as s:
            out2 = await sched._sdx_reorder_recipients(s, room, run_obj, a1, [a2, a3], primary_count=1)
        assert out2[0] == a2, "the direct reply/mention target is a MUST and is never reordered"

        # Shadow (active=False) → NO change (T-SDX-23).
        async with session_factory() as s:
            await s.execute(
                text(
                    "UPDATE agora.sdx_dynamics_effects SET active = false "
                    "WHERE room_id = :r AND effect_kind = 'cross_family_pairing'"
                ),
                {"r": room},
            )
            await s.commit()
            run_obj = (await s.execute(select(Run).where(Run.id == run))).scalar_one()
            out3 = await sched._sdx_reorder_recipients(s, room, run_obj, a1, [a2, a3], primary_count=0)
        assert out3 == [a2, a3], "shadow mode must not reshape wake selection"
    finally:
        await _cleanup(session_factory, room)


# --- fair_share ----------------------------------------------------------------


async def test_fair_share_promotes_below_median(session_factory):
    """§7.3: "Wake selection gives a fairness bonus to agents below the median
    activation share." a1/a2 have many completed activations (above median),
    a3/a4 few (below). With an ACTIVE fair_share effect the below-median
    agents are promoted ahead of the above-median ones in the non-primary
    tier, preserving base order within each tier."""
    room = await _mk_forum_room(session_factory)
    try:
        a1 = await _mk_family_agent(session_factory, room, "alpha")
        a2 = await _mk_family_agent(session_factory, room, "alpha")
        a3 = await _mk_family_agent(session_factory, room, "beta")
        a4 = await _mk_family_agent(session_factory, room, "beta")
        run = await _mk_forum_run(session_factory, room)

        # a1/a2 are "loud" (many activations); a3/a4 are starved (few).
        for _ in range(3):
            await _mk_activation(session_factory, room, run, a1)
            await _mk_activation(session_factory, room, run, a2)
        await _mk_activation(session_factory, room, run, a3)
        await _mk_activation(session_factory, room, run, a4)
        await _seed_effect(session_factory, room, "fair_share")

        sched = _scheduler(session_factory)
        async with session_factory() as s:
            shares = await sched._sdx_activation_shares(s, room, [a1, a2, a3, a4])
        # a3/a4 strictly below the median; a1/a2 above.
        median = sorted(shares.values())[len(shares) // 2]
        assert shares[a3] < median and shares[a4] < median
        assert shares[a1] > shares[a3]

        async with session_factory() as s:
            run_obj = (await s.execute(select(Run).where(Run.id == run))).scalar_one()
            ordered = [a1, a2, a3, a4]  # base (above-median-first) order
            out = await sched._sdx_reorder_recipients(s, room, run_obj, a1, ordered, primary_count=0)
        # Below-median (a3, a4) promoted to the front, base order preserved
        # within each tier: [a3, a4] then [a1, a2].
        assert out[:2] == [a3, a4], f"below-median agents must lead, got {out}"
        assert set(out) == {a1, a2, a3, a4}, "fair share re-orders, never adds/removes"

        # Feature flag off → the pass is a no-op (base order unchanged).
        sched_off = SocialAttentionSchedulerOff(session_factory)
        async with session_factory() as s:
            run_obj = (await s.execute(select(Run).where(Run.id == run))).scalar_one()
            out_off = await sched_off._sdx_reorder_recipients(s, room, run_obj, a1, ordered, primary_count=0)
        assert out_off == ordered, "feature flag off must leave wake selection untouched"
    finally:
        await _cleanup(session_factory, room)


class SocialAttentionSchedulerOff:
    """The scheduler with the SDX feature flag OFF (a no-op consumer)."""

    def __init__(self, session_factory):
        from agora.runtime.social_scheduler import SocialAttentionScheduler

        off = _settings(sdx=False)
        self._inner = SocialAttentionScheduler(off, session_factory)

    async def _sdx_reorder_recipients(self, *a, **k):
        return await self._inner._sdx_reorder_recipients(*a, **k)


# --- scout_wake -----------------------------------------------------------------


async def test_scout_wake_coalesced(session_factory):
    """§7.3: "The `scout` is woken with the neglected-question digest."

    A room with an ACTIVE scout_wake effect + a current ``scout`` role-holder:
    the attention pass creates exactly ONE ``scheduled`` wake for the scout
    (reason ``scheduled`` so the T3.6 scheduler claims it with its normal
    gates), a repeat pass coalesces (no stack), and a scheduling hold
    suppresses the pass."""
    from agora.core.attention_dashboard import coalesced_wake_ref
    from agora.runtime.social_scheduler import SCHEDULED_REASON

    room = await _mk_forum_room(session_factory)
    try:
        scout = await _mk_family_agent(session_factory, room, "alpha")
        await _mk_family_agent(session_factory, room, "beta")
        run = await _mk_forum_run(session_factory, room)
        await _mk_scout_role(session_factory, room, scout)
        await _seed_effect(session_factory, room, "scout_wake", value={"digest_count": 3})

        sched = _scheduler(session_factory)
        report = await sched.run_pass()
        assert report.disabled is False

        wakes = await _wakes(session_factory, room)
        assert len(wakes) == 1, [w.agent_id for w in wakes]
        w = wakes[0]
        assert w.agent_id == scout, "the SCOUT is woken, not another member"
        assert w.reason == SCHEDULED_REASON
        assert w.state == WakeState.pending
        assert w.run_id == run
        assert w.ref_assignment == coalesced_wake_ref("scout", room, scout, "digest:3")
        assert w.priority > 0

        # COALESCED: a second pass on unchanged state must NOT stack a second
        # wake for the same (room, scout, digest).
        await sched.run_pass()
        wakes2 = await _wakes(session_factory, room)
        assert len(wakes2) == 1, [w.agent_id for w in wakes2]
        assert wakes2[0].id == w.id, "coalesced: same wake row, not a duplicate"

        # No scout role → no wake (spec: the scout specifically is woken).
        async with session_factory() as s:
            await s.execute(
                text("UPDATE agora.sdx_role_assignments SET ends_at = now() WHERE room_id = :r"),
                {"r": room},
            )
            await s.commit()
        await sched.run_pass()
        assert len(await _wakes(session_factory, room)) == 1, "no active scout → no new wake"

        # A scheduling hold suppresses the pass entirely.
        async with session_factory() as s:
            sysrow = (
                await s.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
            ).scalar_one()
            sysrow.scheduling_hold = True
            await s.commit()
        report_held = await sched.run_pass()
        assert report_held.held is True
        assert len(await _wakes(session_factory, room)) == 1
    finally:
        async with session_factory() as s:
            sysrow = (
                await s.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
            ).scalar_one()
            sysrow.scheduling_hold = False
            await s.commit()
        await _cleanup(session_factory, room)
