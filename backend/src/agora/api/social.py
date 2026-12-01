"""SOC-10 — the social API surface (ADR-0061 §15 amendment row 10-11).

Wires the SOC-3->SOC-8 service layer (already constructed on ``app.state``)
to operator-facing routes. The 33 social event families already landed with
those slices; this module is their FIRST operator-facing API (the agent-side
action appliers are a separate slice per the SOC-5 house note).

10a (this commit): forum session reads — the derived status summary
(``forum_room_summary``), the renewal advisory (``can_renew``), and the
non-additive scope report (``scope_report`` over the room's scope rows).

House style (mirrors api/claims.py + api/rooms.py):
  * reads are plain GETs over ``session_scope``;
  * ``mode_enabled`` gates live in the services (they raise
    ``mode_not_enabled``);
  * missing rows are a stable 404 (``common.not_found_http``);
  * mutations (10b-10d) ride the ``Idempotency-Key`` machinery and map
    ``DomainError`` service returns through the global handler.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, NoReturn, cast

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from agora.api import common
from agora.api.schemas import (
    BallotCancelIn,
    BallotOpenIn,
    BallotVoteIn,
    BallotVoteWithdrawIn,
    ChallengeCreateIn,
    PolicyVersionCreateIn,
    ProposalCreateIn,
    ProposalReviseIn,
    ProposalSubmitIn,
    ProposalWithdrawIn,
    PublicationApproveIn,
    SdxAlertAckIn,
    SdxAppealDecideIn,
    SdxCaseActionIn,
    SdxInterventionPolicyIn,
    SdxNormsApproveIn,
    SdxRatingIn,
    SdxRoleAssignIn,
    SdxRoleEndIn,
    SdxRoleRotationPolicyIn,
)
from agora.core.budget_scopes import (
    SCOPE_AGENT_SOCIAL,
    SCOPE_ROOM_SOCIAL,
    SCOPE_SESSION,
    SCOPE_TOKENS,
)
from agora.core.errors import DomainError, ErrorCode
from agora.db.models import (
    BudgetReservation,
    Proposal,
    ReservationAllocation,
    ResourceBudgetScope,
    Room,
    RoomMember,
)
from agora.db.session import session_scope
from agora.services.budgets import scope_report
from agora.services.dynamics_policy import DynamicsPolicyService
from agora.services.forum_controls import _nonterminal_forum_session, forum_room_summary
from agora.services.forum_sessions import ForumSessionService
from agora.services.moderation import ModerationService
from agora.services.proposals_ballots import ProposalBallotService
from agora.services.research_authorizations import ResearchAuthorizationService
from agora.services.research_launch import ResearchLaunchService
from agora.services.research_publication import ResearchPublicationService
from agora.services.roles import RoleService
from agora.services.stances import StanceService
from agora.services.standing import StandingService

router = APIRouter(tags=["social"])


def _forums(request: Request) -> ForumSessionService:
    return cast(ForumSessionService, request.app.state.forum_sessions)


def _pb(request: Request) -> ProposalBallotService:
    return cast(ProposalBallotService, request.app.state.proposals_ballots)


def _authz(request: Request) -> ResearchAuthorizationService:
    return cast(ResearchAuthorizationService, request.app.state.research_authorizations)


def _launch(request: Request) -> ResearchLaunchService:
    return cast(ResearchLaunchService, request.app.state.research_launch)


def _publication(request: Request) -> ResearchPublicationService:
    return cast(ResearchPublicationService, request.app.state.research_publication)


async def _active_forum_run_id(request: Request, room_id: str) -> str | None:
    """The room's ACTIVE (nonterminal) forum-session run id, or None when the
    room is unknown / not a forum room / has no active session. Proposal +
    ballot effects resolve ``run_id`` from here — they authorize the acting
    member against the CURRENT session (``_agent_allowed``) and snapshot the
    electorate / policy from it."""
    async with session_scope(request.app.state.session_factory) as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if room is None:
            raise common.not_found_http("room")
        if room.mode.value != "open_forum":
            raise common.validation_http("room is not an open_forum room", details={"mode": room.mode.value})
        active = await _nonterminal_forum_session(session, room)
    return active.id if active is not None else None


async def _store_receipt(
    request: Request,
    *,
    command_kind: str,
    key: str,
    req_hash: str,
    body: dict[str, Any],
    status_code: int = 200,
) -> JSONResponse | None:
    """Store the operator command receipt AFTER a self-contained service effect
    commits (the 10b proposal/ballot services own their own MutationService
    transaction, so the receipt rides a separate commit — unlike commands.py,
    which stores it inside its apply closure). A concurrent same-key duplicate
    that slipped past the pre-check hits the ``uq_command_scope_key`` unique
    constraint; the winner's original response is returned (the loser's effect
    was a no-op under the service's own content-keyed idempotency)."""
    factory = request.app.state.session_factory
    try:
        async with session_scope(factory) as session:
            await common.store_command_receipt(
                session,
                effect_key=common.command_effect_key(command_kind, key),
                idempotency_key=key,
                request_hash=req_hash,
                command_kind=command_kind,
                original_response={"status_code": status_code, "body": body},
            )
        return None
    except IntegrityError:
        existing = await common.guard_idempotent(
            factory, command_kind=command_kind, idempotency_key=key, request_hash=req_hash
        )
        if existing is not None and existing.original_response is not None:
            return common.receipt_replay(existing.original_response)
        return None


# --- 10a: forum session reads ----------------------------------------------------


@router.get("/api/rooms/{room_id}/forum")
async def get_forum(room_id: str, request: Request) -> Any:
    """The forum room's derived status (§3.3, SOC-10 surfaces it): base +
    derived state, archive/renewal-hold, active/last session run ids, thread
    count. Non-forum rooms and unknown rooms are a stable 404/422 — the
    operator is never handed a misleading summary for a non-forum room."""
    async with session_scope(request.app.state.session_factory) as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if room is None:
            raise common.not_found_http("room")
        if room.mode.value != "open_forum":
            raise common.validation_http("room is not an open_forum room", details={"mode": room.mode.value})
        return await forum_room_summary(session, room)


@router.get("/api/rooms/{room_id}/forum/renewal")
async def get_forum_renewal(room_id: str, request: Request) -> Any:
    """Advisory: may this room start the next session? Wraps
    ``can_renew`` (a persistent renewal hold blocks; ``auto_renew`` must be
    on in the frozen policy; the prior session must be terminal). Pure read."""
    result = await _forums(request).can_renew(room_id=room_id)
    if isinstance(result, Exception):
        raise result
    return result


