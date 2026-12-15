"""SOC 7.1-7.4 — proposals and ballots service (SOC 1.0 §10, ADR-0061).

Two separate state machines, per §10.1 (deliberation vs execution):

* Proposal lifecycle: ``DRAFT -> DISCUSSION -> BALLOT_OPEN ->
  RECOMMENDED | REJECTED | EXPIRED``, with ``WITHDRAWN`` allowed before an
  open ballot. Rejected/expired/recommended proposals WITHOUT a
  pending/consumed launch authorization may be revised to a new DRAFT
  version; prior versions/ballots remain history.
* Execution state (§10.1) is DERIVED from authorization/launch records
  (SOC-8); this service never writes execution authority.

Authority: ADR-0061 (SOC-7 row). §10.2: only the OPERATOR opens/cancels
ballots — agents submit proposals for discussion, no autonomous opening.
§10.3: closure uses exact-integer fractions (``core/ballots.py``) and
NEVER calls a model. House pattern: every domain change flows through
:class:`agora.services.mutations.MutationService` as one logical effect
(locks -> receipt -> validation -> apply -> event -> receipt) with stable
§7.2 effect keys (retries are idempotent).

Electorate (SOC 10.2): fixed at ballot opening — eligible ENABLED room
members with the ``vote`` permission flag, version-pinned. New members
never join an existing electorate; a disabled member prevents NEW votes
immediately while existing votes remain history.

Attention (SOC-5 seam): committed proposal/ballot events emit a
``forum.attention.derive`` outbox intent (deduped by the source event seq,
``room.last_seq + 1`` = the seq the primary event will receive) so the
SOC-5 attention pass can derive durable notification/attention groups —
zero model calls here.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core import ballots as bals
from agora.core import social as soc
from agora.core import stances as core_stances
from agora.core.errors import DomainError, ErrorCode, not_found
from agora.core.social import BallotChoice, PermissionFlag, ProposalState, RunKind
from agora.db.models import (
    Agent,
    Ballot,
    BallotElectorate,
    BallotVote,
    BallotVoteHistory,
    ForumPolicyVersion,
    Proposal,
    ProposalVersion,
    ResearchAuthorization,
    ResearchLaunch,
    Room,
    RoomMember,
    Run,
    RunMember,
    SdxStance,
    Thread,
)
from agora.runtime.social_scheduler import emit_attention_intent
from agora.services.mutations import MutationRequest, MutationResult, MutationService
from agora.services.stances import StanceService, distinct_families_voting
from agora.settings import AgoraSettings

#: §10.2: rationale bounds for ballot votes (SOC 6.1: 10-2000 chars).
VOTE_RATIONALE_BOUNDS: tuple[int, int] = (10, 2000)

#: Operator actor identity (base §7.2 convention).
OPERATOR_ACTOR = "operator"

#: System actor for the deadline closure effect (mirrors protocol.py).
CLOSURE_ACTOR = "ballot-closure"


def _validation(message: str, details: dict[str, Any] | None = None) -> DomainError:
    return DomainError(ErrorCode.validation_error, message, details=details)


def _denied(code: soc.DenialCode) -> DomainError:
    return DomainError(ErrorCode.permission_denied, soc.deny(code))


def _mode_not_enabled() -> DomainError:
    return DomainError(
        ErrorCode.mode_not_enabled,
        "the open_forum mode is Deferred until SOC-G2 (enable AGORA_SOC_FORUM_ENABLED)",
    )


def _dt(value: Any) -> datetime:
    """Coerce a stored timestamp (aware datetime or ISO string) to aware UTC."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    return datetime.fromisoformat(str(value))


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _epoch(dt: datetime) -> float:
    return dt.timestamp()


def _proposal_state(proposal: Proposal) -> ProposalState:
    return ProposalState(proposal.lifecycle_state)


def _content_sha256(content: dict[str, Any]) -> str:
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


_PROPOSAL_CONTENT_FIELDS: tuple[str, ...] = (
    "title",
    "question",
    "motivation",
    "expected_value",
    "scope",
    "suggested_method",
    "requested_outcome",
    "known_objections",
    "evidence_refs",
    "suggested_agent_handles",
    "requested_mode",
)


@dataclass(frozen=True)
class BallotTallyView:
    """Read-side tally of a ballot (SOC 10.2 public votes).

    `votes` carries the ACTIVE per-voter rows (agent_id / choice / revision)
    so an operator surface can withdraw a specific vote with its CAS revision
    (SOC-10 follow-through: the GUI needs the revision the tally implies)."""

    ballot_id: str
    proposal_id: str
    proposal_version: int
    state: str
    closes_at: str
    approve: int
    reject: int
    abstain: int
    electorate_size: int
    votes: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class BallotOutcomeResult:
    """The committed closure of a ballot (assertable in tests)."""

    ballot_id: str
    proposal_id: str
    outcome: str
    participation: int
    decisive: int
    electorate_size: int
    approved: bool


