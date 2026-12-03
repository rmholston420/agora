"""SDX Phase S4 (ADR-SDX-008): moderation service.

The DB-bound half of spec §8. The pure decisions live in
:mod:`agora.core.moderation`; this service does the querying + durable
writes:

* **Norms** (T4.1): operator-approved immutable versions — a new version,
  never an edit. Out-of-catalog keys (e.g. ``"false"``) are rejected, not
  coerced (T-SDX-35: moderation never adjudicates factual truth).
* **The deterministic screen** (T4.2/T-SDX-30): a worker tick pass
  (``run_pass``) mirroring the S3 dynamics pass — advisory lock + flag
  gate + hold check + per-post idempotency (the signal unique key
  suppresses re-screening). pg_trgm duplicate, reference resolver, rate,
  injection pre-screen, low-information heuristics → ``sdx_moderation_signals``
  rows. The screen has NO sanction authority — EXCEPT the §8.5 immediate
  collapse + quarantine for a HIGH injection pre-screen (the one
  sanctioned deterministic action, ``actor_kind='deterministic'``).
* **The case opener** (T4.3/T-SDX-28/29): the deterministic rule
  (high signal / two-family quorum / steward / operator), idempotent via
  the partial unique index on active cases (T-SDX-29: concurrent
  two-family flags open the case exactly once).
* **Flags** (T-SDX-28/37): ``flag_content`` agent action — per-session
  cap, no self-flag, no re-flag, bad-flag cooldown gate (spec §8.8).
  Same-family flags alone never open a case (anti-brigade).
* **Sanctions** (T-SDX-33/34): the ladder — who-can-apply from core
  (steward collapse without a violated finding is rejected); the
  content-state PROJECTION is upserted (labels / collapsed / quarantined /
  tombstoned) — NEVER a DELETE of content (L4 retire removes the
  membership row, not the agent or its posts).
* **Findings + review** (T-SDX-32/40): reviewer selection (different
  family, else ``same_family_review=true``), a coalesced
  ``moderation_review`` wake (priority 2; the §12.1 separate allowance
  is enforced at the scheduler claim, T-SDX-27), structured finding
  commit with INV-7 pause fencing (T-SDX-40: a paused room / global hold
  rejects the commit — no stale finding lands after pause).
* **Appeals** (T-SDX-36): one per case, author only, rationale ≤ 600;
  operator decision ``upheld`` | ``reversed``; a reversal restores the
  content-state projection + a reversal note + re-evaluates every
  flagger's bad-flag cooldown.

Flag gate (spec §10.3): the controller policy gate is the primary
rejection; every service entrypoint re-checks the flag (defense in depth).

G1 byte-identical replay (ADR-0043 shape): agent actions ride
``MutationService.execute`` with the payload dict mutated in place by the
apply closure (the receipt stores the committed original verbatim).
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Float, exists, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core import moderation as core_mod
from agora.core.errors import DomainError, ErrorCode
from agora.db.models import (
    Activation,
    Agent,
    ModelCall,
    Post,
    Room,
    RoomMember,
    SdxAgentSocialLimit,
    SdxAppeal,
    SdxContentState,
    SdxModelLineage,
    SdxModerationAction,
    SdxModerationCase,
    SdxModerationSignal,
    SdxRoleAssignment,
    SdxRoomNorms,
    SystemState,
    WakeItem,
    WakeState,
)
from agora.services.mutations import (
    SYSTEM_STATE_ID,
    MutationRequest,
    MutationResult,
    MutationService,
)
from agora.settings import AgoraSettings

#: spec §8.2: the deterministic screen's advisory lock (distinct from the
#: S3 dynamics key — the two passes never block each other).
SCREEN_ADVISORY_KEY = 0xAC71
#: spec §8.6: flag limits (ADR-SDX-029: note re-capped 300→600 — the 27B's
#: measured median for this field is 413; one cap per note field name,
#: taught+enforced in lockstep with the forum schema).
FLAGS_PER_AGENT_PER_SESSION = 3
FLAG_NOTE_MAX = 600
#: spec §8.1: default duplicate threshold.
DUP_THRESHOLD = 0.6
#: spec §8.1: default rate norm (posts / 10 min window per author).
RATE_NORM = 12
RATE_WINDOW_MIN = 10
#: spec §8.8: bad-flag cooldown defaults.
BAD_FLAG_RATE = 0.7
BAD_FLAG_MIN = 5
#: spec §8.7: appeal rationale bound.
APPEAL_RATIONALE_MAX = 600
#: §8.4 L2/L3 durations expressed in "sessions" (spec §8.4 wording; one
#: day each is the starting value for a small local community).
COOLDOWN_DAYS = 1
SUSPENSION_DAYS = 1
#: §12.1 separate moderation allowance (tokens, per day).
MODERATION_DAILY_TOKENS = 40_000

CASE_STATUS_OPEN = "open"
CASE_STATUS_UNDER_REVIEW = "under_review"
CASE_STATUS_SANCTIONED = "sanctioned"
CASE_STATUS_APPEALED = "appealed"
CASE_STATUS_CLOSED = "closed"
CASE_STATUS_REVERSED = "reversed"
_ACTIVE_CASE_STATUSES = (
    CASE_STATUS_OPEN,
    CASE_STATUS_UNDER_REVIEW,
    CASE_STATUS_SANCTIONED,
    CASE_STATUS_APPEALED,
)
_WAKE_REASON = "moderation_review"
_REF_PREFIX = "mod-review:"


def _not_enabled() -> DomainError:
    return DomainError(ErrorCode.mode_not_enabled, "AGORA_FEATURE_SOCIAL_DYNAMICS is off")


def _validation(msg: str) -> DomainError:
    return DomainError(ErrorCode.validation_error, msg)


def _denied(code: ErrorCode, msg: str, details: dict[str, Any] | None = None) -> DomainError:
    return DomainError(code, msg, details=details)


def _dt(value: Any) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    return _dt(value).isoformat()


def _screen_source_ref(post_id: str) -> str:
    """Stable per-post source ref for the deterministic screen (one screen
    pass per post — the signal dedup key's identity)."""
    return f"screen:{post_id}"


def _label_id(norm_key: str, case_id: str | None) -> str:
    h = hashlib.sha256(f"label|{norm_key or ''}|{case_id or ''}".encode()).hexdigest()[:16]
    return f"lbl-{h}"


def _sim_digest(*parts: Any) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()


# ---------------------------------------------------------------------------
# Reads (shared)
# ---------------------------------------------------------------------------


async def _room_or_none(session: AsyncSession, room_id: str) -> Room | None:
    return (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()


async def _latest_norms(session: AsyncSession, room_id: str) -> SdxRoomNorms | None:
    return (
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


async def _families_by_agent(session: AsyncSession, room_id: str) -> dict[str, str]:
    """agent_id → declared lineage family ("" when unknown)."""
    members = (
        await session.execute(
            select(RoomMember.agent_id, Agent.current_profile_version).where(
                RoomMember.room_id == room_id, RoomMember.agent_id == Agent.id
            )
        )
    ).all()
    out: dict[str, str] = {str(a): "" for a, _ in members}
    pvs = [str(pv) for _a, pv in members if pv is not None]
    if not pvs:
        return out
    fam_by_pv = dict(
        (
            await session.execute(
                select(SdxModelLineage.profile_version_id, SdxModelLineage.family).where(
                    SdxModelLineage.profile_version_id.in_(pvs)
                )
            )
        ).all()
    )
    for a, pv in members:
        if pv is not None:
            out[str(a)] = fam_by_pv.get(str(pv), "")
    return out


async def _system_held(session: AsyncSession) -> bool:
    system = (
        await session.execute(select(SystemState).where(SystemState.id == SYSTEM_STATE_ID))
    ).scalar_one()
    return bool(system.scheduling_hold or system.thermal_hold)


async def _active_case(
    session: AsyncSession, *, room_id: str, target_kind: str, target_id: str
) -> SdxModerationCase | None:
    return (
        (
            await session.execute(
                select(SdxModerationCase).where(
                    SdxModerationCase.room_id == room_id,
                    SdxModerationCase.target_kind == target_kind,
                    SdxModerationCase.target_id == target_id,
                    SdxModerationCase.status.in_(_ACTIVE_CASE_STATUSES),
                )
            )
        )
        .scalars()
        .first()
    )


async def _record_signal(
    session: AsyncSession,
    *,
    room_id: str,
    target_kind: str,
    target_id: str,
    source_kind: str,
    source_ref: str,
    norm_key: str,
    severity: str,
    details: dict[str, Any],
) -> SdxModerationSignal | None:
    """Idempotent signal upsert (unique room/target/source/ref/norm).
    Returns None when the signal already exists."""
    existing = (
        await session.execute(
            select(SdxModerationSignal.id).where(
                SdxModerationSignal.room_id == room_id,
                SdxModerationSignal.target_kind == target_kind,
                SdxModerationSignal.target_id == target_id,
                SdxModerationSignal.source_kind == source_kind,
                SdxModerationSignal.source_ref == source_ref,
                SdxModerationSignal.norm_key == norm_key,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return None
    row = SdxModerationSignal(
        room_id=room_id,
        target_kind=target_kind,
        target_id=target_id,
        source_kind=source_kind,
        source_ref=source_ref,
        norm_key=norm_key,
        severity=severity,
        details=details,
    )
    session.add(row)
    await session.flush()
    return row


async def _signals_for_target(
    session: AsyncSession, *, room_id: str, target_kind: str, target_id: str
) -> list[core_mod.Signal]:
    rows = (
        (
            await session.execute(
                select(SdxModerationSignal).where(
                    SdxModerationSignal.room_id == room_id,
                    SdxModerationSignal.target_kind == target_kind,
                    SdxModerationSignal.target_id == target_id,
                )
            )
        )
        .scalars()
        .all()
    )
    return [
        core_mod.Signal(norm_key=r.norm_key, severity=r.severity, details=dict(r.details or {})) for r in rows
    ]


async def _flags_for_target(
    session: AsyncSession, *, room_id: str, target_kind: str, target_id: str
) -> list[core_mod.Flag]:
    rows = (
        (
            await session.execute(
                select(SdxModerationSignal).where(
                    SdxModerationSignal.room_id == room_id,
                    SdxModerationSignal.target_kind == target_kind,
                    SdxModerationSignal.target_id == target_id,
                    SdxModerationSignal.source_kind == "agent_flag",
                )
            )
        )
        .scalars()
        .all()
    )
    families = await _families_by_agent(session, room_id)
    return [
        core_mod.Flag(
            agent_id=str(r.source_ref or ""),
            norm_key=r.norm_key,
            family=families.get(str(r.source_ref or ""), ""),
            note=str((r.details or {}).get("note", "")),
        )
        for r in rows
    ]


async def _steward_agent_id(session: AsyncSession, room_id: str) -> str | None:
    return (
        (
            await session.execute(
                select(SdxRoleAssignment.agent_id).where(
                    SdxRoleAssignment.room_id == room_id,
                    SdxRoleAssignment.role_key == "steward",
                    SdxRoleAssignment.ends_at.is_(None),
                )
            )
        )
        .scalars()
        .first()
    )


async def _reviewer_candidates(
    session: AsyncSession, *, room_id: str, author_id: str, flaggers: set[str]
) -> list[tuple[str, str]]:
    """Preference order (spec §8.3): the room steward (if not a party), then
    the room members (stable by agent id). Each entry is (agent_id, family).
    The operator-designated moderation profile is the operator's escalation
    path, not part of the automatic preference order."""
    families = await _families_by_agent(session, room_id)
    parties = {str(author_id), *flaggers}
    candidates: list[tuple[str, str]] = []
    steward = await _steward_agent_id(session, room_id)
    if steward is not None and str(steward) not in parties:
        candidates.append((str(steward), families.get(str(steward), "")))
    members = (
        (
            await session.execute(
                select(RoomMember.agent_id).where(RoomMember.room_id == room_id).order_by(RoomMember.agent_id)
            )
        )
        .scalars()
        .all()
    )
    for agent_id in members:
        a = str(agent_id)
        if a in parties or any(c[0] == a for c in candidates):
            continue
        candidates.append((a, families.get(a, "")))
    return candidates


async def _open_case(
    session: AsyncSession,
    *,
    room_id: str,
    target_kind: str,
    target_id: str,
    rule: str,
    author_id: str | None,
    flaggers: set[str] | None = None,
) -> SdxModerationCase | None:
    """The idempotent case opener (spec §8.2). Returns the case (existing or
    newly opened) or None when the partial-unique race was lost to a
    concurrent opener (the caller then re-reads the winner's case)."""
    flaggers = flaggers or set()
    existing = await _active_case(session, room_id=room_id, target_kind=target_kind, target_id=target_id)
    if existing is not None:
        return existing
    families = await _families_by_agent(session, room_id)
    author_family = families.get(str(author_id or ""), "")
    flagger_families = {families.get(f, "") for f in flaggers} - {""}
    candidates = await _reviewer_candidates(
        session, room_id=room_id, author_id=str(author_id or ""), flaggers=flaggers
    )
    decision = core_mod.select_reviewer(
        candidates=candidates, author_family=author_family, flagger_families=flagger_families
    )
    case = SdxModerationCase(
        room_id=room_id,
        target_kind=target_kind,
        target_id=target_id,
        status=CASE_STATUS_OPEN,
        opened_by_rule=rule,
        reviewer_agent_id=decision.reviewer_id,
        same_family_review=decision.same_family,
    )
    session.add(case)
    try:
        await session.flush()
    except Exception:
        # Concurrent opener won the uq_sdx_modcase_active race: abandon the
        # new row (the flush rolled it back via the savepoint; the enclosing
        # transaction is still usable) and report "no new case".
        await session.rollback()
        await session.begin()
        return None
    return case


async def _schedule_review_wake(
    session: AsyncSession, *, case: SdxModerationCase, room_id: str, run_id: str | None
) -> WakeItem | None:
    """One coalesced ``moderation_review`` wake per case (spec §12.1
    priority 2; §8.3). Coalescing is by the stable ``ref_assignment`` (the
    scheduler claims it under all holds + the separate moderation
    allowance, T-SDX-27). No outbox row: the wake itself is the durable
    intent, claimed by the scheduler's FOR UPDATE SKIP LOCKED pass."""
    if case.reviewer_agent_id is None:
        return None
    ref = f"{_REF_PREFIX}{case.id}"
    existing = (
        await session.execute(
            select(WakeItem.id).where(
                WakeItem.room_id == room_id,
                WakeItem.agent_id == case.reviewer_agent_id,
                WakeItem.reason == _WAKE_REASON,
                WakeItem.ref_assignment == ref,
                WakeItem.state.in_((WakeState.pending, WakeState.claimed)),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return None
    wake = WakeItem(
        room_id=room_id,
        run_id=run_id,
        agent_id=case.reviewer_agent_id,
        reason=_WAKE_REASON,
        ref_assignment=ref,
        priority=99,  # spec §12.1: below operator nudges (100), above direct
        # replies (98) on the attention_wake_priority (100 - index) scale
        session_run_id=run_id,
    )
    session.add(wake)
    await session.flush()
    return wake


# ---------------------------------------------------------------------------
# Content-state projection (the ONLY moderation effect on content)
# ---------------------------------------------------------------------------


async def _get_content_state(
    session: AsyncSession, *, target_kind: str, target_id: str
) -> SdxContentState | None:
    return (
        (
            await session.execute(
                select(SdxContentState).where(
                    SdxContentState.target_kind == target_kind,
                    SdxContentState.target_id == target_id,
                )
            )
        )
        .scalars()
        .first()
    )


async def _upsert_content_state(
    session: AsyncSession,
    *,
    target_kind: str,
    target_id: str,
    labels: list[dict[str, Any]] | None = None,
    collapsed: bool | None = None,
    quarantined: bool | None = None,
    tombstoned: bool | None = None,
) -> SdxContentState:
    """Upsert the projection (ADR-SDX-008: states are PROJECTIONS, never
    DELETEs — the target keeps its full row). ``None`` args leave the flag
    untouched; ``labels`` appends, deduped by label id."""
    row = await _get_content_state(session, target_kind=target_kind, target_id=target_id)
    if row is None:
        row = SdxContentState(target_kind=target_kind, target_id=target_id)
        session.add(row)
        await session.flush()
    if labels is not None:
        current = list(row.labels or [])
        have = {item.get("id") for item in current if isinstance(item, dict)}
        for item in labels:
            if item.get("id") not in have:
                current.append(item)
        row.labels = current
    if collapsed is not None:
        row.collapsed = collapsed
    if quarantined is not None:
        row.quarantined = quarantined
    if tombstoned is not None:
        row.tombstoned_for_agents = tombstoned
    await session.flush()
    return row


async def _restore_content_state(session: AsyncSession, *, target_kind: str, target_id: str) -> None:
    """A reversal restores the collapsed/quarantined flags (labels are
    history and stay; a tombstone is an operator act that a case appeal
    does not undo)."""
    await _upsert_content_state(
        session,
        target_kind=target_kind,
        target_id=target_id,
        collapsed=False,
        quarantined=False,
    )


# ---------------------------------------------------------------------------
# Social-limit projection (L2 cooldown / L3 suspension / bad-flag cooldown)
# ---------------------------------------------------------------------------


async def _upsert_social_limit(
    session: AsyncSession,
    *,
    room_id: str,
    agent_id: str,
    halve_refill: bool = False,
    suspension_days: int | None = None,
    flag_cooldown: bool = False,
) -> SdxAgentSocialLimit:
    """The per-agent social-limit projection. A halved refill is the
    spec line 385 rate-shaping (the refill is HALVED — ADR-SDX-007's
    slow, not a hard block); a suspension window is the L2/L3 no-wake
    window; the flag cooldown is the §8.8 bad-flag weaponization stop."""
    now = datetime.now(UTC)
    limit = (
        (
            await session.execute(
                select(SdxAgentSocialLimit).where(
                    SdxAgentSocialLimit.room_id == room_id,
                    SdxAgentSocialLimit.agent_id == agent_id,
                )
            )
        )
        .scalars()
        .first()
    )
    if limit is None:
        limit = SdxAgentSocialLimit(
            room_id=room_id, agent_id=agent_id, capacity=1.0, refill_per_min=1.0 / 60.0
        )
        session.add(limit)
    if halve_refill and limit.refill_per_min > 0:
        limit.refill_per_min = limit.refill_per_min / 2
    if suspension_days is not None:
        until = now + timedelta(days=suspension_days)
        if limit.cooldown_until is None or until > limit.cooldown_until:
            limit.cooldown_until = until
    if flag_cooldown:
        limit.flag_cooldown_until = now + timedelta(days=COOLDOWN_DAYS)
    await session.flush()
    return limit


async def _reconsider_flag_cooldown(session: AsyncSession, *, room_id: str, agent_id: str) -> bool:
    """spec §8.8: a flagger whose flags were reversed/rejected more than
    ``BAD_FLAG_RATE`` of at least ``BAD_FLAG_MIN`` gets a
    ``flag_cooldown_until`` (no ``flag_content`` for N sessions)."""
    total = (
        await session.execute(
            select(func.count())
            .select_from(SdxModerationSignal)
            .where(
                SdxModerationSignal.room_id == room_id,
                SdxModerationSignal.source_kind == "agent_flag",
                SdxModerationSignal.source_ref == agent_id,
            )
        )
    ).scalar_one()
    reversed_count = (
        await session.execute(
            select(func.count())
            .select_from(SdxModerationSignal)
            .where(
                SdxModerationSignal.room_id == room_id,
                SdxModerationSignal.source_kind == "agent_flag",
                SdxModerationSignal.source_ref == agent_id,
                SdxModerationSignal.target_id.in_(
                    select(SdxModerationCase.target_id).where(
                        SdxModerationCase.room_id == room_id,
                        SdxModerationCase.status == CASE_STATUS_REVERSED,
                    )
                ),
            )
        )
    ).scalar_one()
    if core_mod.bad_flag_cooldown(
        total_flags=total, reversed_flags=reversed_count, rate=BAD_FLAG_RATE, min_flags=BAD_FLAG_MIN
    ):
        await _upsert_social_limit(session, room_id=room_id, agent_id=agent_id, flag_cooldown=True)
        return True
    return False


# ---------------------------------------------------------------------------
# pg_trgm helpers
# ---------------------------------------------------------------------------


async def _similarity(session: AsyncSession, a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    try:
        val = (
            await session.execute(text("SELECT similarity(:a, :b)"), {"a": a[:4000], "b": b[:4000]})
        ).scalar_one()
        return float(val or 0.0)
    except Exception:
        return 0.0  # trgm unavailable (e.g. pre-migration DB): no dup signal


async def _max_similarity(session: AsyncSession, body: str, others: list[str]) -> float:
    best = 0.0
    for ob in others[-100:]:
        s = await _similarity(session, body, ob)
        if s > best:
            best = s
    return best


# ---------------------------------------------------------------------------
# The service
# ---------------------------------------------------------------------------


class ModerationService:
    """Spec §8 moderation: norms, screen, flags, cases, sanctions, appeals."""

    def __init__(self, *, session_factory: Any, settings: AgoraSettings) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._mutations = MutationService(session_factory)

    def enabled(self) -> bool:
        return self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS

    async def _execute(self, req: MutationRequest) -> MutationResult | DomainError:
        """execute() + the raise→return contract: a ``DomainError`` raised by
        an ``apply()`` closure (locked-row validation) is caught and returned,
        matching the receipt-conflict path that returns it natively."""
        try:
            return await self._mutations.execute(req)
        except DomainError as exc:
            return exc

    # ---- T4.1 norms (operator-approved immutable versions) -------------------

    async def approve_norms(
        self, *, room_id: str, body_md: str, norm_keys: list[str]
    ) -> dict[str, Any] | DomainError:
        """Append a new immutable norms version (spec §8.1). Key membership
        is the catalog — an out-of-catalog key (e.g. ``"false"``) is
        rejected by schema, never coerced (T-SDX-35)."""
        if not self.enabled():
            return _not_enabled()
        bad = [k for k in norm_keys if not core_mod.norm_key_valid(k)]
        if bad:
            return _denied(
                ErrorCode.validation_error,
                f"norm keys outside the catalog: {bad}",
                {"norm_keys": bad},
            )
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            latest = await _latest_norms(session, room.id)
            version = (latest.version + 1) if latest else 1
            row = SdxRoomNorms(
                room_id=room.id,
                version=version,
                body_md=body_md,
                norm_keys=sorted(set(norm_keys)) or list(core_mod.NORM_KEYS),
                approved_by_operator_at=datetime.now(UTC),
            )
            session.add(row)
            await session.flush()
            holder.update(
                accepted=True,
                room_id=str(room.id),
                norm_id=str(row.id),
                version=version,
                norm_keys=list(row.norm_keys),
            )

        key = (
            "sdx.norms.approve:"
            f"{room_id}:{len(norm_keys)}:{hashlib.sha256(body_md.encode()).hexdigest()[:16]}"
        )
        result = await self._execute(
            MutationRequest(
                room_id=room_id,
                effect_key=key,
                input={
                    "sdx.norms.approve": {
                        "body_chars": len(body_md),
                        "keys": sorted(set(norm_keys)),
                    }
                },
                actor_type="operator",
                actor_id="operator",
                event_type="sdx.norms.approved",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    async def get_norms(self, *, room_id: str) -> dict[str, Any] | None | DomainError:
        if not self.enabled():
            return _not_enabled()
        async with self._session_factory() as session:
            row = await _latest_norms(session, room_id)
            if row is None:
                return None
            return {
                "norm_id": str(row.id),
                "version": row.version,
                "body_md": row.body_md,
                "norm_keys": list(row.norm_keys),
                "approved_by_operator_at": _iso(row.approved_by_operator_at),
            }

    # ---- T4.2 the deterministic screen (worker tick pass) ---------------------

    async def run_pass(self, *, now: datetime | None = None) -> dict[str, Any]:
        """One deterministic moderation screen (spec §8.2). Mirrors the S3
        dynamics pass: advisory lock + flag gate + hold check + per-post
        idempotency (the signal unique key suppresses re-screening). NO
        model calls. Signals only — EXCEPT the §8.5 immediate collapse +
        quarantine for a HIGH injection pre-screen (applied INLINE in the
        pass's own transaction: the room lock is already held here, so a
        nested ``MutationService.execute`` would self-deadlock). Cases
        opened by the pass emit exactly one digest-scoped
        ``moderation.case_opened`` event per case, post-commit."""
        report = {
            "posts_screened": 0,
            "signals_recorded": 0,
            "cases_opened": 0,
            "quarantined": 0,
            "events_emitted": 0,
            "disabled": not self.enabled(),
            "held": False,
        }
        if not self.enabled():
            return report
        opened: list[tuple[str, SdxModerationCase]] = []
        async with self._session_factory() as session:
            try:
                await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": SCREEN_ADVISORY_KEY})
                if await _system_held(session):
                    report["held"] = True
                    await session.commit()
                    return report
                rooms = (
                    await session.execute(
                        select(Room.id, Room.active_run_id).where(
                            Room.mode.in_(("open_forum", "hybrid")),
                            Room.archived_at.is_(None),
                            Room.renewal_hold_reason.is_(None),
                        )
                    )
                ).all()
                for room_id, run_id in rooms:
                    r = await self._screen_room(session, room_id=str(room_id), run_id=run_id, now=now)
                    report["posts_screened"] += r["posts"]
                    report["signals_recorded"] += r["signals"]
                    report["cases_opened"] += r["cases"]
                    report["quarantined"] += r["quarantined"]
                    opened.extend(r["opened"])
                await session.commit()
            except BaseException:
                await session.rollback()
                raise
        # Post-commit events: one per newly opened case (digest-scoped
        # effect key → replay-safe; S3 run_pass pattern).
        for room_id, case in opened:
            effect_key = (
                f"sdx.mod.case_opened:{room_id}:{case.target_kind}:{case.target_id}:{case.opened_by_rule}"
            )
            result = await self._execute(
                MutationRequest(
                    room_id=room_id,
                    effect_key=effect_key,
                    input={
                        "sdx.moderation.case_opened": {
                            "target_kind": case.target_kind,
                            "target_id": str(case.target_id),
                            "rule": case.opened_by_rule,
                        }
                    },
                    actor_type="system",
                    actor_id="moderation-screen",
                    event_type="moderation.case_opened",
                    payload={
                        "room_id": room_id,
                        "case_id": str(case.id),
                        "target_kind": case.target_kind,
                        "target_id": str(case.target_id),
                        "opened_by_rule": case.opened_by_rule,
                    },
                )
            )
            if result is not None and not getattr(result, "replayed", False):
                report["events_emitted"] += 1
        return report

    async def _screen_room(
        self, session: AsyncSession, *, room_id: str, run_id: Any, now: datetime | None
    ) -> dict[str, Any]:
        """Screen the room's unscreened posts (signal dedup makes
        re-screening a no-op). Returns counts + the cases opened this tick."""
        now = now or datetime.now(UTC)
        screened = set(
            (
                await session.execute(
                    select(SdxModerationSignal.target_id).where(
                        SdxModerationSignal.room_id == room_id,
                        SdxModerationSignal.source_kind == "deterministic",
                    )
                )
            )
            .scalars()
            .all()
        )
        posts = (
            (
                await session.execute(
                    select(Post).where(Post.room_id == room_id).order_by(Post.created_at, Post.id)
                )
            )
            .scalars()
            .all()
        )
        todo = [p for p in posts if str(p.id) not in screened]
        out: dict[str, Any] = {"posts": 0, "signals": 0, "cases": 0, "quarantined": 0, "opened": []}
        if not todo:
            return out
        bodies = {str(p.id): (p.body or "") for p in posts}
        window = timedelta(minutes=RATE_WINDOW_MIN)
        for p in todo:
            pid = str(p.id)
            body = bodies[pid]
            earlier = [bodies[str(q.id)] for q in posts if str(q.id) != pid]
            sim = await _max_similarity(session, body, earlier)
            # Reference resolver: post:<uuid> refs that do not exist.
            unresolved = [
                r
                for r in sorted(set(re.findall(r"post:([0-9a-f-]{36})", body)))
                if r != pid
                and (await session.execute(select(Post.id).where(Post.id == r))).scalar_one_or_none() is None
            ]
            # Rate: the author's posts in the trailing window.
            author = str(p.author)
            created = _dt(p.created_at)
            count = sum(
                1
                for q in posts
                if str(q.author) == author and (created - window) <= _dt(q.created_at) <= created
            )
            parent_sim = 0.0
            if p.reply_target is not None and str(p.reply_target) in bodies:
                parent_sim = await _similarity(session, body, bodies[str(p.reply_target)])
            new_refs = len(set(re.findall(r"post:([0-9a-f-]{36})", body)) - {pid})
            signals = core_mod.screen_post(
                body=body,
                similarity=sim,
                fts_overlap=0.0,
                dup_threshold=DUP_THRESHOLD,
                unresolved_refs=unresolved,
                posts_in_window=count,
                rate_norm=RATE_NORM,
                parent_similarity=parent_sim,
                new_references=new_refs,
            )
            for sig in signals:
                await _record_signal(
                    session,
                    room_id=room_id,
                    target_kind="post",
                    target_id=pid,
                    source_kind="deterministic",
                    source_ref=_screen_source_ref(pid),
                    norm_key=sig.norm_key,
                    severity=sig.severity,
                    details=sig.details,
                )
                out["signals"] += 1
            # §8.5: HIGH injection pre-screen → immediate collapse +
            # quarantine (inline; actor_kind='deterministic').
            inj = next((s for s in signals if s.norm_key == "instruction_injection"), None)
            if inj is not None and inj.severity == "high":
                await self._apply_inline_sanction(
                    session,
                    case_id=None,
                    action="collapse",
                    actor_kind="deterministic",
                    actor_ref=_screen_source_ref(pid),
                    target_kind="post",
                    target_id=pid,
                    norm_key="instruction_injection",
                    quarantine=True,
                    effect_key=f"sdx.mod.quarantine:{pid}",
                    params={"preview_chars": core_mod.QUARANTINE_PREVIEW_CHARS},
                )
                out["quarantined"] += 1
            # Case opener (spec §8.2): a high-severity deterministic signal
            # opens on its own (signals carry no family — quorum is the
            # flag path).
            if any(
                s.severity == "high" and s.norm_key in core_mod.HIGH_SEVERITY_DETERMINISTIC for s in signals
            ):
                case = await _open_case(
                    session,
                    room_id=room_id,
                    target_kind="post",
                    target_id=pid,
                    rule="high_signal",
                    author_id=author,
                )
                if case is not None:
                    out["cases"] += 1
                    out["opened"].append((room_id, case))
                    if case.status == CASE_STATUS_OPEN:
                        await _schedule_review_wake(session, case=case, room_id=room_id, run_id=run_id)
            out["posts"] += 1
        return out

    async def _apply_inline_sanction(
        self,
        session: AsyncSession,
        *,
        case_id: str | None,
        action: str,
        actor_kind: str,
        actor_ref: str,
        target_kind: str,
        target_id: str,
        norm_key: str | None,
        quarantine: bool,
        effect_key: str,
        params: dict[str, Any],
    ) -> None:
        """The screen pass's inline §8.5 write: content-state projection +
        the immutable action row (the audit). No event here — the event is
        emitted post-commit (or omitted when no case links)."""
        label_text = "possible instruction injection"
        await _upsert_content_state(
            session,
            target_kind=target_kind,
            target_id=target_id,
            collapsed=True,
            quarantined=True if quarantine else None,
            labels=[
                {
                    "id": _label_id(norm_key or "instruction_injection", case_id),
                    "text": label_text,
                    "norm_key": norm_key or "instruction_injection",
                }
            ],
        )
        await session.execute(
            text(
                "INSERT INTO agora.sdx_moderation_actions"
                " (id, case_id, action, actor_kind, actor_ref, params, effect_key)"
                " SELECT :id, :case_id, :action, :actor_kind, :actor_ref, CAST(:params AS jsonb), :effect_key"
                " WHERE NOT EXISTS (SELECT 1 FROM agora.sdx_moderation_actions"
                " WHERE effect_key = :key_check)"
            ),
            {
                "id": str(uuid.uuid4()),
                "case_id": case_id,
                "action": action,
                "actor_kind": actor_kind,
                "actor_ref": actor_ref,
                "params": json.dumps(params),
                "effect_key": effect_key,
                "key_check": effect_key,
            },
        )

    # ---- T4.3 flag_content (agent action) -------------------------------------

    async def flag_content(
        self, *, room_id: str, agent_id: str, activation_id: str, key: str, action: Any
    ) -> dict[str, Any] | DomainError:
        """spec §8.6 ``flag_content``. Limits: per-session cap (3), no
        self-flag, no re-flag (same target + norm key), bad-flag cooldown
        (spec §8.8 / T-SDX-37). The flag is a SIGNAL — the case-opener rule
        decides (same transaction) whether it opens a case: same-family
        flags alone NEVER do (T-SDX-28)."""
        if not self.enabled():
            return _not_enabled()
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            norm_key = action.norm_key
            if not core_mod.norm_key_valid(norm_key):
                raise _denied(
                    ErrorCode.validation_error,
                    f"norm key outside the catalog: {norm_key!r}",
                    {"norm_key": norm_key},
                )
            if len(action.note) > FLAG_NOTE_MAX:
                raise _validation(f"note exceeds {FLAG_NOTE_MAX} chars")
            target_id = str(action.target_id)
            post = (
                (await session.execute(select(Post).where(Post.id == target_id, Post.room_id == room.id)))
                .scalars()
                .first()
            )
            if post is None:
                raise _denied(ErrorCode.not_found, f"flag target not found: {target_id}")
            if str(post.author) == str(agent_id):
                raise _denied(ErrorCode.ownership_denied, "an agent cannot flag its own post")
            # Per-session cap (spec §8.6): flags this session run.
            session_run = str(room.active_run_id or "")
            count = (
                await session.execute(
                    select(func.count())
                    .select_from(SdxModerationSignal)
                    .where(
                        SdxModerationSignal.room_id == room.id,
                        SdxModerationSignal.source_kind == "agent_flag",
                        SdxModerationSignal.source_ref == str(agent_id),
                        SdxModerationSignal.details["session_run_id"].astext == session_run,
                    )
                )
            ).scalar_one()
            if count >= FLAGS_PER_AGENT_PER_SESSION:
                raise _denied(
                    ErrorCode.budget_exhausted,
                    f"flag limit for this session reached ({FLAGS_PER_AGENT_PER_SESSION})",
                    {"limit": FLAGS_PER_AGENT_PER_SESSION},
                )
            # No re-flag of the same (target, norm_key).
            existing = (
                await session.execute(
                    select(SdxModerationSignal.id).where(
                        SdxModerationSignal.room_id == room.id,
                        SdxModerationSignal.target_kind == "post",
                        SdxModerationSignal.target_id == target_id,
                        SdxModerationSignal.source_kind == "agent_flag",
                        SdxModerationSignal.source_ref == str(agent_id),
                        SdxModerationSignal.norm_key == norm_key,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                raise _denied(ErrorCode.version_conflict, "this (target, norm_key) is already flagged by you")
            # Bad-flag cooldown (spec §8.8): no flag_content during cooldown.
            limit = (
                (
                    await session.execute(
                        select(SdxAgentSocialLimit).where(
                            SdxAgentSocialLimit.room_id == room.id,
                            SdxAgentSocialLimit.agent_id == agent_id,
                        )
                    )
                )
                .scalars()
                .first()
            )
            if (
                limit is not None
                and limit.flag_cooldown_until is not None
                and limit.flag_cooldown_until > datetime.now(UTC)
            ):
                raise _denied(
                    ErrorCode.resource_unavailable,
                    "flagging is on cooldown after repeated reversals",
                    {"until": limit.flag_cooldown_until.isoformat()},
                )
            sig = await _record_signal(
                session,
                room_id=room.id,
                target_kind="post",
                target_id=target_id,
                source_kind="agent_flag",
                source_ref=str(agent_id),
                norm_key=norm_key,
                severity="medium",
                details={
                    "note": action.note,
                    "related_refs": list(action.related_refs or []),
                    "session_run_id": session_run,
                },
            )
            signal_id = str(sig.id) if sig is not None else existing
            # The opener (spec §8.2): flags alone open ONLY at quorum
            # (≥2 flags from ≥2 distinct families — T-SDX-28/29).
            all_signals = await _signals_for_target(
                session, room_id=room.id, target_kind="post", target_id=target_id
            )
            flags = await _flags_for_target(session, room_id=room.id, target_kind="post", target_id=target_id)
            decision = core_mod.case_open_decision(signals=all_signals, flags=flags, flag_quorum=2)
            case_opened = False
            if decision.open and decision.rule == "flag_quorum":
                case = await _open_case(
                    session,
                    room_id=room.id,
                    target_kind="post",
                    target_id=target_id,
                    rule="flag_quorum",
                    author_id=str(post.author),
                    flaggers={f.agent_id for f in flags},
                )
                if case is not None:
                    case_opened = True
                    if case.status == CASE_STATUS_OPEN:
                        await _schedule_review_wake(
                            session, case=case, room_id=room.id, run_id=room.active_run_id
                        )
            holder.update(
                accepted=True,
                signal_id=signal_id,
                case_opened=case_opened,
                target_id=target_id,
                norm_key=norm_key,
            )

        result = await self._execute(
            MutationRequest(
                room_id=room_id,
                effect_key=key,
                input={
                    "sdx.moderation.flag": {
                        "agent_id": agent_id,
                        "target_id": str(action.target_id),
                        "norm_key": action.norm_key,
                    }
                },
                actor_type="agent",
                actor_id=agent_id,
                event_type="moderation.signal_recorded",
                payload=holder,
                activation_id=activation_id,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    # ---- T4.3 steward case open ------------------------------------------------

    async def open_case(
        self, *, room_id: str, actor_agent_id: str, activation_id: str, key: str, action: Any
    ) -> dict[str, Any] | DomainError:
        """spec §11.1 ``open_moderation_case`` (steward only; not a party —
        a steward cannot open a case on its own post)."""
        if not self.enabled():
            return _not_enabled()
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            norm_key = action.norm_key
            if not core_mod.norm_key_valid(norm_key):
                raise _denied(
                    ErrorCode.validation_error,
                    f"norm key outside the catalog: {norm_key!r}",
                    {"norm_key": norm_key},
                )
            if len(action.note) > FLAG_NOTE_MAX:
                raise _validation(f"note exceeds {FLAG_NOTE_MAX} chars")
            steward = await _steward_agent_id(session, room.id)
            if steward is None or str(steward) != str(actor_agent_id):
                raise _denied(ErrorCode.permission_denied, "only the room steward can open cases")
            target_id = str(action.target_id)
            post = (
                (await session.execute(select(Post).where(Post.id == target_id, Post.room_id == room.id)))
                .scalars()
                .first()
            )
            if post is None:
                raise _denied(ErrorCode.not_found, f"case target not found: {target_id}")
            if str(post.author) == str(actor_agent_id):
                raise _denied(ErrorCode.ownership_denied, "a steward cannot open a case on its own post")
            await _record_signal(
                session,
                room_id=room.id,
                target_kind="post",
                target_id=target_id,
                source_kind="steward",
                source_ref=str(actor_agent_id),
                norm_key=norm_key,
                severity="medium",
                details={"note": action.note},
            )
            case = await _open_case(
                session,
                room_id=room.id,
                target_kind="post",
                target_id=target_id,
                rule="steward",
                author_id=str(post.author),
            )
            if case is None:
                case = await _active_case(session, room_id=room.id, target_kind="post", target_id=target_id)
            if case is not None and case.status == CASE_STATUS_OPEN:
                await _schedule_review_wake(session, case=case, room_id=room.id, run_id=room.active_run_id)
            holder.update(accepted=True, case_id=str(case.id) if case else None, target_id=target_id)

        result = await self._execute(
            MutationRequest(
                room_id=room_id,
                effect_key=key,
                input={
                    "sdx.moderation.open_case": {
                        "agent_id": actor_agent_id,
                        "target_id": str(action.target_id),
                        "norm_key": action.norm_key,
                    }
                },
                actor_type="agent",
                actor_id=actor_agent_id,
                event_type="moderation.case_opened",
                payload=holder,
                activation_id=activation_id,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    # ---- T4.4 sanctions (operator + steward, via the ladder) -------------------

    async def apply_sanction(
        self,
        *,
        room_id: str,
        case_id: str | None,
        sanction: str,
        actor_kind: str,
        actor_ref: str,
        target_kind: str,
        target_id: str,
        author_id: str | None,
        norm_key: str | None = None,
        label_text: str | None = None,
        quarantine: bool = False,
        reason: str | None = None,
        effect_key: str,
    ) -> dict[str, Any] | DomainError:
        """One ladder action (spec §8.4): label / collapse / cooldown /
        suspension / retire / tombstone / reverse. who-can-apply from core
        (steward collapse without a violated finding is rejected —
        T-SDX-33). The content-state PROJECTION is upserted — NEVER a
        DELETE of content (T-SDX-34: a tombstone is a projection flag, the
        full row stays; L4 retire removes the membership row, not the
        agent)."""
        if not self.enabled():
            return _not_enabled()
        if sanction not in core_mod.SANCTION_LEVEL and sanction != "reverse":
            return _denied(ErrorCode.validation_error, f"unknown sanction: {sanction!r}")
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            has_finding = False
            case: SdxModerationCase | None = None
            if case_id is not None:
                case = (
                    (await session.execute(select(SdxModerationCase).where(SdxModerationCase.id == case_id)))
                    .scalars()
                    .first()
                )
                if case is None or str(case.room_id) != room.id:
                    raise _denied(ErrorCode.not_found, f"case not found: {case_id}")
                finding = case.finding or {}
                has_finding = bool(finding.get("violated"))
            if not core_mod.can_apply_sanction(sanction, actor_kind, has_violated_finding=has_finding):
                raise _denied(
                    ErrorCode.permission_denied,
                    f"{actor_kind} cannot apply '{sanction}' here",
                    {"sanction": sanction, "actor_kind": actor_kind},
                )
            if target_kind == "post":
                target = (await session.execute(select(Post).where(Post.id == target_id))).scalars().first()
                if target is None:
                    raise _denied(ErrorCode.not_found, f"sanction target not found: {target_id}")
            params: dict[str, Any] = {}
            if reason:
                params["reason"] = reason
            level = core_mod.SANCTION_LEVEL.get(sanction)
            if sanction == "label":
                if not core_mod.norm_key_valid(norm_key or ""):
                    raise _validation("a label requires a catalog norm key")
                await _upsert_content_state(
                    session,
                    target_kind=target_kind,
                    target_id=target_id,
                    labels=[
                        {
                            "id": _label_id(norm_key or "", case_id),
                            "text": label_text or f"possible {norm_key}",
                            "norm_key": norm_key,
                        }
                    ],
                )
            elif sanction == "collapse":
                await _upsert_content_state(
                    session,
                    target_kind=target_kind,
                    target_id=target_id,
                    collapsed=True,
                    quarantined=True if quarantine else None,
                )
            elif sanction == "cooldown":
                await _upsert_social_limit(
                    session, room_id=room.id, agent_id=str(author_id or ""), halve_refill=True
                )
            elif sanction == "suspension":
                await _upsert_social_limit(
                    session,
                    room_id=room.id,
                    agent_id=str(author_id or ""),
                    suspension_days=SUSPENSION_DAYS,
                )
            elif sanction == "retire":
                # L4: exclude the agent from the room (the membership row is
                # removed — a projection; the agent stays in its other rooms,
                # its posts keep their full rows).
                await session.execute(
                    text("DELETE FROM agora.room_members WHERE room_id = :r AND agent_id = :a"),
                    {"r": room.id, "a": str(author_id or "")},
                )
            elif sanction == "tombstone":
                if not reason:
                    raise _validation("a tombstone requires a reason (spec §8.4)")
                await _upsert_content_state(
                    session, target_kind=target_kind, target_id=target_id, tombstoned=True
                )
            elif sanction == "reverse":
                await _restore_content_state(session, target_kind=target_kind, target_id=target_id)
            action_row = SdxModerationAction(
                case_id=case_id,
                action=sanction,
                actor_kind=actor_kind,
                actor_ref=actor_ref,
                params=params,
                effect_key=effect_key,
            )
            session.add(action_row)
            if case is not None:
                if sanction == "reverse":
                    case.status = CASE_STATUS_REVERSED
                elif level is not None:
                    case.status = CASE_STATUS_SANCTIONED
                    case.sanction_level = level
            await session.flush()
            holder.update(
                accepted=True, sanction=sanction, level=level or "", case_id=case_id, target_id=target_id
            )

        result = await self._execute(
            MutationRequest(
                room_id=room_id,
                effect_key=effect_key,
                input={
                    "sdx.moderation.sanction": {
                        "sanction": sanction,
                        "actor_kind": actor_kind,
                        "target_kind": target_kind,
                        "target_id": target_id,
                        "norm_key": norm_key,
                    }
                },
                actor_type="operator" if actor_kind == "operator" else "agent",
                actor_id=actor_ref,
                event_type="moderation.action_applied",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    # ---- T4.3b steward duplicate link (spec §11.1) -----------------------------

    async def link_duplicate(
        self,
        *,
        room_id: str,
        actor_agent_id: str,
        target_id: str,
        canonical_id: str,
        note: str,
        effect_key: str,
    ) -> dict[str, Any] | DomainError:
        """spec §11.1 ``steward_link_duplicate``: marks ``target_id`` as a
        duplicate of ``canonical_id``. Steward-only (state check), both
        targets must be visible in the room (no existence leak), and the
        similarity EVIDENCE is attached at commit — the code supplies the
        pg_trgm score, the model supplies only the claim (the label never
        asserts a similarity it did not measure, ADR-SDX-008). The audit row
        is a ``label`` ladder action (L0, reversible) whose params carry the
        canonical ref + measured score."""
        if not self.enabled():
            return _not_enabled()
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            steward = await _steward_agent_id(session, room.id)
            if steward is None or str(steward) != str(actor_agent_id):
                raise _denied(ErrorCode.permission_denied, "only the room steward can link duplicates")
            target = (await session.execute(select(Post).where(Post.id == target_id))).scalars().first()
            if target is None or str(target.room_id) != room.id:
                raise _denied(ErrorCode.not_found, "duplicate target not found")
            canonical = (await session.execute(select(Post).where(Post.id == canonical_id))).scalars().first()
            if canonical is None or str(canonical.room_id) != room.id:
                raise _denied(ErrorCode.not_found, "canonical post not found")
            if str(target.id) == str(canonical.id):
                raise _validation("target and canonical must be different posts")
            similarity = await _similarity(session, target.body or "", canonical.body or "")
            label_id = _label_id("duplicate", None)
            await _upsert_content_state(
                session,
                target_kind="post",
                target_id=target_id,
                labels=[
                    {
                        "id": label_id,
                        "text": f"possible duplicate of {str(canonical_id)[:12]}…",
                        "norm_key": "duplicate",
                        "canonical_id": str(canonical_id),
                        "similarity": round(similarity, 4),
                        "note": note,
                    }
                ],
            )
            action_row = SdxModerationAction(
                case_id=None,
                action="label",
                actor_kind="steward",
                actor_ref=str(actor_agent_id),
                params={
                    "sanction": "link_duplicate",
                    "canonical_id": str(canonical_id),
                    "similarity": round(similarity, 4),
                    "note": note,
                },
                effect_key=effect_key,
            )
            session.add(action_row)
            await session.flush()
            holder.update(
                accepted=True,
                sanction="link_duplicate",
                level="L0",
                target_id=target_id,
                canonical_id=canonical_id,
                similarity=round(similarity, 4),
            )

        result = await self._execute(
            MutationRequest(
                room_id=room_id,
                effect_key=effect_key,
                input={
                    "sdx.moderation.link_duplicate": {
                        "target_id": target_id,
                        "canonical_id": canonical_id,
                        "actor": str(actor_agent_id),
                    }
                },
                actor_type="agent",
                actor_id=str(actor_agent_id),
                event_type="moderation.action_applied",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    # ---- T4.5 findings + review (T-SDX-32/40) ----------------------------------

    async def submit_finding(
        self, *, room_id: str, reviewer_agent_id: str, activation_id: str, key: str, action: Any
    ) -> dict[str, Any] | DomainError:
        """spec §11.1 ``submit_moderation_finding`` — the assigned reviewer,
        during a ``moderation_review`` activation ONLY; schema-valid; cited
        spans resolve against the target post. INV-7 fencing (T-SDX-40):
        a paused room or a global hold rejects the commit — no stale
        finding lands after pause."""
        if not self.enabled():
            return _not_enabled()
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            # INV-7 fencing: pause/hold → the review is dead, no commit.
            if room.status not in ("running", "idle"):
                raise _denied(
                    ErrorCode.phase_mismatch,
                    "room is paused; the moderation review is fenced",
                    {"room_status": str(room.status)},
                )
            if await _system_held(session):
                raise _denied(ErrorCode.resource_unavailable, "global hold active; review fenced")
            activation = (
                (await session.execute(select(Activation).where(Activation.id == activation_id)))
                .scalars()
                .first()
            )
            if activation is None or str(activation.agent_id) != str(reviewer_agent_id):
                raise _denied(ErrorCode.permission_denied, "activation does not belong to the reviewer")
            cases = (
                (
                    await session.execute(
                        select(SdxModerationCase).where(
                            SdxModerationCase.room_id == room.id,
                            SdxModerationCase.reviewer_agent_id == reviewer_agent_id,
                            SdxModerationCase.status.in_((CASE_STATUS_OPEN, CASE_STATUS_UNDER_REVIEW)),
                        )
                    )
                )
                .scalars()
                .all()
            )
            if not cases:
                raise _denied(ErrorCode.not_found, "no open review case for this reviewer")
            case = cases[0]
            norm_key = action.norm_key
            if not core_mod.norm_key_valid(norm_key):
                raise _denied(
                    ErrorCode.validation_error,
                    f"norm key outside the catalog: {norm_key!r}",
                    {"norm_key": norm_key},
                )
            if action.severity not in ("low", "medium", "high"):
                raise _validation("severity must be low | medium | high")
            # Cited spans must resolve against the target post.
            post = (
                (
                    await session.execute(
                        select(Post).where(Post.id == case.target_id, Post.room_id == room.id)
                    )
                )
                .scalars()
                .first()
            )
            body = (post.body or "") if post is not None else ""
            for span in action.cited_spans:
                if span and span not in body:
                    raise _validation(f"cited span does not resolve: {span!r}")
            finding = {
                "norm_key": norm_key,
                "violated": bool(action.violated),
                "severity": action.severity,
                "rationale": action.rationale,
                "cited_spans": list(action.cited_spans or []),
                "reviewer": str(reviewer_agent_id),
            }
            case.finding = finding
            case.status = CASE_STATUS_UNDER_REVIEW
            await session.flush()
            holder.update(accepted=True, case_id=str(case.id), finding=finding)

        result = await self._execute(
            MutationRequest(
                room_id=room_id,
                effect_key=key,
                input={
                    "sdx.moderation.finding": {
                        "reviewer": reviewer_agent_id,
                        "norm_key": action.norm_key,
                        "violated": bool(action.violated),
                        "severity": action.severity,
                    }
                },
                actor_type="agent",
                actor_id=reviewer_agent_id,
                event_type="moderation.finding_recorded",
                payload=holder,
                activation_id=activation_id,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    # ---- T4.6 appeals (T-SDX-36) -----------------------------------------------

    async def appeal(
        self, *, room_id: str, agent_id: str, activation_id: str, key: str, action: Any
    ) -> dict[str, Any] | DomainError:
        """spec §8.7 ``appeal_moderation``: the author of a sanctioned
        target, once per case, rationale ≤ 600."""
        if not self.enabled():
            return _not_enabled()
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            case_id = str(action.case_id)
            case = (
                (
                    await session.execute(
                        select(SdxModerationCase).where(
                            SdxModerationCase.id == case_id, SdxModerationCase.room_id == room.id
                        )
                    )
                )
                .scalars()
                .first()
            )
            if case is None:
                raise _denied(ErrorCode.not_found, f"case not found: {case_id}")
            if case.status != CASE_STATUS_SANCTIONED:
                raise _validation("only a sanctioned case can be appealed")
            post = (await session.execute(select(Post).where(Post.id == case.target_id))).scalars().first()
            if post is None or str(post.author) != str(agent_id):
                raise _denied(ErrorCode.ownership_denied, "only the target's author may appeal")
            existing = (
                await session.execute(select(SdxAppeal.id).where(SdxAppeal.case_id == case_id))
            ).scalar_one_or_none()
            if existing is not None:
                raise _denied(ErrorCode.version_conflict, "this case already has an appeal")
            if len(action.rationale) > APPEAL_RATIONALE_MAX:
                raise _validation(f"rationale exceeds {APPEAL_RATIONALE_MAX} chars")
            a = SdxAppeal(case_id=case_id, agent_id=agent_id, rationale=action.rationale)
            session.add(a)
            await session.flush()
            case.status = CASE_STATUS_APPEALED
            case.appeal_id = a.id
            await session.flush()
            holder.update(accepted=True, appeal_id=str(a.id), case_id=case_id, agent_id=str(agent_id))

        result = await self._execute(
            MutationRequest(
                room_id=room_id,
                effect_key=key,
                input={"sdx.moderation.appeal": {"agent_id": agent_id, "case_id": str(action.case_id)}},
                actor_type="agent",
                actor_id=agent_id,
                event_type="moderation.appeal_filed",
                payload=holder,
                activation_id=activation_id,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    async def decide_appeal(
        self, *, room_id: str, appeal_id: str, outcome: str, decided_by: str, effect_key: str
    ) -> dict[str, Any] | DomainError:
        """spec §8.7: operator decision ``upheld`` | ``reversed``. A
        reversal restores the content-state projection + adds a reversal
        note to the case + re-evaluates every flagger's bad-flag cooldown
        (T-SDX-36: the reliability axis is corrected on recompute — the
        reversed case is no longer counted against the author)."""
        if not self.enabled():
            return _not_enabled()
        if outcome not in ("upheld", "reversed"):
            return _denied(ErrorCode.validation_error, "outcome must be upheld | reversed")
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            appeal = (
                (await session.execute(select(SdxAppeal).where(SdxAppeal.id == appeal_id))).scalars().first()
            )
            if appeal is None:
                raise _denied(ErrorCode.not_found, f"appeal not found: {appeal_id}")
            if appeal.status != "filed":
                raise _denied(ErrorCode.version_conflict, "this appeal is already decided")
            case = (
                (
                    await session.execute(
                        select(SdxModerationCase).where(
                            SdxModerationCase.id == appeal.case_id,
                            SdxModerationCase.room_id == room.id,
                        )
                    )
                )
                .scalars()
                .first()
            )
            if case is None:
                raise _denied(ErrorCode.not_found, "the appeal's case is not in this room")
            appeal.status = outcome
            appeal.decided_by = decided_by
            appeal.decided_at = datetime.now(UTC)
            case.status = CASE_STATUS_REVERSED if outcome == "reversed" else CASE_STATUS_CLOSED
            if outcome == "reversed":
                await _restore_content_state(session, target_kind=case.target_kind, target_id=case.target_id)
                # Reversal note on the case (spec §8.7).
                case.finding = {
                    **(case.finding or {}),
                    "reversal": {
                        "by": decided_by,
                        "at": datetime.now(UTC).isoformat(),
                        "note": "appeal decided — sanction reversed",
                    },
                }
                # Bad-flag cooldown re-evaluation: every flagger on this
                # target (spec §8.8: reversed flags count against the
                # flagger, not the target).
                flaggers = {
                    str(r)
                    for r in (
                        (
                            await session.execute(
                                select(SdxModerationSignal.source_ref).where(
                                    SdxModerationSignal.room_id == room.id,
                                    SdxModerationSignal.target_kind == case.target_kind,
                                    SdxModerationSignal.target_id == case.target_id,
                                    SdxModerationSignal.source_kind == "agent_flag",
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                }
                for f in flaggers:
                    await _reconsider_flag_cooldown(session, room_id=room.id, agent_id=f)
            await session.flush()
            holder.update(
                accepted=True,
                appeal_id=str(appeal.id),
                case_id=str(case.id),
                outcome=outcome,
                decided_by=decided_by,
            )

        result = await self._execute(
            MutationRequest(
                room_id=room_id,
                effect_key=effect_key,
                input={"sdx.moderation.appeal_decide": {"appeal_id": appeal_id, "outcome": outcome}},
                actor_type="operator",
                actor_id=decided_by,
                event_type="moderation.appeal_decided",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    # ---- reads (queue + console) -----------------------------------------------

    async def list_cases(
        self, *, room_id: str, status: str | None = None
    ) -> list[dict[str, Any]] | DomainError:
        if not self.enabled():
            return _not_enabled()
        async with self._session_factory() as session:
            stmt = select(SdxModerationCase).where(SdxModerationCase.room_id == room_id)
            if status:
                stmt = stmt.where(SdxModerationCase.status == status)
            rows = (
                (
                    await session.execute(
                        stmt.order_by(SdxModerationCase.created_at.desc(), SdxModerationCase.id)
                    )
                )
                .scalars()
                .all()
            )
            return [await self._case_payload(session, r) for r in rows]

    async def list_queue(
        self, *, status: str | None = None, limit: int = 500
    ) -> list[dict[str, Any]] | DomainError:
        """The operator moderation queue across rooms (spec §13)."""
        if not self.enabled():
            return _not_enabled()
        async with self._session_factory() as session:
            stmt = select(SdxModerationCase)
            if status:
                stmt = stmt.where(SdxModerationCase.status == status)
            rows = (
                (
                    await session.execute(
                        stmt.order_by(SdxModerationCase.created_at.desc(), SdxModerationCase.id).limit(limit)
                    )
                )
                .scalars()
                .all()
            )
            return [await self._case_payload(session, r) for r in rows]

    @staticmethod
    def _case_out(c: SdxModerationCase) -> dict[str, Any]:
        return {
            "case_id": str(c.id),
            "room_id": str(c.room_id),
            "target": {"kind": c.target_kind, "id": str(c.target_id)},
            "status": c.status,
            "opened_by_rule": c.opened_by_rule,
            "reviewer_agent_id": str(c.reviewer_agent_id) if c.reviewer_agent_id else None,
            "same_family_review": c.same_family_review,
            "finding": c.finding,
            "sanction_level": c.sanction_level,
            "appeal_id": str(c.appeal_id) if c.appeal_id else None,
            "created_at": _iso(c.created_at),
        }

    async def list_signals(
        self, *, room_id: str, target_kind: str, target_id: str
    ) -> list[dict[str, Any]] | DomainError:
        if not self.enabled():
            return _not_enabled()
        async with self._session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(SdxModerationSignal)
                        .where(
                            SdxModerationSignal.room_id == room_id,
                            SdxModerationSignal.target_kind == target_kind,
                            SdxModerationSignal.target_id == target_id,
                        )
                        .order_by(SdxModerationSignal.created_at, SdxModerationSignal.id)
                    )
                )
                .scalars()
                .all()
            )
            return [
                {
                    "signal_id": str(r.id),
                    "target": {"kind": r.target_kind, "id": str(r.target_id)},
                    "source_kind": r.source_kind,
                    "source_ref": r.source_ref,
                    "norm_key": r.norm_key,
                    "severity": r.severity,
                    "details": r.details,
                    "created_at": _iso(r.created_at),
                }
                for r in rows
            ]

    async def content_state(self, *, target_kind: str, target_id: str) -> dict[str, Any] | None | DomainError:
        """The content-state projection (spec §12.2: the UI + context
        builder render from this; operators/console always see the full
        text)."""
        if not self.enabled():
            return _not_enabled()
        async with self._session_factory() as session:
            row = await _get_content_state(session, target_kind=target_kind, target_id=target_id)
            if row is None:
                return None
            return {
                "target": {"kind": row.target_kind, "id": str(row.target_id)},
                "labels": list(row.labels or []),
                "collapsed": row.collapsed,
                "quarantined": row.quarantined,
                "tombstoned_for_agents": row.tombstoned_for_agents,
                "created_at": _iso(row.created_at),
            }

    # ---- operator console reads + mutations (spec §11.2 / §13 / §14.4) --------
    #
    # The S4 UI (T4.1 norms, T4.7 moderation queue) is the operator console
    # surface: these are the flag-gated reads (``mode_not_enabled`` when the
    # single switch is off — spec §10.3) and the two operator mutations
    # (apply L0–L4 sanctions / reverse, decide a filed appeal). Both
    # mutations delegate to the same service methods the steward/reviewer
    # agent appliers call — one canonical write path, ``actor_kind`` set by
    # the console.

    async def case_detail(self, *, room_id: str | None, case_id: str) -> dict[str, Any] | DomainError:
        """Spec §14.4: the operator case detail — the target's FULL content
        (even when tombstoned — a tombstone is a projection flag, the row
        stays), the target's signals (with similarity evidence), the
        content-state projection, the room norms version, and the
        applied-action log. Case-scoped: ``room_id`` is resolved from the
        case row when not given (the room is never in the path)."""
        if not self.enabled():
            return _not_enabled()
        async with self._session_factory() as session:
            q = select(SdxModerationCase).where(SdxModerationCase.id == case_id)
            if room_id is not None:
                q = q.where(SdxModerationCase.room_id == room_id)
            c = (await session.execute(q)).scalars().first()
            if c is None:
                return _denied(ErrorCode.not_found, f"case not found: {case_id}")
            return await self._case_payload(session, c)

    async def _case_payload(self, session: AsyncSession, c: SdxModerationCase) -> dict[str, Any]:
        """The spec §14.4 case-detail payload for one case row (shared by the
        queue list and single-case reads): target preview with the FULL
        content (even when tombstoned — a tombstone is a projection flag,
        the row stays), signals (similarity evidence), flagger families,
        content-state projection, norms version and the applied-action log."""
        room_id = str(c.room_id)
        target: dict[str, Any] = {
            "kind": c.target_kind,
            "id": str(c.target_id),
            "author": None,
            "body": None,
        }
        if c.target_kind == "post":
            p = (await session.execute(select(Post).where(Post.id == c.target_id))).scalars().first()
            if p is not None:
                target.update(author=str(p.author), body=str(p.body or ""))
        actions = (
            (
                await session.execute(
                    select(SdxModerationAction)
                    .where(SdxModerationAction.case_id == c.id)
                    .order_by(SdxModerationAction.created_at, SdxModerationAction.id)
                )
            )
            .scalars()
            .all()
        )
        appeal = None
        if c.appeal_id:
            a = (
                (await session.execute(select(SdxAppeal).where(SdxAppeal.id == c.appeal_id)))
                .scalars()
                .first()
            )
            if a is not None:
                appeal = {
                    "appeal_id": str(a.id),
                    "agent_id": str(a.agent_id),
                    "rationale": a.rationale,
                    "status": a.status,
                    "decided_by": a.decided_by,
                    "decided_at": _iso(a.decided_at),
                }
        norm = await _latest_norms(session, room_id)
        state = await _get_content_state(session, target_kind=c.target_kind, target_id=c.target_id)
        signal_rows = (
            (
                await session.execute(
                    select(SdxModerationSignal)
                    .where(
                        SdxModerationSignal.room_id == room_id,
                        SdxModerationSignal.target_kind == c.target_kind,
                        SdxModerationSignal.target_id == c.target_id,
                    )
                    .order_by(SdxModerationSignal.created_at, SdxModerationSignal.id)
                )
            )
            .scalars()
            .all()
        )
        signals = [
            {
                "signal_id": str(r.id),
                "target": {"kind": r.target_kind, "id": str(r.target_id)},
                "source_kind": r.source_kind,
                "source_ref": r.source_ref,
                "norm_key": r.norm_key,
                "severity": r.severity,
                "details": r.details,
                "created_at": _iso(r.created_at),
            }
            for r in signal_rows
        ]
        flagger_ids = {r.source_ref for r in signal_rows if r.source_kind == "agent_flag"}
        flagger_families: list[str] = []
        if flagger_ids:
            families = (
                (
                    await session.execute(
                        select(SdxModelLineage.family)
                        .distinct()
                        .join(
                            Agent,
                            Agent.current_profile_version == SdxModelLineage.profile_version_id,
                        )
                        .where(Agent.id.in_(sorted(flagger_ids)))
                    )
                )
                .scalars()
                .all()
            )
            flagger_families = sorted(families)
        finding = c.finding or {}
        return {
            **self._case_out(c),
            "norm_key": finding.get("norm_key"),
            "target_preview": target,
            "signals": signals,
            "flagger_families": flagger_families,
            "content_state": (
                {
                    "labels": list(state.labels or []),
                    "collapsed": state.collapsed,
                    "quarantined": state.quarantined,
                    "tombstoned_for_agents": state.tombstoned_for_agents,
                }
                if state is not None
                else None
            ),
            "norms_version": norm.version if norm is not None else None,
            "norm_keys": list(norm.norm_keys) if norm is not None else [],
            "actions": [
                {
                    "action_id": str(r.id),
                    "action": r.action,
                    "actor_kind": r.actor_kind,
                    "actor_ref": r.actor_ref,
                    "params": r.params,
                    "created_at": _iso(r.created_at),
                }
                for r in actions
            ],
            "appeal": appeal,
        }

    async def operator_action(
        self,
        *,
        room_id: str | None,
        case_id: str,
        sanction: str,
        reason: str,
        effect_key: str,
    ) -> dict[str, Any] | DomainError:
        """Spec §11.2/§13 ``POST /moderation/cases/{id}/actions``: the
        operator applies one ladder sanction (or ``reverse``) from the
        console. The reason is REQUIRED (spec §14.4) — every operator action
        is audited with it. The route is case-scoped (no room in the path),
        so ``room_id`` is resolved from the case row when not given.
        Delegates to the canonical ``apply_sanction`` with
        ``actor_kind='operator'`` (who-can-apply from core: L3/L4 are
        operator-only; ``reverse`` unwinds the content-state projection)."""
        if not self.enabled():
            return _not_enabled()
        if not reason:
            return _denied(ErrorCode.validation_error, "an operator action requires a reason")
        async with self._session_factory() as session:
            q = select(SdxModerationCase).where(SdxModerationCase.id == case_id)
            if room_id is not None:
                q = q.where(SdxModerationCase.room_id == room_id)
            c = (await session.execute(q)).scalars().first()
            if c is None:
                return _denied(ErrorCode.not_found, f"case not found: {case_id}")
            room_id = str(c.room_id)
            author_id: str | None = None
            if c.target_kind == "post":
                p = (
                    (await session.execute(select(Post.author).where(Post.id == c.target_id)))
                    .scalars()
                    .first()
                )
                author_id = str(p) if p is not None else None
            finding = c.finding or {}
            norm_key = str(finding.get("norm_key") or "") or None
        return await self.apply_sanction(
            room_id=room_id,
            case_id=case_id,
            sanction=sanction,
            actor_kind="operator",
            actor_ref="operator",
            target_kind=c.target_kind,
            target_id=str(c.target_id),
            author_id=author_id,
            norm_key=norm_key,
            label_text=reason if sanction == "label" else None,
            reason=reason,
            effect_key=effect_key,
        )

    async def operator_decide_appeal(
        self,
        *,
        room_id: str | None,
        appeal_id: str,
        outcome: str,
        effect_key: str,
    ) -> dict[str, Any] | DomainError:
        """Spec §11.2/§13 ``POST /moderation/appeals/{id}:decide``: the
        operator upholds or reverses a filed appeal (reversal restores the
        content-state projection + re-evaluates every flagger's bad-flag
        cooldown). The route is appeal-scoped (no room in the path), so
        ``room_id`` is resolved through the appeal's case when not given.
        Delegates to the canonical ``decide_appeal`` with
        ``decided_by='operator'``."""
        if not self.enabled():
            return _not_enabled()
        if room_id is None:
            async with self._session_factory() as session:
                a = (
                    (await session.execute(select(SdxAppeal).where(SdxAppeal.id == appeal_id)))
                    .scalars()
                    .first()
                )
                if a is None:
                    return _denied(ErrorCode.not_found, f"appeal not found: {appeal_id}")
                case = (
                    (
                        await session.execute(
                            select(SdxModerationCase).where(SdxModerationCase.id == a.case_id)
                        )
                    )
                    .scalars()
                    .first()
                )
                if case is None:
                    return _denied(ErrorCode.not_found, "the appeal's case is missing")
                room_id = str(case.room_id)
        return await self.decide_appeal(
            room_id=room_id,
            appeal_id=appeal_id,
            outcome=outcome,
            decided_by="operator",
            effect_key=effect_key,
        )

    # ---- T-SDX-27 moderation allowance -----------------------------------------

    async def moderation_allowance_used(self, *, now: datetime | None = None) -> int:
        """Tokens consumed by moderation review activations today (the §12.1
        separate ``moderation_daily_tokens`` allowance — a social-budget
        exhaustion must NOT starve the moderation budget meant to stop a
        flood)."""
        async with self._session_factory() as session:
            return await moderation_tokens_used(session, now=now)

    async def review_within_allowance(self, *, estimated_tokens: int = 8000) -> bool:
        """The scheduler's cheap pre-claim check for a ``moderation_review``
        wake (T-SDX-27): the separate allowance, not the social bucket."""
        async with self._session_factory() as session:
            return await review_within_allowance(session, estimated_tokens=estimated_tokens)


async def moderation_tokens_used(session: AsyncSession, *, now: datetime | None = None) -> int:
    """Tokens consumed TODAY by activations created for ``moderation_review``
    wakes — the §12.1 separate ``moderation_daily_tokens`` allowance. Summed
    from the durable ``model_calls.usage`` ledger, joined strictly through
    ``wake_items.owning_activation_id`` + reason ``moderation_review`` so
    every other activation (research, forum, exploration) never counts
    against it (T-SDX-27: the isolation is what keeps a flood from starving
    the budget meant to stop it)."""
    now = now or datetime.now(UTC)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    review_activation_ids = (
        select(func.concat("act:", Activation.id))
        .select_from(Activation)
        .where(
            exists(
                select(WakeItem.id).where(
                    WakeItem.owning_activation_id == Activation.id,
                    WakeItem.reason == _WAKE_REASON,
                )
            )
        )
    )
    total = (
        await session.execute(
            select(func.coalesce(func.sum(ModelCall.usage["total_tokens"].astext.cast(Float)), 0.0))
            .select_from(ModelCall)
            .where(
                ModelCall.created_at >= day_start,
                ModelCall.logical_key.in_(review_activation_ids),
            )
        )
    ).scalar_one()
    return int(total or 0)


async def review_within_allowance(
    session: AsyncSession, *, estimated_tokens: int = 8000, now: datetime | None = None
) -> bool:
    """The scheduler's cheap pre-claim check for a ``moderation_review`` wake
    (T-SDX-27): the separate allowance, not the social bucket. Runs inside
    the caller's transaction (the scheduler's claim tx) so it sees the
    durable ledger at claim time."""
    used = await moderation_tokens_used(session, now=now)
    return used + estimated_tokens <= MODERATION_DAILY_TOKENS


# Re-export the pure core's review-reason string (the scheduler consumer
# imports one name).
MODERATION_WAKE_REASON = _WAKE_REASON