@router.post("/api/rooms/{room_id}/policy-versions", status_code=201, response_model=dict[str, Any])
async def create_policy_version(room_id: str, body: PolicyVersionCreateIn, request: Request) -> Any:
    """SOC 5.3 / ADR-0076: the operator creates the room's NEXT immutable
    policy version AND activates it atomically (create-and-activate in one
    call — the room's ``current_policy_version_id`` moves to the new row in
    the same transaction; the previous version is never edited). Only the
    OVERRIDES are supplied; every other §4.1 field keeps its default. The
    validated full policy is frozen into the NEXT session (a running session
    keeps the snapshot frozen at its creation)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.policy_version.create",
        room_id=room_id,
        input_dict={"create": body.model_dump(mode="json")},
    )
    if replay is not None:
        return replay
    # Only the fields the operator actually set (None = keep default).
    overrides = {k: v for k, v in body.model_dump(mode="json").items() if v is not None}
    result = await _forums(request).create_policy_version(
        room_id=room_id, overrides=overrides, created_by="operator"
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="social.policy_version.create",
        key=key,
        req_hash=req_hash,
        body=result,
        status_code=201,
    )
    return replay if replay is not None else result


async def _uncertain_for_scope(session: AsyncSession, scope_id: str) -> float:
    """The uncertain token actuals for ONE scope row: the distinct
    ``scope:<key>`` reservations whose uncertain flag is set AND that have an
    allocation to this scope (each uncertain operation charges a scope once).
    ``scope_uncertain_total`` sums over a run's reservations, which would
    over-count a per-scope row; this scopes to the allocations that actually
    touch the row."""
    rows = (
        (
            await session.execute(
                select(BudgetReservation.actual)
                .join(ReservationAllocation, ReservationAllocation.reservation_id == BudgetReservation.id)
                .where(
                    ReservationAllocation.scope_id == scope_id,
                    BudgetReservation.uncertain.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    total = 0.0
    for actual in rows:
        v = (actual or {}).get(SCOPE_TOKENS)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            total += float(v)
    return total


@router.get("/api/rooms/{room_id}/scope-report")
async def get_forum_scope_report(room_id: str, request: Request) -> Any:
    """The non-additive §9.2 budget report for a forum room.

    Each scope row is reported INDEPENDENTLY (``scope_report`` is single-row):
    the room-social row is the headline; the active session's row and each
    participating agent's agent-social row are the detail entries. Nested
    scopes are NEVER summed (the SOC-6 invariant — the same tokens are not
    counted four times); a client wanting a total reads the room row.

    ``uncertain`` per row is the row's own uncertain token actuals (derived
    from the row's allocations — see ``_uncertain_for_scope``)."""
    async with session_scope(request.app.state.session_factory) as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if room is None:
            raise common.not_found_http("room")
        if room.mode.value != "open_forum":
            raise common.validation_http("room is not an open_forum room", details={"mode": room.mode.value})

        # The active (nonterminal) forum session, if any (its session scope row
        # + the session run id) — the canonical helper (single source of truth).
        active = await _nonterminal_forum_session(session, room)

        room_row = (
            (
                await session.execute(
                    select(ResourceBudgetScope)
                    .where(
                        ResourceBudgetScope.scope_type == SCOPE_ROOM_SOCIAL,
                        ResourceBudgetScope.scope_key == room_id,
                    )
                    .order_by(ResourceBudgetScope.created_at.desc())
                    .limit(1)
                )
            )
            .scalars()
            .first()
        )

        entries: list[dict[str, Any]] = []
        if room_row is not None:
            entries.append(
                {
                    "scope": SCOPE_ROOM_SOCIAL,
                    "scope_id": room_row.id,
                    "key": room_id,
                    "window": [
                        room_row.window_start.isoformat() if room_row.window_start else None,
                        room_row.window_end.isoformat() if room_row.window_end else None,
                    ],
                    "report": scope_report(
                        room_row, uncertain=await _uncertain_for_scope(session, room_row.id)
                    ),
                }
            )

        # Active session's session-scope row.
        if active is not None:
            session_row = (
                (
                    await session.execute(
                        select(ResourceBudgetScope)
                        .where(
                            ResourceBudgetScope.scope_type == SCOPE_SESSION,
                            ResourceBudgetScope.scope_key == active.id,
                        )
                        .order_by(ResourceBudgetScope.created_at.desc())
                        .limit(1)
                    )
                )
                .scalars()
                .first()
            )
            if session_row is not None:
                entries.append(
                    {
                        "scope": SCOPE_SESSION,
                        "scope_id": session_row.id,
                        "key": active.id,
                        "window": [
                            session_row.window_start.isoformat() if session_row.window_start else None,
                            session_row.window_end.isoformat() if session_row.window_end else None,
                        ],
                        "report": scope_report(
                            session_row, uncertain=await _uncertain_for_scope(session, session_row.id)
                        ),
                    }
                )

        # Participating agents' agent-social rows (deterministic: ordered by
        # handle). Global-social is machine-wide (other rooms' operations), so
        # it is intentionally NOT part of a room-level report (SOC-9 D4).
        agent_ids = (
            (
                await session.execute(
                    select(RoomMember.agent_id)
                    .where(RoomMember.room_id == room_id)
                    .order_by(RoomMember.created_at)
                )
            )
            .scalars()
            .all()
        )
        for agent_id in agent_ids:
            agent_row = (
                (
                    await session.execute(
                        select(ResourceBudgetScope)
                        .where(
                            ResourceBudgetScope.scope_type == SCOPE_AGENT_SOCIAL,
                            ResourceBudgetScope.scope_key == agent_id,
                        )
                        .order_by(ResourceBudgetScope.created_at.desc())
                        .limit(1)
                    )
                )
                .scalars()
                .first()
            )
            if agent_row is not None:
                entries.append(
                    {
                        "scope": SCOPE_AGENT_SOCIAL,
                        "scope_id": agent_row.id,
                        "key": agent_id,
                        "window": [
                            agent_row.window_start.isoformat() if agent_row.window_start else None,
                            agent_row.window_end.isoformat() if agent_row.window_end else None,
                        ],
                        "report": scope_report(
                            agent_row, uncertain=await _uncertain_for_scope(session, agent_row.id)
                        ),
                    }
                )

        return {
            "room_id": room_id,
            "active_session_run_id": active.id if active is not None else None,
            "scopes": entries,
        }


