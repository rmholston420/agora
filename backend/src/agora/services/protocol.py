"""T3.7 — Protocol coordinator (spec §14.3, §14.5, §14.6, §18.1, §7.2).

Applies the pure transition table (:mod:`agora.protocol.transitions`)
through the transactional mutation service. Each phase transition is ONE
logical effect with the §7.2 stable key::

    run:<run_id>:phase:<new_generation>:transition

so it is idempotent under replay (T-IDEM-1/2). In one transaction
(§14.5): lock run/room, evaluate the step-produced snapshot (reason),
increment ``run.phase_generation``, fence unfinished prior-phase effects
(queued activations of the old generation are cancelled; running ones are
fenced at commit by the generation gate in
``MutationService._validate_defaults`` — T-PHASE-1), emit the transition
event, create the new generation's ``PhaseAssignment`` rows +
``phase_entry`` wakes. A cap-driven exit leaves assignments open — the
incomplete work the gap report names (§14.5/§18.1).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import DomainError, ErrorCode, not_found
from agora.db.models import (
    Activation,
    ActivationState,
    Assessment,
    Claim,
    ClaimVersion,
    Event,
    EvidenceLink,
    Objection,
    Passage,
    PhaseAssignment,
    Post,
    PostKind,
    ProtocolRole,
    Room,
    RoomStatus,
    Run,
    RunClosure,
    RunMember,
    RunState,
    SourceAccessGrant,
    SourceVersion,
    Visibility,
    WakeItem,
    WakeState,
)
from agora.protocol import transitions as T
from agora.protocol.transitions import (
    MAX_CROSS_EXAM_ROUNDS,
    FindingRef,
    GapReportInput,
    RoundSnapshot,
    TransitionReason,
    build_gap_report,
    classify_round,
    entry_wake_roles,
    framing_roles,
    next_phase,
)
from agora.services.budgets import active_wall, sync_pause_state
from agora.services.mutations import MutationRequest, MutationResult, MutationService

COORDINATOR_ACTOR = "protocol-coordinator"


def _uid() -> str:
    """A fresh id (the models' id columns are plain VARCHAR-uuid strings)."""
    return str(uuid.uuid4())


#: §14.3/§14.5 default per-phase caps in ACTIVATIONS per unit
#: (unit: investigator / reviewer+claim / owner+round / run for framing &
#: synthesis). ``run.phase_caps`` (frozen at run start) dominates.
DEFAULT_PHASE_CAPS: dict[str, int] = {
    "framing": 2,
    "independent": 3,
    "cross_exam": 2,
    "followup": 2,
    "synthesis": 2,
}

#: Phase -> phase_caps key (§14.3 naming).
_CAP_KEY: dict[str, str] = {
    T.FRAMING: "framing",
    T.INDEPENDENT: "independent",
    T.PUBLISH: "publish",
    T.CROSS_EXAM: "cross_exam",
    T.FOLLOWUP: "followup",
    T.SYNTHESIS: "synthesis",
}


def _validation(message: str, details: dict[str, Any] | None = None) -> DomainError:
    return DomainError(ErrorCode.validation_error, message, details=details)


@dataclass
class TransitionResult:
    run_id: str
    from_phase: str
    to_phase: str
    reason: str
    phase_generation: int
    assignments: int
    wakes: int


class ProtocolCoordinator:
    """Applies phase transitions + terminal closure (T3.7)."""

    def __init__(self, session_factory: Any) -> None:
        self._session_factory = session_factory
        self._svc = MutationService(session_factory)

    # --- helpers -----------------------------------------------------------

    @staticmethod
    def transition_effect_key(run_id: str, new_generation: int) -> str:
        """§7.2 stable key: one effect per (run, resulting generation)."""
        return f"run:{run_id}:phase:{new_generation}:transition"

    async def _run_effect(self, req: MutationRequest) -> MutationResult | DomainError:
        """Run one effect, normalizing the two failure surfaces to a RETURNED
        ``DomainError`` (matching this coordinator's ``... | DomainError``
        contract): the receipt-conflict path is already returned by
        ``execute``; a ``DomainError`` raised inside ``apply`` (not_found /
        validation) is propagated by ``execute`` and captured here."""
        try:
            return await self._svc.execute(req)
        except DomainError as exc:
            return exc

    @staticmethod
    def _caps(run: Run) -> dict[str, int]:
        snap = run.config_snapshot or {}
        return {**DEFAULT_PHASE_CAPS, **(snap.get("phase_caps") or {})}

    @staticmethod
    async def _members(session: AsyncSession, run_id: str) -> list[RunMember]:
        return list((await session.execute(select(RunMember).where(RunMember.run_id == run_id))).scalars())

    @staticmethod
    def _entry_roles(run: Run, target: str) -> frozenset[ProtocolRole]:
        if target == T.FRAMING:
            return framing_roles((run.config_snapshot or {}).get("mode", "research"))
        return entry_wake_roles(target)

    # --- run-start dispatch (§14.3 FRAMING entry) --------------------------

    async def dispatch_run_start(self, *, room_id: str, run_id: str) -> dict[str, Any] | DomainError:
        """Seed FRAMING (generation 1) at run start. The run row already
        carries phase=FRAMING (run-start, T2.x); this idempotent effect
        creates the FRAMING assignment + ``phase_entry`` wake for the
        framing actor (chair in debate; research framing is the operator's
        -> no agent wake) WITHOUT bumping the generation."""
        payload: dict[str, Any] = {"run_id": run_id, "phase": T.FRAMING, "framing_wakes": 0}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            run = (
                await session.execute(select(Run).where(Run.id == run_id).where(Run.room_id == room.id))
            ).scalar_one_or_none()
            if run is None:
                raise not_found("run")
            if run.phase != T.FRAMING:
                raise _validation(f"run is not in FRAMING (phase={run.phase})")
            mode = (run.config_snapshot or {}).get("mode", "research")
            roles = framing_roles(mode)
            n = 0
            for m in await self._members(session, run_id):
                if m.frozen_role not in roles:
                    continue
                existing = (
                    await session.execute(
                        select(PhaseAssignment).where(
                            PhaseAssignment.run_id == run_id,
                            PhaseAssignment.agent_id == m.agent_id,
                            PhaseAssignment.phase == T.FRAMING,
                            PhaseAssignment.phase_generation == run.phase_generation,
                        )
                    )
                ).scalar_one_or_none()
                if existing is None:
                    session.add(
                        PhaseAssignment(
                            run_id=run_id,
                            room_id=room_id,
                            agent_id=m.agent_id,
                            phase=T.FRAMING,
                            phase_generation=run.phase_generation,
                            role=m.frozen_role,
                            cap=self._caps(run).get("framing", 2),
                        )
                    )
                session.add(
                    WakeItem(
                        room_id=room_id,
                        run_id=run_id,
                        agent_id=m.agent_id,
                        reason="phase_entry",
                        ref_assignment=f"phase:{run_id}:1:{m.agent_id}",
                        priority=0,
                    )
                )
                n += 1
            payload["framing_wakes"] = n

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"run:{run_id}:phase:1:seed",
                input={"seed": "framing"},
                actor_type="system",
                actor_id=COORDINATOR_ACTOR,
                event_type="phase.seeded",
                payload=payload,
                apply=apply,
                run_id=run_id,
            )
        )
        if isinstance(result, DomainError):
            return result
        return {"run_id": run_id, "phase": T.FRAMING, **(result.result or {})}

    # --- transitions --------------------------------------------------------

    async def transition(
        self,
        *,
        room_id: str,
        run_id: str,
        reason: TransitionReason | None = None,
        snapshot: dict[str, Any] | None = None,
        fence_wakes: bool = False,
    ) -> TransitionResult | DomainError:
        """Evaluate ``reason`` against the run's current phase and apply the
        §14.5 transition atomically (fence + generation bump + assignments +
        entry wakes). When ``reason`` is omitted, a FOLLOWUP run is
        classified from ``snapshot`` via §14.6 (``classify_round``).
        Idempotent by §7.2 key: a replay returns the original result.

        ``fence_wakes=True`` (§11.6 / T-BUD-3): the transition was forced by
        budget exhaustion with research wakes still PENDING — the scheduler
        would otherwise dispatch them as new-phase work — so they are dropped
        atomically with the transition (claimed wakes are already bound to
        the fenced queued activations)."""
        # Pre-read (advisory): resolve the target + payload before the tx.
        async with self._session_factory() as session:
            run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
            if run is None:
                return not_found("run")
            current = run.phase
            gen = run.phase_generation
            members = await self._members(session, run_id)

        if reason is None:
            if current != T.FOLLOWUP:
                return _validation("snapshot-classified reason requires a FOLLOWUP run")
            snap = self._round_snapshot(snapshot)
            reason = classify_round(snap)
        try:
            target = next_phase(current, reason)
        except T.TransitionError as exc:
            return _validation(str(exc))

        target_roles = self._entry_roles(run, target)
        n_entry = sum(1 for m in members if m.frozen_role in target_roles)
        payload: dict[str, Any] = {
            "run_id": run_id,
            "from_phase": current,
            "to_phase": target,
            "reason": reason.value,
            "phase_generation": gen + 1,
            "assignments": n_entry,
            "wakes": n_entry,
        }

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            run = (
                await session.execute(select(Run).where(Run.id == run_id).where(Run.room_id == room.id))
            ).scalar_one_or_none()
            if run is None:
                raise not_found("run")
            if run.state not in (RunState.active, RunState.awaiting_operator):
                raise _validation(f"run is not active (state={run.state.value})")
            if room.status not in (RoomStatus.running, RoomStatus.stepping):
                raise _validation(
                    f"transition requires a running/stepping room (room is {room.status.value})"
                )
            if run.phase != current or run.phase_generation != gen:
                # Pre-read raced a concurrent transition: the §7.2 key for
                # THIS generation was not the one committed, so treat as a
                # conflict (replay with the current generation).
                raise _validation(
                    "run phase/generation changed concurrently",
                    details={"phase": run.phase, "generation": run.phase_generation},
                )
            # §14.5: increment the generation, then fence the old one.
            run.phase_generation = gen + 1
            run.phase = target
            if current == T.FOLLOWUP and target == T.CROSS_EXAM:
                run.round += 1
            # §14.5 fence: queued prior-phase activations are cancelled
            # (they must never dispatch). A RUNNING prior-phase activation is
            # fenced at COMMIT: its research writes hit the generation gate
            # in MutationService._validate_defaults -> phase_mismatch
            # (T-PHASE-1). Accounting/diagnostics finalization stays allowed.
            await session.execute(
                update(Activation)
                .where(
                    Activation.run_id == run_id,
                    Activation.phase_generation == gen,
                    Activation.state == ActivationState.queued,
                )
                .values(state=ActivationState.cancelled)
            )
            if fence_wakes:
                # §11.6 / T-BUD-3: budget exhaustion forced this transition
                # with research wakes still pending — drop them so the
                # scheduler cannot dispatch them against the new phase.
                await session.execute(
                    update(WakeItem)
                    .where(
                        WakeItem.run_id == run_id,
                        WakeItem.state == WakeState.pending,
                    )
                    .values(state=WakeState.dropped)
                )
            if target in (T.DONE, T.AWAITING_OPERATOR):
                # §11.6 (ADR-0049): close any open pause span and record the
                # pause-aware active wall time before the run leaves the active
                # set — mirrors apply_stop (operator stop). Without this the
                # natural-completion path (synthesis complete/fallback) persists
                # wall_elapsed_seconds=0 even though the run took real time;
                # started_at/ended_at stay the authoritative fallback either way.
                await sync_pause_state(session, room, paused=False)
                if run.started_at is not None:
                    run.wall_elapsed_seconds = active_wall(run)
                run.state = RunState.completed if target == T.DONE else RunState.awaiting_operator
                # §18.3 (T6.4): the stop reason is the transition's OWN
                # reason (``synthesis_complete`` -> DONE, ``synthesis_fallback``
                # -> AWAITING_OPERATOR) — a failed/exhausted synthesis is
                # labeled with its fallback reason, never a success label.
                run.stop_reason = reason.value
                run.ended_at = datetime.now(UTC)
                # A DONE room is completed; an AWAITING_OPERATOR room returns
                # to idle so the operator can inspect the partial closure and
                # decide (resume / stop / start a fresh run) — §18.3.
                room.status = RoomStatus.completed if target == T.DONE else RoomStatus.idle
                room.active_run_id = None
            else:
                caps = self._caps(run)
                cap = caps.get(_CAP_KEY.get(target, ""), 1)
                # §14.6 version binding: review assignments (CROSS_EXAM /
                # FOLLOWUP) bind the round's claim-version baseline so stale
                # reviews cannot satisfy new-version obligations. The baseline
                # is the run's claim versions AT transition time (run.round is
                # already bumped above for a justified repeat).
                ref_scope: str | None = None
                if target in (T.CROSS_EXAM, T.FOLLOWUP):
                    claim_versions: dict[str, str] = {}
                    for claim_id, current_version in (
                        await session.execute(
                            select(Claim.id, Claim.current_version).where(Claim.run_id == run_id)
                        )
                    ).all():
                        claim_versions[claim_id] = current_version
                    ref_scope = json.dumps(
                        {"round": run.round, "claim_versions": claim_versions}, sort_keys=True
                    )
                for m in await self._members(session, run_id):
                    if m.frozen_role not in target_roles:
                        continue
                    existing = (
                        await session.execute(
                            select(PhaseAssignment).where(
                                PhaseAssignment.run_id == run_id,
                                PhaseAssignment.agent_id == m.agent_id,
                                PhaseAssignment.phase == target,
                                PhaseAssignment.phase_generation == gen + 1,
                            )
                        )
                    ).scalar_one_or_none()
                    if existing is None:
                        session.add(
                            PhaseAssignment(
                                run_id=run_id,
                                room_id=room_id,
                                agent_id=m.agent_id,
                                phase=target,
                                phase_generation=gen + 1,
                                role=m.frozen_role,
                                cap=cap,
                                ref_scope=ref_scope,
                            )
                        )
                    session.add(
                        WakeItem(
                            room_id=room_id,
                            run_id=run_id,
                            agent_id=m.agent_id,
                            reason="phase_entry",
                            ref_assignment=f"phase:{run_id}:{gen + 1}:{m.agent_id}",
                            priority=0,
                        )
                    )
            # §14.5 publication: leaving INDEPENDENT makes the independent
            # drafts (private posts + claim versions) and their cited
            # discoveries peer-visible, atomically with the transition.
            # Fires for EVERY exit out of INDEPENDENT — including
            # graceful_stop / research_exhaustion, which skip PUBLISH — so
            # the synthesizer and cross-exam always see the findings.
            if current == T.INDEPENDENT:
                await self._publish(session, room, run)

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=self.transition_effect_key(run_id, gen + 1),
                input={"reason": reason.value, "snapshot": snapshot or {}},
                actor_type="system",
                actor_id=COORDINATOR_ACTOR,
                event_type="phase.transitioned",
                payload=payload,
                apply=apply,
                run_id=run_id,
            )
        )
        if isinstance(result, DomainError):
            return result
        return TransitionResult(
            run_id=run_id,
            from_phase=str((result.result or {}).get("from_phase", current)),
            to_phase=str((result.result or {}).get("to_phase", target)),
            reason=str((result.result or {}).get("reason", reason.value)),
            phase_generation=int((result.result or {}).get("phase_generation", gen + 1)),
            assignments=int((result.result or {}).get("assignments", 0)),
            wakes=int((result.result or {}).get("wakes", 0)),
        )

    # --- §14.5 publication ---------------------------------------------------

    async def _publish(self, session: AsyncSession, room: Room, run: Run) -> None:
        """§14.5/§6.6: make independent work peer-visible, atomically with the
        transition that leaves INDEPENDENT. Three effects in the caller's
        transaction:

        * private posts of THIS run -> room-visible (each emits
          ``post.published``);
        * private claim versions of THIS run -> room-visible;
        * source versions cited by those claim versions that an AGENT
          discovered (owner-scoped grant only) gain a run-scoped peer grant
          (each new grant emits ``source.access_granted``).

        Idempotent by construction: the whole transition is one §7.2 effect
        keyed on the new generation, so a replay returns the committed
        receipt and never re-runs this method. The flip itself is also a
        no-op the second time (rows are already room-visible), and the grant
        insert is deduped by ``originating_effect``. Operator inspection of
        drafts is unaffected — operators already see everything (§6.6)."""
        run_id = run.id
        room_id = room.id
        # 1. Private posts -> room-visible, one post.published event each.
        posts = (
            (
                await session.execute(
                    select(Post).where(
                        Post.run_id == run_id,
                        Post.visibility == Visibility.private,
                    )
                )
            )
            .scalars()
            .all()
        )
        for post in posts:
            post.visibility = Visibility.room
            room.last_seq += 1
            session.add(
                Event(
                    room_id=room_id,
                    room_seq=room.last_seq,
                    run_id=run_id,
                    actor_type="system",
                    actor_id=COORDINATOR_ACTOR,
                    event_type="post.published",
                    schema_version=1,
                    payload={"post_id": post.id, "room_seq": room.last_seq},
                )
            )
        # 2. Private claim versions -> room-visible.
        versions = (
            (
                await session.execute(
                    select(ClaimVersion).where(
                        ClaimVersion.claim_id.in_(select(Claim.id).where(Claim.run_id == run_id)),
                        ClaimVersion.visibility == Visibility.private,
                    )
                )
            )
            .scalars()
            .all()
        )
        for version in versions:
            version.visibility = Visibility.room
        # 3. Cited agent-discovered versions gain a run-scoped peer grant.
        if versions:
            links = (
                (
                    await session.execute(
                        select(EvidenceLink.passage_id).where(
                            EvidenceLink.claim_id.in_(select(Claim.id).where(Claim.run_id == run_id)),
                            EvidenceLink.claim_version.in_([v.version for v in versions]),
                        )
                    )
                )
                .scalars()
                .all()
            )
            if links:
                rows = (
                    await session.execute(
                        select(Passage.source_version_id, SourceVersion.fetching_activation_id)
                        .select_from(Passage)
                        .join(SourceVersion, SourceVersion.id == Passage.source_version_id)
                        .where(Passage.id.in_(links))
                    )
                ).all()
                for sv_id, fetched_by_activation in sorted(set(rows)):
                    if fetched_by_activation is None:
                        continue  # not an agent discovery — no owner grant to widen
                    already = (
                        await session.execute(
                            select(SourceAccessGrant.id).where(
                                SourceAccessGrant.source_version_id == sv_id,
                                SourceAccessGrant.room_id == room_id,
                                SourceAccessGrant.scope == "run",
                                SourceAccessGrant.run_id == run_id,
                                SourceAccessGrant.originating_effect == "publication",
                            )
                        )
                    ).scalar_one_or_none()
                    if already is not None:
                        continue
                    grant = SourceAccessGrant(
                        id=_uid(),
                        source_version_id=sv_id,
                        room_id=room_id,
                        run_id=run_id,
                        scope="run",
                        owner_agent_id=None,
                        granted_by=COORDINATOR_ACTOR,
                        originating_effect="publication",
                    )
                    session.add(grant)
                    await session.flush()
                    room.last_seq += 1
                    session.add(
                        Event(
                            room_id=room_id,
                            room_seq=room.last_seq,
                            run_id=run_id,
                            actor_type="system",
                            actor_id=COORDINATOR_ACTOR,
                            event_type="source.access_granted",
                            schema_version=1,
                            payload={
                                "grant_id": grant.id,
                                "source_version_id": sv_id,
                                "scope": "run",
                                "owner_agent_id": None,
                            },
                        )
                    )
        if posts or versions:
            await session.execute(
                text("SELECT pg_notify(:channel, :message)"),
                {
                    "channel": "agora.room",
                    "message": json.dumps(
                        {"room_id": room_id, "room_seq": room.last_seq},
                        separators=(",", ":"),
                    ),
                },
            )

    # --- closure + gap report (§18.1) ---------------------------------------

    async def persist_closure(
        self, *, room_id: str, run_id: str, report_input: GapReportInput
    ) -> dict[str, Any] | DomainError:
        """Persist the structured closure snapshot (§18.1) exactly once for a
        terminal run. The report is built purely from authoritative state
        (no false "supported" claims — see :func:`build_gap_report`)."""
        stored: dict[str, Any] = {}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            run = (
                await session.execute(select(Run).where(Run.id == run_id).where(Run.room_id == room.id))
            ).scalar_one_or_none()
            if run is None:
                raise not_found("run")
            existing = (
                await session.execute(select(RunClosure).where(RunClosure.run_id == run_id))
            ).scalar_one_or_none()
            if existing is None:
                rep = build_gap_report(report_input)
                stored["report"] = rep
                session.add(
                    RunClosure(
                        run_id=run_id,
                        room_id=room_id,
                        phase=run.phase,
                        stop_reason=run.stop_reason,
                        report=rep,
                        partial=report_input.partial,
                    )
                )

        result = await self._svc.execute(
            MutationRequest(
                room_id=room_id,
                effect_key=f"run:{run_id}:closure",
                input={"stop_reason": report_input.stop_reason or ""},
                actor_type="system",
                actor_id=COORDINATOR_ACTOR,
                event_type="run.closure",
                payload={"run_id": run_id, "partial": report_input.partial},
                apply=apply,
                run_id=run_id,
            )
        )
        if isinstance(result, DomainError):
            return result
        return stored.get("report") or {}

    async def gap_report_input(self, *, room_id: str, run_id: str) -> GapReportInput | DomainError:
        """Build the :class:`GapReportInput` from authoritative state (§18.1):
        question from the frame, findings from the claim ledger with their
        evidence/objection status, open questions from posts, missing
        reviews from unfulfilled review assignments. Support is STRUCTURAL:
        a finding is supported only with a claim + evidence; anything else
        lands in the gaps — never in "Supported findings"."""
        async with self._session_factory() as session:
            room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
            run = (
                await session.execute(select(Run).where(Run.id == run_id).where(Run.room_id == room_id))
            ).scalar_one_or_none()
            if room is None or run is None:
                return not_found("run")
            # The operator frame is the ROOM's question, authored before the
            # run exists (framing requires an idle room — §16.2), so its
            # Post.run_id is NULL by construction. Scoping by run_id would
            # never match and silently fall back to the room title.
            question = (
                (
                    await session.execute(
                        select(Post)
                        .where(
                            Post.room_id == room_id,
                            Post.kind == PostKind.framing,
                        )
                        .order_by(Post.created_at)
                    )
                )
                .scalars()
                .first()
            )
            question_text = question.body if question is not None else room.title

            findings: list[FindingRef] = []
            claims = (await session.execute(select(Claim).where(Claim.run_id == run_id))).scalars().all()
            for claim in claims:
                if claim.withdrawn:
                    continue
                cv = (
                    await session.execute(
                        select(ClaimVersion).where(
                            ClaimVersion.claim_id == claim.id,
                            ClaimVersion.version == claim.current_version,
                        )
                    )
                ).scalar_one_or_none()
                if cv is None:
                    continue
                links = (
                    (
                        await session.execute(
                            select(EvidenceLink).where(
                                EvidenceLink.claim_id == claim.id,
                                EvidenceLink.claim_version == claim.current_version,
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                objections = (
                    (await session.execute(select(Objection).where(Objection.target_claim_id == claim.id)))
                    .scalars()
                    .all()
                )
                material = any(o.disposition in ("open", "accepted") for o in objections)
                findings.append(
                    FindingRef(
                        text=cv.statement,
                        claim_id=claim.id,
                        claim_version=claim.current_version,
                        has_evidence=len(links) > 0,
                        has_material_objection=material,
                    )
                )

            open_qs = [
                p.body
                for p in (
                    (
                        await session.execute(
                            select(Post).where(
                                Post.room_id == room_id,
                                Post.run_id == run_id,
                                Post.kind == PostKind.question,
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
            ]

            phases_completed = (
                (
                    await session.execute(
                        select(Event)
                        .where(
                            Event.room_id == room_id,
                            Event.run_id == run_id,
                            Event.event_type == "phase.transitioned",
                        )
                        .order_by(Event.room_seq)
                    )
                )
                .scalars()
                .all()
            )
            phases_completed = [str(e.payload.get("to_phase")) for e in phases_completed]

            missing_reviews: list[str] = []
            members = {m.agent_id: m for m in await self._members(session, run_id)}
            assignments = (
                (
                    await session.execute(
                        select(PhaseAssignment).where(
                            PhaseAssignment.run_id == run_id,
                            PhaseAssignment.phase.in_([T.CROSS_EXAM, T.FOLLOWUP]),
                        )
                    )
                )
                .scalars()
                .all()
            )
            for a in assignments:
                if a.state == "open" and a.activations == 0 and a.phase_generation == run.phase_generation:
                    role = members.get(a.agent_id)
                    missing_reviews.append(
                        f"{role.frozen_role.value if role else a.role.value} review unfulfilled "
                        f"({a.phase} gen {a.phase_generation})"
                    )

            partial = run.state in (RunState.completed, RunState.awaiting_operator) and (
                run.stop_reason != "synthesis_complete" or run.phase == T.AWAITING_OPERATOR
            )
            return GapReportInput(
                question=question_text,
                findings=findings,
                open_questions=open_qs,
                phases_completed=phases_completed,
                missing_reviews=missing_reviews,
                stop_reason=run.stop_reason,
                partial=partial or run.phase not in (T.DONE,),
            )

    @staticmethod
    def _round_snapshot(snapshot: dict[str, Any] | None) -> RoundSnapshot:
        s = snapshot or {}
        return RoundSnapshot(
            round_number=int(s.get("round_number", 1)),
            qualifying_evidence_added=bool(s.get("qualifying_evidence_added", False)),
            new_claim_version=bool(s.get("new_claim_version", False)),
            materially_changed_assessment=bool(s.get("materially_changed_assessment", False)),
            rounds_remaining=bool(s.get("rounds_remaining", True)),
            cap_reached=bool(s.get("cap_reached", False)),
        )

    # --- §14.6 production follow-up round classification -----------------------

    async def classify_round_for(self, room_id: str, run_id: str) -> TransitionResult | DomainError:
        """§14.6 (production): classify a FOLLOWUP run's exit from AUTHORITATIVE
        state and apply the transition. The measured round is everything since
        the entry into the most recent CROSS_EXAM round (the completed round):
        a round qualifies ONLY if it added qualifying (quote-verified) evidence,
        a claim version, or a new assessment — notes, comments, and agreement
        do not. The §14.6 round cap dominates. Requires a FOLLOWUP run (anything
        else is a validation error, not a transition)."""
        async with self._session_factory() as session:
            run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
            if run is None:
                return not_found("run")
            if run.phase != T.FOLLOWUP:
                return _validation(
                    "round classification requires a FOLLOWUP run",
                    details={"phase": run.phase},
                )
            # Anchor: the entry event of the completed round (the most recent
            # transition INTO cross-examination), ordered by room sequence.
            anchor_row = (
                await session.execute(
                    select(Event.created_at)
                    .where(
                        Event.room_id == room_id,
                        Event.run_id == run_id,
                        Event.event_type == "phase.transitioned",
                        Event.payload["to_phase"].astext == T.CROSS_EXAM,
                    )
                    .order_by(Event.room_seq.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            anchor = anchor_row or datetime.fromtimestamp(0, UTC)
            claim_ids = [
                r[0] for r in (await session.execute(select(Claim.id).where(Claim.run_id == run_id))).all()
            ]
            qualifying_evidence = 0
            if claim_ids:
                qualifying_evidence = (
                    await session.execute(
                        select(func.count())
                        .select_from(EvidenceLink)
                        .where(
                            EvidenceLink.claim_id.in_(claim_ids),
                            EvidenceLink.created_at > anchor,
                            EvidenceLink.verification["verified"].astext == "true",
                        )
                    )
                ).scalar_one()
            new_claim_version = (
                await session.execute(
                    select(func.count())
                    .select_from(ClaimVersion)
                    .where(
                        ClaimVersion.claim_id.in_(claim_ids)
                        if claim_ids
                        else ClaimVersion.claim_id.is_(None),
                        ClaimVersion.created_at > anchor,
                    )
                )
            ).scalar_one()
            new_assessment = (
                await session.execute(
                    select(func.count())
                    .select_from(Assessment)
                    .where(
                        Assessment.target_id.in_(claim_ids) if claim_ids else Assessment.target_id.is_(None),
                        Assessment.created_at > anchor,
                    )
                )
            ).scalar_one()
            snapshot = {
                "round_number": run.round + 1,
                "cap_reached": run.round + 1 >= MAX_CROSS_EXAM_ROUNDS,
                "rounds_remaining": run.round + 1 < MAX_CROSS_EXAM_ROUNDS,
                "qualifying_evidence_added": qualifying_evidence > 0,
                "new_claim_version": new_claim_version > 0,
                "materially_changed_assessment": new_assessment > 0,
            }
        reason = classify_round(self._round_snapshot(snapshot))
        return await self.transition(room_id=room_id, run_id=run_id, reason=reason, snapshot=snapshot)