class ProposalBallotService:
    """SOC 7 — proposals + ballots. DB-bound, one per app (main.py wires it)."""

    def __init__(self, session_factory: Any, settings: AgoraSettings) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._svc = MutationService(session_factory)

    # --- shared guards ---------------------------------------------------------

    def mode_enabled(self) -> bool:
        return soc.forum_mode_enabled(soc_forum_enabled=self._settings.AGORA_SOC_FORUM_ENABLED)

    async def _run_effect(self, req: MutationRequest) -> MutationResult | DomainError:
        """Normalize both failure surfaces to a RETURNED DomainError (house
        pattern from :class:`agora.services.forum_sessions.ForumSessionService`):
        ``execute`` re-raises denials raised inside the apply closure after a
        rollback; callers see one uniform returned-value surface."""
        try:
            return await self._svc.execute(req)
        except DomainError as exc:
            return exc

    @staticmethod
    async def _load_proposal(session: AsyncSession, proposal_id: str, lock: bool) -> Proposal:
        stmt = select(Proposal).where(Proposal.id == proposal_id)
        if lock:
            stmt = stmt.with_for_update()
        proposal = (await session.execute(stmt)).scalar_one_or_none()
        if proposal is None:
            raise not_found("proposal")
        return proposal

    @staticmethod
    async def _load_ballot(session: AsyncSession, ballot_id: str, lock: bool) -> Ballot:
        stmt = select(Ballot).where(Ballot.id == ballot_id)
        if lock:
            stmt = stmt.with_for_update()
        ballot = (await session.execute(stmt)).scalar_one_or_none()
        if ballot is None:
            raise not_found("ballot")
        return ballot

    @staticmethod
    async def _current_version(session: AsyncSession, proposal: Proposal) -> ProposalVersion:
        return (
            await session.execute(
                select(ProposalVersion).where(
                    ProposalVersion.proposal_id == proposal.id,
                    ProposalVersion.version == proposal.current_version,
                )
            )
        ).scalar_one()

    async def _room_id_for_proposal(self, proposal_id: str) -> str:
        async with self._session_factory() as session:
            row = (
                await session.execute(select(Proposal.room_id).where(Proposal.id == proposal_id))
            ).scalar_one_or_none()
        if row is None:
            raise not_found("proposal")
        return str(row)

    async def _room_id_for_ballot(self, ballot_id: str) -> str:
        async with self._session_factory() as session:
            row = (
                await session.execute(
                    select(Proposal.room_id)
                    .select_from(Ballot)
                    .join(Proposal, Ballot.proposal_id == Proposal.id)
                    .where(Ballot.id == ballot_id)
                )
            ).scalar_one_or_none()
        if row is None:
            raise not_found("ballot")
        return str(row)

    @staticmethod
    def _permission_flags(participation: dict[str, Any] | None) -> dict[str, bool] | None:
        """SOC 4.2: the stored ``forum_participation.permissions`` is a list of
        ENABLED flag names (SOC-3 writes the sorted default set).
        ``participant_permissions`` consumes the explicit ``{flag: bool}`` map
        ("only explicit boots apply"), so make every flag explicit: True if
        granted, False otherwise — a reduced list must not let §4.2 defaults
        leak back in for a booted flag."""
        raw = (participation or {}).get("permissions")
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, list):
            return {f.value: (f.value in raw) for f in soc.PermissionFlag}
        return None

    async def _agent_allowed(
        self,
        session: AsyncSession,
        *,
        room_id: str,
        run_id: str,
        agent_id: str,
        action: str,
    ) -> None:
        """§10.2 + SOC 4.2: the acting agent must belong to the room's CURRENT
        FORUM session (kind/phase frozen on the run) with the action's
        permission flag and be an enabled room member. Machine-readable
        denials; no record contents leak."""
        run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
        if run is None or run.kind != soc.RunKind.FORUM_SESSION.value:
            raise _denied(soc.DenialCode.NOT_A_FORUM_SESSION)
        member = (
            await session.execute(
                select(RoomMember).where(RoomMember.room_id == room_id, RoomMember.agent_id == agent_id)
            )
        ).scalar_one_or_none()
        if member is None:
            raise _denied(soc.DenialCode.MISSING_PERMISSION)
        run_member = (
            await session.execute(
                select(RunMember).where(RunMember.run_id == run_id, RunMember.agent_id == agent_id)
            )
        ).scalar_one_or_none()
        agent = (await session.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
        if agent is None or not agent.enabled:
            raise _denied(soc.DenialCode.MISSING_PERMISSION)
        permissions = self._permission_flags(run_member.forum_participation if run_member else None)
        allowed, code = soc.forum_action_allowed(
            action,
            kind=RunKind.FORUM_SESSION,
            phase=run.phase,
            role=soc.ForumRole.PARTICIPANT,
            permissions=permissions,
        )
        if not allowed:
            raise _denied(code or soc.DenialCode.MISSING_PERMISSION)

    @staticmethod
    def _ballot_policy(snapshot: dict[str, Any]) -> bals.BallotPolicy:
        policy = (snapshot or {}).get("policy") or {}
        num, den = policy.get("ballot_approval_fraction", (2, 3))
        return bals.BallotPolicy(int(policy.get("ballot_min_participation", 3)), (int(num), int(den)))

    async def _electorate_eligible(self, session: AsyncSession, *, ballot: Ballot, agent_id: str) -> bool:
        """SOC 10.2: eligibility is frozen at opening — the agent must be in
        the electorate with eligible=True AND still be an enabled room member
        (disabling prevents NEW votes immediately; existing votes remain)."""
        row = (
            await session.execute(
                select(BallotElectorate).where(
                    BallotElectorate.ballot_id == ballot.id, BallotElectorate.agent_id == agent_id
                )
            )
        ).scalar_one_or_none()
        if row is None or not row.eligible:
            return False
        agent = (await session.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
        return agent is not None and bool(agent.enabled)

    @staticmethod
    async def _policy_snapshot(session: AsyncSession, room: Room) -> dict[str, Any]:
        """SOC 10.2 / ADR-0076: snapshot the EXACT policy at opening (the
        room's CURRENT immutable policy version row if one exists, else the
        §4.1 defaults — the no-policy path is byte-identical)."""
        if room.current_policy_version_id is None:
            return {
                "source": "defaults",
                "policy_version_id": None,
                "charter_version_id": room.current_charter_version_id,
                "policy": soc.default_policy(),
            }
        row = (
            await session.execute(
                select(ForumPolicyVersion).where(ForumPolicyVersion.id == room.current_policy_version_id)
            )
        ).scalar_one_or_none()
        if row is None:
            raise not_found("policy version")
        return {
            "source": "policy_version",
            "policy_version_id": row.id,
            "charter_version_id": room.current_charter_version_id,
            "policy": row.policy,
        }

    async def _execution_state(self, session: AsyncSession, proposal: Proposal) -> soc.ExecutionState:
        """SOC 10.1: execution state is DERIVED from authorization/launch
        records — never a mutable field on the proposal (SOC-8 fills the
        seam from ``research_authorizations`` / ``research_launches``)."""
        auth = (
            (
                await session.execute(
                    select(ResearchAuthorization)
                    .where(
                        ResearchAuthorization.proposal_id == proposal.id,
                        ResearchAuthorization.proposal_version == proposal.current_version,
                    )
                    .order_by(ResearchAuthorization.created_at.desc())
                )
            )
            .scalars()
            .first()
        )
        auth_state = auth.state if auth is not None else None
        launch_status: str | None = None
        if auth is not None and auth.consumed_launch_id is not None:
            launch = (
                await session.execute(
                    select(ResearchLaunch).where(ResearchLaunch.id == auth.consumed_launch_id)
                )
            ).scalar_one_or_none()
            launch_status = launch.status if launch is not None else None
        return soc.derive_execution_state(auth_state=auth_state, launch_status=launch_status)

    # --- 7.1 proposal lifecycle --------------------------------------------------

    async def create_proposal(
        self,
        *,
        room_id: str,
        run_id: str,
        agent_id: str,
        payload: dict[str, Any],
        origin_thread_id: str | None = None,
    ) -> dict[str, Any] | DomainError:
        """§10.1: agents submit proposals for discussion (v1, DRAFT). One
        effect: eligibility -> payload validation -> Proposal + immutable
        ProposalVersion (SHA-256'd) -> ``proposal.created`` + attention
        intent (passive — a proposal is content, not a direct reply)."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        denial = soc.validate_proposal_payload(payload)
        if denial is not None:
            return _denied(denial)
        content = {k: payload[k] for k in _PROPOSAL_CONTENT_FIELDS}
        sha = _content_sha256(content)

        payload_holder: dict[str, Any] = {
            "proposal_id": "",
            "version": 1,
            "origin_thread_id": origin_thread_id,
            "content_sha256": sha,
        }

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            await self._agent_allowed(
                session, room_id=room.id, run_id=run_id, agent_id=agent_id, action="create_proposal"
            )
            if origin_thread_id is not None:
                thread_ok = (
                    await session.execute(
                        select(Thread.id).where(Thread.id == origin_thread_id, Thread.room_id == room.id)
                    )
                ).scalar_one_or_none()
                if thread_ok is None:
                    raise _validation("origin_thread_id is not a thread of this room")
            proposal = Proposal(
                room_id=room.id,
                origin_thread_id=origin_thread_id,
                author_id=agent_id,
                current_version=1,
                lifecycle_state=ProposalState.DRAFT.value,
                version=1,
            )
            session.add(proposal)
            await session.flush()
            session.add(
                ProposalVersion(
                    proposal_id=proposal.id,
                    version=1,
                    content=content,
                    sha256=sha,
                    origin_context={"author_id": agent_id, "origin_thread_id": origin_thread_id},
                )
            )
            payload_holder["proposal_id"] = proposal.id
            emit_attention_intent(
                session,
                room_id=room.id,
                event_seq=room.last_seq + 1,
                thread_id=origin_thread_id,
                proposal_id=proposal.id,
                author_agent_id=agent_id,
                reason="subscribed_update",
                passive_only=True,
            )
            await session.flush()

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"proposal:create:{run_id}:{agent_id}:{sha}",
                input={
                    "create_proposal": {
                        "room_id": room_id,
                        "run_id": run_id,
                        "agent_id": agent_id,
                        "payload": payload,
                        "origin_thread_id": origin_thread_id,
                    }
                },
                actor_type="agent",
                actor_id=agent_id,
                run_id=run_id,
                event_type="proposal.created",
                payload=payload_holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return {
            "proposal_id": payload_holder["proposal_id"],
            "version": 1,
            "state": ProposalState.DRAFT.value,
            "content_sha256": sha,
            "accepted": True,
        }

    async def submit_proposal(
        self, *, proposal_id: str, run_id: str, agent_id: str
    ) -> dict[str, Any] | DomainError:
        """§10.1: DRAFT -> DISCUSSION (owner only)."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        room_id = await self._room_id_for_proposal(proposal_id)
        payload_holder: dict[str, Any] = {"proposal_id": proposal_id, "version": 0}
        async with self._session_factory() as s:
            pre = (
                await s.execute(select(Proposal.version).where(Proposal.id == proposal_id))
            ).scalar_one_or_none()
        # Pre-state discriminator: the proposal row cycles DRAFT->DISCUSSION->
        # ...->CLOSED->revise->DRAFT->submit (version increments each step), so
        # the effect key embeds the pre-submit version to stay unique per cycle
        # while remaining identical for a true retry (SOC 7.4 idempotency).
        key_version = pre if pre is not None else 0

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            proposal = await self._load_proposal(session, proposal_id, lock=True)
            await self._agent_allowed(
                session, room_id=room.id, run_id=run_id, agent_id=agent_id, action="submit_proposal"
            )
            if proposal.author_id != agent_id:
                raise DomainError(ErrorCode.ownership_denied, "only the author may submit this proposal")
            if not soc.proposal_submit_ok(_proposal_state(proposal)):
                raise _denied(soc.DenialCode.PROPOSAL_STATE_INVALID)
            proposal.lifecycle_state = ProposalState.DISCUSSION.value
            proposal.version += 1
            payload_holder["version"] = proposal.current_version
            emit_attention_intent(
                session,
                room_id=room.id,
                event_seq=room.last_seq + 1,
                proposal_id=proposal.id,
                author_agent_id=agent_id,
                reason="subscribed_update",
                passive_only=True,
            )
            await session.flush()

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"proposal:submit:{proposal_id}:{key_version}",
                input={
                    "submit_proposal": {"proposal_id": proposal_id, "run_id": run_id, "agent_id": agent_id}
                },
                actor_type="agent",
                actor_id=agent_id,
                run_id=run_id,
                event_type="proposal.submitted",
                payload=payload_holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return {"proposal_id": proposal_id, "state": ProposalState.DISCUSSION.value, "accepted": True}

    async def revise_proposal(
        self,
        *,
        proposal_id: str,
        run_id: str,
        agent_id: str,
        payload: dict[str, Any],
        rationale: str,
        expected_version: int,
    ) -> dict[str, Any] | DomainError:
        """§10.1: revise to a NEW DRAFT version. Allowed from DRAFT (no
        open ballot) or a terminal outcome without a pending/consumed launch
        authorization (SOC-8 guard; in SOC-7 none exists). Owner only;
        expected-version CAS on ``current_version``; prior versions/ballots
        remain history."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        denial = soc.validate_proposal_payload(payload)
        if denial is not None:
            return _denied(denial)
        if not (isinstance(rationale, str) and 1 <= len(rationale) <= 1000):
            return _denied(soc.DenialCode.RATIONALE_LENGTH)
        content = {k: payload[k] for k in _PROPOSAL_CONTENT_FIELDS}
        sha = _content_sha256(content)
        room_id = await self._room_id_for_proposal(proposal_id)
        payload_holder: dict[str, Any] = {
            "proposal_id": proposal_id,
            "version": 0,
            "content_sha256": sha,
            "rationale": rationale,
        }

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            proposal = await self._load_proposal(session, proposal_id, lock=True)
            await self._agent_allowed(
                session, room_id=room.id, run_id=run_id, agent_id=agent_id, action="revise_proposal"
            )
            if proposal.author_id != agent_id:
                raise DomainError(ErrorCode.ownership_denied, "only the author may revise this proposal")
            # CAS first: a stale expected_version is a stable version_conflict
            # even when the proposal also happens to be non-revisable — the
            # client's snapshot is what it is, and the conflict says so.
            if proposal.current_version != expected_version:
                raise DomainError(
                    ErrorCode.version_conflict,
                    "expected_version does not match the proposal's current_version",
                    details={"current_version": proposal.current_version},
                )
            if proposal.active_ballot_id is not None:
                open_ballot = (
                    await session.execute(select(Ballot).where(Ballot.id == proposal.active_ballot_id))
                ).scalar_one_or_none()
                if open_ballot is not None and open_ballot.state == "open":
                    raise _denied(soc.DenialCode.OPEN_BALLOT_BLOCKS_EDIT)
            if not soc.proposal_can_revise(
                _proposal_state(proposal), execution=await self._execution_state(session, proposal)
            ):
                raise _denied(soc.DenialCode.PROPOSAL_STATE_INVALID)
            new_version = proposal.current_version + 1
            session.add(
                ProposalVersion(
                    proposal_id=proposal.id,
                    version=new_version,
                    content=content,
                    sha256=sha,
                    origin_context={
                        "author_id": agent_id,
                        "rationale": rationale,
                        "revises_version": proposal.current_version,
                    },
                )
            )
            proposal.current_version = new_version
            proposal.lifecycle_state = ProposalState.DRAFT.value
            proposal.version += 1
            payload_holder["version"] = new_version
            emit_attention_intent(
                session,
                room_id=room.id,
                event_seq=room.last_seq + 1,
                proposal_id=proposal.id,
                author_agent_id=agent_id,
                reason="subscribed_update",
                passive_only=True,
            )
            await session.flush()

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"proposal:revise:{proposal_id}:{expected_version}:{sha}",
                input={
                    "revise_proposal": {
                        "proposal_id": proposal_id,
                        "run_id": run_id,
                        "agent_id": agent_id,
                        "expected_version": expected_version,
                        "payload": payload,
                        "rationale": rationale,
                    }
                },
                actor_type="agent",
                actor_id=agent_id,
                run_id=run_id,
                event_type="proposal.revised",
                payload=payload_holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return {
            "proposal_id": proposal_id,
            "version": payload_holder["version"],
            "state": ProposalState.DRAFT.value,
            "content_sha256": sha,
            "accepted": True,
        }

    async def withdraw_proposal(
        self, *, proposal_id: str, run_id: str, agent_id: str, rationale: str
    ) -> dict[str, Any] | DomainError:
        """§10.1: WITHDRAWN (owner + DRAFT/DISCUSSION + no open ballot)."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        if not (isinstance(rationale, str) and 1 <= len(rationale) <= 1000):
            return _denied(soc.DenialCode.RATIONALE_LENGTH)
        room_id = await self._room_id_for_proposal(proposal_id)
        payload_holder: dict[str, Any] = {"proposal_id": proposal_id, "version": 0, "rationale": rationale}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            proposal = await self._load_proposal(session, proposal_id, lock=True)
            await self._agent_allowed(
                session, room_id=room.id, run_id=run_id, agent_id=agent_id, action="withdraw_proposal"
            )
            if proposal.author_id != agent_id:
                raise DomainError(ErrorCode.ownership_denied, "only the author may withdraw this proposal")
            open_ballot = proposal.active_ballot_id is not None
            if not soc.proposal_can_withdraw(_proposal_state(proposal), has_open_ballot=open_ballot):
                raise _denied(soc.DenialCode.PROPOSAL_STATE_INVALID)
            proposal.lifecycle_state = ProposalState.WITHDRAWN.value
            proposal.version += 1
            payload_holder["version"] = proposal.current_version
            await session.flush()

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"proposal:withdraw:{proposal_id}",
                input={
                    "withdraw_proposal": {"proposal_id": proposal_id, "run_id": run_id, "agent_id": agent_id}
                },
                actor_type="agent",
                actor_id=agent_id,
                run_id=run_id,
                event_type="proposal.withdrawn",
                payload=payload_holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return {"proposal_id": proposal_id, "state": ProposalState.WITHDRAWN.value, "accepted": True}

    # --- 7.2 ballot opening (operator only) --------------------------------------

    async def open_ballot(
        self, *, proposal_id: str, run_id: str, duration_seconds: int | None = None
    ) -> dict[str, Any] | DomainError:
        """§10.2: ONE operator effect — validate DISCUSSION + current
        version, snapshot eligible enabled room members with the vote
        permission, snapshot exact policy, ensure feasible quorum, freeze
        version/hash and calendar-time window, create the OPEN ballot, set
        the proposal BALLOT_OPEN, emit ``ballot.opened`` + attention intent.
        Only the operator opens ballots — never an agent action."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        async with self._session_factory() as s:
            proposal = (
                await s.execute(select(Proposal).where(Proposal.id == proposal_id))
            ).scalar_one_or_none()
        if proposal is None:
            raise not_found("proposal")
        room_id = proposal.room_id
        # Pre-state discriminator: after a ballot closes the proposal can be
        # revised + re-submitted and re-opened (version increments each step),
        # so the effect key embeds the pre-open version to stay unique per
        # cycle while remaining identical for a true retry (SOC 7.4).
        key_version = proposal.version
        payload_holder: dict[str, Any] = {
            "ballot_id": "",
            "proposal_id": proposal_id,
            "proposal_version": proposal.current_version,
            "closes_at": "",
        }
        # SDX §6.3: filled by the apply closure when a sealed phase opens.
        # A MUTABLE list (G1 pattern): ``MutationRequest`` is built before
        # ``apply`` runs, so the secondary_events reference must be a live
        # list the closure appends to, not a value captured at construction.
        sealed_secondary: list[dict[str, Any]] = []

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            p = await self._load_proposal(session, proposal_id, lock=True)
            if _proposal_state(p) is not ProposalState.DISCUSSION:
                raise _denied(soc.DenialCode.PROPOSAL_STATE_INVALID)
            if p.active_ballot_id is not None:
                existing = (
                    await session.execute(select(Ballot).where(Ballot.id == p.active_ballot_id))
                ).scalar_one_or_none()
                if existing is not None and existing.state == "open":
                    raise _denied(soc.DenialCode.BALLOT_NOT_OPEN)
            run = (await session.execute(select(Run).where(Run.id == run_id))).scalar_one_or_none()
            if run is None or run.kind != soc.RunKind.FORUM_SESSION.value:
                raise _denied(soc.DenialCode.NOT_A_FORUM_SESSION)
            version = await self._current_version(session, p)
            snapshot = await self._policy_snapshot(session, room)
            policy = self._ballot_policy(snapshot)
            # Electorate (SOC 10.2): eligible ENABLED room members with the
            # vote flag, version-pinned at opening — FIXED thereafter (new
            # members never join an existing electorate).
            members = list(
                (await session.execute(select(RoomMember).where(RoomMember.room_id == room.id))).scalars()
            )
            agent_rows = (
                await session.execute(select(Agent).where(Agent.id.in_([m.agent_id for m in members])))
            ).scalars()
            agents = {a.id: a for a in agent_rows}
            run_member_rows = (
                await session.execute(select(RunMember).where(RunMember.run_id == run_id))
            ).scalars()
            run_members = {rm.agent_id: rm for rm in run_member_rows}
            eligible_ids: list[str] = []
            for m in members:
                agent = agents.get(m.agent_id)
                if agent is None or not agent.enabled:
                    continue
                rm = run_members.get(m.agent_id)
                if rm is None:
                    continue
                flags = self._permission_flags(rm.forum_participation)
                if not soc.role_allows(soc.ForumRole.PARTICIPANT, flags, PermissionFlag.VOTE):
                    continue
                eligible_ids.append(m.agent_id)
            feasible, denial = bals.opening_feasible(len(eligible_ids), policy)
            if not feasible:
                raise _denied(denial or soc.DenialCode.QUORUM_INFEASIBLE)
            duration = int(
                duration_seconds
                or (snapshot.get("policy") or {}).get("proposal_ballot_duration_seconds", 86_400)
            )
            now = datetime.now(UTC)
            ballot = Ballot(
                proposal_id=p.id,
                proposal_version=version.version,
                policy_snapshot=snapshot,
                opens_at=now,
                closes_at=now + timedelta(seconds=duration),
                state="open",
                outcome=None,
                closure_counts={},
                version=1,
            )
            session.add(ballot)
            await session.flush()
            # SDX §6.3 / ADR-SDX-006: optional commit–reveal sealed first-
            # stance phase. Created inside the SAME mutation transaction when
            # the frozen policy enables it (flag-gated: spec §10.3). The
            # ``ballot.sealed_phase_opened`` event is a secondary durable fact
            # of this effect — appended to the MUTABLE list (G1 pattern):
            # ``MutationRequest`` is built before ``apply`` runs, so a
            # conditional expression would evaluate while the holder is still
            # empty and drop the event.
            sdx_policy = snapshot.get("policy") or {}
            if self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS and bool(
                sdx_policy.get("sealed_first_stance", False)
            ):
                phase = await StanceService.open_sealed_phase(
                    session=session, room_id=room.id, ballot_id=ballot.id, policy=sdx_policy
                )
                sealed_secondary.append(
                    {
                        "event_type": "ballot.sealed_phase_opened",
                        "payload": {
                            "ballot_id": ballot.id,
                            "proposal_id": p.id,
                            "sealed_opens_at": _iso(phase.sealed_opens_at),
                            "sealed_closes_at": _iso(phase.sealed_closes_at),
                        },
                    }
                )
            for agent_id in eligible_ids:
                agent = agents[agent_id]
                session.add(
                    BallotElectorate(
                        ballot_id=ballot.id,
                        agent_id=agent_id,
                        profile_version_id=agent.current_profile_version,
                        instruction_version_id=agent.current_instruction_version,
                        eligible=True,
                        voting_role={"role": "participant", "permission": "vote"},
                    )
                )
            p.active_ballot_id = ballot.id
            p.lifecycle_state = ProposalState.BALLOT_OPEN.value
            p.version += 1
            closes_iso = _iso(ballot.closes_at)
            payload_holder["ballot_id"] = ballot.id
            payload_holder["closes_at"] = closes_iso
            emit_attention_intent(
                session,
                room_id=room.id,
                event_seq=room.last_seq + 1,
                proposal_id=p.id,
                author_agent_id=OPERATOR_ACTOR,
                reason="ballot_deadline_review",
                passive_only=False,
            )
            await session.flush()

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"ballot:open:{proposal_id}:{key_version}",
                input={
                    "open_ballot": {
                        "proposal_id": proposal_id,
                        "run_id": run_id,
                        "duration_seconds": duration_seconds,
                    }
                },
                actor_type="operator",
                actor_id=OPERATOR_ACTOR,
                run_id=run_id,
                event_type="ballot.opened",
                payload=payload_holder,
                # Live mutable list (G1 pattern): the apply closure appends the
                # sealed-phase event; empty list = no secondary events.
                secondary_events=sealed_secondary,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return {
            "ballot_id": payload_holder["ballot_id"],
            "proposal_id": proposal_id,
            "proposal_version": payload_holder["proposal_version"],
            "closes_at": payload_holder["closes_at"],
            "accepted": True,
        }

    # --- 7.3 voting ---------------------------------------------------------------

    async def cast_ballot(
        self,
        *,
        ballot_id: str,
        run_id: str,
        agent_id: str,
        choice: str,
        rationale: str,
        expected_vote_revision: int,
    ) -> dict[str, Any] | DomainError:
        """§10.2: cast/CHANGE a vote on an OPEN ballot. Database time is
        authoritative — accept only when ``opens_at <= now < closes_at``
        rechecked under the ballot lock (no grace period). Changes require
        the expected vote revision (CAS); unique (ballot, agent) current
        vote; history row per revision."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        if not bals.vote_choice_valid(choice):
            return _validation("choice must be one of approve/reject/abstain")
        if not bals.vote_rationale_ok(rationale, VOTE_RATIONALE_BOUNDS):
            return _denied(soc.DenialCode.RATIONALE_LENGTH)
        room_id = await self._room_id_for_ballot(ballot_id)
        payload_holder: dict[str, Any] = {"ballot_id": ballot_id, "choice": choice, "revision": 0}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            ballot = await self._load_ballot(session, ballot_id, lock=True)
            if ballot.state != "open":
                raise _denied(soc.DenialCode.BALLOT_NOT_OPEN)
            # SDX §6.3 / ADR-SDX-006: OPEN_VOTING starts when the sealed
            # commit phase is revealed. While the window is still sealed,
            # votes are DENIED (commit–reveal: no public position before the
            # reveal). No sealed phase -> SRC-1.0 unchanged.
            if self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
                sealed = await StanceService.sealed_phase_for(session, ballot_id)
                if sealed is not None:
                    now_ep = _epoch(_dt((await session.execute(select(func.now()))).scalar_one()))
                    state = core_stances.sealed_phase_state(
                        sealed_opens_at=_epoch(_dt(sealed.sealed_opens_at)),
                        sealed_closes_at=_epoch(_dt(sealed.sealed_closes_at)),
                        revealed_at=_epoch(_dt(sealed.revealed_at)) if sealed.revealed_at else None,
                        now=now_ep,
                    )
                    if state == core_stances.SealedPhaseState.SEALED:
                        raise _denied(soc.DenialCode.SDX_SEALED_VOTING_BLOCKED)
            decision_time = (await session.execute(select(func.now()))).scalar_one()
            if not bals.window_accepts(
                _epoch(_dt(decision_time)), _epoch(_dt(ballot.opens_at)), _epoch(_dt(ballot.closes_at))
            ):
                raise _denied(soc.DenialCode.BALLOT_WINDOW_CLOSED)
            proposal = await self._load_proposal(session, ballot.proposal_id, lock=True)
            await self._agent_allowed(
                session, room_id=proposal.room_id, run_id=run_id, agent_id=agent_id, action="cast_ballot"
            )
            if not await self._electorate_eligible(session, ballot=ballot, agent_id=agent_id):
                raise _denied(soc.DenialCode.MISSING_PERMISSION)
            current = (
                await session.execute(
                    select(BallotVote).where(
                        BallotVote.ballot_id == ballot.id,
                        BallotVote.agent_id == agent_id,
                        BallotVote.active.is_(True),
                    )
                )
            ).scalar_one_or_none()
            current_view = (
                bals.CurrentVote(agent_id=agent_id, choice=current.choice, revision=current.revision)
                if current is not None
                else None
            )
            if not bals.vote_change_conflict(expected_vote_revision, current_view)[0]:
                raise DomainError(
                    ErrorCode.version_conflict,
                    "expected_vote_revision does not match the current vote",
                    details={"current_revision": current.revision if current is not None else 0},
                )
            if current is None:
                revision = 1
                effect = "cast"
                session.add(
                    BallotVote(
                        ballot_id=ballot.id,
                        agent_id=agent_id,
                        choice=choice,
                        rationale=rationale,
                        revision=revision,
                        active=True,
                        last_effect=effect,
                    )
                )
            else:
                revision = current.revision + 1
                effect = "change"
                current.choice = choice
                current.rationale = rationale
                current.revision = revision
                current.last_effect = effect
            session.add(
                BallotVoteHistory(
                    ballot_id=ballot.id,
                    agent_id=agent_id,
                    revision=revision,
                    choice=choice,
                    rationale=rationale,
                    last_effect=effect,
                )
            )
            payload_holder["revision"] = revision
            # §7.3(d): a ballot vote is passive content — passive attention
            # only (subscribed updates), never an inference wake.
            emit_attention_intent(
                session,
                room_id=room.id,
                event_seq=room.last_seq + 1,
                proposal_id=proposal.id,
                author_agent_id=agent_id,
                reason="subscribed_update",
                passive_only=True,
            )
            await session.flush()

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"ballot:vote:{ballot_id}:{agent_id}:{expected_vote_revision}:{choice}",
                input={
                    "cast_ballot": {
                        "ballot_id": ballot_id,
                        "run_id": run_id,
                        "agent_id": agent_id,
                        "choice": choice,
                        "expected_vote_revision": expected_vote_revision,
                    }
                },
                actor_type="agent",
                actor_id=agent_id,
                run_id=run_id,
                event_type="ballot.vote_recorded",
                payload=payload_holder,
                target_locks=(("ballots", ballot_id),),
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        if result.replayed:
            # §7.2: a replay reconstructs the ORIGINAL result (stored receipt
            # payload), not a fresh one — the apply closure did not re-run.
            original: dict[str, Any] = dict(result.result or {})
            return {
                "ballot_id": ballot_id,
                "choice": original.get("choice", choice),
                "revision": int(original.get("revision", 0)),
                "accepted": True,
            }
        return {
            "ballot_id": ballot_id,
            "choice": choice,
            "revision": payload_holder["revision"],
            "accepted": True,
        }

    async def withdraw_ballot_vote(
        self,
        *,
        ballot_id: str,
        run_id: str,
        agent_id: str,
        rationale: str,
        expected_vote_revision: int,
    ) -> dict[str, Any] | DomainError:
        """§10.2: withdraw the agent's current vote (open ballot only,
        expected-revision CAS). Creates history (``withdrawn``) and sets
        ``active=false`` — the current-vote projection is removed, the
        history row remains."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        if not bals.vote_rationale_ok(rationale, VOTE_RATIONALE_BOUNDS):
            return _denied(soc.DenialCode.RATIONALE_LENGTH)
        room_id = await self._room_id_for_ballot(ballot_id)
        payload_holder: dict[str, Any] = {"ballot_id": ballot_id, "revision": 0}

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            ballot = await self._load_ballot(session, ballot_id, lock=True)
            if ballot.state != "open":
                raise _denied(soc.DenialCode.BALLOT_NOT_OPEN)
            decision_time = (await session.execute(select(func.now()))).scalar_one()
            if not bals.window_accepts(
                _epoch(_dt(decision_time)), _epoch(_dt(ballot.opens_at)), _epoch(_dt(ballot.closes_at))
            ):
                raise _denied(soc.DenialCode.BALLOT_WINDOW_CLOSED)
            proposal = await self._load_proposal(session, ballot.proposal_id, lock=True)
            await self._agent_allowed(
                session, room_id=proposal.room_id, run_id=run_id, agent_id=agent_id, action="withdraw_ballot"
            )
            current = (
                await session.execute(
                    select(BallotVote).where(
                        BallotVote.ballot_id == ballot.id,
                        BallotVote.agent_id == agent_id,
                        BallotVote.active.is_(True),
                    )
                )
            ).scalar_one_or_none()
            current_view = (
                bals.CurrentVote(agent_id=agent_id, choice=current.choice, revision=current.revision)
                if current is not None
                else None
            )
            if not bals.withdrawal_allowed(current_view, ballot_open=True):
                raise _denied(soc.DenialCode.BALLOT_NOT_OPEN)
            assert current is not None  # narrowed by withdrawal_allowed
            if expected_vote_revision != current.revision:
                raise DomainError(
                    ErrorCode.version_conflict,
                    "expected_vote_revision does not match the current vote",
                    details={"current_revision": current.revision},
                )
            new_revision = current.revision + 1
            current.active = False
            current.revision = new_revision
            current.last_effect = "withdraw"
            session.add(
                BallotVoteHistory(
                    ballot_id=ballot.id,
                    agent_id=agent_id,
                    revision=new_revision,
                    choice="withdrawn",
                    rationale=rationale,
                    last_effect="withdraw",
                )
            )
            payload_holder["revision"] = new_revision
            emit_attention_intent(
                session,
                room_id=room.id,
                event_seq=room.last_seq + 1,
                proposal_id=proposal.id,
                author_agent_id=agent_id,
                reason="subscribed_update",
                passive_only=True,
            )
            await session.flush()

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"ballot:withdraw:{ballot_id}:{agent_id}:{expected_vote_revision}",
                input={
                    "withdraw_ballot": {
                        "ballot_id": ballot_id,
                        "run_id": run_id,
                        "agent_id": agent_id,
                        "expected_vote_revision": expected_vote_revision,
                    }
                },
                actor_type="agent",
                actor_id=agent_id,
                run_id=run_id,
                event_type="ballot.vote_withdrawn",
                payload=payload_holder,
                target_locks=(("ballots", ballot_id),),
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return {"ballot_id": ballot_id, "revision": payload_holder["revision"], "accepted": True}

    # --- 7.4 cancellation (operator only) + closure --------------------------------

    async def cancel_ballot(self, *, ballot_id: str, rationale: str) -> dict[str, Any] | DomainError:
        """§10.2/10.4: the OPERATOR cancels an open ballot (only the
        operator may cancel — never an agent action). Existing votes remain
        history; the proposal returns to DISCUSSION (so it may be revised);
        a new ballot may then be opened."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        if not (isinstance(rationale, str) and 1 <= len(rationale) <= 1000):
            return _denied(soc.DenialCode.RATIONALE_LENGTH)
        room_id = await self._room_id_for_ballot(ballot_id)
        payload_holder: dict[str, Any] = {"ballot_id": ballot_id, "rationale": rationale}

        async def apply(session: AsyncSession) -> None:
            ballot = await self._load_ballot(session, ballot_id, lock=True)
            if ballot.state != "open":
                raise _denied(soc.DenialCode.BALLOT_NOT_OPEN)
            proposal = await self._load_proposal(session, ballot.proposal_id, lock=True)
            ballot.state = "cancelled"
            proposal.active_ballot_id = None
            if _proposal_state(proposal) is ProposalState.BALLOT_OPEN:
                proposal.lifecycle_state = ProposalState.DISCUSSION.value
            proposal.version += 1
            await session.flush()

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"ballot:cancel:{ballot_id}",
                input={"cancel_ballot": {"ballot_id": ballot_id}},
                actor_type="operator",
                actor_id=OPERATOR_ACTOR,
                event_type="ballot.cancelled",
                payload=payload_holder,
                target_locks=(("ballots", ballot_id),),
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        return {"ballot_id": ballot_id, "state": "cancelled", "accepted": True}

    async def close_ballot(self, *, ballot_id: str) -> BallotOutcomeResult | DomainError:
        """§10.3: normal closure AT/AFTER the deadline (a system timer or an
        operator request). Early closure is DENIED by default — the operator
        operator may cancel, not prematurely declare victory. Under the ballot lock:
        tally active votes, compute the exact-integer outcome ONCE, snapshot
        the immutable closure payload (counts, electorate size, policy
        fraction/hash, closure time, outcome), set the proposal's terminal
        state. Closure NEVER calls a model or launches research."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        room_id = await self._room_id_for_ballot(ballot_id)
        async with self._session_factory() as s:
            ballot_row = (await s.execute(select(Ballot).where(Ballot.id == ballot_id))).scalar_one_or_none()
        if ballot_row is None:
            raise not_found("ballot")
        payload_holder: dict[str, Any] = {
            "ballot_id": ballot_id,
            "proposal_id": ballot_row.proposal_id,
            "outcome": "",
        }
        holder: dict[str, Any] = {
            "participation": 0,
            "decisive": 0,
            "electorate": 0,
        }
        # SDX T2.2: filled by the apply closure when the auto-reveal fires.
        # A MUTABLE list (G1 pattern): ``MutationRequest`` is built before
        # ``apply`` runs, so the secondary_events reference must be a live
        # list the closure appends to, not a value captured at construction.
        reveal_secondary: list[dict[str, Any]] = []

        async def apply(session: AsyncSession) -> None:
            room = (
                await session.execute(select(Room).where(Room.id == room_id).with_for_update())
            ).scalar_one()
            ballot = await self._load_ballot(session, ballot_id, lock=True)
            if ballot.state != "open":
                raise _denied(soc.DenialCode.BALLOT_NOT_OPEN)
            decision_time = _dt((await session.execute(select(func.now()))).scalar_one())
            if _epoch(decision_time) < _epoch(_dt(ballot.closes_at)):
                raise _validation("early closure is denied: cancel the ballot instead")
            proposal = await self._load_proposal(session, ballot.proposal_id, lock=True)
            votes = list(
                (
                    await session.execute(
                        select(BallotVote).where(
                            BallotVote.ballot_id == ballot.id, BallotVote.active.is_(True)
                        )
                    )
                ).scalars()
            )
            approve = sum(1 for v in votes if v.choice == BallotChoice.APPROVE.value)
            reject = sum(1 for v in votes if v.choice == BallotChoice.REJECT.value)
            abstain = sum(1 for v in votes if v.choice == BallotChoice.ABSTAIN.value)
            electorate = int(
                (
                    await session.execute(
                        select(func.count())
                        .select_from(BallotElectorate)
                        .where(BallotElectorate.ballot_id == ballot.id)
                    )
                ).scalar_one()
            )
            tally = bals.BallotTally(
                approve=approve, reject=reject, abstain=abstain, electorate_size=electorate
            )
            result = bals.evaluate_closure(tally, self._ballot_policy(ballot.policy_snapshot))
            # SDX T2.3 / ADR-SDX-003: lineage quorum guard. When the frozen
            # policy sets ``min_distinct_families`` and the NON-ABSTAINING
            # electorate has fewer distinct model families, the outcome is
            # NO_DECISION_LINEAGE (a floor on diversity, not a veto). Off by
            # default (None) -> SRC-1.0 arithmetic unchanged (T-SDX-10).
            if self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
                min_fams = (ballot.policy_snapshot.get("policy") or {}).get("min_distinct_families")
                if min_fams is not None:
                    decisive_agents = [v.agent_id for v in votes if v.choice != BallotChoice.ABSTAIN.value]
                    distinct = await distinct_families_voting(
                        session, ballot_id=ballot.id, vote_agent_ids=decisive_agents
                    )
                    guarded = core_stances.lineage_guard_outcome(
                        distinct_families=distinct,
                        min_distinct_families=int(min_fams),
                        base_outcome=result.outcome.value,
                    )
                    if guarded != result.outcome.value:
                        result = bals.ClosureResult(
                            outcome=soc.BallotOutcome.NO_DECISION_LINEAGE,
                            participation=result.participation,
                            decisive=result.decisive,
                            electorate_size=result.electorate_size,
                            min_participation=result.min_participation,
                            approval_fraction=result.approval_fraction,
                        )
            ballot.state = bals.closure_state().value
            ballot.outcome = result.outcome.value
            ballot.version += 1
            # SDX T2.2 / ADR-SDX-006: auto-reveal at close. The close is
            # AT/AFTER the ballot deadline, which is after the sealed window
            # (default max(1 session, 12h) << the ballot duration), so the
            # reveal is due. Flipped idempotently INSIDE the close mutation
            # (a guarded single mutation — T-SDX-14); if the standalone
            # reveal effect already ran, revealed_at is set and this is a
            # no-op. ``ballot.stances_revealed`` is a secondary fact of the
            # SAME effect (exactly one per ballot, keyed by the close effect).
            sp = await StanceService.sealed_phase_for(session, ballot.id)
            if sp is not None and sp.revealed_at is None:
                now_rev = _dt((await session.execute(select(func.now()))).scalar_one())
                if _epoch(now_rev) >= _epoch(_dt(sp.sealed_closes_at)):
                    stances = list(
                        (
                            await session.execute(
                                select(SdxStance).where(
                                    SdxStance.ballot_id == ballot.id,
                                    SdxStance.visibility == core_stances.STANCE_VISIBILITY_SEALED,
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )
                    revealed_ids = [str(s.id) for s in stances]
                    for s in stances:
                        s.visibility = core_stances.STANCE_VISIBILITY_VISIBLE
                    sp.revealed_at = now_rev
                    reveal_secondary.append(
                        {
                            "event_type": "ballot.stances_revealed",
                            "payload": {
                                "ballot_id": ballot.id,
                                "revealed_at": _iso(now_rev),
                                "revealed_count": len(revealed_ids),
                                "stance_ids": revealed_ids,
                            },
                        }
                    )
            ballot.closure_counts = {
                "approve": approve,
                "reject": reject,
                "abstain": abstain,
                "participation": result.participation,
                "decisive": result.decisive,
                "electorate_size": result.electorate_size,
                "min_participation": result.min_participation,
                "approval_fraction": list(result.approval_fraction),
                "closure_time": _iso(decision_time),
                "outcome": result.outcome.value,
                "policy_hash": _content_sha256(ballot.policy_snapshot),
                "proposal_version": ballot.proposal_version,
            }
            outcome_state = {
                soc.BallotOutcome.RECOMMENDED: ProposalState.RECOMMENDED,
                soc.BallotOutcome.REJECTED: ProposalState.REJECTED,
                soc.BallotOutcome.EXPIRED: ProposalState.EXPIRED,
                # SDX ADR-SDX-003: the lineage guard is a NON-DECISION — the
                # proposal stays open for deliberation, never a terminal
                # recommendation (T-SDX-09/10).
                soc.BallotOutcome.NO_DECISION_LINEAGE: ProposalState.NO_DECISION_LINEAGE,
            }[result.outcome]
            proposal.lifecycle_state = outcome_state.value
            proposal.last_completed_ballot_id = ballot.id
            proposal.active_ballot_id = None
            proposal.version += 1
            payload_holder["outcome"] = result.outcome.value
            holder["participation"] = result.participation
            holder["decisive"] = result.decisive
            holder["electorate"] = result.electorate_size
            emit_attention_intent(
                session,
                room_id=room.id,
                event_seq=room.last_seq + 1,
                proposal_id=proposal.id,
                reason="ballot_deadline_review",
                passive_only=True,
            )
            await session.flush()

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"ballot:close:{ballot_id}",
                input={"close_ballot": {"ballot_id": ballot_id}},
                actor_type="system",
                actor_id=CLOSURE_ACTOR,
                event_type="ballot.closed",
                payload=payload_holder,
                target_locks=(("ballots", ballot_id),),
                # Live mutable list (G1 pattern): the apply closure appends the
                # reveal event; empty list = no secondary events.
                secondary_events=reveal_secondary,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        if result.replayed:
            # §7.2: a replay reconstructs the ORIGINAL committed result — the
            # apply closure did not re-run, so the holders are empty; read the
            # immutable closure snapshot back from the ballot row instead.
            async with self._session_factory() as s:
                b = (await s.execute(select(Ballot).where(Ballot.id == ballot_id))).scalar_one()
            counts = b.closure_counts or {}
            outcome = b.outcome or ""
            return BallotOutcomeResult(
                ballot_id=ballot_id,
                proposal_id=b.proposal_id,
                outcome=outcome,
                participation=int(counts.get("participation", 0)),
                decisive=int(counts.get("decisive", 0)),
                electorate_size=int(counts.get("electorate_size", 0)),
                approved=outcome == "recommended",
            )
        return BallotOutcomeResult(
            ballot_id=ballot_id,
            proposal_id=payload_holder["proposal_id"],
            outcome=payload_holder["outcome"],
            participation=holder["participation"],
            decisive=holder["decisive"],
            electorate_size=holder["electorate"],
            approved=payload_holder["outcome"] == "recommended",
        )

    # --- reads --------------------------------------------------------------------

    async def get_ballot_state(self, *, ballot_id: str) -> BallotTallyView | DomainError:
        """Read side (SOC 10.2 public votes): active-vote tally + electorate
        size. Pure read: no effect, no lock."""
        async with self._session_factory() as session:
            ballot = await self._load_ballot(session, ballot_id, lock=False)
            votes = list(
                (
                    await session.execute(
                        select(BallotVote).where(
                            BallotVote.ballot_id == ballot.id, BallotVote.active.is_(True)
                        )
                    )
                ).scalars()
            )
            electorate = (
                await session.execute(
                    select(func.count())
                    .select_from(BallotElectorate)
                    .where(BallotElectorate.ballot_id == ballot.id)
                )
            ).scalar_one()
            return BallotTallyView(
                ballot_id=ballot.id,
                proposal_id=ballot.proposal_id,
                proposal_version=ballot.proposal_version,
                state=ballot.state,
                closes_at=_iso(_dt(ballot.closes_at)),
                approve=sum(1 for v in votes if v.choice == BallotChoice.APPROVE.value),
                reject=sum(1 for v in votes if v.choice == BallotChoice.REJECT.value),
                abstain=sum(1 for v in votes if v.choice == BallotChoice.ABSTAIN.value),
                electorate_size=int(electorate),
                votes=tuple(
                    {"agent_id": v.agent_id, "choice": v.choice, "revision": v.revision} for v in votes
                ),
            )

    async def get_proposal(self, *, proposal_id: str) -> dict[str, Any] | DomainError:
        """Read side: proposal + current content + DERIVED execution state
        (SOC-8 source; NONE in SOC-7)."""
        async with self._session_factory() as session:
            proposal = await self._load_proposal(session, proposal_id, lock=False)
            version = await self._current_version(session, proposal)
            return {
                "proposal_id": proposal.id,
                "room_id": proposal.room_id,
                "author_id": proposal.author_id,
                "origin_thread_id": proposal.origin_thread_id,
                "current_version": proposal.current_version,
                # SDX S2: the stance target_id (target_kind="proposal_version").
                "current_version_id": version.id,
                "state": proposal.lifecycle_state,
                "active_ballot_id": proposal.active_ballot_id,
                "last_completed_ballot_id": proposal.last_completed_ballot_id,
                "content": version.content,
                "content_sha256": version.sha256,
                "execution_state": (await self._execution_state(session, proposal)).value,
            }