# --- 10b: proposals + ballots -----------------------------------------------------
#
# The proposal/ballot services (SOC-7) are SELF-CONTAINED: each mutation runs
# its own MutationService effect internally (a content-keyed effect_key),
# returning ``dict | DomainError``. The route therefore does not own an
# ``apply()`` closure (unlike commands.py) — it resolves the acting session's
# ``run_id``, delegates, and stores the operator ``CommandReceipt`` AFTER the
# service commits (``_store_receipt``). The pre-check + receipt give the §16.2
# contract: same key + same body -> original 200; same key + changed body -> 409.
#
# Acting identity: the operator NAMES the member acting (``agent_id``); the
# service authorizes it against the current session (``_agent_allowed``) and,
# for proposals, enforces ownership. ``open/close/cancel_ballot`` are
# operator-only (no ``agent_id``).


async def _idempotency_preamble(
    request: Request, *, command_kind: str, room_id: str, input_dict: dict[str, Any]
) -> tuple[JSONResponse | None, str, str]:
    """§16.2 mutation preamble: require the key, hash the operator-visible
    input (path params + body), and resolve a replay. Returns
    ``(replay_response, key, req_hash)`` — when ``replay_response`` is not None
    the key was reused (stop and return it); otherwise proceed and store a
    receipt after the effect using ``key`` / ``req_hash``."""
    key = common.require_idempotency_key(request)
    req_hash = common.canonical_json_hash({**input_dict, "room": room_id})
    existing = await common.guard_idempotent(
        request.app.state.session_factory,
        command_kind=command_kind,
        idempotency_key=key,
        request_hash=req_hash,
    )
    replay = common.resolve_idempotency(existing, req_hash)
    return replay, key, req_hash


def _no_active_session() -> NoReturn:
    raise common.http_error(
        ErrorCode.room_not_in_state, "the room has no active forum session for this effect"
    )


@router.post("/api/rooms/{room_id}/proposals", status_code=201, response_model=dict[str, Any])
async def create_proposal(room_id: str, body: ProposalCreateIn, request: Request) -> Any:
    """§10.1: the operator submits a proposal on behalf of a member (DRAFT v1,
    SHA-256'd). The agent applier is a separate slice; this is the operator
    surface. Requires an active forum session."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.proposal.create",
        room_id=room_id,
        input_dict={"create": body.model_dump(mode="json")},
    )
    if replay is not None:
        return replay
    run_id = await _active_forum_run_id(request, room_id)
    if run_id is None:
        _no_active_session()
    result = await _pb(request).create_proposal(
        room_id=room_id,
        run_id=run_id,
        agent_id=body.agent_id,
        payload=body.content.model_dump(mode="json"),
        origin_thread_id=body.origin_thread_id,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="social.proposal.create",
        key=key,
        req_hash=req_hash,
        body=result,
        status_code=201,
    )
    return replay if replay is not None else result


@router.get("/api/rooms/{room_id}/proposals", response_model=list[dict[str, Any]])
async def list_proposals(
    room_id: str,
    request: Request,
    state: str | None = Query(default=None, max_length=16),
    author: str | None = Query(default=None, max_length=64, alias="author_id"),
) -> Any:
    """Read side: the room's proposals (filter by lifecycle state and/or
    author). Lightweight projection — full content via the per-proposal GET."""
    async with session_scope(request.app.state.session_factory) as session:
        room = (await session.execute(select(Room).where(Room.id == room_id))).scalar_one_or_none()
        if room is None:
            raise common.not_found_http("room")
        if room.mode.value != "open_forum":
            raise common.validation_http("room is not an open_forum room", details={"mode": room.mode.value})
        stmt = select(Proposal).where(Proposal.room_id == room_id)
        if state is not None:
            stmt = stmt.where(Proposal.lifecycle_state == state)
        if author is not None:
            stmt = stmt.where(Proposal.author_id == author)
        rows = (await session.execute(stmt.order_by(Proposal.created_at.desc(), Proposal.id))).scalars().all()
        return [
            {
                "proposal_id": p.id,
                "author_id": p.author_id,
                "current_version": p.current_version,
                "state": p.lifecycle_state,
                "active_ballot_id": p.active_ballot_id,
                "last_completed_ballot_id": p.last_completed_ballot_id,
                "created_at": p.created_at,
            }
            for p in rows
        ]


@router.get("/api/rooms/{room_id}/proposals/{proposal_id}", response_model=dict[str, Any])
async def get_proposal(room_id: str, proposal_id: str, request: Request) -> Any:
    """Read side: the proposal + current content + derived execution state
    (SOC-8 source)."""
    result = await _pb(request).get_proposal(proposal_id=proposal_id)
    if isinstance(result, DomainError):
        raise result
    return result


@router.post("/api/rooms/{room_id}/proposals/{proposal_id}/submit", response_model=dict[str, Any])
async def submit_proposal(room_id: str, proposal_id: str, body: ProposalSubmitIn, request: Request) -> Any:
    """§10.1: DRAFT -> DISCUSSION (the named author; the service enforces
    ownership + state)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.proposal.submit",
        room_id=room_id,
        input_dict={"submit": {"proposal_id": proposal_id, "agent_id": body.agent_id}},
    )
    if replay is not None:
        return replay
    run_id = await _active_forum_run_id(request, room_id)
    if run_id is None:
        _no_active_session()
    result = await _pb(request).submit_proposal(
        proposal_id=proposal_id, run_id=run_id, agent_id=body.agent_id
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request, command_kind="social.proposal.submit", key=key, req_hash=req_hash, body=result
    )
    return replay if replay is not None else result


@router.post("/api/rooms/{room_id}/proposals/{proposal_id}/revise", response_model=dict[str, Any])
async def revise_proposal(room_id: str, proposal_id: str, body: ProposalReviseIn, request: Request) -> Any:
    """§10.1: revise to a NEW DRAFT version (owner; CAS on expected_version)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.proposal.revise",
        room_id=room_id,
        input_dict={"revise": {"proposal_id": proposal_id, **body.model_dump(mode="json")}},
    )
    if replay is not None:
        return replay
    run_id = await _active_forum_run_id(request, room_id)
    if run_id is None:
        _no_active_session()
    content = {
        "title": body.title,
        "question": body.question,
        "motivation": body.motivation,
        "expected_value": body.expected_value,
        "scope": body.scope,
        "suggested_method": body.suggested_method,
        "requested_outcome": body.requested_outcome,
        "known_objections": body.known_objections,
        "evidence_refs": body.evidence_refs,
        "suggested_agent_handles": body.suggested_agent_handles,
        "requested_mode": body.requested_mode,
    }
    result = await _pb(request).revise_proposal(
        proposal_id=proposal_id,
        run_id=run_id,
        agent_id=body.agent_id,
        payload=content,
        rationale=body.rationale,
        expected_version=body.expected_version,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request, command_kind="social.proposal.revise", key=key, req_hash=req_hash, body=result
    )
    return replay if replay is not None else result


@router.post("/api/rooms/{room_id}/proposals/{proposal_id}/withdraw", response_model=dict[str, Any])
async def withdraw_proposal(
    room_id: str, proposal_id: str, body: ProposalWithdrawIn, request: Request
) -> Any:
    """§10.1: WITHDRAWN (owner + DRAFT/DISCUSSION + no open ballot)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.proposal.withdraw",
        room_id=room_id,
        input_dict={
            "withdraw": {
                "proposal_id": proposal_id,
                "agent_id": body.agent_id,
                "rationale": body.rationale,
            }
        },
    )
    if replay is not None:
        return replay
    run_id = await _active_forum_run_id(request, room_id)
    if run_id is None:
        _no_active_session()
    result = await _pb(request).withdraw_proposal(
        proposal_id=proposal_id, run_id=run_id, agent_id=body.agent_id, rationale=body.rationale
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request, command_kind="social.proposal.withdraw", key=key, req_hash=req_hash, body=result
    )
    return replay if replay is not None else result


