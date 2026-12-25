"""Action controller (spec §8.3/§8.4, T3.4).

Owns the non-tool half of the activation decision loop (§9.1 "commit
non-tool actions sequentially"):

 1. ``policy.decide_batch`` — structural parse first (T-ACT-1: an invalid
    batch has NO research effects), then one pure (role, phase) decision
    per action (§8.4 role/phase gate).
 2. Per accepted action: server-side reference checks (§8.4 "reference
    visibility", "expected versions", "resource availability") — stale
    versions get a machine-readable conflict; unknown OR unauthorized IDs
    are indistinguishable ``not_found`` (no existence leak, §8.4).
 3. Each action is committed as its OWN logical effect (stable effect
    key ``act:<activation>:decision:<n>:action:<m>``) through the
    mutation service — a later rejection does NOT roll back earlier
    accepted actions (T3.4 acceptance: "later rejection preserves
    earlier effects").
 4. Every action (accepted or rejected) leaves an ``action_outcomes``
    row + an ``action.accepted`` / ``action.rejected`` catalog event.
    Rejection machine reasons are the fixed policy strings — never IDs
    or record contents (§8.4).

Generic ``publish_post`` cannot create ``operator_note``/``framing``/
``synthesis`` records (§8.4): the post kind is structurally restricted
to agent kinds by the action schema, and those kinds are created only by
the dedicated paths (operator frame command, ``submit_synthesis``).

Tool requests are authorized here but executed by the tool layer (T5);
in P3 an authorized tool request is accepted and reported for the
workflow (T3.5) to dispatch.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.actions import (
    Action,
    Assess,
    ChallengeClaim,
    ConsequentialAction,
    ProposeClaim,
    ProposeExperiment,
    PublishPost,
    RequestObjectionResolution,
    ReviseClaim,
    SubmitFrame,
    SubmitSynthesis,
    ToolRequest,
    WithdrawClaim,
    WriteNote,
    Yield,
)
from agora.core.consequential import (
    CONSEQUENTIAL_DISPATCH_KIND,
    ApprovalFacts,
    args_fingerprint,
    consumption_decision,
)
from agora.core.errors import (
    DomainError,
    ErrorCode,
    not_found,
    ownership_denied,
    validation_error,
    version_conflict,
)
from agora.core.ids import new_id
from agora.core.policy import BatchVerdict, Phase, Role, check_action, parse_batch
from agora.core.synthesis import (
    _MATERIAL_OBJECTION_DISPOSITIONS,
    ClaimFact,
    validate_synthesis,
)
from agora.db.models import (
    ActionOutcome,
    AgentNote,
    Assessment,
    Claim,
    ClaimStatus,
    ClaimVersion,
    Confidence,
    ConsequentialApproval,
    ConsequentialApprovalState,
    ConsequentialInvocation,
    Event,
    EvidenceLink,
    EvidenceRelation,
    Objection,
    ObjectionDisposition,
    Outbox,
    Passage,
    Post,
    PostCitation,
    PostKind,
    RunMember,
    SourceAccessGrant,
    SynthesisArtifact,
    Thread,
    ToolCall,
    ToolOutcome,
    Visibility,
)
from agora.runtime.fault import arm_if_armed, is_armed
from agora.services.mutations import (
    MutationRequest,
    MutationResult,
    MutationService,
    activation_action_key,
    stable_input_hash,
)
from agora.services.quote_verifier import passage_exists, verify_quote_for_passage
from agora.services.visibility import Principal, compute_claim_status

RoleForDB: dict[Role, str] = {
    Role.chair: "chair",
    Role.investigator: "investigator",
    Role.critic: "critic",
    Role.auditor: "auditor",
    Role.synthesizer: "synthesizer",
}

#: §18.2 (T6.4): the structured-synthesis validation version. Bump when the
#: §18.2 validation policy changes so stored artifacts record which policy
#: accepted them (the version is part of the artifact's provenance).
SYNTHESIS_VALIDATION_VERSION = 1


@dataclass(frozen=True, slots=True)
class ActionOutcomeInfo:
    """Controller-level outcome for one action (accepted or rejected)."""

    index: int
    action_type: str
    action_key: str
    state: str  # accepted | rejected
    machine_reason: str | None = None
    event_id: str | None = None
    replayed: bool = False
    result: dict[str, Any] | None = None


@dataclass(slots=True)
class BatchExecution:
    verdict: BatchVerdict
    outcomes: list[ActionOutcomeInfo] = field(default_factory=list)
    yield_reason: str | None = None
    tool_request: ToolRequest | None = None
    #: ADR-0066: the forum family's typed internal reads (``forum_read``) —
    #: the forum twin of ``tool_request``. The schema allows several reads per
    #: batch (each must be last), so this is a LIST in batch order. ``None``
    #: for every research execution (additive field; research behavior
    #: byte-identical).
    forum_reads: list[Any] | None = None


class ActionController:
    """§8.4 controller for one activation (frozen role + current phase)."""

    def __init__(
        self,
        *,
        room_id: str,
        run_id: str,
        activation_id: str,
        agent_id: str,
        role: Role,
        phase: str,
        decision_number: int,
        mutation_service: MutationService,
        session_factory: Callable[[], AsyncSession],
    ) -> None:
        self.room_id = room_id
        self.run_id = run_id
        self.activation_id = activation_id
        self.agent_id = agent_id
        self.role = role
        self.phase = phase
        self.decision_number = decision_number
        self._svc = mutation_service
        self._session_factory = session_factory

    # --- entry point ------------------------------------------------------------

    async def execute_batch(self, raw: object, *, fault_point: str | None = None) -> BatchExecution:
        """Parse → policy-decide → commit accepted actions sequentially.

        ``fault_point`` (T3.8, T-REC-2): after the LAST accepted action's
        durable effect commits, arm this crash point — the crash window is
        "domain committed, step not yet checkpointed". Replays that find
        the batch already committed do not re-fire it.
        """
        batch, _err = parse_batch(raw)
        if batch is None:
            # T-ACT-1: structurally invalid -> NO per-action decisions, no effects.
            verdict = BatchVerdict(structural=False, decisions=(), reason="structural_rejection")
            return BatchExecution(verdict=verdict)
        verdict = BatchVerdict(
            structural=True,
            decisions=tuple(check_action(self.role, Phase(self.phase), a) for a in batch.actions),
        )
        exec_ = BatchExecution(verdict=verdict)
        # T-REC-2 (crash after domain commit / before step checkpoint): decide
        # BEFORE applying anything whether this decision's batch was ALREADY
        # committed by a prior (crashed) run. A recovery replay re-enters this
        # method with the effects durable; re-arming the crash point there would
        # crash-loop forever. So: fresh = no outcome rows exist for this
        # decision yet (checked before the loop commits the first row). Armed
        # only — the count query never runs on the ordinary (unarmed) path.
        fresh = False
        if fault_point is not None and is_armed(
            fault_point, decision_number=self.decision_number, activation_id=self.activation_id
        ):
            async with self._session_factory() as session:
                outcome_count = (
                    await session.execute(
                        select(func.count())
                        .select_from(ActionOutcome)
                        .where(
                            ActionOutcome.activation_id == self.activation_id,
                            ActionOutcome.decision_number == self.decision_number,
                        )
                    )
                ).scalar_one()
            fresh = outcome_count == 0
        for index, (decision, action) in enumerate(zip(verdict.decisions, batch.actions, strict=True)):
            key = activation_action_key(self.activation_id, self.decision_number, index)
            if not decision.allowed:
                if (
                    decision.reason is not None
                    and decision.reason.value == "tool_not_authorized"
                    and action.type == "tool_request"
                ):
                    # §11.5: a tool DENIAL — its own event + denied row,
                    # recorded separately from executed-call counters. The
                    # machine reason (not the human message) is the stable
                    # denial code on the row and in the event payload.
                    await self._record_tool_denial(
                        action, index, key, decision.reason.value, decision.message
                    )
                elif (
                    decision.reason is not None
                    and decision.reason.value == "consequential_not_authorized"
                    and action.type == "consequential_action"
                ):
                    # P9.7 / ADR-0042: consequential_action is ALWAYS denied by
                    # the policy matrix (default-deny, SEC-7/SEC-8). This
                    # intercept routes to the exact-call approval check — the
                    # only authority to spend an external effect. A matched
                    # pending approval is consumed ATOMICALLY here (§7.1 seam);
                    # otherwise a typed denial + audit row, no external effect.
                    await self._apply_consequential(action, index, key, exec_)
                else:
                    await self._record_rejection(action, index, key, decision.message, exec_)
                continue
            await self._apply_action(action, index, key, exec_)
        if fresh and fault_point is not None:
            # The whole batch is now durable; crash before the step checkpoint.
            await arm_if_armed(
                fault_point, decision_number=self.decision_number, activation_id=self.activation_id
            )
        return exec_

    # --- per-action application --------------------------------------------------

    async def _apply_action(
        self,
        action: Action,
        index: int,
        key: str,
        exec_: BatchExecution,
        *,
        fault_point: str | None = None,
    ) -> None:
        event_type, payload_builder = _EVENT_MAP[action.type]
        payload: dict[str, Any] = {}
        try:
            async with self._session_factory() as session:
                await self._check_references(session, action)
            await _APPLIERS[action.type](self, action, key, payload, event_type)
        except DomainError as exc:
            await self._record_rejection(
                action, index, key, exc.code.value, exec_, details=exc.details, event_id=None
            )
            return
        # _APPLIERS already committed via the mutation service; record the
        # action_outcomes audit row (accounting write, not a domain effect).
        result = payload
        await self._record_outcome_row(action, index, key, "accepted", None, result)
        exec_.outcomes.append(
            ActionOutcomeInfo(
                index=index,
                action_type=action.type,
                action_key=key,
                state="accepted",
                result=result,
                replayed=False,
            )
        )
        if action.type == "yield":
            assert isinstance(action, Yield)
            exec_.yield_reason = action.reason
        elif action.type == "tool_request":
            exec_.tool_request = action  # workflow (T3.5) dispatches; tools = T5
        _ = payload_builder  # reserved for typed payload validation at the event layer

    async def _check_references(self, session: AsyncSession, action: Action) -> None:
        """§8.4 reference checks: visibility before existence, uniform
        not_found for missing AND denied (§8.4 no existence leak)."""
        principal = Principal(
            role="agent",
            agent_id=self.agent_id,
            room_id=self.room_id,
            run_id=self.run_id,
            phase=self.phase,
            activation_id=self.activation_id,
        )
        if isinstance(action, (ChallengeClaim, ReviseClaim, WithdrawClaim)):
            claim = await self._same_run_claim(session, action.claim_id)
            if claim is None:
                raise not_found("claim")
            if isinstance(action, (ReviseClaim, WithdrawClaim)) and claim.author != self.agent_id:
                raise ownership_denied("claim")
            if not isinstance(action, ChallengeClaim) and claim.current_version != action.expected_version:
                raise version_conflict(
                    "claim", expected=action.expected_version, actual=claim.current_version
                )
        elif isinstance(action, RequestObjectionResolution):
            if await self._same_run_objection(session, action.objection_id) is None:
                raise not_found("objection")
        elif isinstance(action, Assess):
            if action.target_type == "claim":
                claim = await self._same_run_claim(session, action.target_id)
                if claim is None:
                    raise not_found("claim")
                # §13.3: an auditor cannot assess its own authored claim —
                # self-assertion is not audit.
                if claim.author == self.agent_id:
                    raise ownership_denied("claim")
            elif action.target_type == "objection":
                if await self._same_run_objection(session, action.target_id) is None:
                    raise not_found("objection")
            elif (
                action.target_type == "evidence"
                and await self._granted_passage(session, principal, action.target_id) is None
            ):
                raise not_found("passage")
        elif isinstance(action, PublishPost):
            if (
                action.thread_id is not None
                and await self._same_run_thread(session, action.thread_id) is None
            ):
                raise not_found("thread")
            if (
                action.reply_target is not None
                and await self._same_run_post(session, action.reply_target) is None
            ):
                raise not_found("post")
            for citation in action.citations:
                if await self._granted_passage(session, principal, citation.passage_id) is None:
                    raise not_found("passage")
        elif isinstance(action, ProposeExperiment):
            # ADR-0090: the experiment must target a claim in this run.
            if await self._same_run_claim(session, action.claim_id) is None:
                raise not_found("claim")
        elif isinstance(action, (ProposeClaim, ReviseClaim, ChallengeClaim)):
            for ref in action.evidence:
                if await self._granted_passage(session, principal, ref.passage_id) is None:
                    raise not_found("passage")
        elif isinstance(action, SubmitSynthesis):
            for f in (*action.synthesis.supported_findings, *action.synthesis.contested_or_unresolved):
                for r in f.claim_refs:
                    cid = r.get("claim_id")
                    if cid and await self._same_run_claim(session, cid) is None:
                        raise not_found("claim")
                for link_id in f.evidence_link_ids:
                    if await self._granted_passage(session, principal, link_id) is None:
                        raise not_found("passage")

    # --- reference loaders (uniform not_found) ------------------------------------

    async def _same_run_claim(self, session: AsyncSession, claim_id: str) -> Claim | None:
        row = (await session.execute(select(Claim).where(Claim.id == claim_id))).scalar_one_or_none()
        if row is None or row.run_id != self.run_id:
            return None
        return row

    async def _same_run_objection(self, session: AsyncSession, objection_id: str) -> Objection | None:
        row = (
            await session.execute(select(Objection).where(Objection.id == objection_id))
        ).scalar_one_or_none()
        if row is None:
            return None
        claim = (
            await session.execute(select(Claim).where(Claim.id == row.target_claim_id))
        ).scalar_one_or_none()
        if claim is None or claim.run_id != self.run_id:
            return None
        return row

    async def _same_run_thread(self, session: AsyncSession, thread_id: str) -> Thread | None:
        row = (await session.execute(select(Thread).where(Thread.id == thread_id))).scalar_one_or_none()
        if row is None or row.run_id != self.run_id:
            return None
        return row

    async def _same_run_post(self, session: AsyncSession, post_id: str) -> Post | None:
        row = (await session.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
        if row is None or row.run_id != self.run_id:
            return None
        return row

    async def _granted_passage(
        self, session: AsyncSession, principal: Principal, passage_id: str
    ) -> Passage | None:
        """A passage is referenceable only with an applicable grant (T1.5
        §6.6); denied and unknown are indistinguishable (no existence leak)."""
        grant = (
            await session.execute(
                select(SourceAccessGrant.id)
                .join(Passage, Passage.source_version_id == SourceAccessGrant.source_version_id)
                .where(Passage.id == passage_id)
                .where(SourceAccessGrant.room_id == principal.room_id)
                .where(
                    (SourceAccessGrant.scope == "room")
                    | (SourceAccessGrant.scope == "shared")
                    | ((SourceAccessGrant.scope == "run") & (SourceAccessGrant.run_id == principal.run_id))
                )
                .where(
                    (SourceAccessGrant.owner_agent_id.is_(None))
                    | (SourceAccessGrant.owner_agent_id == principal.agent_id)
                )
                .limit(1)
            )
        ).first()
        if grant is None:
            return None
        return (await session.execute(select(Passage).where(Passage.id == passage_id))).scalar_one()

    # --- rejections / outcomes -----------------------------------------------------

    async def _record_rejection(
        self,
        action: Any,
        index: int,
        key: str,
        machine_reason: str,
        exec_: BatchExecution,
        *,
        details: dict[str, Any] | None = None,
        event_id: str | None = None,
    ) -> None:
        """Reject with a catalog event (fixed machine reason) + outcome row.

        The event is its own config-scoped logical effect (replayable); the
        machine reason is the FIXED policy string — details never carry
        record contents (§8.4)."""
        event_payload = {
            "activation_id": self.activation_id,
            "decision_number": self.decision_number,
            "action_key": key,
            "machine_reason": machine_reason,
        }
        outcome_event_id = event_id

        async def apply(session: AsyncSession) -> None:
            # Config-scoped: no row changes; the event + receipt are the audit.
            del session

        req = MutationRequest(
            room_id=self.room_id,
            effect_key=f"{key}:rejected",
            input=event_payload,
            actor_type="agent",
            actor_id=self.agent_id,
            event_type="action.rejected",
            payload=event_payload,
            apply=apply,
            run_id=self.run_id,
            activation_id=self.activation_id,
            config_scope=True,
        )
        result = await self._svc.execute(req)
        if isinstance(result, MutationResult):
            outcome_event_id = result.primary_event_id or outcome_event_id
        else:
            # Rejection event itself was blocked (epoch/phase conflict):
            # the activation is fenced — surface as rejected with the
            # conflict code, no outcome row (the activation is dead).
            await self._record_outcome_row(action, index, key, "rejected", machine_reason, None)
            raise DomainError(ErrorCode.control_conflict, "activation fenced: " + machine_reason)
        await self._record_outcome_row(
            action, index, key, "rejected", machine_reason, None, event_id=outcome_event_id
        )
        exec_.outcomes.append(
            ActionOutcomeInfo(
                index=index,
                action_type=action.type,
                action_key=key,
                state="rejected",
                machine_reason=machine_reason,
                event_id=outcome_event_id,
                replayed=False,
            )
        )
        _ = details  # details stay server-side; wire carries the fixed reason
        # T8.5 / §18.3: the §18.2 rejection REASONS are server-side details —
        # the wire carries the fixed machine reason only. Persist the stable
        # reason codes in the outcome's result_ref (a detail column, not
        # record contents) so the context loader can render trusted repair
        # feedback into the synthesizer's NEXT decision; without it the model
        # re-emits blind (RERUN 2: 4 identical rejections, 0 artifacts).
        if details is not None and machine_reason == "validation_error":
            try:
                reasons = details.get("reasons")
                if isinstance(reasons, list) and reasons:
                    ref = json.dumps(sorted(set(str(r) for r in reasons)))
                    if len(ref) <= 256:
                        await self._set_outcome_result_ref(key, ref)
            except (TypeError, ValueError):  # pragma: no cover - defensive
                pass

    async def _set_outcome_result_ref(self, key: str, ref: str) -> None:
        """T8.5: set the persisted outcome row's ``result_ref`` (the §18.2
        reason codes) for this activation/decision/key. A detail column —
        never record contents, and never on the wire (the wire carries the
        fixed machine reason). Idempotent: replays overwrite the same value."""
        async with self._session_factory() as session:
            existing = (
                await session.execute(
                    select(ActionOutcome).where(
                        ActionOutcome.activation_id == self.activation_id,
                        ActionOutcome.decision_number == self.decision_number,
                        ActionOutcome.action_key == key,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None and existing.result_ref != ref:
                existing.result_ref = ref
                await session.commit()

    async def _record_tool_denial(
        self, action: Action, index: int, key: str, reason: str, message: str
    ) -> None:
        """§8.4/§11.5: a policy-denied tool request is a DENIAL — a separate
        ``tool.denied`` event (not the generic action rejection) plus a
        durable denied ``ToolCall`` row. Denied calls are recorded but never
        counted against the executed-call budget counter.

        ``reason`` is the stable machine string (``tool_not_authorized``) —
        it is the denial code on the row and in the event payload. ``message``
        is the human sentence; it stays server-side only and is never the
        machine-reason field.
        """
        from datetime import datetime

        assert isinstance(action, ToolRequest)
        logical_key = f"act:{self.activation_id}:d{self.decision_number}:tool"
        event_payload = {
            "logical_key": logical_key,
            "tool_name": action.tool,
            "machine_reason": reason,
        }
        outcome_event_id: str | None = None
        async with self._session_factory() as session:
            existing = (
                await session.execute(select(ToolCall).where(ToolCall.logical_key == logical_key))
            ).scalar_one_or_none()
            if existing is None:
                now = datetime.now(UTC)
                existing = ToolCall(
                    logical_key=logical_key,
                    attempt=1,
                    activation_id=self.activation_id,
                    decision_number=self.decision_number,
                    tool_name=action.tool,
                    args=dict(action.args or {}),
                    outcome=ToolOutcome.denied,
                    denial_reason=reason,
                    started_at=now,
                    ended_at=now,
                )
                session.add(existing)
                await session.commit()
        outcome = await self._svc.record_tool_event(
            room_id=self.room_id,
            event_type="tool.denied",
            effect_key=f"{logical_key}:denied",
            payload=event_payload,
            activation_id=self.activation_id,
            agent_id=self.agent_id,
            decision_number=self.decision_number,
        )
        if outcome.primary_event_id is not None:
            outcome_event_id = outcome.primary_event_id
        await self._record_outcome_row(
            action, index, key, "rejected", message, None, event_id=outcome_event_id
        )

    async def _apply_consequential(self, action: Action, index: int, key: str, exec_: BatchExecution) -> None:
        """P9.7 / ADR-0042: the exact-call approval gate for a
        ``consequential_action`` proposal (SEC-7 "no approval, no effect").

        The §7.1 seam: the atomic consumption (CAS the approval
        ``pending -> consumed``), the outbox enqueue (``consequential.
        dispatch``), the room event (``consequential.proposed``), and the SEC-10
        ``consequential_invocations`` audit row all commit in ONE transaction
        (``MutationService.execute`` step 5 ``apply`` + step 6 event + step 8
        outbox). A crash after the commit re-dispatches from the outbox
        (at-most-once, §4); a crash before it rolls the approval back to
        ``pending``. A DBOS replay re-enters through the §7.2 effect receipt and
        returns the original result without re-consuming (the effect key is the
        stable action key, and the approval is already ``consumed`` so the pure
        decision would deny a second consume).

        Both CONSUME and DENY are committed outcomes -- never a raised error
        (``execute`` propagates an ``apply``-raised ``DomainError`` with full
        rollback, which would erase the very audit row SEC-10 requires). The
        denial path writes the audit row + a ``consequential.proposed`` event
        carrying the stable denial code and enqueues NO outbox intent, so
        "no approval, no effect" holds while the attempt is still audited.
        """
        assert isinstance(action, ConsequentialAction)
        handle = action.action_handle
        args = dict(action.args or {})
        fingerprint = args_fingerprint(args)
        now = datetime.now(UTC)

        # The SAME payload dict is mutated inside apply() and read by step 6
        # (event) + step 7 (receipt) -- skill rule for dynamic payloads.
        payload: dict[str, Any] = {
            "activation_id": self.activation_id,
            "decision_number": self.decision_number,
            "action_handle": handle,
            "args_fingerprint": fingerprint,
            "outcome": "denied",
            "denial_code": "approval_required",
            "approval_id": None,
        }

        async def apply(session: AsyncSession) -> None:
            # §19.4 SEC-7: SELECT ... FOR UPDATE the EXACT matching pending
            # approval (handle + fingerprint + run + agent). The unique
            # constraint caps one such row; the approval's FK to the catalog
            # already guarantees the handle is operator-registered, so the
            # approval row is the single authority (no separate catalog check).
            approval = (
                await session.execute(
                    select(ConsequentialApproval)
                    .where(
                        ConsequentialApproval.action_handle == handle,
                        ConsequentialApproval.args_fingerprint == fingerprint,
                        ConsequentialApproval.run_id == self.run_id,
                        ConsequentialApproval.agent_id == self.agent_id,
                        ConsequentialApproval.state == ConsequentialApprovalState.pending,
                    )
                    .with_for_update()
                )
            ).scalar_one_or_none()
            facts: ApprovalFacts | None = (
                None
                if approval is None
                else ApprovalFacts(
                    approval_id=approval.id,
                    state=approval.state.value,
                    run_id=approval.run_id,
                    agent_id=approval.agent_id,
                    expires_at=approval.expires_at,
                )
            )
            decision = consumption_decision(facts, run_id=self.run_id, agent_id=self.agent_id, now=now)
            inv_id = new_id()
            if decision.consume:
                # ATOMIC consumption (SEC-7): CAS pending -> consumed in THIS
                # transaction, alongside the audit row + outbox enqueue.
                assert approval is not None
                approval.state = ConsequentialApprovalState.consumed
                approval.consumed_effect_key = key
                approval.consumed_at = now
                session.add(
                    ConsequentialInvocation(
                        id=inv_id,
                        action_handle=handle,
                        args_fingerprint=fingerprint,
                        args=args,
                        room_id=self.room_id,
                        run_id=self.run_id,
                        agent_id=self.agent_id,
                        approval_id=decision.approval_id,
                        outcome="consumed",
                        denial_code=None,
                        external_status=None,
                    )
                )
                # Outbox enqueue in the SAME tx (atomic with the CAS). The
                # ConsequentialDispatcher re-issues the external HTTP call from
                # the invocation row (at-most-once, §4).
                session.add(
                    Outbox(
                        kind=CONSEQUENTIAL_DISPATCH_KIND,
                        payload={
                            "invocation_id": inv_id,
                            "action_handle": handle,
                            "args_fingerprint": fingerprint,
                            "args": args,
                            "run_id": self.run_id,
                            "agent_id": self.agent_id,
                        },
                        deduplication_key=key,
                    )
                )
                payload["outcome"] = "consumed"
                payload["denial_code"] = None
                payload["approval_id"] = decision.approval_id
            else:
                # No approval, no effect -- a COMMITTED typed denial (SEC-10).
                session.add(
                    ConsequentialInvocation(
                        id=inv_id,
                        action_handle=handle,
                        args_fingerprint=fingerprint,
                        args=args,
                        room_id=self.room_id,
                        run_id=self.run_id,
                        agent_id=self.agent_id,
                        approval_id=decision.approval_id,
                        outcome="denied",
                        denial_code=decision.denial_code,
                        external_status=None,
                    )
                )
                payload["outcome"] = "denied"
                payload["denial_code"] = decision.denial_code
                payload["approval_id"] = decision.approval_id

        await self._svc.execute(
            MutationRequest(
                room_id=self.room_id,
                effect_key=key,
                input={"type": "consequential_action", "action_handle": handle, "args": args},
                actor_type="agent",
                actor_id=self.agent_id,
                event_type="consequential.proposed",
                payload=payload,
                apply=apply,
                run_id=self.run_id,
                activation_id=self.activation_id,
            )
        )
        consumed = payload["outcome"] == "consumed"
        state = "accepted" if consumed else "rejected"
        await self._record_outcome_row(
            action,
            index,
            key,
            state,
            None if consumed else payload["denial_code"],
            {
                "outcome": payload["outcome"],
                "denial_code": payload["denial_code"],
                "approval_id": payload["approval_id"],
            },
        )
        exec_.outcomes.append(
            ActionOutcomeInfo(
                index=index,
                action_type="consequential_action",
                action_key=key,
                state=state,
                machine_reason=None if consumed else payload["denial_code"],
                result=dict(payload),
                replayed=False,
            )
        )

    async def _record_outcome_row(
        self,
        action: Action,
        index: int,
        key: str,
        state: str,
        machine_reason: str | None,
        result: dict[str, Any] | None,
        *,
        event_id: str | None = None,
    ) -> None:
        """action_outcomes audit row (upsert by activation/decision/key —
        recovery replays refresh, never duplicate)."""
        input_hash = _stable_action_hash(action)
        async with self._session_factory() as session:
            existing = (
                await session.execute(
                    select(ActionOutcome).where(
                        ActionOutcome.activation_id == self.activation_id,
                        ActionOutcome.decision_number == self.decision_number,
                        ActionOutcome.action_key == key,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                existing = ActionOutcome(
                    activation_id=self.activation_id,
                    decision_number=self.decision_number,
                    action_key=key,
                    input_hash=input_hash,
                    state=state,
                    machine_reason=machine_reason,
                    primary_event_id=event_id,
                    result_ref=None,
                )
                session.add(existing)
            else:
                existing.state = state
                existing.machine_reason = machine_reason
                existing.primary_event_id = event_id
            await session.commit()
        _ = result


def _stable_action_hash(action: Action) -> str:
    return stable_input_hash(action.model_dump(mode="json"))


# --- event mapping + appliers -------------------------------------------------------

_EVENT_MAP: dict[str, tuple[str, Callable[..., dict[str, Any]]]] = {
    "submit_frame": ("post.created", lambda **_: {}),
    "publish_post": ("post.created", lambda **_: {}),
    "propose_claim": ("claim.proposed", lambda **_: {}),
    "challenge_claim": ("objection.raised", lambda **_: {}),
    "revise_claim": ("claim.revised", lambda **_: {}),
    "withdraw_claim": ("claim.withdrawn", lambda **_: {}),
    "assess": ("assessment.recorded", lambda **_: {}),
    "request_objection_resolution": ("objection.resolution_requested", lambda **_: {}),
    "write_note": ("note.written", lambda **_: {}),
    "submit_synthesis": ("synthesis.completed", lambda **_: {}),
    "propose_experiment": ("experiment.proposed", lambda **_: {}),
    "yield": ("action.accepted", lambda **_: {}),
    "tool_request": ("action.accepted", lambda **_: {}),
}


async def _applier_none(
    c: ActionController, action: Action, key: str, payload: dict[str, Any], event_type: str
) -> None:  # pragma: no cover - never reached
    raise AssertionError("unreachable")


def _draft_visibility(phase: str) -> Visibility:
    """§14.4/§14.5: independent-phase drafts (posts, claim versions) are
    written PRIVATE and become room-visible only when the system runs
    publication (leaving INDEPENDENT). Every other agent phase writes
    room-visible — by the time research has passed INDEPENDENT, publication
    has already flipped the drafts. Visibility is system-controlled; agents
    never set it (the action schema has no visibility field)."""
    return Visibility.private if phase == "INDEPENDENT" else Visibility.room


async def _apply_frame(c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str) -> None:
    assert isinstance(a, SubmitFrame)
    post_id: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        post = Post(
            room_id=c.room_id,
            run_id=c.run_id,
            author=c.agent_id,
            kind=PostKind.framing,
            body=a.scope,
            visibility=Visibility.room,
            activation_id=c.activation_id,
            originating_effect=key,
        )
        session.add(post)
        await session.flush()
        post_id["id"] = post.id

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={"post_id": post_id.get("id", ""), "author": c.agent_id, "kind": "framing"},
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(post_id)


async def _apply_post(c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str) -> None:
    assert isinstance(a, PublishPost)
    ids: dict[str, str] = {}
    thread_id: str | None = a.thread_id

    async def apply(session: AsyncSession) -> None:
        nonlocal thread_id
        if thread_id is None:
            assert a.new_thread_title is not None
            thr = Thread(room_id=c.room_id, run_id=c.run_id, title=a.new_thread_title, creator=c.agent_id)
            session.add(thr)
            await session.flush()
            thread_id = thr.id
            ids["thread_id"] = thr.id
        post = Post(
            room_id=c.room_id,
            run_id=c.run_id,
            thread_id=thread_id,
            author=c.agent_id,
            kind=PostKind(a.kind),
            body=a.body,
            reply_target=a.reply_target,
            visibility=_draft_visibility(c.phase),
            activation_id=c.activation_id,
            originating_effect=key,
        )
        session.add(post)
        await session.flush()
        ids["post_id"] = post.id
        # §13.1: citations are verified against the full stored passage at
        # attachment time. Nonmatching links remain visible (the row is
        # written with mode not_found) but contribute no support. A passage
        # id the model invented is SKIPPED (ADR-SDX-014) — the post stays
        # visible and the link contributes no support instead of the durable
        # step dying on NoResultFound.
        for cit in a.citations:
            if not await passage_exists(session, cit.passage_id):
                continue
            ver = await verify_quote_for_passage(session, cit.passage_id, cit.quote)
            session.add(
                PostCitation(
                    post_id=post.id,
                    passage_id=cit.passage_id,
                    quote=cit.quote or "",
                    verification_mode=ver.mode,
                    verification_version=ver.version,
                    match_offsets={"start": ver.offsets[0], "end": ver.offsets[1]} if ver.offsets else None,
                )
            )

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={
                "post_id": ids.get("post_id", ""),
                "thread_id": thread_id,
                "author": c.agent_id,
                "kind": a.kind,
                "reply_target": a.reply_target,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(ids)


async def _apply_propose_claim(
    c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, ProposeClaim)
    ids: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        claim = Claim(
            room_id=c.room_id,
            run_id=c.run_id,
            author=c.agent_id,
            current_version="v1",
        )
        session.add(claim)
        await session.flush()
        version = ClaimVersion(
            claim_id=claim.id,
            version="v1",
            statement=a.statement,
            scope=a.scope,
            confidence=Confidence(a.confidence),
            computed_status=ClaimStatus.proposed,
            visibility=_draft_visibility(c.phase),
        )
        session.add(version)
        for ref in a.evidence:
            # ADR-SDX-014: a model-invented passage id is SKIPPED (the link
            # contributes no support) instead of the durable step dying on
            # NoResultFound.
            if not await passage_exists(session, ref.passage_id):
                continue
            ver = await verify_quote_for_passage(session, ref.passage_id, ref.quote)
            link = EvidenceLink(
                claim_id=claim.id,
                claim_version="v1",
                passage_id=ref.passage_id,
                relation=EvidenceRelation(ref.relation),
                quote=ref.quote,
                verification=ver.to_json(),
                added_by=c.agent_id,
            )
            session.add(link)
            await session.flush()
        ids["claim_id"] = claim.id

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={
                "claim_id": ids.get("claim_id", ""),
                "version": "v1",
                "author": c.agent_id,
                "confidence": a.confidence,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(ids)


async def _apply_challenge_claim(
    c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, ChallengeClaim)
    ids: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        version_row = (
            await session.execute(
                select(ClaimVersion).where(
                    ClaimVersion.claim_id == a.claim_id, ClaimVersion.version == a.claim_version
                )
            )
        ).scalar_one_or_none()
        if version_row is None:
            raise version_conflict("claim_version", expected=a.claim_version, actual="absent")
        objection = Objection(
            target_claim_id=a.claim_id,
            target_claim_version_id=version_row.id,
            author=c.agent_id,
            typed_issue=a.objection_type,
            rationale=a.rationale,
            requested_resolution=a.requested_resolution,
            disposition=ObjectionDisposition.open,
        )
        session.add(objection)
        await session.flush()
        ids["objection_id"] = objection.id
        # Contested recomputation (§13.3): open objection on the current
        # version flips the claim status.
        claim = (await session.execute(select(Claim).where(Claim.id == a.claim_id))).scalar_one()
        if claim.current_version == a.claim_version:
            assessments = (
                (await session.execute(select(Assessment).where(Assessment.target_id == a.claim_id)))
                .scalars()
                .all()
            )
            objections = (
                (await session.execute(select(Objection).where(Objection.target_claim_id == a.claim_id)))
                .scalars()
                .all()
            )
            new_status = compute_claim_status(
                claim=claim,
                current=version_row,
                assessments=list(assessments),
                objections=list(objections),
            )
            if version_row.computed_status != new_status:
                version_row.computed_status = new_status

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={
                "objection_id": ids.get("objection_id", ""),
                "target_claim_id": a.claim_id,
                "target_claim_version": a.claim_version,
                "typed_issue": a.objection_type,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(ids)


async def _apply_revise_claim(
    c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, ReviseClaim)
    ids: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        claim = (await session.execute(select(Claim).where(Claim.id == a.claim_id))).scalar_one()
        if claim.current_version != a.expected_version:
            raise version_conflict("claim", expected=a.expected_version, actual=claim.current_version)
        next_version = f"v{_next_version_number(a.expected_version)}"
        version = ClaimVersion(
            claim_id=claim.id,
            version=next_version,
            statement=a.statement,
            scope=a.scope,
            confidence=Confidence(a.confidence),
            rationale=a.rationale,
            computed_status=ClaimStatus.proposed,
            visibility=_draft_visibility(c.phase),
        )
        session.add(version)
        for ref in a.evidence:
            # ADR-SDX-014: a model-invented passage id is SKIPPED (the link
            # contributes no support) instead of the durable step dying on
            # NoResultFound.
            if not await passage_exists(session, ref.passage_id):
                continue
            ver = await verify_quote_for_passage(session, ref.passage_id, ref.quote)
            link = EvidenceLink(
                claim_id=claim.id,
                claim_version=next_version,
                passage_id=ref.passage_id,
                relation=EvidenceRelation(ref.relation),
                quote=ref.quote,
                verification=ver.to_json(),
                added_by=c.agent_id,
            )
            session.add(link)
        claim.current_version = next_version
        ids["claim_id"] = claim.id
        ids["version"] = next_version

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={
                "claim_id": a.claim_id,
                "previous_version": a.expected_version,
                "version": f"v{_next_version_number(a.expected_version)}",
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(ids)


def _next_version_number(current: str) -> int:
    try:
        return int(current.lstrip("v")) + 1
    except ValueError:
        return 2


async def _apply_withdraw_claim(
    c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, WithdrawClaim)
    async with c._session_factory() as session:
        claim = (await session.execute(select(Claim).where(Claim.id == a.claim_id))).scalar_one()
        version = claim.current_version

    async def apply(s2: AsyncSession) -> None:
        claim = (await s2.execute(select(Claim).where(Claim.id == a.claim_id))).scalar_one()
        if claim.current_version != a.expected_version:
            raise version_conflict("claim", expected=a.expected_version, actual=claim.current_version)
        claim.withdrawn = True
        version_row = (
            await s2.execute(
                select(ClaimVersion).where(
                    ClaimVersion.claim_id == a.claim_id,
                    ClaimVersion.version == a.expected_version,
                )
            )
        ).scalar_one()
        if version_row.computed_status != ClaimStatus.withdrawn:
            version_row.computed_status = ClaimStatus.withdrawn

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={
                "claim_id": a.claim_id,
                "version": a.expected_version,
                "rationale": a.rationale,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update({"claim_id": a.claim_id, "version": version})


async def _apply_assess(c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str) -> None:
    assert isinstance(a, Assess)
    ids: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        assessment = Assessment(
            target_type=a.target_type,
            target_id=a.target_id,
            target_version=a.target_version,
            reviewer=c.agent_id,
            verdict=a.verdict,
            rationale=a.rationale,
        )
        session.add(assessment)
        await session.flush()
        ids["assessment_id"] = assessment.id
        if a.target_type == "claim":
            claim = (await session.execute(select(Claim).where(Claim.id == a.target_id))).scalar_one()
            version = claim.current_version if a.target_version is None else a.target_version
            version_row = (
                await session.execute(
                    select(ClaimVersion).where(
                        ClaimVersion.claim_id == a.target_id, ClaimVersion.version == version
                    )
                )
            ).scalar_one_or_none()
            if version_row is not None and version == claim.current_version:
                assessments = (
                    (await session.execute(select(Assessment).where(Assessment.target_id == a.target_id)))
                    .scalars()
                    .all()
                )
                objections = (
                    (await session.execute(select(Objection).where(Objection.target_claim_id == a.target_id)))
                    .scalars()
                    .all()
                )
                links = (
                    (
                        await session.execute(
                            select(EvidenceLink).where(
                                EvidenceLink.claim_id == a.target_id,
                                EvidenceLink.claim_version == version,
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                qualifying = sum(1 for link in links if (link.verification or {}).get("verified") is True)
                new_status = compute_claim_status(
                    claim=claim,
                    current=version_row,
                    assessments=list(assessments),
                    objections=list(objections),
                    qualifying_support=qualifying,
                )
                if version_row.computed_status != new_status:
                    version_row.computed_status = new_status

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={
                "assessment_id": ids.get("assessment_id", ""),
                "target_type": a.target_type,
                "target_id": a.target_id,
                "target_version": a.target_version,
                "verdict": a.verdict,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(ids)


async def _apply_objection_resolution(
    c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, RequestObjectionResolution)
    async with c._session_factory() as session:
        obj = (await session.execute(select(Objection).where(Objection.id == a.objection_id))).scalar_one()
        if obj.disposition != ObjectionDisposition.open:
            raise version_conflict(
                "objection_disposition",
                expected="open",
                actual=obj.disposition.value,
            )

    async def apply(session: AsyncSession) -> None:
        # The REQUEST records intent; disposition is applied by the target
        # claim author / auditor in their own decision (T3.4: the controller
        # authorizes — one actor cannot resolve another's objection).
        pass

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={
                "objection_id": a.objection_id,
                "proposed_disposition": a.proposed_disposition,
                "rationale": a.rationale,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update({"objection_id": a.objection_id})


async def _apply_note(c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str) -> None:
    assert isinstance(a, WriteNote)
    ids: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        note = AgentNote(
            owner_agent_id=c.agent_id,
            room_id=c.room_id,
            text=a.content,
            activation_id=c.activation_id,
        )
        session.add(note)
        await session.flush()
        ids["note_id"] = note.id

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={"note_id": ids.get("note_id", ""), "owner_agent_id": c.agent_id, "room_id": c.room_id},
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(ids)


async def _apply_synthesis(
    c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str
) -> None:
    """§18.2/§18.3 (T6.4): structured synthesis with FULL validation.

    The synthesis is validated against the run's authoritative claim
    snapshot INSIDE the mutation transaction (the same transaction that
    would persist the artifact, so the check is race-free): every claim ref
    must resolve to a real, same-room, same-run claim at its CURRENT
    version; a supported finding must be grounded in a SUPPORTED claim
    (T-SYN-1: a contested/unresolved claim can never back a supported
    finding); and a material unresolved objection on a supported claim must
    be represented. Any violation rejects the action with stable machine
    reasons (``validation_error``) — no artifact is persisted. The artifact
    state is ``complete`` on acceptance (the validator guarantees it is not
    a false "supported"); the §18.3 partial closure (no synthesis artifact
    by the time the run exits synthesis) is persisted separately by the
    phase-exit driver and is ALWAYS labeled partial."""
    assert isinstance(a, SubmitSynthesis)

    async def apply(session: AsyncSession) -> None:
        member = (
            await session.execute(
                select(RunMember).where(RunMember.run_id == c.run_id, RunMember.agent_id == c.agent_id)
            )
        ).scalar_one_or_none()
        role_db = RoleForDB.get(c.role, c.role.value)
        if member is None and role_db != "synthesizer":
            raise not_found("run_member")
        # §18.2 snapshot: the run's claims at CURRENT version + their
        # material (open/accepted) objections on the current version.
        claims_rows = (await session.execute(select(Claim).where(Claim.run_id == c.run_id))).scalars().all()
        facts: dict[str, ClaimFact] = {}
        for claim in claims_rows:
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
            objections = (
                (
                    await session.execute(
                        select(Objection).where(
                            Objection.target_claim_id == claim.id,
                            Objection.disposition.in_(("open", "accepted")),
                        )
                    )
                )
                .scalars()
                .all()
            )
            # Only objections ON THE CURRENT version are material for it
            # (§13.2: old-version objections do not contest a new version).
            material = frozenset(
                o.id
                for o in objections
                if o.target_claim_version_id == cv.id
                and o.disposition.value in _MATERIAL_OBJECTION_DISPOSITIONS
            )
            facts[claim.id] = ClaimFact(
                claim_id=claim.id,
                room_id=claim.room_id,
                run_id=claim.run_id,
                current_version=claim.current_version,
                status=cv.computed_status.value
                if hasattr(cv.computed_status, "value")
                else str(cv.computed_status),
                material_objection_ids=material,
            )
        verdict = validate_synthesis(a.synthesis, room_id=c.room_id, run_id=c.run_id, claims=facts)
        if not verdict.ok:
            raise validation_error("synthesis rejected by §18.2 validation", details=verdict.detail())
        last_seq = (
            await session.execute(select(func.max(Event.room_seq)).where(Event.run_id == c.run_id))
        ).scalar()
        anchor = int(last_seq) if last_seq is not None else 1
        markdown = _render_synthesis_markdown(a)
        artifact = SynthesisArtifact(
            run_id=c.run_id,
            payload=a.synthesis.model_dump(mode="json"),
            rendered_markdown=markdown,
            validation_version=SYNTHESIS_VALIDATION_VERSION,
            state="complete",
            referenced_seq=anchor,
        )
        session.add(artifact)
        await session.flush()
        # Write result fields into the caller's payload dict: MutationService
        # reads req.payload AFTER apply runs, so the persisted event carries
        # the real ids/counts (a pre-apply ids.get() skeleton leaked zeros).
        payload["artifact_id"] = artifact.id
        payload["state"] = "complete"
        payload["referenced_seq"] = anchor
        payload["finding_count"] = len(a.synthesis.supported_findings) + len(
            a.synthesis.contested_or_unresolved
        )

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload=payload,
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)


def _render_synthesis_markdown(a: SubmitSynthesis) -> str:
    s = a.synthesis
    lines = [f"# Synthesis: {s.question}", ""]
    lines.append("## Supported findings")
    for i, f in enumerate(s.supported_findings, start=1):
        refs = ", ".join(r.get("claim_id", "")[:8] for r in f.claim_refs)
        lines.append(f"{i}. {f.statement}" + (f" (claims: {refs})" if refs else ""))
    lines.append("")
    lines.append("## Contested / unresolved")
    for i, f in enumerate(s.contested_or_unresolved, start=1):
        lines.append(f"{i}. {f.statement}")
    lines.append("")
    lines.append("## Open questions")
    lines.extend(f"- {q}" for q in s.open_questions)
    lines.append("")
    lines.append("## Evidence gaps")
    lines.extend(f"- {g}" for g in s.evidence_gaps)
    if s.method_notes:
        lines.append("")
        lines.append("## Method notes")
        lines.extend(f"- {n}" for n in s.method_notes)
    return "\n".join(lines)


async def _apply_yield(c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str) -> None:
    """Yield is a control decision, not a domain effect: it leaves the
    action_outcomes audit row + action.accepted event (no room_seq event —
    config-scoped) and the workflow (T3.5) finalizes the activation."""

    async def apply(session: AsyncSession) -> None:
        del session

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={
                "activation_id": c.activation_id,
                "decision_number": c.decision_number,
                "action_key": key,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
            config_scope=True,
        )
    )
    _require_success(key, result)
    payload.update({"yield": True})


async def _apply_tool_request(
    c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str
) -> None:
    """Tool requests are ACCEPTED here (authorization already passed the
    policy gate); the workflow (T3.5) dispatches execution (T5). Until P5
    tools report explicit unavailable."""
    assert isinstance(a, ToolRequest)

    async def apply(session: AsyncSession) -> None:
        del session

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={
                "activation_id": c.activation_id,
                "decision_number": c.decision_number,
                "action_key": key,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
            config_scope=True,
        )
    )
    _require_success(key, result)
    payload.update({"tool": a.tool})


async def _apply_propose_experiment(
    c: ActionController, a: Action, key: str, payload: dict[str, Any], et: str
) -> None:
    """ADR-0090: persist the proposal + mechanical feasibility only.

    Approval/freeze and result recording are operator-side service
    calls; execution is the phase-3 sandbox backend. Infeasibility is
    recorded on the row, never a rejection (the debate sees why)."""
    assert isinstance(a, ProposeExperiment)
    from agora.services.experiments import plan_payload_from_action, propose_experiment

    ids: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        row = await propose_experiment(
            session,
            room_id=c.room_id,
            run_id=c.run_id,
            claim_id=a.claim_id,
            author=c.agent_id,
            payload=plan_payload_from_action(a),
        )
        ids["proposal_id"] = row.id

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={"claim_id": a.claim_id, "kind": a.kind, "author": c.agent_id},
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(ids)


_APPLIERS: dict[str, Any] = {
    "submit_frame": _apply_frame,
    "publish_post": _apply_post,
    "propose_claim": _apply_propose_claim,
    "challenge_claim": _apply_challenge_claim,
    "revise_claim": _apply_revise_claim,
    "withdraw_claim": _apply_withdraw_claim,
    "assess": _apply_assess,
    "request_objection_resolution": _apply_objection_resolution,
    "write_note": _apply_note,
    "submit_synthesis": _apply_synthesis,
    "propose_experiment": _apply_propose_experiment,
    "yield": _apply_yield,
    "tool_request": _apply_tool_request,
}


def _require_success(key: str, result: Any) -> None:
    if not isinstance(result, MutationResult):
        assert isinstance(result, DomainError)
        raise result
    _ = key
