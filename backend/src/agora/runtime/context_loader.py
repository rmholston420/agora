"""Visibility-filtered context input loading for one activation/decision.

Spec §10.3 (isolation): the context builder is pure; the CALLER must
guarantee that every item it passes is visible to the activation's
principal. This loader is that caller — it mirrors the room-detail
visibility rules exactly:

* room-scoped items (claims, posts, notes): private rows only for their
  owner; room rows for room members (every run member is a room member
  by protocol); shared rows for everyone.
* evidence passages: the agent's grants — owner-specific
  (``owner_agent_id`` set) or team-shared (NULL) — joined through
  ``source_versions``.
* tool results: this activation's completed ``tool_calls`` rows.
* run frame: the run's title/topic and its config snapshot; the
  operator's free text is the assignment.

The loader is a DB-bound step (not a DBOS step itself) so it can be
called from within a durable step with a short-lived session.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core.context import (
    ClaimItem,
    ContextInputs,
    NoteItem,
    ObjectionItem,
    PassageItem,
    PostItem,
    ToolResultItem,
)
from agora.core.policy import Phase, Role, authorized_tools
from agora.core.synthesis import synthesis_repair_text
from agora.db.models import (
    ActionOutcome,
    AgentNote,
    Claim,
    ClaimVersion,
    ModelProfileVersion,
    Objection,
    Passage,
    Post,
    RoomMember,
    Run,
    RunMember,
    SourceAccessGrant,
    ToolCall,
    Visibility,
)

SessionLike = Callable[[], AsyncSession]


async def _member_of_room(session: AsyncSession, room_id: str, agent_id: str) -> bool:
    row = await session.execute(
        select(RoomMember.id).where(RoomMember.room_id == room_id, RoomMember.agent_id == agent_id)
    )
    return row.scalar_one_or_none() is not None


async def _visible_claims(
    session: AsyncSession, *, room_id: str, agent_id: str, is_member: bool
) -> list[ClaimItem]:
    q = (
        select(Claim, ClaimVersion)
        .join(ClaimVersion, ClaimVersion.claim_id == Claim.id)
        .where(
            Claim.room_id == room_id,
            Claim.current_version == ClaimVersion.version,
            Claim.withdrawn.is_(False),
        )
    )
    if is_member:
        # room members see room+shared rows; private rows only their own
        q = q.where(
            or_(
                ClaimVersion.visibility.in_([Visibility.room, Visibility.shared]),
                and_(
                    ClaimVersion.visibility == Visibility.private,
                    Claim.author == agent_id,
                ),
            )
        )
    else:
        q = q.where(ClaimVersion.visibility == Visibility.shared)
    rows = (await session.execute(q)).all()
    items: list[ClaimItem] = []
    for claim, version in rows:
        items.append(
            ClaimItem(
                id=claim.id,
                version=claim.current_version,
                title="",
                text=version.statement,
                status=version.computed_status.value,
            )
        )
    return items


async def _visible_posts(
    session: AsyncSession, *, room_id: str, agent_id: str, is_member: bool
) -> list[PostItem]:
    q = select(Post).where(Post.room_id == room_id)
    if is_member:
        q = q.where(or_(Post.visibility != Visibility.private, Post.author == agent_id))
    else:
        q = q.where(Post.visibility == Visibility.shared)
    posts = (await session.execute(q)).scalars().all()
    items: list[PostItem] = []
    for p in posts:
        items.append(
            PostItem(
                id=p.id,
                kind=p.kind.value,
                author_role="agent",
                text=p.body,
            )
        )
    return items


async def _visible_notes(session: AsyncSession, *, agent_id: str, room_id: str) -> list[NoteItem]:
    rows = (
        (
            await session.execute(
                select(AgentNote).where(AgentNote.owner_agent_id == agent_id, AgentNote.room_id == room_id)
            )
        )
        .scalars()
        .all()
    )
    return [NoteItem(id=n.id, content=n.text) for n in rows]


async def _visible_objections(
    session: AsyncSession,
    *,
    room_id: str,
    agent_id: str,
    is_member: bool,
    visible_claim_ids: set[str],
) -> list[ObjectionItem]:
    rows = (
        (
            await session.execute(
                select(Objection)
                .join(Claim, Claim.id == Objection.target_claim_id)
                .where(Claim.room_id == room_id)
            )
        )
        .scalars()
        .all()
    )
    items: list[ObjectionItem] = []
    for o in rows:
        if o.target_claim_id not in visible_claim_ids:
            continue  # isolation: never leak a claim's objection metadata
        text = o.rationale or o.typed_issue
        items.append(ObjectionItem(id=o.id, target_claim_id=o.target_claim_id, text=text))
    return items


async def _visible_passages(
    session: AsyncSession, *, agent_id: str, room_id: str, run_id: str
) -> list[PassageItem]:
    """Passages the agent may read: room/run grants that are team-shared
    (``owner_agent_id`` NULL) or specific to this agent (§10.3 isolation
    through ``source_access_grants``)."""
    rows = (
        (
            await session.execute(
                select(Passage)
                .join(SourceAccessGrant, SourceAccessGrant.source_version_id == Passage.source_version_id)
                .where(
                    SourceAccessGrant.room_id == room_id,
                    or_(
                        SourceAccessGrant.run_id.is_(None),
                        SourceAccessGrant.run_id == run_id,
                    ),
                    or_(
                        SourceAccessGrant.owner_agent_id.is_(None),
                        SourceAccessGrant.owner_agent_id == agent_id,
                    ),
                )
            )
        )
        .scalars()
        .all()
    )
    return [
        PassageItem(
            source_version_id=p.source_version_id,
            text=p.text,
            focus_offset=p.char_start,
            focus_length=max(0, p.char_end - p.char_start),
            id=p.id,
        )
        for p in rows
    ]


async def _tool_results(session: AsyncSession, *, activation_id: str) -> list[ToolResultItem]:
    rows = (
        (
            await session.execute(
                select(ToolCall).where(ToolCall.activation_id == activation_id).order_by(ToolCall.id)
            )
        )
        .scalars()
        .all()
    )
    items: list[ToolResultItem] = []
    for tc in rows:
        if tc.result is None:
            continue
        try:
            text = json.dumps(tc.result, ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError):
            text = str(tc.result)
        items.append(ToolResultItem(tool_name=tc.tool_name, result_text=text))
    return items


async def _latest_synthesis_repair(session: AsyncSession, *, activation_id: str) -> str | None:
    """T8.5: trusted repair feedback for the activation's MOST RECENT
    §18.2-rejected ``submit_synthesis`` (its stable reason codes), or None.

    The controller persists the reason codes in the rejected outcome's
    ``result_ref``; ``machine_reason='validation_error'`` is raised only in
    the synthesis apply path, so a rejected outcome carrying a JSON list in
    ``result_ref`` is unambiguously a failed ``submit_synthesis``. The text is
    trusted server structure (rendered as row 9, not wrapped as data)."""
    row = (
        await session.execute(
            select(ActionOutcome)
            .where(
                ActionOutcome.activation_id == activation_id,
                ActionOutcome.state == "rejected",
                ActionOutcome.machine_reason == "validation_error",
            )
            .order_by(ActionOutcome.decision_number.desc(), ActionOutcome.action_key.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None or row.result_ref is None:
        return None
    try:
        reasons = json.loads(row.result_ref)
    except (TypeError, ValueError):
        return None
    if not isinstance(reasons, list) or not reasons:
        return None
    return synthesis_repair_text(reasons)


async def load_context_inputs(
    session: AsyncSession,
    *,
    room_id: str,
    run_id: str,
    activation_id: str,
    agent_id: str,
    role: Role,
    platform_instructions: str,
    action_schema: str,
) -> tuple[ContextInputs, ModelProfileVersion]:
    """Build visibility-filtered :class:`ContextInputs` for one decision.

    Returns the inputs plus the activation's frozen model profile version
    (window limits + sampling knobs for the gateway step).
    """
    is_member = await _member_of_room(session, room_id, agent_id)
    run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one()

    member = (
        await session.execute(
            select(RunMember).where(RunMember.run_id == run_id, RunMember.agent_id == agent_id)
        )
    ).scalar_one_or_none()
    if member is None:
        raise ValueError(f"agent {agent_id} is not a member of run {run_id}")

    profile: ModelProfileVersion | None = None
    if member.profile_version_id is not None:
        profile = (
            await session.execute(
                select(ModelProfileVersion).where(ModelProfileVersion.id == member.profile_version_id)
            )
        ).scalar_one_or_none()
    if profile is None:
        raise ValueError(f"agent {agent_id} has no frozen model profile version on run {run_id}")

    claims = await _visible_claims(session, room_id=room_id, agent_id=agent_id, is_member=is_member)
    posts = await _visible_posts(session, room_id=room_id, agent_id=agent_id, is_member=is_member)
    notes = await _visible_notes(session, agent_id=agent_id, room_id=room_id)
    objections = await _visible_objections(
        session,
        room_id=room_id,
        agent_id=agent_id,
        is_member=is_member,
        visible_claim_ids={c.id for c in claims},
    )
    passages = await _visible_passages(session, agent_id=agent_id, room_id=room_id, run_id=run_id)
    tool_results = await _tool_results(session, activation_id=activation_id)
    # T8.5 / §18.3: if this activation's synthesis was §18.2-rejected, feed
    # the reason codes back as trusted repair feedback so the NEXT decision
    # re-emits informed (without it the model repeats the same error until
    # the decision budget runs out — RERUN 2). Only the synthesizer can have
    # such an outcome, so the query is gated on the role (inert otherwise).
    repair_feedback = (
        await _latest_synthesis_repair(session, activation_id=activation_id)
        if role is Role.synthesizer
        else None
    )

    run_frame: dict[str, Any] = {
        "run_id": run.id,
        "phase": run.phase,
        "phase_generation": run.phase_generation,
        "round": run.round,
        "budget": run.budget,
        "spent": run.spent,
    }
    config = dict(run.config_snapshot or {})
    if isinstance(config, dict):
        run_frame["topic"] = config.get("topic", "")
        run_frame["assignment"] = config.get("assignment", "")
    else:  # pragma: no cover - config_snapshot is typed JSONB dict
        run_frame["topic"] = ""
        run_frame["assignment"] = ""
    assignment = str(run_frame.pop("assignment", "") or "") or None

    permitted = sorted(authorized_tools(role, Phase(run.phase)))

    inputs = ContextInputs(
        platform_instructions=platform_instructions,
        role_instructions=role.value,
        action_schema=action_schema,
        run_frame=run_frame,
        permitted_actions=permitted,
        resource_summary={"run_state": run.state.value},
        assignment=assignment,
        notes=notes,
        claims=claims,
        objections=objections,
        posts=posts,
        passages=passages,
        tool_results=tool_results,
        repair_feedback=repair_feedback,
    )
    return inputs, profile


def model_settings_for(profile: ModelProfileVersion) -> dict[str, Any]:
    """Sampling knobs from the frozen profile — never secrets (§10.2)."""
    return {
        "temperature": profile.temperature,
        "top_p": profile.top_p,
        "max_tokens": profile.output_limit,
        "output_mode": profile.output_mode.value,
    }