@router.post(
    "/api/rooms/{room_id}/proposals/{proposal_id}/ballots", status_code=201, response_model=dict[str, Any]
)
async def open_ballot(room_id: str, proposal_id: str, body: BallotOpenIn, request: Request) -> Any:
    """§10.2: OPEN a ballot on a DISCUSSION proposal (operator-only). Snapshots
    the eligible electorate + the exact policy at opening."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.ballot.open",
        room_id=room_id,
        input_dict={"open": {"proposal_id": proposal_id, "duration_seconds": body.duration_seconds}},
    )
    if replay is not None:
        return replay
    run_id = await _active_forum_run_id(request, room_id)
    if run_id is None:
        _no_active_session()
    result = await _pb(request).open_ballot(
        proposal_id=proposal_id, run_id=run_id, duration_seconds=body.duration_seconds
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request, command_kind="social.ballot.open", key=key, req_hash=req_hash, body=result, status_code=201
    )
    return replay if replay is not None else result


@router.get("/api/rooms/{room_id}/ballots/{ballot_id}", response_model=dict[str, Any])
async def get_ballot_state(room_id: str, ballot_id: str, request: Request) -> Any:
    """Read side: the ballot's active-vote tally + electorate size (SOC 10.2
    public votes)."""
    result = await _pb(request).get_ballot_state(ballot_id=ballot_id)
    if isinstance(result, DomainError):
        raise result
    return asdict(result)


@router.post("/api/rooms/{room_id}/ballots/{ballot_id}/votes", response_model=dict[str, Any])
async def cast_ballot(room_id: str, ballot_id: str, body: BallotVoteIn, request: Request) -> Any:
    """§10.2: cast/CHANGE one member's vote on an OPEN ballot (DB time is
    authoritative for the window)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.ballot.vote",
        room_id=room_id,
        input_dict={
            "vote": {
                "ballot_id": ballot_id,
                "agent_id": body.agent_id,
                "choice": body.choice,
                "rationale": body.rationale,
                "expected_vote_revision": body.expected_vote_revision,
            }
        },
    )
    if replay is not None:
        return replay
    run_id = await _active_forum_run_id(request, room_id)
    if run_id is None:
        _no_active_session()
    result = await _pb(request).cast_ballot(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=body.agent_id,
        choice=body.choice,
        rationale=body.rationale,
        expected_vote_revision=body.expected_vote_revision,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request, command_kind="social.ballot.vote", key=key, req_hash=req_hash, body=result
    )
    return replay if replay is not None else result


@router.post(
    "/api/rooms/{room_id}/ballots/{ballot_id}/votes/{agent_id}/withdraw", response_model=dict[str, Any]
)
async def withdraw_ballot_vote(
    room_id: str, ballot_id: str, agent_id: str, body: BallotVoteWithdrawIn, request: Request
) -> Any:
    """§10.2: withdraw one member's vote (open ballot only)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.ballot.vote_withdraw",
        room_id=room_id,
        input_dict={
            "vote_withdraw": {
                "ballot_id": ballot_id,
                "agent_id": agent_id,
                "rationale": body.rationale,
                "expected_vote_revision": body.expected_vote_revision,
            }
        },
    )
    if replay is not None:
        return replay
    run_id = await _active_forum_run_id(request, room_id)
    if run_id is None:
        _no_active_session()
    result = await _pb(request).withdraw_ballot_vote(
        ballot_id=ballot_id,
        run_id=run_id,
        agent_id=agent_id,
        rationale=body.rationale,
        expected_vote_revision=body.expected_vote_revision,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request, command_kind="social.ballot.vote_withdraw", key=key, req_hash=req_hash, body=result
    )
    return replay if replay is not None else result


@router.post("/api/rooms/{room_id}/ballots/{ballot_id}/close", response_model=dict[str, Any])
async def close_ballot(room_id: str, ballot_id: str, request: Request) -> Any:
    """§10.3: normal closure AT/AFTER the deadline (a system timer or operator
    request). Early closure is denied — the operator cancels, not declares
    victory."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.ballot.close",
        room_id=room_id,
        input_dict={"close": {"ballot_id": ballot_id}},
    )
    if replay is not None:
        return replay
    result = await _pb(request).close_ballot(ballot_id=ballot_id)
    if isinstance(result, DomainError):
        raise result
    body = asdict(result)
    replay = await _store_receipt(
        request, command_kind="social.ballot.close", key=key, req_hash=req_hash, body=body
    )
    return replay if replay is not None else body


