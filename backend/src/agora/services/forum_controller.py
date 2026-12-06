"""Forum action controller (ADR-0066 D1/D2) — the forum twin of the research
:class:`agora.services.controller.ActionController`.

The research controller is family-specific in four ways (parse, policy, the
``Phase(run.phase)`` construction, and the ``_APPLIERS`` table). This module
builds a **forum-parallel** controller that reuses every family-agnostic
mechanism from the base (the durable effect seam through
:class:`MutationService`, the ``action_outcomes`` audit rows, the rejection
recording, the crash-window / fault-point machinery) with three family
differences, EXACTLY per ADR-0066:

* **parse** — :func:`agora.core.forum_actions.parse_forum_batch` (wire v2).
* **policy** — :func:`agora.core.social.forum_action_allowed`, the PURE forum
  policy built in SOC-1, keyed on ``ForumRole`` + the stored permission flags
  (NOT the research ``Role``/``Phase``).
* **appliers** — ``_FORUM_APPLIERS`` (the 13 forum actions, three classes).

The 13 appliers:

* **(a) direct-ORM writes** — ``publish_post`` (Post + optional Thread +
  PostCitation), ``write_note`` (AgentNote with SOC 5.2 scope),
  ``set_reaction`` (PostReaction upsert), ``set_subscription`` (Subscription
  upsert), ``yield`` + ``tool_request`` (control decisions, config-scoped).
* **(b) service delegations** — ``create_proposal`` / ``revise_proposal`` /
  ``submit_proposal`` / ``withdraw_proposal`` / ``cast_ballot`` /
  ``withdraw_ballot`` → :class:`ProposalBallotService` (the SAME durable
  services the SOC-10 REST surface uses — NO parallel write path).
* **(c) ``forum_read``** — a typed internal read ACCEPTED here (config-scoped
  receipt, like tool_request); the workflow (ADR-0066 D2c) executes it and
  stores the result on a ToolCall row so the next decision's ``tool_results``
  section carries it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.errors import DomainError, ErrorCode, not_found
from agora.core.forum_actions import (
    AppealModeration,
    CastBallot,
    CreateProposal,
    DeclareStance,
    FlagContent,
    ForumPublishPost,
    ForumReadAction,
    ForumWriteNote,
    OpenModerationCase,
    ReviseProposal,
    ReviseStance,
    SetReaction,
    SetSubscription,
    StewardCollapse,
    StewardLabel,
    StewardLinkDuplicate,
    SubmitModerationFinding,
    SubmitProposal,
    WithdrawBallot,
    WithdrawProposal,
    parse_forum_batch,
)
from agora.core.policy import BatchVerdict
from agora.core.social import (
    DenialCode,
    ForumRole,
    PermissionFlag,
    RunKind,
    deny,
    forum_action_allowed,
    role_allows,
)
from agora.db.models import (
    Agent,
    AgentNote,
    Ballot,
    Post,
    PostCitation,
    PostKind,
    PostReaction,
    Proposal,
    Room,
    Subscription,
    Thread,
    Visibility,
)
from agora.runtime.fault import arm_if_armed, is_armed
from agora.runtime.social_scheduler import emit_attention_intent
from agora.services.controller import (
    ActionController,
    ActionOutcomeInfo,
    BatchExecution,
)
from agora.services.mutations import (
    MutationRequest,
    MutationResult,
    MutationService,
    activation_action_key,
)

#: tool name → the permission flag that authorizes it (SOC 6.1 shared families
#: keep their base gates; the forum gate is the participant's stored flags).
_TOOL_FLAG: dict[str, PermissionFlag] = {
    "web_search": PermissionFlag.USE_WEB,
    "fetch_url": PermissionFlag.USE_WEB,
    "library_search": PermissionFlag.USE_LIBRARY,
    "read_passages": PermissionFlag.USE_LIBRARY,
}


# --- per-action policy decision (forum) ---------------------------------------


@dataclass(frozen=True, slots=True)
class ForumDecision:
    """Pure outcome for one forum action (SOC 6.1 + 4.2).

    The forum twin of the research :class:`PolicyDecision`: it carries the
    forum :class:`DenialCode` (NOT the research ``Denial`` enum) and renders
    the message through :func:`agora.core.social.deny` — the fixed, code-keyed
    strings that never embed record contents (§8.4). The base audit machinery
    consumes only ``.allowed`` / ``.reason.value`` / ``.message``.
    """

    allowed: bool
    reason: DenialCode | None = None

    @property
    def message(self) -> str:
        if self.allowed:
            return "allowed"
        assert self.reason is not None
        return deny(self.reason)


def _forum_decision(
    action: Any,
    *,
    kind: RunKind,
    phase: str,
    role: ForumRole,
    permissions: dict[str, bool] | None,
    sdx_enabled: bool = False,
) -> ForumDecision:
    """Pure eligibility for one forum action (SOC 6.1 + 4.2).

    For the shared ``tool_request`` family the policy defers to the base gate
    — here that gate is the participant's stored ``use_web`` / ``use_library``
    flags (NOT the research ``authorized_tools``, which would need a research
    ``Phase``); every other family is the PURE :func:`forum_action_allowed`.
    """
    if action.type == "tool_request":
        flag = _TOOL_FLAG.get(action.tool)
        if flag is None or not role_allows(role, permissions, flag):
            return ForumDecision(allowed=False, reason=DenialCode.MISSING_PERMISSION)
        return ForumDecision(allowed=True)
    allowed, denial = forum_action_allowed(
        action.type,
        kind=kind,
        phase=phase,
        role=role,
        permissions=permissions,
        sdx_enabled=sdx_enabled,
    )
    if allowed:
        return ForumDecision(allowed=True)
    return ForumDecision(allowed=False, reason=denial)


class ForumActionController(ActionController):
    """§8.4 forum controller for one activation (frozen participation +
    current forum phase). Subclasses :class:`ActionController` to inherit the
    audit / outcome / rejection / fault-point machinery verbatim."""

    def __init__(
        self,
        *,
        room_id: str,
        run_id: str,
        activation_id: str,
        agent_id: str,
        role: Any,  # research Role (frozen_role) — inherited, unused by forum policy
        phase: str,
        decision_number: int,
        mutation_service: MutationService,
        session_factory: Any,
        kind: RunKind,
        forum_role: ForumRole,
        permissions: dict[str, bool] | None,
        proposal_ballot_service: Any,
        research_publication_service: Any,
        sdx_enabled: bool = False,
        sdx_roles: dict[str, Any] | None = None,
        stance_service: Any = None,
        moderation_service: Any = None,
        prefix_salvage: bool = False,
        schema_salvage: bool = False,
        truncate_salvage: bool = False,
    ) -> None:
        super().__init__(
            room_id=room_id,
            run_id=run_id,
            activation_id=activation_id,
            agent_id=agent_id,
            role=role,
            phase=phase,
            decision_number=decision_number,
            mutation_service=mutation_service,
            session_factory=session_factory,
        )
        self._kind = kind
        self._forum_role = forum_role
        self._permissions = permissions
        self._proposal_svc = proposal_ballot_service
        self._pub_svc = research_publication_service
        # SDX §11.1 (ADR-SDX-005): flag + the agent's FROZEN participation
        # roles (from the session snapshot — never live rows, ADR-SDX-001).
        self._sdx_enabled = sdx_enabled
        self._sdx_roles = sdx_roles or {}
        # ADR-SDX-038: prefix-object salvage for MID-STRING breaks (the
        # controller's parse is the REAL dispatch path — lockstep with the
        # validator in workflow._forum_batch_validator).
        self._prefix_salvage = prefix_salvage
        # ADR-SDX-039: skip-invalid salvage for CLASS (c) complete-JSON
        # schema-invalid batches (sibling of the prefix salvage — disjoint
        # corruption classes, same Pydantic-final-arbiter safety profile).
        self._schema_salvage = schema_salvage
        # Attempt-15 candidate (ADR-SDX-039): truncation salvage for the
        # over-cap floor (third sibling — keeps the over-cap action itself,
        # truncated to cap, vs skip-invalid which keeps its valid followers).
        self._truncate_salvage = truncate_salvage
        # SDX §11.1 (ADR-SDX-005): the stance service (class-b delegate —
        # the SAME durable path the operator REST surface uses). None when
        # the flag is off; the stance appliers are unreachable then (parse +
        # policy gate both reject the family, spec §10.3).
        self._stance_svc = stance_service
        # SDX §11.1 (ADR-SDX-008): the moderation service (class-b delegate
        # for the 7 moderation actions). None when the flag is off — same
        # flag-gated reachability as the stance service (spec §10.3).
        self._moderation_svc = moderation_service

    # --- entry point (forum parse + policy) -----------------------------------

    async def execute_batch(self, raw: object, *, fault_point: str | None = None) -> BatchExecution:
        """Forum twin of the research ``execute_batch`` (ADR-0066 D1): parse
        (forum wire v2) → policy-decide (pure forum policy) → commit accepted
        actions sequentially, with the SAME fault-point + outcome-row +
        rejection-recording mechanics and the SAME ``BatchExecution`` shape."""
        batch, _err = parse_forum_batch(
            raw,
            sdx=self._sdx_enabled,
            prefix_salvage=self._prefix_salvage,
            schema_salvage=self._schema_salvage,
            truncate_salvage=self._truncate_salvage,
        )
        if batch is None:
            # T-ACT-1: structurally invalid -> NO per-action decisions, no effects.
            verdict = BatchVerdict(structural=False, decisions=(), reason="structural_rejection")
            return BatchExecution(verdict=verdict)
        verdict = BatchVerdict(
            structural=True,
            decisions=tuple(
                _forum_decision(
                    a,
                    kind=self._kind,
                    phase=self.phase,
                    role=self._forum_role,
                    permissions=self._permissions,
                    sdx_enabled=self._sdx_enabled,
                )
                for a in batch.actions
            ),
        )
        exec_ = BatchExecution(verdict=verdict)
        # T-REC-2 (crash after domain commit / before step checkpoint) — mirror
        # of the research controller: armed only on a fresh (uncommitted)
        # decision so a recovery replay cannot crash-loop.
        fresh = False
        if fault_point is not None and is_armed(
            fault_point, decision_number=self.decision_number, activation_id=self.activation_id
        ):
            async with self._session_factory() as session:
                from agora.db.models import ActionOutcome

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
                machine_reason = decision.reason.value if decision.reason is not None else "denied"
                if decision.reason is not None and action.type == "tool_request":
                    # A denied forum tool request — the same tool.denial seam
                    # the research controller uses (stable reason + denied row).
                    await self._record_tool_denial(
                        action, index, key, "tool_not_authorized", decision.message
                    )
                else:
                    await self._record_rejection(action, index, key, machine_reason, exec_)
                continue
            await self._forum_apply_action(action, index, key, exec_)
        if fresh and fault_point is not None:
            await arm_if_armed(
                fault_point, decision_number=self.decision_number, activation_id=self.activation_id
            )
        return exec_

    # --- per-action application (forum tables) --------------------------------

    async def _forum_apply_action(
        self,
        action: Any,
        index: int,
        key: str,
        exec_: BatchExecution,
        *,
        fault_point: str | None = None,
    ) -> None:
        """Mirror of the research ``_apply_action`` against the FORUM event
        map + applier table (the base reads module-global research tables)."""
        event_type, _payload_builder = _FORUM_EVENT_MAP[action.type]
        payload: dict[str, Any] = {}
        try:
            async with self._session_factory() as session:
                await self._check_references(session, action)
            await _FORUM_APPLIERS[action.type](self, action, key, payload, event_type)
        except DomainError as exc:
            await self._record_rejection(
                action, index, key, exc.code.value, exec_, details=exc.details, event_id=None
            )
            return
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
            exec_.yield_reason = action.reason
        elif action.type == "tool_request":
            exec_.tool_request = action
        elif action.type == "forum_read":
            if exec_.forum_reads is None:
                exec_.forum_reads = []
            exec_.forum_reads.append(action)

    # --- reference checks (forum) ---------------------------------------------

    async def _check_references(self, session: AsyncSession, action: Any) -> None:
        """§8.4 forum reference checks: uniform ``not_found`` for missing AND
        out-of-room (no existence leak). State-dependent checks (expected
        versions, owner, open-ballot) are enforced by the SOC-7 services in
        the class-b appliers, not here."""
        if isinstance(action, ForumPublishPost):
            if action.thread_id is not None and (
                await self._same_room_thread(session, action.thread_id) is None
            ):
                raise not_found("thread")
            if action.reply_target is not None and (
                await self._same_room_post(session, action.reply_target) is None
            ):
                raise not_found("post")
        elif isinstance(action, SetReaction):
            if await self._same_room_post(session, action.post_id) is None:
                raise not_found("post")
        elif isinstance(action, ForumWriteNote):
            if (
                action.scope == "thread"
                and action.thread_id is not None
                and await self._same_room_thread(session, action.thread_id) is None
            ):
                raise not_found("thread")
        elif isinstance(action, CreateProposal):
            if await self._same_room_thread(session, action.origin_thread_id) is None:
                raise not_found("thread")
        elif isinstance(action, (ReviseProposal, SubmitProposal, WithdrawProposal)):
            if await self._same_room_proposal(session, action.proposal_id) is None:
                raise not_found("proposal")
        elif isinstance(action, (CastBallot, WithdrawBallot)) and (
            await self._same_room_ballot(session, action.ballot_id) is None
        ):
            raise not_found("ballot")

    # --- reference loaders (uniform not_found, room-scoped) -------------------

    async def _same_room_thread(self, session: AsyncSession, thread_id: str) -> Thread | None:
        row = (await session.execute(select(Thread).where(Thread.id == thread_id))).scalar_one_or_none()
        if row is None or row.room_id != self.room_id:
            return None
        return row

    async def _same_room_post(self, session: AsyncSession, post_id: str) -> Post | None:
        row = (await session.execute(select(Post).where(Post.id == post_id))).scalar_one_or_none()
        if row is None or row.room_id != self.room_id:
            return None
        return row

    async def _same_room_proposal(self, session: AsyncSession, proposal_id: str) -> Proposal | None:
        row = (await session.execute(select(Proposal).where(Proposal.id == proposal_id))).scalar_one_or_none()
        if row is None or row.room_id != self.room_id:
            return None
        return row

    async def _same_room_ballot(self, session: AsyncSession, ballot_id: str) -> Ballot | None:
        row = (await session.execute(select(Ballot).where(Ballot.id == ballot_id))).scalar_one_or_none()
        if row is None:
            return None
        proposal = (
            await session.execute(select(Proposal).where(Proposal.id == row.proposal_id))
        ).scalar_one_or_none()
        if proposal is None or proposal.room_id != self.room_id:
            return None
        return row


# --- event map (forum) ----------------------------------------------------------

# The catalog event type each forum action commits. Class-b (proposal/ballot)
# actions emit their OWN domain event inside ProposalBallotService (the applier
# delegates and does NOT emit a second event) — the strings below are the
# authoritative catalog entry for that action, kept for the audit + the
# event-catalog completeness gate.
_FORUM_EVENT_MAP: dict[str, tuple[str, Callable[..., dict[str, Any]]]] = {
    "publish_post": ("post.created", lambda **_: {}),
    "write_note": ("note.written", lambda **_: {}),
    "set_reaction": ("reaction.changed", lambda **_: {}),
    "set_subscription": ("subscription.changed", lambda **_: {}),
    "create_proposal": ("proposal.created", lambda **_: {}),
    "revise_proposal": ("proposal.revised", lambda **_: {}),
    "submit_proposal": ("proposal.submitted", lambda **_: {}),
    "withdraw_proposal": ("proposal.withdrawn", lambda **_: {}),
    "cast_ballot": ("ballot.vote_recorded", lambda **_: {}),
    "withdraw_ballot": ("ballot.vote_withdrawn", lambda **_: {}),
    "forum_read": ("action.accepted", lambda **_: {}),
    "yield": ("action.accepted", lambda **_: {}),
    "tool_request": ("action.accepted", lambda **_: {}),
    # SDX §11.1 (ADR-SDX-005): class-b stance actions emit their OWN domain
    # event inside StanceService (the applier delegates) — these are the
    # authoritative catalog entries for the audit gate.
    "declare_stance": ("sdx.stance.declared", lambda **_: {}),
    "revise_stance": ("sdx.stance.revised", lambda **_: {}),
    # SDX §11.1 (ADR-SDX-008): class-b moderation actions emit their OWN
    # domain event inside ModerationService (the applier delegates) — these
    # are the authoritative catalog entries for the audit gate.
    "flag_content": ("moderation.signal_recorded", lambda **_: {}),
    "open_moderation_case": ("moderation.case_opened", lambda **_: {}),
    "steward_label": ("moderation.action_applied", lambda **_: {}),
    "steward_collapse": ("moderation.action_applied", lambda **_: {}),
    "steward_link_duplicate": ("moderation.action_applied", lambda **_: {}),
    "appeal_moderation": ("moderation.appeal_filed", lambda **_: {}),
    "submit_moderation_finding": ("moderation.finding_recorded", lambda **_: {}),
}


def _require_success(key: str, result: Any) -> None:
    if not isinstance(result, MutationResult):
        assert isinstance(result, DomainError)
        raise result
    _ = key


# --- class (a) appliers: direct-ORM writes -------------------------------------


async def _forum_apply_post(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, ForumPublishPost)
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
        # §6.3: forum posts are always room-visible (there is no INDEPENDENT
        # draft phase for a forum session; the forum has no private-publication
        # chain). ``mentions`` is schema-bounded but has no storage column
        # (SOC-5.2) — it is carried on the wire + the input hash, not a row.
        post = Post(
            room_id=c.room_id,
            run_id=c.run_id,
            thread_id=thread_id,
            author=c.agent_id,
            kind=PostKind(a.kind),
            body=a.body,
            reply_target=a.reply_target,
            visibility=Visibility.room,
            activation_id=c.activation_id,
            originating_effect=key,
            intent=a.intent,
            tags=list(a.tags),
        )
        session.add(post)
        await session.flush()
        ids["post_id"] = post.id
        # ADR-0066f / §7.1: a committed agent post emits the forum content
        # attention intent (the emission contract the SOC-5
        # ``emit_attention_intent`` docstring assigns to the forum-execution
        # slice). ``post.created`` is ACTIVE content (not §7.3 passive) — the
        # worker's demand-driven attention pass derives the durable attention
        # group + the ``scheduled`` inference wake without a model call.
        # The mutation service increments the locked room's ``last_seq``
        # AFTER apply() (mutations.py step 6), so the committed event's seq is
        # pre-commit ``last_seq + 1`` — the same convention
        # ``proposals_ballots.py`` uses.
        room = (
            await session.execute(select(Room).where(Room.id == c.room_id).with_for_update())
        ).scalar_one()
        mention_ids = (
            (await session.execute(select(Agent.id).where(Agent.handle.in_([str(m) for m in a.mentions]))))
            .scalars()
            .all()
            if a.mentions
            else []
        )
        if a.reply_target is not None:
            reason = "direct_reply"
        elif mention_ids:
            reason = "direct_mention"
        else:
            reason = "subscribed_update"
        emit_attention_intent(
            session,
            room_id=c.room_id,
            event_seq=room.last_seq + 1,
            thread_id=thread_id,
            author_agent_id=c.agent_id,
            reason=reason,
            mention_agent_ids=[str(m) for m in mention_ids],
            reply_target_agent_id=None,
        )
        # Citations are verified against the full stored passage at attachment
        # time (mirror of the research applier; the forum schema reuses the
        # base passage_id/quote citation shape).
        for cit in a.citations:
            from agora.services.quote_verifier import (
                passage_exists,
                verify_quote_for_passage,
            )

            # The forum schema stores citations as raw dicts (object values);
            # the verifier wants str. A model may cite a passage id it was
            # never given (T-SDX-50 / ADR-SDX-014): guard with passage_exists
            # and SKIP the citation — the post stays visible and the link
            # contributes no support (§13.1) — instead of letting
            # NoResultFound escape the durable step and kill the activation.
            passage_id = str(cit["passage_id"])
            if not await passage_exists(session, passage_id):
                continue
            quote = str(cit.get("quote") or "")
            ver = await verify_quote_for_passage(session, passage_id, quote)
            session.add(
                PostCitation(
                    post_id=post.id,
                    passage_id=passage_id,
                    quote=quote,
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


async def _forum_apply_note(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, ForumWriteNote)
    ids: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        note = AgentNote(
            owner_agent_id=c.agent_id,
            room_id=c.room_id,
            text=a.content,
            activation_id=c.activation_id,
            scope_type=a.scope,
            scope_ref_id=a.thread_id,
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
            payload={
                "note_id": ids.get("note_id", ""),
                "owner_agent_id": c.agent_id,
                "room_id": c.room_id,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(ids)


async def _forum_apply_reaction(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, SetReaction)
    ids: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        # Current-reaction projection: upsert by (room, post, agent, reaction).
        # An idempotent no-op state set records a receipt, not a 2nd event
        # (SOC 6.3) — the effect key is stable for the same target + state.
        existing = (
            (
                await session.execute(
                    select(PostReaction).where(
                        PostReaction.room_id == c.room_id,
                        PostReaction.post_id == a.post_id,
                        PostReaction.agent_id == c.agent_id,
                        PostReaction.reaction == a.reaction,
                    )
                )
            )
            .scalars()
            .first()
        )
        if existing is None:
            row = PostReaction(
                room_id=c.room_id,
                post_id=a.post_id,
                agent_id=c.agent_id,
                reaction=a.reaction,
                enabled=a.enabled,
                last_effect=key,
            )
            session.add(row)
            await session.flush()
            ids["reaction_id"] = row.id
        else:
            existing.enabled = a.enabled
            existing.last_effect = key
            await session.flush()
            ids["reaction_id"] = existing.id
        # ADR-0066f / §7.3 MUST: a reaction is PASSIVE content — a passive
        # notification / attention-group update only, NEVER an inference wake.
        post = (await session.execute(select(Post).where(Post.id == a.post_id))).scalar_one_or_none()
        if post is not None:
            room = (
                await session.execute(select(Room).where(Room.id == c.room_id).with_for_update())
            ).scalar_one()
            emit_attention_intent(
                session,
                room_id=c.room_id,
                event_seq=room.last_seq + 1,
                thread_id=post.thread_id,
                author_agent_id=c.agent_id,
                reason="subscribed_update",
                passive_only=True,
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
                "post_id": a.post_id,
                "reaction": a.reaction,
                "enabled": a.enabled,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(ids)


async def _forum_apply_subscription(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, SetSubscription)
    ids: dict[str, str] = {}

    async def apply(session: AsyncSession) -> None:
        existing = (
            (
                await session.execute(
                    select(Subscription).where(
                        Subscription.agent_id == c.agent_id,
                        Subscription.source_room_id == c.room_id,
                        Subscription.target_type == a.target_type,
                        Subscription.target_id == a.target_id,
                    )
                )
            )
            .scalars()
            .first()
        )
        if existing is None:
            row = Subscription(
                agent_id=c.agent_id,
                source_room_id=c.room_id,
                target_type=a.target_type,
                target_id=a.target_id,
                enabled=a.enabled,
            )
            session.add(row)
            await session.flush()
            ids["subscription_id"] = row.id
        else:
            existing.enabled = a.enabled
            await session.flush()
            ids["subscription_id"] = existing.id

    result = await c._svc.execute(
        MutationRequest(
            room_id=c.room_id,
            effect_key=key,
            input=a.model_dump(mode="json"),
            actor_type="agent",
            actor_id=c.agent_id,
            event_type=et,
            payload={
                "subscription_id": ids.get("subscription_id", ""),
                "target_type": a.target_type,
                "target_id": a.target_id,
                "enabled": a.enabled,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
        )
    )
    _require_success(key, result)
    payload.update(ids)


async def _forum_apply_yield(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    """Yield is a control decision (mirror of the research applier)."""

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


async def _forum_apply_tool_request(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    """Tool requests are ACCEPTED here (the use_web/use_library flag gate
    already passed in _forum_decision); the workflow dispatches execution.
    The forum tool call also reserves its scope ledger unit in the tool step
    (SOC-9)."""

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


async def _forum_apply_forum_read(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    """forum_read (SOC 6.2): ACCEPTED here (config-scoped receipt, like
    tool_request); the workflow (ADR-0066 D2c) executes the typed read and
    stores the result on a ToolCall row so the next decision's ``tool_results``
    carries it. Read-cursor bookkeeping is the workflow's job (separate)."""
    assert isinstance(a, ForumReadAction)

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
                "read": a.read.read,
            },
            apply=apply,
            run_id=c.run_id,
            activation_id=c.activation_id,
            config_scope=True,
        )
    )
    _require_success(key, result)
    payload.update({"read": a.read.read})


