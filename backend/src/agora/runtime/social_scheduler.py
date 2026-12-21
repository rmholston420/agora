"""SOC-5 — demand-driven attention / scheduler (SOC 7.1–7.3, ADR-0039 repurpose).

ADR-0061 §9 + D8: bounded FORUM sessions are DEMAND-DRIVEN, not
cadence-driven. This module is the producer half of that — the periodic
controller tick that turns COMMITTED forum content into bounded attention
groups + passive notifications + ``scheduled`` wake items. It invokes NO
models:

    §7.1 committed forum event  ->  outbox intent (forum.attention.derive)
    §7.2 controller tick         ->  derive attention (cheap eligibility
                                     before inference), coalesce groups,
                                     enforce causal circuit breakers, create
                                     `scheduled` wakes + passive notifications
    §7.2 step 7 + ADR-0039       ->  the EXISTING T3.6 Scheduler consumes the
                                     `scheduled` wakes into activations
                                     (unchanged — this slice is the producer)

The T3.6 scheduler (``runtime/scheduler.py``) remains the single authority
that turns wakes into activations; this pass only creates wakes / attention /
notifications, and never bypasses a hold, capacity, budget, or causal-breaker
check.

Mode-gated: with ``AGORA_SOC_FORUM_ENABLED=False`` (the default until SOC-G2)
every pass is a no-op (report ``disabled``). The §7.2 tick "reads persisted
due records" — it selects due attention-derive outbox intents + due
``social_checkpoints`` with safe row locking, never a model call.

The ``commit_failure`` LIVE caller (SOC 3.3): a failed bounded session is
finalized by :class:`ForumFailureReconciler` — the worker failure hook that
sets the PERSISTENT renewal hold (no infinite restart loop). SOC-4 left
``commit_failure`` with no live caller (catalog-ready only); this slice wires
it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from agora.core import social as soc
from agora.core.attention_dashboard import coalesced_wake_ref, cross_family_first, fair_share_bonus
from agora.db.models import (
    Activation,
    ActivationState,
    Agent,
    Outbox,
    OutboxState,
    Post,
    Room,
    RoomMember,
    RoomMode,
    RoomStatus,
    Run,
    RunMember,
    RunState,
    SdxDynamicsEffect,
    SdxRoleAssignment,
    SocialAttention,
    SocialCheckpoint,
    SocialNotification,
    Subscription,
    SystemState,
    WakeItem,
    WakeState,
)
from agora.runtime.scheduler import SCHEDULER_ADVISORY_KEY
from agora.services.budgets import research_exhausted
from agora.services.dynamics_recompute import _member_lineage_families
from agora.services.forum_sessions import FORUM_SESSION_KIND, ForumSessionService
from agora.services.mutations import SYSTEM_STATE_ID
from agora.settings import AgoraSettings

#: Outbox intent kind: a committed forum content event asks the attention
#: processor to derive durable notification / attention groups (§7.1).
OUTBOX_ATTENTION_DERIVE_KIND = "forum.attention.derive"

#: The ``scheduled`` wake reason the ADR-0039 cadence producer used — now
#: repurposed as the demand-driven attention tick's wake source (ADR-0061 D8).
SCHEDULED_REASON = "scheduled"

#: The exploration checkpoint type (SOC 7.2: "an authorized exploration
#: opportunity"; the §4.1 ``exploration_interval_seconds`` interval).
CHECKPOINT_EXPLORATION = "exploration"

#: The ``social_attention.reason_priority`` ordering is delegated to
#: :func:`soc.attention_priority`; the wake ``priority`` column is a small
#: integer where HIGHER is scheduled first by the T3.6 scheduler
#: (``order_by(priority.desc())``). Invert: a lower attention-priority index
#: (more urgent) maps to a HIGHER wake priority.
_WAKE_PRIORITY_BASE = 100

#: The 15-minute causal window (SOC 7.3: "max six activations per thread per
#: rolling 15-minute window").
_THREAD_WINDOW = timedelta(minutes=15)

#: The lease for a claimed attention-derive intent (matches the outbox lease
#: convention; short — the derive is a bounded DB transaction).
_ATTENTION_LEASE = timedelta(seconds=30)

#: §7.2: the machine-reason strings a no-op (empty) check records when it
#: advances a checkpoint without creating a wake.
EMPTY_CHECK_ADVANCE = "empty_check_advance"


def session_policy(run: Run) -> dict[str, Any]:
    """The forum session's frozen §4.1 policy table (``dict[str, Any]``).
    ``None``-safe — a research run (no forum snapshot) yields the default
    table; the tick never reads a forum run's policy off the mutable room,
    only the frozen session snapshot (SOC 3.1: the snapshot is the source of
    truth). Typed ``dict[str, Any]`` to match the house policy-reading
    pattern (``create_session._policy_snapshot``) so ``int(policy.get(...))``
    reads like the rest of the codebase."""
    snap = run.forum_policy_snapshot
    if snap and isinstance(snap.get("policy"), dict):
        return dict(snap["policy"])
    return soc.default_policy()


def attention_wake_priority(reason: str) -> int:
    """Map the §7.1 attention reason to the wake ``priority`` integer. The
    T3.6 scheduler orders wakes by ``priority.desc()`` — so the MORE URGENT
    reason (lower :func:`soc.attention_priority` index) gets the HIGHER wake
    priority. Bounded well below the research operator/assignment priorities
    so forum attention never preempts an operator assignment."""
    return _WAKE_PRIORITY_BASE - soc.attention_priority(reason)


@dataclass
class AttentionReport:
    """One attention-derive pass — assertable in tests."""

    disabled: bool = False
    held: bool = False
    considered: int = 0  # intents + checkpoints considered
    attention_groups: int = 0  # social_attention rows upserted
    notifications: int = 0  # passive social_notifications created
    wakes_created: int = 0  # `scheduled` wake items created
    scout_wakes_created: int = 0  # SDX T3.4 coalesced scout digest wakes
    deferred: int = 0  # eligible-but-blocked (cooled down / breaker / cap)
    checkpoints_advanced: int = 0  # empty-check next_due advances


@dataclass
class FailureReport:
    """One failure-reconcile pass (the commit_failure live caller)."""

    disabled: bool = False  # mode gate closed until SOC-G2 -> no-op
    considered: int = 0
    finalized: int = 0
    reasons: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Attention derivation (SOC 7.1) — committed content -> attention + wakes
# ---------------------------------------------------------------------------


class SocialAttentionScheduler:
    """§7.2 the periodic demand-driven attention controller tick.

    Reuses the T3.6 scheduler's pass-level advisory key so two worker
    processes cannot double-derive the same event / double-claim a checkpoint.
    """

    def __init__(self, settings: AgoraSettings, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._settings = settings
        self._session_factory = session_factory

    # --- one tick -------------------------------------------------------------

    async def run_pass(self, *, now: datetime | None = None) -> AttentionReport:
        now = now or datetime.now(UTC)
        report = AttentionReport()
        if not self._settings.AGORA_SOC_FORUM_ENABLED:
            report.disabled = True  # mode gate closed until SOC-G2 -> no-op
            return report
        async with self._session_factory() as session:
            try:
                # Same pass-level serialization key as the T3.6 scheduler:
                # two worker processes cannot double-derive one event or
                # double-claim one checkpoint in the same tick window.
                await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": SCHEDULER_ADVISORY_KEY})
                system = (
                    await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
                ).scalar_one()
                if system.scheduling_hold or system.thermal_hold:
                    report.held = True
                    await session.commit()
                    return report

                # (A) committed forum content -> attention derive (§7.1).
                for intent in await self._due_derive_intents(session, now):
                    report.considered += 1
                    await self._derive_intent(session, intent, now, report)

                # (B) due exploration checkpoints -> bounded opportunity (§7.2).
                for ckpt in await self._due_checkpoints(session, now):
                    report.considered += 1
                    advanced = await self._exploration_ckpt(session, ckpt, now, report)
                    if advanced:
                        report.checkpoints_advanced += 1

                # (C) SDX T3.4: scout wake for rooms under an ACTIVE
                # neglected-questions effect (spec §7.3).
                await self._sdx_scout_wake_pass(session, now, report)

                await session.commit()
            except BaseException:
                await session.rollback()
                raise
        return report

    # --- (A) committed-content attention derive --------------------------------

    async def _due_derive_intents(self, session: AsyncSession, now: datetime) -> list[Outbox]:
        return list(
            (
                await session.execute(
                    select(Outbox)
                    .where(
                        Outbox.kind == OUTBOX_ATTENTION_DERIVE_KIND,
                        Outbox.state == OutboxState.pending,
                        (Outbox.next_attempt_at.is_(None)) | (Outbox.next_attempt_at <= now),
                    )
                    .order_by(Outbox.created_at, Outbox.id)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )

    async def _derive_intent(
        self, session: AsyncSession, intent: Outbox, now: datetime, report: AttentionReport
    ) -> None:
        payload = dict(intent.payload or {})
        room_id = payload.get("room_id")
        if not room_id:
            intent.state = OutboxState.dispatched
            return
        room = (
            await session.execute(select(Room).where(Room.id == room_id).with_for_update())
        ).scalar_one_or_none()
        if room is None or room.mode is not RoomMode.open_forum:
            intent.state = OutboxState.dispatched
            return
        # §7.2 step 1: cheap eligibility on the ROOM (before any per-agent work).
        system = (
            await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
        ).scalar_one()
        if (
            system.scheduling_hold
            or system.thermal_hold
            or room.archived_at is not None
            or room.renewal_hold_reason is not None
            or room.status is not RoomStatus.running
        ):
            intent.state = OutboxState.dispatched
            return
        run: Run | None = None
        if room.active_run_id is not None:
            run = (
                await session.execute(select(Run).where(Run.id == room.active_run_id))
            ).scalar_one_or_none()
        if run is None or run.kind != FORUM_SESSION_KIND or run.state is not RunState.active:
            intent.state = OutboxState.dispatched
            return
        if research_exhausted(run) is not None:
            intent.state = OutboxState.dispatched
            return  # session budget exhausted: the committed event is consumed
            # (dispatched) but creates no wake — a bounded session, once
            # exhausted, is finalized (commit_failure), never re-derives.

        thread_id = payload.get("thread_id")
        proposal_id = payload.get("proposal_id")
        author = payload.get("author_agent_id")
        reason = str(payload.get("reason") or "subscribed_update")
        event_seq = int(payload.get("event_seq") or 0)
        causal_root_id = payload.get("causal_root_id")
        parent_depth = int(payload.get("causal_depth") or 0)
        # §7.3 MUST: reactions / ballot votes are passive-only — projections +
        # notifications, NEVER inference. (The applier sets this flag.)
        passive_only = bool(payload.get("passive_only"))

        recipients = await self._recipients(session, room_id, run, thread_id, author, payload)
        policy = session_policy(run)
        fanout_cap = int(
            policy.get("event_wake_recipients_max", soc.ForumPolicyDefaults.event_wake_recipients_max)
        )
        depth = parent_depth + 1
        wakes_before = report.wakes_created
        cooldown_deferred = 0
        for idx, agent_id in enumerate(recipients):
            group_key = soc.attention_group_key(thread_id=thread_id, proposal_id=proposal_id, reason=reason)
            # Coalesce the attention group regardless (its high-water mark
            # tracks the latest committed seq for this (scope, reason)).
            await self._upsert_attention(session, room_id, agent_id, group_key, reason, event_seq)
            # §7.3: passive-only events skip the inference-eligibility gate
            # (they are not inference — a cooled-down / breaker-deferred
            # subscriber still receives the passive notification).
            if passive_only:
                await self._passive_notification(session, room_id, agent_id, reason, thread_id, event_seq)
                continue
            eligible, machine_reason = await self._agent_eligible(
                session,
                agent_id=agent_id,
                room=room,
                run=run,
                depth=depth,
                thread_id=thread_id,
                now=now,
            )
            if not eligible:
                report.deferred += 1
                if machine_reason == "agent_cooldown":
                    cooldown_deferred += 1
                continue
            # §7.1: only the first `fanout_cap` inference-eligible recipients
            # get a `scheduled` wake; the rest receive PASSIVE notifications
            # (no inference wake).
            if idx < fanout_cap:
                if await self._create_scheduled_wake(
                    session,
                    room=room,
                    run=run,
                    agent_id=agent_id,
                    reason=reason,
                    group_key=group_key,
                    event_seq=event_seq,
                    causal_root_id=causal_root_id,
                    depth=depth,
                ):
                    report.wakes_created += 1
            else:
                await self._passive_notification(session, room_id, agent_id, reason, thread_id, event_seq)
        report.attention_groups = max(report.attention_groups, len(recipients))
        # Cooldown is TRANSIENT (§4.1 inter-wake window): an intent whose
        # only inference blockers were cooldowns must not be consumed
        # forever — forum smoke 20261221b needed a second operator nudge
        # because post-derived intents dispatched during the 300s cooldown
        # were dropped. Defer (bounded: 5 attempts x 90s > the 300s window)
        # and re-derive once the window passes; wake creation is idempotent
        # per (run, agent, group), so a retry cannot double-wake.
        if report.wakes_created == wakes_before and cooldown_deferred > 0 and intent.attempts < 5:
            intent.attempts += 1
            intent.next_attempt_at = now + timedelta(seconds=90)
            return
        intent.state = OutboxState.dispatched
        intent.lease_owner = None
        intent.lease_expires_at = None

    async def _recipients(
        self,
        session: AsyncSession,
        room_id: str,
        run: Run,
        thread_id: str | None,
        author: str | None,
        payload: dict[str, object],
    ) -> list[str]:
        """§7.1 fan-out order: direct reply/mention recipients first, then
        subscribers/followers, then topical. Dedupe + exclude the author (no
        self-notification). Members only (run members). Deterministic (stable
        id tie-break).

        SDX T3.4 (spec §7.3): when the dynamics engine has an ACTIVE
        ``cross_family_pairing`` / ``fair_share`` effect, the NON-primary
        recipients are re-ordered (never the direct reply/mention targets —
        those are a MUST). Direct-reply-first is preserved; the intervention
        only reshapes the secondary tier (ADR-SDX-007: wake SELECTION only).
        """
        member_ids = list(
            (await session.execute(select(RunMember.agent_id).where(RunMember.run_id == run.id))).scalars()
        )
        member_set = set(member_ids)

        primary: list[str] = []
        mention_ids = payload.get("mention_agent_ids")
        if isinstance(mention_ids, list):
            primary.extend(a for a in mention_ids if a in member_set and a != author)
        # Direct reply: the thread author (when this is a reply in a thread).
        reply_target = payload.get("reply_target_agent_id")
        if (
            reply_target
            and reply_target in member_set
            and reply_target != author
            and reply_target not in primary
        ):
            primary.append(reply_target)

        subscribed: list[str] = []
        if thread_id:
            sub_ids = list(
                (
                    await session.execute(
                        select(Subscription.agent_id).where(
                            Subscription.source_room_id == room_id,
                            Subscription.target_type == "thread",
                            Subscription.target_id == thread_id,
                            Subscription.enabled.is_(True),
                        )
                    )
                )
                .scalars()
                .all()
            )
            subscribed.extend(a for a in sub_ids if a in member_set and a != author)

        seen: set[str] = set()
        ordered: list[str] = []
        for a in primary + subscribed + [a for a in sorted(member_set)]:
            if a == author or a in seen:
                continue
            seen.add(a)
            ordered.append(a)
        return await self._sdx_reorder_recipients(session, room_id, run, author, ordered, len(primary))

    # --- SDX T3.4: cross-family pairing + fair-share (spec §7.3) --------------

    async def _sdx_active_intervention_effects(
        self, session: AsyncSession, *, room_id: str, now: datetime
    ) -> set[str]:
        """The ACTIVE (applied) wake-selection intervention effects for a
        room: the ``sdx_dynamics_effects`` current-state surface, kinds
        ``cross_family_pairing`` / ``fair_share``. Shadow (``active=False``)
        and expired rows are excluded — T-SDX-23: shadow mode changes NO
        dashboards or wakes. No-op when the feature flag is off."""
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            return set()
        rows = (
            await session.execute(
                select(SdxDynamicsEffect.effect_kind).where(
                    SdxDynamicsEffect.room_id == room_id,
                    SdxDynamicsEffect.effect_kind.in_(["cross_family_pairing", "fair_share"]),
                    SdxDynamicsEffect.active.is_(True),
                    (SdxDynamicsEffect.expires_at.is_(None)) | (SdxDynamicsEffect.expires_at > now),
                )
            )
        ).scalars()
        return set(rows.all())

    async def _sdx_reorder_recipients(
        self,
        session: AsyncSession,
        room_id: str,
        run: Run,
        author: str | None,
        ordered: list[str],
        primary_count: int,
    ) -> list[str]:
        """SDX T3.4 / spec §7.3: apply the ACTIVE cross-family-pairing and
        fair-share interventions to the NON-primary recipient tier.

        * ``cross_family_pairing`` — prefer an eligible agent from a
          DIFFERENT family than the author (when one has remaining allowance).
        * ``fair_share`` — a fairness bonus to agents BELOW the median
          activation share (extends SRC-1.0 starvation protection).

        The primary tier (direct reply / explicit mentions) is NEVER touched
        (a MUST per §7.1); only the secondary tier is re-ordered. Both
        interventions are selection-order changes only — they never add or
        remove recipients (ADR-SDX-007). Deterministic (stable order, lowest
        id tie-break). The pure core (``cross_family_first`` /
        ``fair_share_bonus``) does the math; this method only feeds it live
        state (families, activation shares)."""
        if not ordered or primary_count >= len(ordered):
            return ordered
        effects = await self._sdx_active_intervention_effects(session, room_id=room_id, now=datetime.now(UTC))
        if not effects:
            return ordered
        primary = ordered[:primary_count]
        tail = ordered[primary_count:]
        bonus: dict[str, float] = {}
        if "fair_share" in effects:
            shares = await self._sdx_activation_shares(session, room_id, tail)
            bonus = fair_share_bonus(shares)
        families: dict[str, str] = {}
        if "cross_family_pairing" in effects:
            families = await _member_lineage_families(session, room_id)
        known = {a: f for a, f in families.items() if f and f != "?"}
        author_family = known.get(str(author)) if author else None
        if "cross_family_pairing" in effects:
            cands = [{"agent_id": a, "family": families.get(a, "?"), "remaining": 1} for a in tail]
            new_tail = [str(c["agent_id"]) for c in cross_family_first(author_family, cands, active=True)]
        else:
            new_tail = list(tail)
        if bonus:
            # Stable tier order: below-median (bonused) agents first, median+
            # after; relative base order preserved within each tier.
            new_tail = sorted(new_tail, key=lambda a: (0.0 if bonus.get(a, 0.0) > 0 else 1.0, tail.index(a)))
        return primary + new_tail

    async def _sdx_activation_shares(
        self, session: AsyncSession, room_id: str, agents: list[str]
    ) -> dict[str, float]:
        """Per-agent ACTIVATION SHARE within the room (spec §7.3 fair-share:
        "agents below the median activation share"). Share = an agent's
        lifetime activation count in this room / the total across the
        considered members. Durable (the ``activations`` table), not
        process-local. Deterministic."""
        if not agents:
            return {}
        rows = (
            await session.execute(
                select(Activation.agent_id, func.count(Activation.id))
                .where(Activation.room_id == room_id, Activation.agent_id.in_(list(agents)))
                .group_by(Activation.agent_id)
            )
        ).all()
        counts = {str(aid): int(n) for aid, n in rows}
        total = sum(counts.values())
        if total <= 0:
            return {}
        return {a: counts.get(a, 0) / total for a in agents}

    # --- SDX T3.4: scout wake (spec §7.3) --------------------------------------

    async def _sdx_scout_wake_pass(
        self, session: AsyncSession, now: datetime, report: AttentionReport
    ) -> None:
        """SDX T3.4 / spec §7.3: "The `scout` is woken with the
        neglected-question digest."

        For every room with an ACTIVE ``scout_wake`` effect, wake the room's
        current ``scout`` role-holder ONCE (coalesced, like T-SDX-18's
        assign-dissent): the stable ``ref_assignment`` means a repeat effect
        on the same room coalesces to the SAME pending wake instead of
        stacking. The wake is reason ``scheduled`` so the EXISTING T3.6
        scheduler claims it — budgets, holds, cooldowns and the
        one-active-per-room-agent invariant are re-checked at claim time.
        No-op when the feature flag is off, when the room has no active
        forum session, or when no agent holds the ``scout`` role."""
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            return
        effects = (
            await session.execute(
                select(SdxDynamicsEffect.room_id, SdxDynamicsEffect.value).where(
                    SdxDynamicsEffect.effect_kind == "scout_wake",
                    SdxDynamicsEffect.active.is_(True),
                    (SdxDynamicsEffect.expires_at.is_(None)) | (SdxDynamicsEffect.expires_at > now),
                )
            )
        ).all()
        if not effects:
            return
        for room_id, value in effects:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None or room.active_run_id is None:
                continue
            run = (
                await session.execute(select(Run).where(Run.id == room.active_run_id))
            ).scalar_one_or_none()
            if run is None or run.kind != FORUM_SESSION_KIND or run.state is not RunState.active:
                continue
            # The current scout: the role assignment not yet ended (lowest
            # agent id breaks ties — deterministic). No scout -> no wake
            # (spec: the scout specifically is woken).
            scout_ids = (
                await session.execute(
                    select(SdxRoleAssignment.agent_id)
                    .where(
                        SdxRoleAssignment.room_id == room_id,
                        SdxRoleAssignment.role_key == "scout",
                        (SdxRoleAssignment.ends_at.is_(None)) | (SdxRoleAssignment.ends_at > now),
                    )
                    .order_by(SdxRoleAssignment.agent_id)
                )
            ).scalars()
            scout_id = next(iter(scout_ids), None)
            if scout_id is None:
                continue
            digest_count = int((value or {}).get("digest_count", 0))
            scope = f"digest:{digest_count}"
            ref = coalesced_wake_ref("scout", room_id, str(scout_id), scope)
            existing = (
                await session.execute(
                    select(WakeItem.id).where(
                        WakeItem.room_id == room_id,
                        WakeItem.run_id == run.id,
                        WakeItem.agent_id == scout_id,
                        WakeItem.reason == SCHEDULED_REASON,
                        WakeItem.ref_assignment == ref,
                        WakeItem.state.in_([WakeState.pending, WakeState.claimed]),
                    )
                )
            ).first()
            if existing is not None:
                continue
            session.add(
                WakeItem(
                    room_id=room_id,
                    run_id=run.id,
                    agent_id=str(scout_id),
                    reason=SCHEDULED_REASON,
                    ref_assignment=ref,
                    priority=attention_wake_priority("topical_discovery"),
                    session_run_id=run.id,
                )
            )
            report.scout_wakes_created += 1
            report.wakes_created += 1

    async def _agent_eligible(
        self,
        session: AsyncSession,
        *,
        agent_id: str,
        room: Room,
        run: Run,
        depth: int,
        thread_id: str | None,
        now: datetime,
    ) -> tuple[bool, str | None]:
        """§7.2 step 4 + §7.3: the cheap per-agent eligibility gate (NO model).
        Counts come from DURABLE records / current locks (spec 7.3)."""
        # §7.1: "Agents disabled or under isolation hold are ineligible."
        agent = (await session.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
        if agent is None or not agent.enabled:
            return False, "agent_disabled"
        # ADR-0081: a muted member (room-level) is present but excluded from
        # social wake eligibility — never woken, never posts, never grabs a
        # role. Room-level analog of the agent-level `enabled` gate above, so
        # it precedes cooldown/breaker accounting (a muted seat must not
        # consume or be affected by it). Opt-in: `muted` defaults FALSE, so an
        # unmuted seat returns exactly the pre-ADR-0081 behavior.
        if (
            await session.execute(
                select(RoomMember.muted).where(RoomMember.room_id == room.id, RoomMember.agent_id == agent_id)
            )
        ).scalar_one_or_none() is True:
            return False, "member_muted"
        # §8.3: a nonterminal independent-run investigator defers ALL its
        # social activations across rooms.
        if await self._independent_run_excluded(session, agent_id):
            return False, "independent_run_exclusion"
        # Per-agent social cooldown (§4.1 social_agent_cooldown_seconds).
        # SDX T3.4 / spec §7.3: "the bursting agent's social token bucket
        # refill is halved for the rest of the session". This codebase's social
        # rate governor is the inter-wake cooldown window, so a halved refill
        # rate is implemented by DOUBLING that agent's window while an ACTIVE
        # burst_cooldown effect is in force (ADR-SDX-007: interventions change
        # wake selection only; other agents keep the base window).
        policy = session_policy(run)
        cooldown_s = int(policy.get("social_agent_cooldown_seconds", 300))
        if await self._under_burst_cooldown(session, room_id=room.id, agent_id=agent_id, now=now):
            cooldown_s *= 2
        if await self._in_social_cooldown(session, agent_id, run, cooldown_s):
            return False, "agent_cooldown"
        # §7.3 causal circuit breakers (depth / thread-window / fan-out).
        policy = session_policy(run)
        thread_window = 0
        if thread_id:
            # Projected total for THIS thread if this activation were created:
            # the existing live count + this one. The breaker enforces "max six"
            # with `> cap` on the projected total (existing 6 -> projected 7 ->
            # block; existing 5 -> projected 6 -> allow).
            thread_window = (
                await self._thread_activations_in_window(
                    session, room_id=room.id, thread_id=thread_id, now=now
                )
            ) + 1
        depth_cap = int(
            policy.get("causal_activation_depth_max", soc.ForumPolicyDefaults.causal_activation_depth_max)
        )
        window_cap = int(
            policy.get(
                "thread_activations_per_15_minutes", soc.ForumPolicyDefaults.thread_activations_per_15_minutes
            )
        )
        breaker = soc.causal_breaker_block(
            depth=depth,
            thread_activations_in_window=thread_window,
            fanout=1,
            depth_max=depth_cap,
            thread_window_cap=window_cap,
        )
        if breaker is not None:
            return False, breaker
        return True, None

    async def _thread_activations_in_window(
        self, session: AsyncSession, *, room_id: str, thread_id: str, now: datetime
    ) -> int:
        """§7.3: "max six activations per thread per rolling 15-minute window",
        counted from DURABLE records (spec: not process-local memory). A
        thread-scoped activation is one whose scheduled wake's causal root is
        a post in this thread: ``WakeItem.causal_root_id`` (a post id — the
        forum convention) → ``Post.thread_id``. The wake→activation link is
        ``WakeItem.owning_activation_id`` (set by the T3.6 scheduler at claim,
        cleared at release). Only live (queued/running) activations count —
        a finished activation cannot extend a cascade."""
        since = now - _THREAD_WINDOW
        root_ids = (
            await session.execute(select(Post.id).where(Post.thread_id == thread_id, Post.room_id == room_id))
        ).scalars()
        root_list = list(root_ids)
        if not root_list:
            return 0
        return int(
            (
                await session.execute(
                    select(func.count(Activation.id))
                    .join(WakeItem, WakeItem.owning_activation_id == Activation.id)
                    .where(
                        Activation.room_id == room_id,
                        Activation.state.in_([ActivationState.queued, ActivationState.running]),
                        Activation.created_at >= since,
                        WakeItem.causal_root_id.in_(root_list),
                    )
                )
            ).scalar_one()
        )

    async def _independent_run_excluded(self, session: AsyncSession, agent_id: str) -> bool:
        """§8.3: does the agent have a nonterminal investigator assignment in
        an INDEPENDENT phase (across rooms)?"""
        row = (
            await session.execute(
                select(Activation.id)
                .join(Run, Run.id == Activation.run_id)
                .where(
                    Activation.agent_id == agent_id,
                    Activation.state.in_([ActivationState.queued, ActivationState.running]),
                    Run.kind != FORUM_SESSION_KIND,
                    Run.phase == "INDEPENDENT",
                )
            )
        ).first()
        return row is not None

    async def _in_social_cooldown(
        self, session: AsyncSession, agent_id: str, run: Run, cooldown_s: int
    ) -> bool:
        if cooldown_s <= 0:
            return False
        cutoff = datetime.now(UTC) - timedelta(seconds=cooldown_s)
        recent = (
            await session.execute(
                select(Activation.id).where(
                    Activation.agent_id == agent_id,
                    Activation.run_id == run.id,
                    Activation.created_at >= cutoff,
                )
            )
        ).first()
        return recent is not None

    async def _under_burst_cooldown(
        self, session: AsyncSession, *, room_id: str, agent_id: str, now: datetime
    ) -> bool:
        """SDX T3.4 / T-SDX-26: is the agent under an ACTIVE burst cooldown
        (the ``sdx_dynamics_effects`` current-state surface, kind
        ``cooldown``)? The row is written by the dynamics alert engine and
        time-bounded by ``expires_at``; an expired or shadow (``active=False``)
        row never blocks. No-op when the feature flag is off (the table is
        empty then) so the flag gate stays the single switch."""
        if not self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            return False
        row = (
            await session.execute(
                select(SdxDynamicsEffect.effect_kind).where(
                    SdxDynamicsEffect.room_id == room_id,
                    SdxDynamicsEffect.effect_kind == "cooldown",
                    SdxDynamicsEffect.target_id == agent_id,
                    SdxDynamicsEffect.active.is_(True),
                    (SdxDynamicsEffect.expires_at.is_(None)) | (SdxDynamicsEffect.expires_at > now),
                )
            )
        ).first()
        return row is not None

    async def _upsert_attention(
        self,
        session: AsyncSession,
        room_id: str,
        agent_id: str,
        group_key: str,
        reason: str,
        event_seq: int,
    ) -> None:
        """§7.1: coalesce by (room, agent, group_key); newer activity updates
        the SAME group's high-water mark (latest_event_seq) instead of a new
        row. Priority reflects the §7.1 reason ordering."""
        row = (
            await session.execute(
                select(SocialAttention).where(
                    SocialAttention.room_id == room_id,
                    SocialAttention.agent_id == agent_id,
                    SocialAttention.group_key == group_key,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            row = SocialAttention(
                room_id=room_id,
                agent_id=agent_id,
                group_key=group_key,
                latest_event_seq=event_seq,
                reason_priority=soc.attention_priority(reason),
                state="pending",
            )
            session.add(row)
        else:
            # Coalesce: raise the high-water mark (never lower it) + tighten
            # the priority if a more urgent reason lands in the same group.
            row.latest_event_seq = max(row.latest_event_seq, event_seq)
            row.reason_priority = min(row.reason_priority, soc.attention_priority(reason))
            row.state = "pending"  # a superseded group re-arms on new activity

    async def _create_scheduled_wake(
        self,
        session: AsyncSession,
        *,
        room: Room,
        run: Run,
        agent_id: str,
        reason: str,
        group_key: str,
        event_seq: int,
        causal_root_id: str | None,
        depth: int,
    ) -> bool:
        # §7.2 step 7 (producer side): create ONE `scheduled` wake for the
        # eligible attention. Idempotent per (run, agent, group) — re-derives
        # on the same group coalesce no-op. The EXISTING T3.6 scheduler consumes
        # it (reason `scheduled` is already in its eligible set).
        #
        # The ref disambiguates the GROUP within a (run, agent) scope — the
        # run_id / agent_id columns already carry that scope, so the ref is the
        # bounded group key (not run+agent+group, which would exceed the 128-char
        # column: two UUIDs + a group key embedding a third UUID = 134 chars).
        # The human-readable group key (thread/proposal id + reason) is preserved
        # for operator inspection; the [:127] cap is defensive against a
        # pathological operator-supplied reason string.
        ref = ("forum:" + group_key)[:127]
        existing = (
            await session.execute(
                select(WakeItem.id).where(
                    WakeItem.run_id == run.id,
                    WakeItem.agent_id == agent_id,
                    WakeItem.reason == SCHEDULED_REASON,
                    WakeItem.ref_assignment == ref,
                    WakeItem.state.in_([WakeState.pending, WakeState.claimed]),
                )
            )
        ).first()
        if existing is not None:
            return False
        session.add(
            WakeItem(
                room_id=room.id,
                run_id=run.id,
                agent_id=agent_id,
                reason=SCHEDULED_REASON,
                ref_assignment=ref,
                priority=attention_wake_priority(reason),
                causal_root_id=causal_root_id,
                causal_depth=depth,
            )
        )
        return True

    async def _passive_notification(
        self,
        session: AsyncSession,
        room_id: str,
        agent_id: str,
        reason: str,
        thread_id: str | None,
        event_seq: int,
    ) -> None:
        """§7.1: "Other visible subscribers may receive passive notifications
        without an inference wake." Deduped by (recipient, group, reason)."""
        exists = (
            await session.execute(
                select(SocialNotification.id).where(
                    SocialNotification.room_id == room_id,
                    SocialNotification.recipient_id == agent_id,
                    SocialNotification.group_key
                    == soc.attention_group_key(thread_id=thread_id, proposal_id=None, reason=reason),
                    SocialNotification.kind == reason,
                )
            )
        ).first()
        if exists is not None:
            return
        session.add(
            SocialNotification(
                room_id=room_id,
                recipient_id=agent_id,
                source_room_seq=event_seq,
                group_key=soc.attention_group_key(thread_id=thread_id, proposal_id=None, reason=reason),
                kind=reason,
                target_type="thread" if thread_id else "room",
                target_id=thread_id,
                state="unread",
                cause={"reason": reason},
            )
        )

    # --- (B) exploration checkpoints ------------------------------------------

    async def _due_checkpoints(self, session: AsyncSession, now: datetime) -> list[SocialCheckpoint]:
        return list(
            (
                await session.execute(
                    select(SocialCheckpoint)
                    .where(
                        SocialCheckpoint.checkpoint_type == CHECKPOINT_EXPLORATION,
                        SocialCheckpoint.next_due.is_not(None),
                        SocialCheckpoint.next_due <= now,
                    )
                    .order_by(SocialCheckpoint.next_due, SocialCheckpoint.id)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )

    async def _exploration_ckpt(
        self, session: AsyncSession, ckpt: SocialCheckpoint, now: datetime, report: AttentionReport
    ) -> bool:
        """§7.2 step 2-5: a due exploration checkpoint either creates ONE
        exploration `scheduled` wake (if the agent is eligible + the room has
        an active forum session) OR advances ``next_due`` once (empty check —
        no wake, no session, no activation created solely for it)."""
        interval_s = int(soc.ForumPolicyDefaults.exploration_interval_seconds)
        room = (
            await session.execute(select(Room).where(Room.id == ckpt.room_id).with_for_update())
        ).scalar_one_or_none()
        if room is None or room.mode is not RoomMode.open_forum:
            # Not a forum room (a stray row) — advance so it stops re-firing.
            self._advance_checkpoint(ckpt, now, advanced=True, interval_s=interval_s)
            return True
        run: Run | None = None
        if room.active_run_id is not None:
            run = (
                await session.execute(select(Run).where(Run.id == room.active_run_id))
            ).scalar_one_or_none()
        created = False
        if (
            run is not None
            and run.kind == FORUM_SESSION_KIND
            and run.state is RunState.active
            and room.status is RoomStatus.running
            and room.archived_at is None
            and room.renewal_hold_reason is None
            and research_exhausted(run) is None
        ):
            # The session's frozen exploration interval (SOC 3.1 snapshot).
            policy = session_policy(run)
            interval_s = int(
                policy.get(
                    "exploration_interval_seconds",
                    soc.ForumPolicyDefaults.exploration_interval_seconds,
                )
            )
            eligible, _machine_reason = await self._agent_eligible(
                session,
                agent_id=ckpt.agent_id,
                room=room,
                run=run,
                depth=1,
                thread_id=None,
                now=now,
            )
            if eligible:
                group_key = soc.attention_group_key(thread_id=None, proposal_id=None, reason="exploration")
                if await self._create_scheduled_wake(
                    session,
                    room=room,
                    run=run,
                    agent_id=ckpt.agent_id,
                    reason="exploration",
                    group_key=group_key,
                    event_seq=0,
                    causal_root_id=None,
                    depth=1,
                ):
                    created = True
                    report.wakes_created += 1
        # §7.2 step 5: always advance exactly once (either after creating the
        # wake, or as the recorded no-candidate empty check).
        self._advance_checkpoint(ckpt, now, advanced=True, interval_s=interval_s)
        if not created:
            report.checkpoints_advanced += 1
        return True

    @staticmethod
    def _advance_checkpoint(
        ckpt: SocialCheckpoint, now: datetime, *, advanced: bool, interval_s: int
    ) -> None:
        """§7.2 step 5: advance ``next_due`` once by the session's frozen
        exploration interval. This is the observable record of an empty check
        (no wake / no activation / no session created) — the advance is what
        stops the checkpoint re-firing, so a no-candidate check leaves no
        backlog of missed opportunities (SOC 7.2)."""
        if not advanced:
            return
        ckpt.next_due = now + timedelta(seconds=interval_s)
        ckpt.last_claimed = now


# ---------------------------------------------------------------------------
# The commit_failure LIVE caller (SOC 3.3) — a failed bounded session is
# finalized with a PERSISTENT renewal hold (no infinite restart loop).
# ---------------------------------------------------------------------------


class ForumFailureReconciler:
    """The worker failure hook (SOC 3.3 / ADR-0061: "the worker failure hook +
    the command applies" are the two ``commit_failure`` callers). SOC-4 left
    ``commit_failure`` catalog-ready with no live caller; this slice wires the
    worker-side one: a periodic pass that detects a bounded FORUM session
    whose session budget is exhausted (wall/tokens) and finalizes it as
    ``failed`` with the PERSISTENT ``failure`` renewal hold — never a restart
    loop. Mode-gated like the attention pass."""

    def __init__(self, settings: AgoraSettings, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._settings = settings
        self._session_factory = session_factory

    async def run_pass(self, *, now: datetime | None = None) -> FailureReport:
        now = now or datetime.now(UTC)
        report = FailureReport()
        if not self._settings.AGORA_SOC_FORUM_ENABLED:
            report.disabled = True  # mode gate closed until SOC-G2 -> no-op
            return report
        async with self._session_factory() as session:
            try:
                runs = list(
                    (
                        await session.execute(
                            select(Run).where(
                                Run.kind == FORUM_SESSION_KIND,
                                Run.state.in_([RunState.active, RunState.awaiting_operator]),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                for run in runs:
                    report.considered += 1
                    reason = research_exhausted(run, now=now)
                    if reason is None:
                        continue  # not yet exhausted
                    # Drain first: finalizing bumps the control epoch and
                    # fences in-flight activations mid-decision (forum smoke
                    # 20261221b: wall expiry at 600s killed two activations
                    # on decision 2 via epoch_mismatch). Only finalize a
                    # session whose activations are all terminal; the next
                    # pass finalizes it once the in-flight work settles.
                    live = (
                        await session.execute(
                            select(func.count(Activation.id)).where(
                                Activation.run_id == run.id,
                                Activation.state.in_(
                                    [ActivationState.queued, ActivationState.running]
                                ),
                            )
                        )
                    ).scalar_one()
                    if live > 0:
                        continue
                    room = (
                        await session.execute(select(Room).where(Room.id == run.room_id).with_for_update())
                    ).scalar_one_or_none()
                    if room is None:
                        continue
                    # §3.3: finalize as failed with the PERSISTENT hold. The
                    # run is already terminal-guarded inside commit_failure
                    # (idempotent for an already-terminal session).
                    await ForumSessionService.commit_failure(session, run, room, reason="failure")
                    await session.commit()
                    report.finalized += 1
                    report.reasons.append(reason)
            except BaseException:
                await session.rollback()
                raise
        return report


__all__ = [
    "SocialAttentionScheduler",
    "ForumFailureReconciler",
    "AttentionReport",
    "FailureReport",
    "OUTBOX_ATTENTION_DERIVE_KIND",
    "SCHEDULED_REASON",
    "CHECKPOINT_EXPLORATION",
    "attention_wake_priority",
    "emit_attention_intent",
]


def emit_attention_intent(
    session: AsyncSession,
    *,
    room_id: str,
    event_seq: int,
    thread_id: str | None = None,
    proposal_id: str | None = None,
    author_agent_id: str | None = None,
    reason: str = "subscribed_update",
    mention_agent_ids: list[str] | None = None,
    reply_target_agent_id: str | None = None,
    causal_root_id: str | None = None,
    causal_depth: int = 0,
    passive_only: bool = False,
) -> Outbox:
    """§7.1: "On committed forum events, create an outbox intent to derive
    durable notification/attention groups." Emitted by the forum content
    applier (the forum-execution slice) on each committed post/thread/proposal/
    ballot event. Deduped by the source event seq so a re-commit does not
    double-derive. The SOC-5 attention processor claims due intents; tests
    call this directly to simulate a committed event.

    §7.3 MUST: reactions and ballot votes update projections / passive
    notifications ONLY — they MUST NOT automatically trigger inference. The
    applier emits those events with ``passive_only=True``; the derive then
    never creates a `scheduled` wake for them (attention group + passive
    notification only)."""
    dedup = f"attn-derive:{room_id}:{event_seq}:{reason}:{thread_id or '-'}"
    row = Outbox(
        kind=OUTBOX_ATTENTION_DERIVE_KIND,
        payload={
            "room_id": room_id,
            "event_seq": event_seq,
            "thread_id": thread_id,
            "proposal_id": proposal_id,
            "author_agent_id": author_agent_id,
            "reason": reason,
            "mention_agent_ids": mention_agent_ids or [],
            "reply_target_agent_id": reply_target_agent_id,
            "causal_root_id": causal_root_id,
            "causal_depth": causal_depth,
            "passive_only": passive_only,
        },
        deduplication_key=dedup,
    )
    session.add(row)
    return row