@router.post("/api/rooms/{room_id}/ballots/{ballot_id}/cancel", response_model=dict[str, Any])
async def cancel_ballot(room_id: str, ballot_id: str, body: BallotCancelIn, request: Request) -> Any:
    """§10.4: the OPERATOR cancels an open ballot (existing votes stay history;
    the proposal returns to DISCUSSION so it may be revised)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.ballot.cancel",
        room_id=room_id,
        input_dict={"cancel": {"ballot_id": ballot_id, "rationale": body.rationale}},
    )
    if replay is not None:
        return replay
    result = await _pb(request).cancel_ballot(ballot_id=ballot_id, rationale=body.rationale)
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request, command_kind="social.ballot.cancel", key=key, req_hash=req_hash, body=result
    )
    return replay if replay is not None else result


# --- 10c: research authorization + launch ----------------------------------------
#
# The research_authorizations + research_launch services (SOC-8) are
# SELF-CONTAINED like the proposal/ballot services: each mutation runs its own
# MutationService effect (a content-keyed effect_key) and resolves its own room
# from the proposal / authorization, so the route takes NO run_id and does not
# own an apply() closure. The room path param is the operator's addressing
# surface; the service's authoritative room check is the real authority.
#
# The hybrid launch bridge is gated on AGORA_SOC_HYBRID_ENABLED (SOC-G4,
# default off until G2 accepted): the four mutation routes RAISE the
# mode_not_enabled gate (a 422 via the DomainError handler) while reads stay
# ungated. open/close/cancel are operator-only; confirm/revoke/launch likewise
# take no agent_id (the operator is the actor).


@router.post("/api/rooms/{room_id}/research/challenges", status_code=201, response_model=dict[str, Any])
async def create_research_challenge(room_id: str, body: ChallengeCreateIn, request: Request) -> Any:
    """§11.1: create the pending launch draft from a RECOMMENDED proposal
    (config scope — no room-local event). The launch spec is validated at the
    edge (422) and again authoritatively by the service."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.research.challenge",
        room_id=room_id,
        input_dict={"challenge": body.model_dump(mode="json")},
    )
    if replay is not None:
        return replay
    result = await _authz(request).create_challenge(
        proposal_id=body.proposal_id, spec=body.spec.model_dump(mode="json")
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="social.research.challenge",
        key=key,
        req_hash=req_hash,
        body=asdict(result),
        status_code=201,
    )
    return replay if replay is not None else asdict(result)


@router.post(
    "/api/rooms/{room_id}/research/challenges/{challenge_id}/confirm",
    response_model=dict[str, Any],
)
async def confirm_research_challenge(room_id: str, challenge_id: str, request: Request) -> Any:
    """§11.1: re-resolve the exact draft + create the PENDING authorization
    (the ``research.authorization_created`` room event). Operator-only."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.research.confirm",
        room_id=room_id,
        input_dict={"confirm": {"challenge_id": challenge_id}},
    )
    if replay is not None:
        return replay
    result = await _authz(request).confirm_challenge(challenge_id=challenge_id)
    if isinstance(result, DomainError):
        raise result
    body = asdict(result)
    replay = await _store_receipt(
        request, command_kind="social.research.confirm", key=key, req_hash=req_hash, body=body
    )
    return replay if replay is not None else body


@router.get(
    "/api/rooms/{room_id}/research/authorizations/{authorization_id}",
    response_model=dict[str, Any],
)
async def get_research_authorization(room_id: str, authorization_id: str, request: Request) -> Any:
    """Read side: the authorization (state, launch payload, consumed launch)."""
    result = await _authz(request).get_authorization(authorization_id=authorization_id)
    if result is None:
        raise common.not_found_http("research_authorization")
    return result


@router.post(
    "/api/rooms/{room_id}/research/authorizations/{authorization_id}/revoke",
    response_model=dict[str, Any],
)
async def revoke_research_authorization(room_id: str, authorization_id: str, request: Request) -> Any:
    """§11.1: revoke a PENDING authorization before consumption
    (``research.authorization_revoked``). Operator-only."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.research.revoke",
        room_id=room_id,
        input_dict={"revoke": {"authorization_id": authorization_id}},
    )
    if replay is not None:
        return replay
    result = await _authz(request).revoke_authorization(authorization_id=authorization_id)
    if isinstance(result, DomainError):
        raise result
    body = asdict(result)
    replay = await _store_receipt(
        request, command_kind="social.research.revoke", key=key, req_hash=req_hash, body=body
    )
    return replay if replay is not None else body


@router.post(
    "/api/rooms/{room_id}/research/authorizations/{authorization_id}/launch",
    status_code=201,
    response_model=dict[str, Any],
)
async def launch_research(room_id: str, authorization_id: str, request: Request) -> Any:
    """§11.2: consume a PENDING authorization into a child room + run in one
    atomic two-room transaction (``research.launched``). Operator-only. A
    §11.5 launch failure is a 422 (the authorization stays pending)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.research.launch",
        room_id=room_id,
        input_dict={"launch": {"authorization_id": authorization_id}},
    )
    if replay is not None:
        return replay
    result = await _launch(request).launch(authorization_id=authorization_id)
    if isinstance(result, DomainError):
        raise result
    body = asdict(result)
    replay = await _store_receipt(
        request, command_kind="social.research.launch", key=key, req_hash=req_hash, body=body, status_code=201
    )
    return replay if replay is not None else body


@router.get("/api/rooms/{room_id}/research/launches", response_model=list[dict[str, Any]])
async def list_research_launches(
    room_id: str, request: Request, authorization_id: str = Query(min_length=1)
) -> Any:
    """Read side: the launches for an authorization (requested/launched/failed)."""
    return await _launch(request).launches_for_authorization(authorization_id=authorization_id)


@router.get("/api/rooms/{room_id}/research/launches/{launch_id}", response_model=dict[str, Any])
async def get_research_launch(room_id: str, launch_id: str, request: Request) -> Any:
    """Read side: a single launch (status + child room/run ids)."""
    result = await _launch(request).get_launch(launch_id=launch_id)
    if result is None:
        raise common.not_found_http("research_launch")
    return result


# --- 10d: research publication ----------------------------------------------------
#
# The research_publication service (SOC-8 8d) is SELF-CONTAINED like the other
# SOC-8 services: approve + publish each run their own MutationService effect
# (content-keyed) and resolve their own room from the launch / publication, so
# the route takes NO run_id and owns no apply() closure. approve revalidates the
# source at approval time and freezes ONE manifest + SHA-256 (state pending);
# publish authors the deterministic research_result post from that FROZEN
# manifest (never the live artifact). Both RAISE the mode_not_enabled gate (the
# §21.5/SOC-G4 fail-closed circuit breaker) while the reads stay ungated —
# mirroring the 10c authorization/launch routes.


@router.post(
    "/api/rooms/{room_id}/research/launches/{launch_id}/publications/approve",
    response_model=dict[str, Any],
)
async def approve_research_publication(
    room_id: str, launch_id: str, body: PublicationApproveIn, request: Request
) -> Any:
    """§12: approve publication of a child artifact — revalidate the source,
    freeze ONE immutable manifest + SHA-256 (state pending), emit
    ``research.publication_approved`` on the origin room. Operator-only."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.research.publication_approve",
        room_id=room_id,
        input_dict={"approve": {"launch_id": launch_id, "artifact_id": body.artifact_id}},
    )
    if replay is not None:
        return replay
    result = await _publication(request).approve_publication(
        launch_id=launch_id, artifact_id=body.artifact_id
    )
    if isinstance(result, DomainError):
        raise result
    body_out = asdict(result)
    replay = await _store_receipt(
        request,
        command_kind="social.research.publication_approve",
        key=key,
        req_hash=req_hash,
        body=body_out,
    )
    return replay if replay is not None else body_out


