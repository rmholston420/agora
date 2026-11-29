"""SDX Phase S2 (ADR-SDX-005/006): stance service + sealed-phase reveal.

Agent actions ``declare_stance`` / ``revise_stance`` (spec §11.1) ride the
mutation service (room lock, room_seq, effect keys, receipts, outbox).
The sealed-phase reveal (T2.2) is a SINGLE idempotent mutation: one
``sdx.ballot.stances_revealed`` event, exactly once (T-SDX-14).

Deterministic-only (spec §0.4 / §2): the §6.2 justification checks are
pure in :mod:`agora.core.stances` and this service feeds them
database-authoritative reference times. Spec §24.1 assumption 2 FALLBACK
(see docs/sdx/RECONCILIATION.md §6.2): the repo has no per-agent
"first seen" inspection index, so a reference counts as NEW when the
referenced object was CREATED after the prior stance. No model call
anywhere in this module.

Flag gate (spec §10.3): the controller policy gate (``sdx_enabled``)
rejects the actions before commit; every service entrypoint re-checks
the flag (defense in depth).

G1 byte-identical replay (ADR-0043 shape): the mutation service stores
``req.payload`` AFTER the apply closure runs, so each apply mutates the
payload dict in place — a replay returns the committed original verbatim.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core import stances as core_stances
from agora.core.errors import DomainError, ErrorCode
from agora.db.models import (
    Agent,
    Ballot,
    ClaimVersion,
    Post,
    Proposal,
    ProposalVersion,
    Room,
    SdxBallotSealedPhase,
    SdxModelLineage,
    SdxStance,
    SdxStanceRevision,
    Thread,
)
from agora.db.session import session_scope
from agora.services.mutations import MutationRequest, MutationService
from agora.settings import AgoraSettings

#: spec §6.1: role contexts.
ROLE_CONTEXTS = ("organic", "dissent")

#: Reference kinds the §6.2 "created after the prior stance" fallback can
#: resolve (docs/sdx/RECONCILIATION.md §6.2).
_REF_KINDS = ("post", "thread", "proposal_version", "claim_version", "source")


def _not_enabled() -> DomainError:
    return DomainError(ErrorCode.mode_not_enabled, "AGORA_FEATURE_SOCIAL_DYNAMICS is off")


def _validation(msg: str) -> DomainError:
    return DomainError(ErrorCode.validation_error, msg)


def _denied(code: ErrorCode, msg: str, details: dict[str, Any] | None = None) -> DomainError:
    return DomainError(code, msg, details=details)


def _dt(value: Any) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def _epoch(value: Any) -> float:
    return _dt(value).timestamp()


async def _target_created_at(session: AsyncSession, kind: str, target_id: str) -> float:
    """The deterministic reference-creation time (spec §6.2 fallback).

    Unknown target (or out-of-kind) -> 0.0, i.e. never "new". Uniform: no
    existence leak between kinds.
    """
    if kind == "proposal_version":
        row = (
            await session.execute(
                select(ProposalVersion.created_at).where(ProposalVersion.id == target_id)
            )
        ).scalar_one_or_none()
    elif kind == "thread":
        row = (
            await session.execute(select(Thread.created_at).where(Thread.id == target_id))
        ).scalar_one_or_none()
    elif kind == "post":
        row = (
            await session.execute(select(Post.created_at).where(Post.id == target_id))
        ).scalar_one_or_none()
    elif kind == "claim_version":
        row = (
            await session.execute(
                select(ClaimVersion.created_at).where(ClaimVersion.id == target_id)
            )
        ).scalar_one_or_none()
    else:
        return 0.0  # source: no creation-time record in the repo
    return _epoch(row) if row is not None else 0.0


def _row_to_core(row: SdxStance) -> core_stances.StanceRow:
    return core_stances.StanceRow(
        id=row.id,
        room_id=row.room_id,
        agent_id=row.agent_id,
        target_kind=row.target_kind,
        target_id=row.target_id,
        role_context=row.role_context,
        position=row.position,
        confidence=float(row.confidence),
        rationale=row.rationale,
        evidence_refs=list(row.evidence_refs or []),
        visibility=row.visibility,
        current_revision_id=row.current_revision_id,
        created_at=_epoch(row.created_at),
    )


async def _validate_declare_fields(
    session: AsyncSession, *, room: Room, agent_id: str, action: Any
) -> None:
    """spec §6.1 controller-enforced shape checks (target visible, one
    stance per key, confidence resolution, rationale bound)."""
    if not core_stances.position_ok(action.position):
        raise _validation(f"unknown stance position: {action.position!r}")
    if action.target_kind not in core_stances.STANCE_TARGET_KINDS:
        raise _validation(f"unknown stance target kind: {action.target_kind!r}")
    if not core_stances.confidence_ok(action.confidence):
        raise _validation("confidence must be in [0,1] at 0.05 resolution")
    if len(action.rationale) > core_stances.RATIONALE_MAX:
        raise _validation(f"rationale exceeds {core_stances.RATIONALE_MAX} chars")
    if action.role_context not in ROLE_CONTEXTS:
        raise _validation(f"role_context must be one of {ROLE_CONTEXTS}")
    existing = (
        await session.execute(
            select(SdxStance.id).where(
                SdxStance.room_id == room.id,
                SdxStance.agent_id == agent_id,
                SdxStance.target_kind == action.target_kind,
                SdxStance.target_id == action.target_id,
                SdxStance.role_context == action.role_context,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise _validation(
            "a current stance already exists for this (agent, target, role_context); use revise_stance"
        )


class StanceService:
    """Stance declare/revise (agent actions) + sealed-phase reveal (T2.2)."""

    def __init__(self, *, session_factory: Any, settings: AgoraSettings) -> None:
        self._session_factory = session_factory
        self._mutations = MutationService(session_factory)
        self._settings = settings

    def enabled(self) -> bool:
        return self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS

    # --- reads (visibility-filtered; T-SDX-13) ---------------------------------

    @staticmethod
    def _stance_out(
        row: SdxStance,
        *,
        revealed_at: datetime | None,
        requester_agent_id: str | None,
    ) -> dict[str, Any] | None:
        """One stance as a consumer sees it. Returns None when the row is
        not visible to the requester (sealed + another agent)."""
        visible = core_stances.sealed_stance_visible_to(
            row.visibility,
            _epoch(revealed_at) if revealed_at else None,
            requester_agent_id=requester_agent_id,
            author_id=row.agent_id,
        )
        if not visible:
            return None
        return {
            "stance_id": str(row.id),
            "agent_id": row.agent_id,
            "target": {"kind": row.target_kind, "id": row.target_id},
            "role_context": row.role_context,
            "position": row.position,
            "confidence": float(row.confidence),
            "rationale": row.rationale,
            "evidence_refs": list(row.evidence_refs or []),
            "visibility": row.visibility,
            "created_at": _dt(row.created_at).isoformat(),
        }

    async def list_stances(
        self,
        request: Request,
        *,
        target_kind: str,
        target_id: str,
        room_id: str | None = None,
        requester_agent_id: str | None = None,
    ) -> dict[str, Any]:
        """§13 GET /targets/{kind}/{id}/stances with revision history.

        ``requester_agent_id`` None = operator console (sees everything,
        the only consumer of the full sealed payload); an agent id hides
        every OTHER agent's sealed row (T-SDX-13)."""
        async with session_scope(request.app.state.session_factory) as session:
            q = select(SdxStance).where(
                SdxStance.target_kind == target_kind, SdxStance.target_id == target_id
            )
            if room_id is not None:
                q = q.where(SdxStance.room_id == room_id)
            rows = list((await session.execute(q.order_by(SdxStance.created_at))).scalars().all())
            # Reveal state per ballot, for ballot-linked sealed stances.
            revealed: dict[str, datetime | None] = {}
            for r in rows:
                if (
                    r.visibility == core_stances.STANCE_VISIBILITY_SEALED
                    and r.ballot_id is not None
                    and r.ballot_id not in revealed
                ):
                    sp = (
                        await session.execute(
                            select(SdxBallotSealedPhase).where(
                                SdxBallotSealedPhase.ballot_id == r.ballot_id
                            )
                        )
                    ).scalar_one_or_none()
                    revealed[r.ballot_id] = sp.revealed_at if sp is not None else None
            out: list[dict[str, Any]] = []
            for r in rows:
                revealed_at = revealed.get(r.ballot_id) if r.ballot_id is not None else None
                item = self._stance_out(
                    r, revealed_at=revealed_at, requester_agent_id=requester_agent_id
                )
                if item is None:
                    continue
                item["ballot_id"] = str(r.ballot_id) if r.ballot_id else None
                item["revisions"] = await self._revision_rows(session, r.id)
                out.append(item)
            return {"target": {"kind": target_kind, "id": target_id}, "stances": out}

    @staticmethod
    async def _revision_rows(session: AsyncSession, stance_id: str) -> list[dict[str, Any]]:
        rows = (
            (
                await session.execute(
                    select(SdxStanceRevision)
                    .where(SdxStanceRevision.stance_id == stance_id)
                    .order_by(SdxStanceRevision.created_at)
                )
            )
            .scalars()
            .all()
        )
        return [
            {
                "revision_id": str(v.id),
                "position": v.position,
                "confidence": float(v.confidence),
                "change_basis": v.change_basis,
                "justification_check": dict(v.justification_check or {}),
                "unjustified_shift": bool(v.unjustified_shift),
                "created_at": _dt(v.created_at).isoformat(),
            }
            for v in rows
        ]

    # --- T2.1 declare_stance ----------------------------------------------------

    async def declare_stance(
        self,
        *,
        room_id: str,
        agent_id: str,
        activation_id: str,
        key: str,
        action: Any,
    ) -> dict[str, Any] | DomainError:
        """spec §6.1/§11.1 ``declare_stance`` (one current stance per
        (agent, target, role_context)). During an open sealed phase a
        proposal_version target stores the stance SEALED and linked to the
        ballot (T2.2, ADR-SDX-006)."""
        if not self.enabled():
            return _not_enabled()
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            await _validate_declare_fields(session, room=room, agent_id=agent_id, action=action)
            # spec §6.1: the target must be visible to the agent.
            pv: ProposalVersion | None = None
            if action.target_kind == "proposal_version":
                pv = (
                    await session.execute(
                        select(ProposalVersion).where(ProposalVersion.id == action.target_id)
                    )
                ).scalar_one_or_none()
                if pv is None:
                    raise _validation(f"stance target not found: {action.target_id}")
                proposal = (
                    await session.execute(select(Proposal).where(Proposal.id == pv.proposal_id))
                ).scalar_one_or_none()
                if proposal is None or proposal.room_id != room.id:
                    raise _validation("stance target not in this room")
            elif action.target_kind == "thread":
                t = (
                    await session.execute(select(Thread).where(Thread.id == action.target_id))
                ).scalar_one_or_none()
                if t is None or t.room_id != room.id:
                    raise _validation("stance target not in this room")
            # Sealed-phase link (T2.2): an open ballot on this version with a
            # SEALED phase stores the stance with visibility=sealed.
            ballot_id: str | None = None
            visibility = core_stances.STANCE_VISIBILITY_VISIBLE
            now = datetime.now(UTC)
            if action.target_kind == "proposal_version" and pv is not None:
                proposal_row = (
                    await session.execute(select(Proposal).where(Proposal.id == pv.proposal_id))
                ).scalar_one()
                if proposal_row.active_ballot_id is not None:
                    ballot = (
                        await session.execute(
                            select(Ballot).where(Ballot.id == proposal_row.active_ballot_id)
                        )
                    ).scalar_one_or_none()
                    if (
                        ballot is not None
                        and ballot.state == "open"
                        and ballot.proposal_version == pv.version
                    ):
                        sp = (
                            await session.execute(
                                select(SdxBallotSealedPhase).where(
                                    SdxBallotSealedPhase.ballot_id == ballot.id
                                )
                            )
                        ).scalar_one_or_none()
                        state = core_stances.sealed_phase_state(
                            sealed_opens_at=_epoch(sp.sealed_opens_at) if sp else None,
                            sealed_closes_at=_epoch(sp.sealed_closes_at) if sp else None,
                            revealed_at=_epoch(sp.revealed_at) if sp and sp.revealed_at else None,
                            now=now.timestamp(),
                        )
                        if state == core_stances.SealedPhaseState.SEALED:
                            ballot_id = ballot.id
                            visibility = core_stances.STANCE_VISIBILITY_SEALED
                            # one sealed stance per agent per ballot.
                            dup = (
                                await session.execute(
                                    select(SdxStance.id).where(
                                        SdxStance.ballot_id == ballot.id,
                                        SdxStance.agent_id == agent_id,
                                        SdxStance.visibility == core_stances.STANCE_VISIBILITY_SEALED,
                                    )
                                )
                            ).scalar_one_or_none()
                            if dup is not None:
                                raise _validation(
                                    "a sealed stance already exists for this ballot"
                                )
            confidence = core_stances.normalize_confidence(action.confidence)
            stance = SdxStance(
                room_id=room.id,
                agent_id=agent_id,
                target_kind=action.target_kind,
                target_id=action.target_id,
                role_context=action.role_context,
                position=action.position,
                confidence=confidence,
                rationale=action.rationale,
                evidence_refs=list(action.evidence_refs or []),
                visibility=visibility,
                ballot_id=ballot_id,
            )
            session.add(stance)
            await session.flush()
            revision = SdxStanceRevision(
                stance_id=stance.id,
                room_id=room.id,
                agent_id=agent_id,
                prior_revision_id=None,
                position=action.position,
                confidence=confidence,
                rationale=action.rationale,
                change_basis="declared",
                refs={"evidence_refs": list(action.evidence_refs or [])},
                justification_check={"basis": "declared", "justified": True, "reason": "ok:declared"},
                unjustified_shift=False,
                activation_id=activation_id,
                effect_key=key,
            )
            session.add(revision)
            await session.flush()
            stance.current_revision_id = revision.id
            await session.flush()
            if visibility == core_stances.STANCE_VISIBILITY_SEALED:
                # §11.3: the agent-visible payload is REDACTED.
                holder.update(
                    core_stances.sealed_event_payload(
                        agent_id=agent_id,
                        target_kind=action.target_kind,
                        target_id=action.target_id,
                    )
                )
                holder["stance_id"] = str(stance.id)
                holder["ballot_id"] = ballot_id
            else:
                holder.update(
                    {
                        "stance_id": str(stance.id),
                        "agent_id": agent_id,
                        "target": {"kind": action.target_kind, "id": action.target_id},
                        "role_context": action.role_context,
                        "position": action.position,
                        "confidence": confidence,
                    }
                )
            holder["accepted"] = True

        result = await self._mutations.execute(
            MutationRequest(
                room_id=room_id,
                effect_key=key,
                input={
                    "sdx.stance.declare": {
                        "agent_id": agent_id,
                        "target_kind": action.target_kind,
                        "target_id": action.target_id,
                        "position": action.position,
                        "role_context": action.role_context,
                    }
                },
                actor_type="agent",
                actor_id=agent_id,
                event_type="sdx.stance.declared",
                payload=holder,
                activation_id=activation_id,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    # --- T2.1 revise_stance -----------------------------------------------------

    async def revise_stance(
        self,
        *,
        room_id: str,
        agent_id: str,
        activation_id: str,
        key: str,
        action: Any,
    ) -> dict[str, Any] | DomainError:
        """spec §6.2/§11.1 ``revise_stance`` (owner only; the deterministic
        justification check RUNS and is stored; a failed check is FLAGGED
        (``unjustified_shift=true``), never blocked — ADR-SDX-005)."""
        if not self.enabled():
            return _not_enabled()
        holder: dict[str, Any] = {"accepted": False}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one_or_none()
            if room is None:
                raise _validation(f"room not found: {room_id}")
            if not core_stances.position_ok(action.position):
                raise _validation(f"unknown stance position: {action.position!r}")
            if not core_stances.confidence_ok(action.confidence):
                raise _validation("confidence must be in [0,1] at 0.05 resolution")
            if len(action.rationale) > core_stances.RATIONALE_MAX:
                raise _validation(f"rationale exceeds {core_stances.RATIONALE_MAX} chars")
            if action.change_basis not in core_stances.CHANGE_BASES:
                raise _validation(f"unknown change_basis: {action.change_basis!r}")
            stance = (
                await session.execute(
                    select(SdxStance).where(
                        SdxStance.room_id == room.id,
                        SdxStance.agent_id == agent_id,
                        SdxStance.target_kind == action.target_kind,
                        SdxStance.target_id == action.target_id,
                    )
                )
            ).scalars().first()
            if stance is None:
                raise _denied(
                    ErrorCode.not_found,
                    "no current stance to revise for this (agent, target)",
                    details={},
                )
            if stance.visibility == core_stances.STANCE_VISIBILITY_SEALED:
                raise _validation("sealed stances are final until reveal; revise after reveal")
            confidence = core_stances.normalize_confidence(action.confidence)
            prior = _row_to_core(stance)
            # §6.2 deterministic context: reference creation times (spec
            # §24.1 assumption-2 fallback). new_evidence resolves
            # post/thread/proposal_version/claim_version refs; new_argument
            # resolves the cited POSTS (created after prior + not
            # self-authored).
            refs: dict[str, float] = {}
            argument_created: dict[str, float] = {}
            argument_author: dict[str, str] = {}
            for ref in list(action.evidence_refs or []) + list(action.argument_refs or []):
                kind, _, ref_id = ref.partition(":")
                if kind in _REF_KINDS and ref_id:
                    refs[ref] = await _target_created_at(session, kind, ref_id)
            for post_id in list(action.argument_refs or []):
                kind, _, ref_id = post_id.partition(":")
                pid = ref_id if kind else post_id
                p = (
                    await session.execute(select(Post).where(Post.id == pid))
                ).scalar_one_or_none()
                if p is not None:
                    argument_created[pid] = _epoch(p.created_at)
                    argument_author[pid] = p.author
            rev = core_stances.RevisionInput(
                position=action.position,
                confidence=confidence,
                rationale=action.rationale,
                change_basis=action.change_basis,
                evidence_refs=list(action.evidence_refs or []) + list(action.argument_refs or []),
                ref_first_seen=refs,
                argument_post_created=argument_created,
                argument_post_author=argument_author,
                correction_note=action.correction_note or "",
                prior_created_at=prior.created_at,
            )
            verdict = core_stances.check_justification(prior, rev, agent_id)
            stance.position = action.position
            stance.confidence = confidence
            stance.rationale = action.rationale
            stance.evidence_refs = list(action.evidence_refs or [])
            prior_revision_id = stance.current_revision_id
            revision = SdxStanceRevision(
                stance_id=stance.id,
                room_id=room.id,
                agent_id=agent_id,
                prior_revision_id=prior_revision_id,
                position=action.position,
                confidence=confidence,
                rationale=action.rationale,
                change_basis=action.change_basis,
                refs={
                    "evidence_refs": list(action.evidence_refs or []),
                    "argument_refs": list(action.argument_refs or []),
                    "correction_note": action.correction_note or "",
                },
                justification_check={
                    "justified": verdict.justified,
                    "reason": verdict.reason,
                    "spot_check": verdict.spot_check,
                },
                unjustified_shift=not verdict.justified,
                activation_id=activation_id,
                effect_key=key,
            )
            session.add(revision)
            await session.flush()
            stance.current_revision_id = revision.id
            await session.flush()
            holder.update(
                {
                    "stance_id": str(stance.id),
                    "agent_id": agent_id,
                    "target": {"kind": action.target_kind, "id": action.target_id},
                    "position": action.position,
                    "confidence": confidence,
                    "change_basis": action.change_basis,
                    "justified": verdict.justified,
                    "unjustified_shift": not verdict.justified,
                    "justification_reason": verdict.reason,
                    "spot_check": verdict.spot_check,
                }
            )
            holder["accepted"] = True

        result = await self._mutations.execute(
            MutationRequest(
                room_id=room_id,
                effect_key=key,
                input={
                    "sdx.stance.revise": {
                        "agent_id": agent_id,
                        "target_kind": action.target_kind,
                        "target_id": action.target_id,
                        "position": action.position,
                        "change_basis": action.change_basis,
                    }
                },
                actor_type="agent",
                actor_id=agent_id,
                event_type="sdx.stance.revised",
                payload=holder,
                activation_id=activation_id,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    # --- T2.2 sealed-phase open + reveal -----------------------------------------

    @staticmethod
    async def open_sealed_phase(
        *,
        session: AsyncSession,
        room_id: str,
        ballot_id: str,
        policy: dict[str, Any],
    ) -> SdxBallotSealedPhase:
        """T2.2 (ADR-SDX-006): called from ``open_ballot`` inside the SAME
        mutation transaction when the frozen policy has
        ``sealed_first_stance=true``. Window = ``sealed_window_seconds``
        (default max(1 session, 12h) per spec §15)."""
        policy = policy or {}
        window = timedelta(seconds=int(policy.get("sealed_window_seconds", 43_200)))
        now = datetime.now(UTC)
        phase = SdxBallotSealedPhase(
            ballot_id=ballot_id,
            room_id=room_id,
            sealed_opens_at=now,
            sealed_closes_at=now + window,
            revealed_at=None,
        )
        session.add(phase)
        await session.flush()
        return phase

    @staticmethod
    async def sealed_phase_for(session: AsyncSession, ballot_id: str) -> SdxBallotSealedPhase | None:
        return (
            await session.execute(
                select(SdxBallotSealedPhase).where(SdxBallotSealedPhase.ballot_id == ballot_id)
            )
        ).scalar_one_or_none()

    @staticmethod
    def voting_open(sealed: SdxBallotSealedPhase | None, *, now: datetime) -> bool:
        """§6.3: OPEN_VOTING starts when the sealed window closes (the
        reveal is due). No sealed phase -> voting open (SRC-1.0 unchanged)."""
        if sealed is None:
            return True
        state = core_stances.sealed_phase_state(
            sealed_opens_at=_epoch(sealed.sealed_opens_at),
            sealed_closes_at=_epoch(sealed.sealed_closes_at),
            revealed_at=_epoch(sealed.revealed_at) if sealed.revealed_at else None,
            now=now.timestamp(),
        )
        return state != core_stances.SealedPhaseState.SEALED

    async def reveal_sealed_stances(
        self, *, room_id: str, ballot_id: str, key: str = ""
    ) -> dict[str, Any] | DomainError:
        """T2.2 / T-SDX-14: the SINGLE idempotent reveal mutation. Flips
        every sealed stance of the ballot to visible, sets ``revealed_at``,
        emits exactly one ``sdx.ballot.stances_revealed``. Crash mid-way ->
        replay completes it once (default effect key
        ``sdx.ballot.reveal:{ballot}``)."""
        if not self.enabled():
            return _not_enabled()
        holder: dict[str, Any] = {"accepted": False}
        effect_key = key or f"sdx.ballot.reveal:{ballot_id}"

        async def apply(session: AsyncSession) -> None:
            sp = (
                await session.execute(
                    select(SdxBallotSealedPhase)
                    .where(SdxBallotSealedPhase.ballot_id == ballot_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if sp is None:
                raise _validation(f"ballot has no sealed phase: {ballot_id}")
            if sp.revealed_at is not None:
                raise _validation("sealed phase already revealed")
            now = datetime.now(UTC)
            if _epoch(sp.sealed_closes_at) > now.timestamp():
                raise _validation(
                    "sealed window is still open; the reveal is due at sealed_closes_at"
                )
            stances = list(
                (
                    await session.execute(
                        select(SdxStance).where(
                            SdxStance.ballot_id == ballot_id,
                            SdxStance.visibility == core_stances.STANCE_VISIBILITY_SEALED,
                        )
                    )
                )
                .scalars()
                .all()
            )
            revealed_ids: list[str] = []
            for s in stances:
                s.visibility = core_stances.STANCE_VISIBILITY_VISIBLE
                revealed_ids.append(str(s.id))
            sp.revealed_at = now
            await session.flush()
            holder.update(
                {
                    "ballot_id": ballot_id,
                    "revealed_at": now.isoformat(),
                    "revealed_count": len(revealed_ids),
                    "stance_ids": revealed_ids,
                }
            )
            holder["accepted"] = True

        result = await self._mutations.execute(
            MutationRequest(
                room_id=room_id,
                effect_key=effect_key,
                input={"sdx.ballot.reveal": {"ballot_id": ballot_id}},
                actor_type="system",
                actor_id="sdx-sealed-reveal",
                event_type="ballot.stances_revealed",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return holder

    async def seal_status(self, request: Request, *, ballot_id: str) -> dict[str, Any]:
        """§13 (operator console): the sealed-phase window + counts."""
        async with session_scope(request.app.state.session_factory) as session:
            sp = (
                await session.execute(
                    select(SdxBallotSealedPhase).where(SdxBallotSealedPhase.ballot_id == ballot_id)
                )
            ).scalar_one_or_none()
            if sp is None:
                raise _validation(f"ballot has no sealed phase: {ballot_id}")
            sealed = (
                await session.execute(
                    select(func.count())
                    .select_from(SdxStance)
                    .where(
                        SdxStance.ballot_id == ballot_id,
                        SdxStance.visibility == core_stances.STANCE_VISIBILITY_SEALED,
                    )
                )
            ).scalar_one()
            return {
                "ballot_id": ballot_id,
                "sealed_opens_at": _dt(sp.sealed_opens_at).isoformat(),
                "sealed_closes_at": _dt(sp.sealed_closes_at).isoformat(),
                "revealed_at": _dt(sp.revealed_at).isoformat() if sp.revealed_at else None,
                "sealed_stance_count": int(sealed),
            }


# ---------------------------------------------------------------------------
# T2.3 lineage guard read (ADR-SDX-003): distinct families among the
# non-abstaining voters of a ballot. Called from close_ballot under the
# ballot lock.
# ---------------------------------------------------------------------------


async def distinct_families_voting(
    session: AsyncSession, *, ballot_id: str, vote_agent_ids: list[str]
) -> int:
    """Distinct ``sdx_model_lineages.family`` among the decisive voters.

    Voters WITHOUT a declared lineage count as their own family — a
    missing declaration must not INFLATE apparent diversity, but it must
    not silently collapse to zero either (the guard is a FLOOR on
    diversity, ADR-SDX-003)."""
    if not vote_agent_ids:
        return 0
    rows = (
        (await session.execute(select(Agent).where(Agent.id.in_(vote_agent_ids)))).scalars().all()
    )
    pvids = [a.current_profile_version for a in rows if a.current_profile_version is not None]
    version_to_family: dict[str, str] = {}
    if pvids:
        lin = (
            (
                await session.execute(
                    select(SdxModelLineage).where(SdxModelLineage.profile_version_id.in_(pvids))
                )
            )
            .scalars()
            .all()
        )
        version_to_family = {str(ln.profile_version_id): ln.family for ln in lin}
    families: set[str] = set()
    for a in rows:
        pvid = a.current_profile_version
        fam = version_to_family.get(str(pvid)) if pvid is not None else None
        if fam is None:
            fam = f"__undeclared:{a.id}"
        families.add(fam)
    return len(families)