# --- class (b) appliers: service delegations -----------------------------------


def _proposal_payload_dict(a: Any) -> dict[str, Any]:
    """The ProposalPayload -> the flat dict the SOC-7 service expects
    (its ``_PROPOSAL_CONTENT_FIELDS`` read by key)."""
    p = a.proposal
    return {
        "title": p.title,
        "question": p.question,
        "motivation": p.motivation,
        "expected_value": p.expected_value,
        "scope": p.scope,
        "suggested_method": p.suggested_method,
        "requested_outcome": p.requested_outcome,
        "known_objections": list(p.known_objections),
        "evidence_refs": list(p.evidence_refs),
        "suggested_agent_handles": list(p.suggested_agent_handles),
        "requested_mode": p.requested_mode,
    }


async def _forum_apply_create_proposal(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, CreateProposal)
    result = await c._proposal_svc.create_proposal(
        room_id=c.room_id,
        run_id=c.run_id,
        agent_id=c.agent_id,
        payload=_proposal_payload_dict(a),
        origin_thread_id=a.origin_thread_id,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_revise_proposal(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, ReviseProposal)
    result = await c._proposal_svc.revise_proposal(
        proposal_id=a.proposal_id,
        run_id=c.run_id,
        agent_id=c.agent_id,
        payload=_proposal_payload_dict(a),
        rationale=a.rationale,
        expected_version=int(a.expected_current_version) if a.expected_current_version.isdigit() else 0,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_submit_proposal(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, SubmitProposal)
    result = await c._proposal_svc.submit_proposal(
        proposal_id=a.proposal_id,
        run_id=c.run_id,
        agent_id=c.agent_id,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_withdraw_proposal(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, WithdrawProposal)
    result = await c._proposal_svc.withdraw_proposal(
        proposal_id=a.proposal_id,
        run_id=c.run_id,
        agent_id=c.agent_id,
        rationale=a.rationale,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_cast_ballot(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, CastBallot)
    result = await c._proposal_svc.cast_ballot(
        ballot_id=a.ballot_id,
        run_id=c.run_id,
        agent_id=c.agent_id,
        choice=a.choice,
        rationale=a.rationale,
        expected_vote_revision=a.expected_vote_revision,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_withdraw_ballot(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, WithdrawBallot)
    result = await c._proposal_svc.withdraw_ballot_vote(
        ballot_id=a.ballot_id,
        run_id=c.run_id,
        agent_id=c.agent_id,
        rationale=a.rationale,
        expected_vote_revision=a.expected_vote_revision,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_declare_stance(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, DeclareStance)
    # SDX §3.3 (ADR-SDX-001): ``role_context=dissent`` is the DISSENTER role's
    # action — checked from the FROZEN session snapshot (never live rows,
    # never model output). organic needs no role (any member).
    if a.role_context == "dissent":
        roles = c._sdx_roles.get(c.agent_id) or []
        if not any(r.get("role_key") == "dissenter" for r in roles):
            raise DomainError(
                ErrorCode.permission_denied,
                deny(DenialCode.SDX_DISSENTER_ROLE_REQUIRED),
            )
    result = await c._stance_svc.declare_stance(
        room_id=c.room_id,
        agent_id=c.agent_id,
        activation_id=c.activation_id,
        key=key,
        action=a,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_revise_stance(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, ReviseStance)
    result = await c._stance_svc.revise_stance(
        room_id=c.room_id,
        agent_id=c.agent_id,
        activation_id=c.activation_id,
        key=key,
        action=a,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


# --- SDX §11.1 (ADR-SDX-008): moderation appliers (flag-gated) ---------------
# All seven are class-b delegates to ModerationService — the SAME durable
# path the operator REST surface uses. The service owns the state checks
# (steward role, reviewer activation, author-once, violated-finding) and
# emits its own domain event through the canonical mutation path, so the
# applier does NOT emit a second event (same pattern as the S2 stances).
# ``c._moderation_svc`` is None when the flag is off; the appliers are
# unreachable then (parse + policy gate both reject the family, spec §10.3).


def _moderation_svc(c: ForumActionController) -> Any:
    if c._moderation_svc is None:
        raise DomainError(ErrorCode.permission_denied, deny(DenialCode.SDX_MODERATION_NOT_ENABLED))
    return c._moderation_svc


async def _forum_apply_flag_content(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, FlagContent)
    result = await _moderation_svc(c).flag_content(
        room_id=c.room_id,
        agent_id=c.agent_id,
        activation_id=c.activation_id,
        key=key,
        action=a,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_open_moderation_case(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, OpenModerationCase)
    result = await _moderation_svc(c).open_case(
        room_id=c.room_id,
        actor_agent_id=c.agent_id,
        activation_id=c.activation_id,
        key=key,
        action=a,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_steward_label(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, StewardLabel)
    result = await _moderation_svc(c).apply_sanction(
        room_id=c.room_id,
        case_id=None,
        sanction="label",
        actor_kind="steward",
        actor_ref=str(c.agent_id),
        target_kind="post",
        target_id=str(a.target_id),
        author_id=None,
        norm_key=a.norm_key,
        label_text=a.label_text or None,
        effect_key=key,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_steward_collapse(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, StewardCollapse)
    result = await _moderation_svc(c).apply_sanction(
        room_id=c.room_id,
        case_id=str(a.case_id),
        sanction="collapse",
        actor_kind="steward",
        actor_ref=str(c.agent_id),
        target_kind="post",
        target_id=str(a.target_id),
        author_id=None,
        reason=a.reason or None,
        effect_key=key,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_steward_link_duplicate(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, StewardLinkDuplicate)
    result = await _moderation_svc(c).link_duplicate(
        room_id=c.room_id,
        actor_agent_id=str(c.agent_id),
        target_id=str(a.target_id),
        canonical_id=str(a.canonical_id),
        note=a.note,
        effect_key=key,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_appeal_moderation(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, AppealModeration)
    result = await _moderation_svc(c).appeal(
        room_id=c.room_id,
        agent_id=c.agent_id,
        activation_id=c.activation_id,
        key=key,
        action=a,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


async def _forum_apply_submit_moderation_finding(
    c: ForumActionController, a: Any, key: str, payload: dict[str, Any], et: str
) -> None:
    assert isinstance(a, SubmitModerationFinding)
    result = await _moderation_svc(c).submit_finding(
        room_id=c.room_id,
        reviewer_agent_id=str(c.agent_id),
        activation_id=c.activation_id,
        key=key,
        action=a,
    )
    if isinstance(result, DomainError):
        raise result
    payload.update(result)


_FORUM_APPLIERS: dict[str, Any] = {
    "publish_post": _forum_apply_post,
    "write_note": _forum_apply_note,
    "set_reaction": _forum_apply_reaction,
    "set_subscription": _forum_apply_subscription,
    "create_proposal": _forum_apply_create_proposal,
    "revise_proposal": _forum_apply_revise_proposal,
    "submit_proposal": _forum_apply_submit_proposal,
    "withdraw_proposal": _forum_apply_withdraw_proposal,
    "cast_ballot": _forum_apply_cast_ballot,
    "withdraw_ballot": _forum_apply_withdraw_ballot,
    "forum_read": _forum_apply_forum_read,
    "yield": _forum_apply_yield,
    "tool_request": _forum_apply_tool_request,
    # SDX §11.1 (ADR-SDX-005): stances (flag-gated at parse + policy).
    "declare_stance": _forum_apply_declare_stance,
    "revise_stance": _forum_apply_revise_stance,
    # SDX §11.1 (ADR-SDX-008): moderation (flag-gated at parse + policy).
    "flag_content": _forum_apply_flag_content,
    "open_moderation_case": _forum_apply_open_moderation_case,
    "steward_label": _forum_apply_steward_label,
    "steward_collapse": _forum_apply_steward_collapse,
    "steward_link_duplicate": _forum_apply_steward_link_duplicate,
    "appeal_moderation": _forum_apply_appeal_moderation,
    "submit_moderation_finding": _forum_apply_submit_moderation_finding,
}