@router.post(
    "/api/rooms/{room_id}/research/publications/{publication_id}/publish",
    response_model=dict[str, Any],
)
async def publish_research_result(room_id: str, publication_id: str, request: Request) -> Any:
    """§12: author the deterministic research_result post from the FROZEN
    manifest, bind it, flip the publication to published, emit
    ``research.result_published`` on the origin room. Operator-only."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="social.research.result_publish",
        room_id=room_id,
        input_dict={"publish": {"publication_id": publication_id}},
    )
    if replay is not None:
        return replay
    result = await _publication(request).publish_result(publication_id=publication_id)
    if isinstance(result, DomainError):
        raise result
    body_out = asdict(result)
    replay = await _store_receipt(
        request,
        command_kind="social.research.result_publish",
        key=key,
        req_hash=req_hash,
        body=body_out,
    )
    return replay if replay is not None else body_out


@router.get(
    "/api/rooms/{room_id}/research/launches/{launch_id}/publications",
    response_model=list[dict[str, Any]],
)
async def list_research_publications(room_id: str, launch_id: str, request: Request) -> Any:
    """Read side: the publications for a launch (pending/published)."""
    return await _publication(request).publications_for_launch(launch_id=launch_id)


@router.get(
    "/api/rooms/{room_id}/research/publications/{publication_id}",
    response_model=dict[str, Any],
)
async def get_research_publication(room_id: str, publication_id: str, request: Request) -> Any:
    """Read side: a single publication (manifest, sha, bound post, state)."""
    result = await _publication(request).get_publication(publication_id=publication_id)
    if result is None:
        raise common.not_found_http("research_publication")
    return result


# --- SDX S1 (ADR-SDX-001): participation roles (spec §11.2, §14.5) --------------


def _role_svc(request: Request) -> RoleService:
    return cast(RoleService, request.app.state.roles)


@router.get("/api/rooms/{room_id}/roles", response_model=dict[str, Any])
async def role_roster(room_id: str, request: Request) -> Any:
    """Spec §13: room role roster (active + pending assignments)."""
    return await _role_svc(request).roster(request, room_id)


@router.post("/api/rooms/{room_id}/roles", status_code=201, response_model=dict[str, Any])
async def assign_role(room_id: str, body: SdxRoleAssignIn, request: Request) -> Any:
    """Spec §11.2: operator role assignment. Takes effect at the next
    forum-session boundary (T-SDX-02)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="sdx.role.assign",
        room_id=room_id,
        input_dict={"assign": body.model_dump(mode="json")},
    )
    if replay is not None:
        return replay
    result = await _role_svc(request).assign(
        room_id=room_id,
        agent_id=body.agent_id,
        role_key=body.role_key,
        key=key,
        req_hash=req_hash,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="sdx.role.assign",
        key=key,
        req_hash=req_hash,
        body=result,
        status_code=201,
    )
    return replay if replay is not None else result


@router.post("/api/rooms/{room_id}/roles/{assignment_id}/end", response_model=dict[str, Any])
async def end_role(room_id: str, assignment_id: str, body: SdxRoleEndIn, request: Request) -> Any:
    """Spec §11.2: end an active role assignment (append + end, never delete)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="sdx.role.end",
        room_id=room_id,
        input_dict={"end": body.model_dump(mode="json"), "assignment_id": assignment_id},
    )
    if replay is not None:
        return replay
    result = await _role_svc(request).end(
        room_id=room_id,
        assignment_id=assignment_id,
        reason=body.reason,
        key=key,
        req_hash=req_hash,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="sdx.role.end",
        key=key,
        req_hash=req_hash,
        body=result,
    )
    return replay if replay is not None else result


# --- SDX S1 (ADR-SDX-001): role rotation policies (spec §11.2, §13, T1.6) -----


@router.get("/api/rooms/{room_id}/role-rotation-policies")
async def list_rotation_policies(room_id: str, request: Request) -> Any:
    """Approved rotation-policy versions for the room (newest per role first)."""
    return await _role_svc(request).list_rotation_policies(request, room_id)


@router.post("/api/rooms/{room_id}/role-rotation-policies", status_code=201)
async def approve_rotation_policy(room_id: str, body: SdxRoleRotationPolicyIn, request: Request) -> Any:
    """§11.2: approve a NEW version of a role's rotation policy (operator).
    Takes effect at the next session boundary; the selector itself is the
    deterministic core (least-represented family first, seeded tiebreak)."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="sdx.role.policy",
        room_id=room_id,
        input_dict={"approve_policy": body.model_dump(mode="json")},
    )
    if replay is not None:
        return replay
    result = await _role_svc(request).approve_rotation_policy(
        room_id=room_id, role_key=body.role_key, rule=body.rule, key=key, req_hash=req_hash
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="sdx.role.policy",
        key=key,
        req_hash=req_hash,
        body=result,
        status_code=201,
    )
    return replay if replay is not None else result


# --- SDX S2 (ADR-SDX-005/006): stances + sealed ballots (spec §13, §6.3) -------
#
# The declare/revise MUTATION surface is the agent action path (forum
# controller appliers, wired in workflow.py) — this module exposes the
# operator-facing READ surface. Visibility is the T-SDX-13 line: the operator
# console (requester_agent_id=None) sees every row including the full sealed
# payload; an agent id would hide every OTHER agent's sealed row, so the
# agent-facing read is the context builder, not this route.


def _stance_svc(request: Request) -> StanceService:
    return cast(StanceService, request.app.state.stances)


@router.get("/api/targets/{kind}/{id}/stances", response_model=dict[str, Any])
async def list_stances(
    kind: str,
    id: str,
    request: Request,
    room_id: str | None = Query(default=None),
) -> Any:
    """Spec §13 ``GET /targets/{kind}/{id}/stances``: a target's current
    stances + full revision history. Operator console sees everything
    (including revealed sealed payload); ``room_id`` narrows the scope."""
    return await _stance_svc(request).list_stances(
        request, target_kind=kind, target_id=id, room_id=room_id, requester_agent_id=None
    )


@router.get("/api/rooms/{room_id}/ballots/{ballot_id}/seal-status", response_model=dict[str, Any])
async def ballot_seal_status(room_id: str, ballot_id: str, request: Request) -> Any:
    """Spec §6.3/§13 (operator console): the ballot's sealed-phase window,
    reveal state and sealed-stance count (ADR-SDX-006)."""
    result = await _stance_svc(request).seal_status(request, ballot_id=ballot_id)
    if isinstance(result, DomainError):
        raise result
    return result


# --- SDX S3 (ADR-SDX-007): intervention policy + dynamics observability -------
#
# Operator-facing surface for the social-dynamics extension (spec §9.1
# dashboard, §13 reads, T3.4 policy + T3.5 A/B modes). Reads are flag-gated
# in the service (they raise ``mode_not_enabled`` when
# ``AGORA_FEATURE_SOCIAL_DYNAMICS`` is off — the single switch, spec §10.3).
# Mutations (policy approval + alert triage) ride the ``Idempotency-Key``
# machinery and map a ``DomainError`` service return through the global
# handler, exactly like the S1/S2 routes above.


def _dynamics_svc(request: Request) -> DynamicsPolicyService:
    return cast(DynamicsPolicyService, request.app.state.dynamics_policy)


@router.get("/api/rooms/{room_id}/dynamics/summary", response_model=dict[str, Any])
async def dynamics_summary(room_id: str, request: Request) -> Any:
    """Spec §9.1/§13 (operator console): the room's CURRENT dynamics — latest
    metric values, the open alerts, the active intervention effects, and the
    lineage composition. Flag-gated (``mode_not_enabled`` when off)."""
    return await _dynamics_svc(request).summary(request, room_id)


@router.get("/api/rooms/{room_id}/dynamics/metrics", response_model=dict[str, Any])
async def dynamics_metrics(
    room_id: str,
    request: Request,
    metric: str | None = Query(default=None, max_length=48),
    scope: str | None = Query(default=None, max_length=16),
    limit: int = Query(default=50, ge=1, le=500),
    cursor: str | None = Query(default=None, max_length=64),
) -> Any:
    """Spec §13: the metric time series (the immutable snapshot rows, newest
    first). ``metric`` / ``scope`` narrow the series; the house §16.2 envelope
    (default 50, max 500, opaque ``next_cursor`` / ``has_more``)."""
    return await _dynamics_svc(request).metrics(
        request, room_id, metric=metric, scope=scope, limit=limit, cursor=cursor
    )


@router.get("/api/rooms/{room_id}/dynamics/alerts", response_model=dict[str, Any])
async def dynamics_alerts(
    room_id: str,
    request: Request,
    status: str | None = Query(default=None, max_length=16),
) -> Any:
    """Spec §13: the room's alert list (all lifecycle statuses by default,
    ``status`` filters to one). The durable trail is the
    ``dynamics.alert_opened/closed`` event stream; this is the current-state
    view."""
    return await _dynamics_svc(request).alerts(request, room_id, status=status)


@router.post(
    "/api/rooms/{room_id}/dynamics/alerts/{alert_id}/ack",
    status_code=200,
    response_model=dict[str, Any],
)
async def dynamics_alert_ack(room_id: str, alert_id: str, body: SdxAlertAckIn, request: Request) -> Any:
    """Spec §13: operator triage of a dynamics alert — ``acknowledge`` (keep
    open, seen) or ``resolve`` (clear the condition; any live effect the alert
    still owns is deactivated). Requires an Idempotency-Key."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="sdx.alert.ack",
        room_id=room_id,
        input_dict={"alert_id": alert_id, "action": body.action},
    )
    if replay is not None:
        return replay
    result = await _dynamics_svc(request).ack_alert(
        room_id=room_id, alert_id=alert_id, action=body.action, key=key, req_hash=req_hash
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="sdx.alert.ack",
        key=key,
        req_hash=req_hash,
        body=result,
        status_code=200,
    )
    return replay if replay is not None else result


@router.get("/api/rooms/{room_id}/intervention-policy", response_model=dict[str, Any])
async def intervention_policy_list(room_id: str, request: Request) -> Any:
    """Spec §13 / T3.4: the room's intervention-policy versions (newest
    first) + the current (highest) version. Append-only — a wording or
    threshold change is a NEW version (spec §7.3)."""
    return await _dynamics_svc(request).list_policies(request, room_id)


@router.post(
    "/api/rooms/{room_id}/intervention-policy",
    status_code=201,
    response_model=dict[str, Any],
)
async def intervention_policy_approve(room_id: str, body: SdxInterventionPolicyIn, request: Request) -> Any:
    """Spec §13 / T3.4: the operator approves a NEW version of the room's
    intervention policy (append-only, never an edit — spec §7.3). Emits
    ``sdx.policy.approved``; the dynamics engine reads the highest version
    each pass. Requires an Idempotency-Key."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="sdx.intervention_policy",
        room_id=room_id,
        input_dict=body.model_dump(mode="json"),
    )
    if replay is not None:
        return replay
    result = await _dynamics_svc(request).approve_policy(
        room_id=room_id,
        rules=body.rules,
        evaluation_mode=body.evaluation_mode,
        seed=body.seed,
        key=key,
        req_hash=req_hash,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="sdx.intervention_policy",
        key=key,
        req_hash=req_hash,
        body=result,
        status_code=201,
    )
    return replay if replay is not None else result


@router.get("/api/rooms/{room_id}/dynamics/graph", response_model=dict[str, Any])
async def dynamics_graph(room_id: str, request: Request) -> Any:
    """Spec §9.1/§13 (T3.6 graph UI): the interaction graph — nodes (agents,
    colored by declared lineage family + outlined by protocol role) and
    weighted, typed edges, plus the deterministic Louvain community partition.
    Pure read over the worker's projection (no model, no recompute)."""
    return await _dynamics_svc(request).graph(request, room_id)


# --- SDX S4 (ADR-SDX-008): moderation norms + queue (spec §11.2 / §13) ----------
#
# The operator console surface for moderation (T4.1 norms, T4.7 queue).
# Reads are flag-gated in the service (``mode_not_enabled`` when the single
# switch is off — spec §10.3); the three mutations ride the Idempotency-Key
# machinery and map a ``DomainError`` service return through the global
# handler, exactly like the S1/S2/S3 routes above. The case/action/appeal
# routes are case-scoped (no room in the path) — the service resolves the
# room from the row.


def _moderation_svc(request: Request) -> ModerationService:
    return cast(ModerationService, request.app.state.moderation)


@router.get("/api/rooms/{room_id}/norms", response_model=dict[str, Any])
async def list_norms(room_id: str, request: Request) -> Any:
    """Spec §13 ``GET /rooms/{id}/norms`` (T4.1): the room's norms versions.
    The latest immutable version (the operator-approved body + its catalog
    norm keys) — ``norms: null`` when none is approved yet. Flag-gated."""
    result = await _moderation_svc(request).get_norms(room_id=room_id)
    if isinstance(result, DomainError):
        raise result
    return {"room_id": room_id, "norms": result}


@router.post("/api/rooms/{room_id}/norms", status_code=201, response_model=dict[str, Any])
async def approve_norms(room_id: str, body: SdxNormsApproveIn, request: Request) -> Any:
    """Spec §11.2/§13 (T4.1): approve a NEW immutable norms version.
    Append-only (a wording change is a new version, never an edit); takes
    effect for the screen + reviewer context from the next tick."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="sdx.norms.approve",
        room_id=room_id,
        input_dict={"approve_norms": body.model_dump(mode="json")},
    )
    if replay is not None:
        return replay
    result = await _moderation_svc(request).approve_norms(
        room_id=room_id,
        body_md=body.body_md,
        norm_keys=body.norm_keys,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="sdx.norms.approve",
        key=key,
        req_hash=req_hash,
        body=result,
        status_code=201,
    )
    return replay if replay is not None else result


@router.get("/api/rooms/{room_id}/moderation/cases", response_model=dict[str, Any])
async def list_moderation_cases(
    room_id: str,
    request: Request,
    status: str | None = Query(default=None, max_length=16),
) -> Any:
    """Spec §13 (T4.7): the room's moderation queue (the case table — spec
    §14.4): target preview with the FULL content (even tombstoned), norm
    key, signals (similarity evidence), flagger families, reviewer,
    same-family flag, finding, sanction and appeal state. ``status``
    filters to one lifecycle state; newest first. Flag-gated."""
    result = await _moderation_svc(request).list_cases(room_id=room_id, status=status)
    if isinstance(result, DomainError):
        raise result
    return {"room_id": room_id, "cases": result, "count": len(result)}


@router.post("/api/moderation/cases/{case_id}/actions", response_model=dict[str, Any])
async def moderation_case_action(case_id: str, body: SdxCaseActionIn, request: Request) -> Any:
    """Spec §11.2/§13 (T4.7): the operator applies one ladder sanction (or
    ``reverse``) to a case's target. The reason is REQUIRED and audited
    (spec §14.4). The room is resolved from the case row."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="sdx.moderation.case_action",
        room_id=case_id,
        input_dict={"case_id": case_id, "action": body.model_dump(mode="json")},
    )
    if replay is not None:
        return replay
    result = await _moderation_svc(request).operator_action(
        room_id=None,
        case_id=case_id,
        sanction=body.sanction,
        reason=body.reason,
        effect_key=key,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="sdx.moderation.case_action",
        key=key,
        req_hash=req_hash,
        body=result,
    )
    return replay if replay is not None else result


@router.post("/api/moderation/appeals/{appeal_id}:decide", response_model=dict[str, Any])
async def moderation_appeal_decide(appeal_id: str, body: SdxAppealDecideIn, request: Request) -> Any:
    """Spec §11.2/§13 (T4.6/T4.7): the operator upholds or reverses a filed
    appeal (reversal restores the content-state projection + re-evaluates
    every flagger's bad-flag cooldown). Appeal-scoped — the room is resolved
    through the appeal's case."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="sdx.moderation.appeal_decide",
        room_id=appeal_id,
        input_dict={"appeal_id": appeal_id, "outcome": body.outcome},
    )
    if replay is not None:
        return replay
    result = await _moderation_svc(request).operator_decide_appeal(
        room_id=None,
        appeal_id=appeal_id,
        outcome=body.outcome,
        effect_key=key,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="sdx.moderation.appeal_decide",
        key=key,
        req_hash=req_hash,
        body=result,
    )
    return replay if replay is not None else result


# --- SDX S5 (ADR-SDX-011): standing + operator ratings (spec §9.2 / §13 / §14.5) --
#
# Operator console surface for standing: the LATEST deterministic standing
# snapshot per agent (axes as counts + bounded rates + sample sizes; no
# composite score, no composite sort), the operator's 3-point content ratings
# (never shown to agents, never feed standing), and the §9.3 intervention
# A/B evaluation report (Markdown). All reads are flag-gated in the service
# (``validation_error`` when the single SDX switch is off — spec §10.3); the
# rating mutation rides the Idempotency-Key machinery like the S4 routes.


def _standing_svc(request: Request) -> StandingService:
    return cast(StandingService, request.app.state.standing)


@router.get("/api/rooms/{room_id}/standing", response_model=dict[str, Any])
async def list_standing(room_id: str, request: Request) -> Any:
    """Spec §13 ``GET /rooms/{id}/standing`` (T5.1): the room's LATEST standing
    snapshot per agent — axes as counts and bounded rates with sample sizes.
    No combined score and no sorting by a composite (spec §14.5). Flag-gated."""
    result = await _standing_svc(request).standing(room_id=room_id)
    if isinstance(result, DomainError):
        raise result
    return result


@router.post("/api/ratings", status_code=201, response_model=dict[str, Any])
async def create_rating(body: SdxRatingIn, request: Request) -> Any:
    """Spec §13 ``POST /ratings`` (T5.4): record one operator 3-point content
    rating for a post or thread digest. Append-only (the current rating is the
    latest by ``rated_at``); never shown to agents and never feeds standing
    (offline evaluation only — spec §9.2). Flag-gated."""
    replay, key, req_hash = await _idempotency_preamble(
        request,
        command_kind="sdx.ratings.record",
        room_id=body.room_id,
        input_dict={"record_rating": body.model_dump(mode="json")},
    )
    if replay is not None:
        return replay
    result = await _standing_svc(request).rate(
        room_id=body.room_id,
        target_kind=body.target_kind,
        target_id=body.target_id,
        rating=body.rating,
    )
    if isinstance(result, DomainError):
        raise result
    replay = await _store_receipt(
        request,
        command_kind="sdx.ratings.record",
        key=key,
        req_hash=req_hash,
        body=result,
        status_code=201,
    )
    return replay if replay is not None else result


@router.get("/api/rooms/{room_id}/dynamics/eval-report", response_model=dict[str, Any])
async def eval_report(
    room_id: str,
    request: Request,
    from_ts: str | None = Query(default=None, alias="from", max_length=40),
    to_ts: str | None = Query(default=None, alias="to", max_length=40),
) -> Any:
    """Spec §13 ``GET /rooms/{id}/dynamics/eval-report?from=&to=`` (T5.4 /
    T-SDX-48): the §9.3 intervention A/B report (Markdown) comparing on vs off
    forum sessions. States sample sizes; never claims significance when
    sessions per arm < ``min_sessions_per_arm``. Flag-gated."""
    result = await _standing_svc(request).eval_report(room_id, from_ts=from_ts, to_ts=to_ts)
    if isinstance(result, DomainError):
        raise result
    return result
