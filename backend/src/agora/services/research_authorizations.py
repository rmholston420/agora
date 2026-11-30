"""SOC 8.1 — research authorization service (SOC 1.0 §11.1, ADR-0061 §15 row).

The EXACT, immutable, operator-authorized launch payload (SOC 11.1) is built
in TWO steps so a stale proposal can never be launched:

1. **Challenge** (a *draft*): the operator requests a launch from a
   RECOMMENDED proposal. The server resolves the EXACT launch payload from
   live rows (resolved agent IDs + profile versions, child mode, roles, brief,
   budget, publication policy, origin snapshot seq, expiry) and stores it with
   its immutable SHA-256 on a ``research_challenges`` row. This is a pending
   draft — NOT protocol history (no room-local event); the receipt + the
   one-pending-per-(proposal,version) partial unique give idempotency.

2. **Confirm** (the *committed* effect): the server RE-resolves the exact
   payload against live rows and only creates the ``research_authorizations``
   row when the re-resolution is byte-identical (same SHA) AND the proposal
   version pin still matches. Otherwise the challenge is a STALE draft
   (``launch_payload_drift``) — it is transitioned out of ``pending`` (frees
   the unique slot for a fresh challenge) and the operator must re-challenge.
   The confirm commits ``research.authorization_created`` on the origin room.

Revoke + expiry are the terminal authorization states (calendar-time expiry is
deterministic — no model call). Every committed change flows through
:class:`agora.services.mutations.MutationService` with stable §7.2 effect keys
(retries are idempotent replays). The launch bridge is the ``hybrid`` feature
(base spec §1.4 row 143), so it is gated on ``AGORA_SOC_HYBRID_ENABLED``
(SOC-G4), NOT the SOC-G2 forum flag.

House convention (SOC-7): the fail-closed mode gate RAISES (circuit breaker,
before any DB lookup); every other pre-transaction denial is RETURNED
(uniform ``... | DomainError`` surface) — apply-closure denials are normalized
to returns by ``_run_effect``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agora.core import social as soc
from agora.core.errors import DomainError, ErrorCode, not_found
from agora.core.ids import new_id
from agora.db.models import (
    Agent,
    ModelProfileVersion,
    Proposal,
    ProposalVersion,
    ResearchAuthorization,
    ResearchChallenge,
    Room,
    SdxStance,
)
from agora.services.mutations import MutationRequest, MutationResult, MutationService
from agora.settings import AgoraSettings

#: §11.1: the operator actor identity for launch authorization effects.
OPERATOR_ACTOR = "operator"

#: The launch-payload contract version (drift detection across upgrades).
LAUNCH_PAYLOAD_SCHEMA_VERSION = 1

#: §11.1: the authorization expiry window (calendar time, deterministic).
AUTHORIZATION_TTL_HOURS = 24.0


@dataclass
class AuthorizationResult:
    """Outcome of a confirm/revoke/expire (assertable in tests)."""

    authorization_id: str
    state: str
    payload_sha256: str
    replayed: bool = False


@dataclass
class ChallengeResult:
    """Outcome of a challenge (the pending draft)."""

    challenge_id: str
    payload_sha256: str
    expires_at: str
    replayed: bool = False


def _validation(message: str, details: dict[str, Any] | None = None) -> DomainError:
    return DomainError(ErrorCode.validation_error, message, details=details)


def _denied(code: soc.DenialCode) -> DomainError:
    return DomainError(ErrorCode.permission_denied, soc.deny(code))


def _mode_not_enabled() -> DomainError:
    return DomainError(
        ErrorCode.mode_not_enabled,
        "the hybrid launch bridge is Deferred until SOC-G4 (enable AGORA_SOC_HYBRID_ENABLED)",
    )


def _dt(value: Any) -> datetime:
    """Coerce a stored timestamp (aware datetime or ISO string) to aware UTC."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    return datetime.fromisoformat(str(value))


class ResearchAuthorizationService:
    """SOC 11.1 two-step exact launch authorization (challenge → confirm)."""

    def __init__(self, session_factory: Any, settings: AgoraSettings) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._mutation = MutationService(session_factory)

    def mode_enabled(self) -> bool:
        return soc.hybrid_mode_enabled(soc_hybrid_enabled=self._settings.AGORA_SOC_HYBRID_ENABLED)

    # --- mutation wrapper (SOC-7 convention) --------------------------------

    async def _run_effect(self, req: MutationRequest) -> MutationResult | DomainError:
        """``execute()`` PROPAGATES apply-closure DomainErrors (rollback +
        re-raise); this normalizes them to the uniform RETURNED surface."""
        try:
            return await self._mutation.execute(req)
        except DomainError as exc:
            return exc

    # --- resolution ---------------------------------------------------------

    async def _resolve_launch_payload(
        self,
        session: AsyncSession,
        *,
        proposal: Proposal,
        spec: dict[str, Any],
    ) -> dict[str, Any]:
        """§11.1: resolve the EXACT launch payload from the operator's spec +
        live rows (the single source the launch tx creates the child from).

        Raises a ``DomainError`` on any resolution failure (the caller runs
        this inside the mutation apply step, so denials roll back). Members
        are resolved by HANDLE (the operator's exact composition) to stable
        agent IDs + current profile versions.
        """
        room = (await session.execute(select(Room).where(Room.id == proposal.room_id))).scalar_one()
        members_spec = spec.get("members") or []
        if not (isinstance(members_spec, list) and 3 <= len(members_spec) <= 6):
            raise _denied(soc.DenialCode.LAUNCH_PAYLOAD_INVALID)

        resolved_members: list[dict[str, Any]] = []
        seen_agents: set[str] = set()
        for m in members_spec:
            if not isinstance(m, dict):
                raise _denied(soc.DenialCode.LAUNCH_PAYLOAD_INVALID)
            handle = m.get("agent_handle")
            role = m.get("role")
            if not (isinstance(handle, str) and handle) or not (isinstance(role, str) and role):
                raise _denied(soc.DenialCode.LAUNCH_PAYLOAD_INVALID)
            agent = (await session.execute(select(Agent).where(Agent.handle == handle))).scalar_one_or_none()
            if agent is None or not agent.enabled:
                raise _denied(soc.DenialCode.LAUNCH_MEMBER_MISSING)
            if agent.id in seen_agents:
                raise _denied(soc.DenialCode.LAUNCH_PAYLOAD_INVALID)
            seen_agents.add(agent.id)
            # Pin the agent's current profile version (the child run binds to it).
            pv_id = agent.current_profile_version
            if pv_id is None:
                raise _denied(soc.DenialCode.LAUNCH_MEMBER_MISSING)
            pv = (
                await session.execute(select(ModelProfileVersion).where(ModelProfileVersion.id == pv_id))
            ).scalar_one_or_none()
            if pv is None:
                raise _denied(soc.DenialCode.LAUNCH_MEMBER_MISSING)
            resolved_members.append(
                {"agent_id": agent.id, "role": role, "profile_version_id": pv.id, "handle": handle}
            )

        # SDX §11.2 / T-SDX-25: agents with a forum stance on the originating
        # proposal are "exposed" — the investigator selector prefers unexposed
        # agents (spec line 679; stable within each tier, flag-gated +
        # AGORA_SDX_PREFER_UNEXPOSED, default true).
        if self._settings.AGORA_FEATURE_SOCIAL_DYNAMICS:
            current_pv = (
                (
                    await session.execute(
                        select(ProposalVersion).where(
                            ProposalVersion.proposal_id == proposal.id,
                            ProposalVersion.version == proposal.current_version,
                        )
                    )
                )
                .scalars()
                .first()
            )
            if current_pv is not None:
                stance_rows = (
                    (
                        await session.execute(
                            select(SdxStance.agent_id).where(
                                SdxStance.target_kind == "proposal_version",
                                SdxStance.target_id == str(current_pv.id),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
                exposed = {str(a) for a in stance_rows}
                if self._settings.AGORA_SDX_PREFER_UNEXPOSED and exposed:
                    resolved_members = soc.prefer_unexposed_investigators(
                        resolved_members, exposed_agent_ids=exposed
                    )

        ttl = spec.get("ttl_hours")
        ttl_hours = float(ttl) if isinstance(ttl, (int, float)) and 1 <= float(ttl) <= 72 else 24.0
        expires_at = datetime.now(UTC) + timedelta(hours=ttl_hours)

        payload: dict[str, Any] = {
            "schema_version": LAUNCH_PAYLOAD_SCHEMA_VERSION,
            "child_mode": spec.get("child_mode"),
            "child_title": spec.get("child_title") or f"launch:{proposal.id[:8]}",
            "members": resolved_members,
            "brief": spec.get("brief"),
            "budget": spec.get("budget") or {},
            "grants": spec.get("grants") or {},
            "origin_room_id": room.id,
            "origin_proposal_id": proposal.id,
            "origin_snapshot_seq": int(room.last_seq),
            "publication_policy": spec.get("publication_policy") or "approved_only",
            "ttl_hours": ttl_hours,
            "expires_at": expires_at.isoformat(),
        }
        violation = soc.validate_launch_payload(payload)
        if violation is not None:
            raise _denied(violation)
        return payload

    # --- 8.1 challenge (draft) ----------------------------------------------

    async def create_challenge(
        self,
        *,
        proposal_id: str,
        spec: dict[str, Any],
        operator_actor: str = OPERATOR_ACTOR,
    ) -> ChallengeResult | DomainError:
        """§11.1: create the pending launch draft from a RECOMMENDED proposal."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        precheck = _challenge_spec_ok(spec)
        if precheck is not None:
            return precheck
        payload_holder: dict[str, Any] = {}

        async def apply(session: AsyncSession) -> None:
            # Lock the proposal for a consistent version pin (config_scope takes
            # no canonical lock; this is the only lock, so §7.3 order holds).
            proposal = (
                await session.execute(select(Proposal).where(Proposal.id == proposal_id).with_for_update())
            ).scalar_one_or_none()
            if proposal is None:
                raise not_found("proposal")
            if soc.ProposalState(proposal.lifecycle_state) is not soc.ProposalState.RECOMMENDED:
                raise _denied(soc.DenialCode.PROPOSAL_STATE_INVALID)
            # One pending draft per (proposal, version): a fresh challenge on
            # the same version is a stable denial (the partial unique is the
            # authority; this is the readable surface).
            pending = (
                await session.execute(
                    select(ResearchChallenge.id).where(
                        ResearchChallenge.proposal_id == proposal.id,
                        ResearchChallenge.proposal_version == int(proposal.current_version),
                        ResearchChallenge.state == "pending",
                    )
                )
            ).first()
            if pending is not None:
                raise _denied(soc.DenialCode.LAUNCH_CHALLENGE_PENDING)
            payload = await self._resolve_launch_payload(session, proposal=proposal, spec=spec)
            sha = soc.canonical_payload_sha256(payload)
            challenge_id = new_id()
            expires_at = _dt(payload["expires_at"])
            session.add(
                ResearchChallenge(
                    id=challenge_id,
                    room_id=proposal.room_id,
                    proposal_id=proposal.id,
                    proposal_version=int(proposal.current_version),
                    draft_payload=payload,
                    payload_sha256=sha,
                    state="pending",
                    operator_actor=operator_actor,
                    expires_at=expires_at,
                )
            )
            await session.flush()
            payload_holder["challenge_id"] = challenge_id
            payload_holder["payload_sha256"] = sha
            payload_holder["expires_at"] = expires_at.isoformat()

        # config_scope: a pending DRAFT (no room-local event, no room_seq); the
        # receipt + one-pending-per-(proposal,version) partial unique dedupe.
        result = await self._run_effect(
            MutationRequest(
                room_id=proposal_id,  # config_scope: room_id is unused for locking
                effect_key=f"cmd:operator:research.challenge:{proposal_id}:{_spec_version(spec)}",
                input={"challenge": _canonical_input(spec)},
                actor_type="operator",
                actor_id=operator_actor,
                event_type="",
                payload=payload_holder,
                apply=apply,
                config_scope=True,
            )
        )
        if isinstance(result, DomainError):
            return result
        stored = result.result or {}
        return ChallengeResult(
            challenge_id=stored["challenge_id"],
            payload_sha256=stored["payload_sha256"],
            expires_at=stored["expires_at"],
            replayed=result.replayed,
        )

    # --- 8.1 confirm (committed effect) -------------------------------------

    async def confirm_challenge(
        self,
        *,
        challenge_id: str,
        operator_actor: str = OPERATOR_ACTOR,
    ) -> AuthorizationResult | DomainError:
        """§11.1: re-resolve + create the authorization from the exact draft."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        room_id = await self._challenge_room_id(challenge_id)
        if isinstance(room_id, DomainError):
            return room_id
        auth_holder: dict[str, Any] = {}
        # Set by apply() when a drift/terminal denial fires: the challenge's
        # terminal state is a SEPARATE committed fact (it must survive the
        # authorization transaction's rollback — the denial rolls back the
        # authorization write, not the challenge's expiry).
        expired_flag: dict[str, bool] = {"value": False}

        async def apply(session: AsyncSession) -> None:
            challenge = (
                await session.execute(
                    select(ResearchChallenge).where(ResearchChallenge.id == challenge_id).with_for_update()
                )
            ).scalar_one_or_none()
            if challenge is None:
                raise not_found("research_challenge")
            if challenge.state != "pending":
                raise _denied(soc.DenialCode.AUTHORIZATION_TERMINAL)
            now = datetime.now(UTC)
            if _dt(challenge.expires_at) <= now:
                challenge.state = "expired"
                expired_flag["value"] = True
                raise _denied(soc.DenialCode.AUTHORIZATION_TERMINAL)
            proposal = (
                await session.execute(
                    select(Proposal).where(Proposal.id == challenge.proposal_id).with_for_update()
                )
            ).scalar_one()
            # Drift pin (a): the proposal version must be unchanged since the
            # challenge (a revision supersedes the draft).
            if int(proposal.current_version) != int(challenge.proposal_version):
                challenge.state = "expired"
                expired_flag["value"] = True
                raise _denied(soc.DenialCode.LAUNCH_PAYLOAD_DRIFT)
            # Drift pin (b): RE-resolve the exact payload from the stored draft
            # spec and compare the substantive fields (agents/profiles/policy
            # must be unchanged; wall clock + snapshot provenance excluded).
            draft = challenge.draft_payload
            re_resolved = await self._resolve_launch_payload(
                session, proposal=proposal, spec=_draft_to_spec(draft)
            )
            if soc.launch_payload_drift(draft, re_resolved):
                challenge.state = "expired"
                expired_flag["value"] = True
                raise _denied(soc.DenialCode.LAUNCH_PAYLOAD_DRIFT)
            # No drift: create the EXACT authorization from the draft.
            auth_id = new_id()
            session.add(
                ResearchAuthorization(
                    id=auth_id,
                    room_id=challenge.room_id,
                    proposal_id=challenge.proposal_id,
                    proposal_version=int(challenge.proposal_version),
                    ballot_id=proposal.last_completed_ballot_id,
                    launch_payload=draft,
                    payload_sha256=challenge.payload_sha256,
                    expires_at=_dt(draft["expires_at"]),
                    state="pending",
                    operator_actor=challenge.operator_actor,
                )
            )
            challenge.state = "confirmed"
            challenge.authorization_id = auth_id
            challenge.confirmed_at = now
            await session.flush()
            # The payload IS the room-local event (extra-forbid catalog
            # contract) — the service result is rebuilt from the row.
            auth_holder["authorization_id"] = auth_id
            auth_holder["proposal_id"] = challenge.proposal_id
            auth_holder["payload_sha256"] = challenge.payload_sha256
            auth_holder["expires_at"] = _dt(draft["expires_at"]).isoformat()

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"cmd:operator:research.confirm:{challenge_id}",
                input={"confirm": challenge_id},
                actor_type="operator",
                actor_id=operator_actor,
                event_type="research.authorization_created",
                payload=auth_holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            # A drift/terminal denial rolled back the authorization write; the
            # challenge's terminal state must still persist (separate commit).
            if expired_flag["value"]:
                await self._commit_challenge_expired(challenge_id)
            return result
        # The payload is the catalog event; the result is rebuilt from the row.
        auth_id = (result.result or {})["authorization_id"]
        auth = await self.get_authorization(authorization_id=auth_id)
        assert auth is not None
        return AuthorizationResult(
            authorization_id=auth["id"],
            state=auth["state"],
            payload_sha256=auth["payload_sha256"],
            replayed=result.replayed,
        )

    async def _commit_challenge_expired(self, challenge_id: str) -> None:
        """§11.1: persist a drift/terminal-expired challenge as a separate
        committed fact (the authorization transaction that denied it has
        already rolled back). Idempotent: only a still-pending challenge is
        flipped to ``expired``."""
        async with self._session_factory() as session:
            try:
                challenge = (
                    await session.execute(
                        select(ResearchChallenge)
                        .where(ResearchChallenge.id == challenge_id)
                        .with_for_update()
                    )
                ).scalar_one_or_none()
                if challenge is None or challenge.state != "pending":
                    return
                challenge.state = "expired"
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    # --- 8.1 revoke / expire --------------------------------------------------

    async def revoke_authorization(
        self,
        *,
        authorization_id: str,
        operator_actor: str = OPERATOR_ACTOR,
    ) -> AuthorizationResult | DomainError:
        """§11.1: a PENDING authorization is revoked before consumption."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        room_id = await self._authorization_room_id(authorization_id)
        if isinstance(room_id, DomainError):
            return room_id
        holder: dict[str, Any] = {}

        async def apply(session: AsyncSession) -> None:
            auth = (
                await session.execute(
                    select(ResearchAuthorization)
                    .where(ResearchAuthorization.id == authorization_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if auth is None:
                raise not_found("research_authorization")
            if auth.state != "pending":
                raise _denied(soc.DenialCode.AUTHORIZATION_TERMINAL)
            auth.state = "revoked"
            await session.flush()
            holder["authorization_id"] = auth.id

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"cmd:operator:research.revoke:{authorization_id}",
                input={"revoke": authorization_id},
                actor_type="operator",
                actor_id=operator_actor,
                event_type="research.authorization_revoked",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        auth = await self.get_authorization(authorization_id=authorization_id)
        assert auth is not None
        return AuthorizationResult(
            authorization_id=auth["id"],
            state=auth["state"],
            payload_sha256=auth["payload_sha256"],
            replayed=result.replayed,
        )

    async def expire_authorization(
        self,
        *,
        authorization_id: str,
        now: datetime | None = None,
    ) -> AuthorizationResult | DomainError:
        """§11.5: a PENDING authorization passed its calendar expiry
        (deterministic — no model call)."""
        if not self.mode_enabled():
            raise _mode_not_enabled()
        now = now or datetime.now(UTC)
        room_id = await self._authorization_room_id(authorization_id)
        if isinstance(room_id, DomainError):
            return room_id
        holder: dict[str, Any] = {}

        async def apply(session: AsyncSession) -> None:
            auth = (
                await session.execute(
                    select(ResearchAuthorization)
                    .where(ResearchAuthorization.id == authorization_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if auth is None:
                raise not_found("research_authorization")
            if auth.state != "pending":
                raise _denied(soc.DenialCode.AUTHORIZATION_TERMINAL)
            if auth.expires_at is None or not soc.authorization_expired(
                expires_at=_dt(auth.expires_at), now=now
            ):
                raise _denied(soc.DenialCode.AUTHORIZATION_TERMINAL)
            auth.state = "expired"
            await session.flush()
            holder["authorization_id"] = auth.id

        result = await self._run_effect(
            MutationRequest(
                room_id=room_id,
                effect_key=f"cmd:system:research.expire:{authorization_id}",
                input={"expire": authorization_id},
                actor_type="system",
                actor_id="authorization-expiry",
                event_type="research.authorization_expired",
                payload=holder,
                apply=apply,
            )
        )
        if isinstance(result, DomainError):
            return result
        auth = await self.get_authorization(authorization_id=authorization_id)
        assert auth is not None
        return AuthorizationResult(
            authorization_id=auth["id"],
            state=auth["state"],
            payload_sha256=auth["payload_sha256"],
            replayed=result.replayed,
        )

    # --- reads ----------------------------------------------------------------

    async def get_authorization(self, *, authorization_id: str) -> dict[str, Any] | None:
        async with self._session_factory() as session:
            auth = (
                await session.execute(
                    select(ResearchAuthorization).where(ResearchAuthorization.id == authorization_id)
                )
            ).scalar_one_or_none()
        if auth is None:
            return None
        return {
            "id": auth.id,
            "room_id": auth.room_id,
            "proposal_id": auth.proposal_id,
            "proposal_version": auth.proposal_version,
            "state": auth.state,
            "payload_sha256": auth.payload_sha256,
            "launch_payload": auth.launch_payload,
            "consumed_launch_id": auth.consumed_launch_id,
            "expires_at": _dt(auth.expires_at).isoformat() if auth.expires_at else None,
        }

    # --- room lookups (pre-mutation, read-only) --------------------------------

    async def _challenge_room_id(self, challenge_id: str) -> str | DomainError:
        async with self._session_factory() as session:
            row = (
                await session.execute(
                    select(ResearchChallenge.room_id).where(ResearchChallenge.id == challenge_id)
                )
            ).scalar_one_or_none()
        if row is None:
            return not_found("research_challenge")
        return str(row)

    async def _authorization_room_id(self, authorization_id: str) -> str | DomainError:
        async with self._session_factory() as session:
            row = (
                await session.execute(
                    select(ResearchAuthorization.room_id).where(ResearchAuthorization.id == authorization_id)
                )
            ).scalar_one_or_none()
        if row is None:
            return not_found("research_authorization")
        return str(row)


# --- helpers ---------------------------------------------------------------------


def _challenge_spec_ok(spec: dict[str, Any]) -> DomainError | None:
    """Pre-transaction spec bounds (returned, not raised)."""
    members = spec.get("members")
    if not (isinstance(members, list) and 3 <= len(members) <= 6):
        return _validation("members must be 3-6 launch members")
    for m in members:
        if not (
            isinstance(m, dict)
            and isinstance(m.get("agent_handle"), str)
            and m.get("agent_handle")
            and isinstance(m.get("role"), str)
            and m.get("role")
        ):
            return _validation("each member needs agent_handle + role")
    if spec.get("child_mode") not in ("research", "debate"):
        return _validation("child_mode must be research or debate")
    brief = spec.get("brief")
    if not (isinstance(brief, str) and 1 <= len(brief) <= 4_000):
        return _validation("brief must be a 1-4000 char launch objective")
    if spec.get("publication_policy") not in ("none", "approved_only", "auto"):
        return _validation("publication_policy must be none|approved_only|auto")
    return None


def _canonical_input(spec: dict[str, Any]) -> dict[str, Any]:
    """The stable idempotency input (sorted) for a challenge."""
    return {
        "members": sorted((m.get("agent_handle"), m.get("role")) for m in (spec.get("members") or [])),
        "child_mode": spec.get("child_mode"),
        "child_title": spec.get("child_title"),
        "brief": spec.get("brief"),
        "budget": spec.get("budget"),
        "grants": spec.get("grants"),
        "publication_policy": spec.get("publication_policy"),
        "ttl_hours": spec.get("ttl_hours"),
    }


def _spec_version(spec: dict[str, Any]) -> str:
    """A stable discriminator for the challenge effect key (the exact spec)."""
    canon = json.dumps(_canonical_input(spec), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()[:12]


def _draft_to_spec(draft: dict[str, Any]) -> dict[str, Any]:
    """Rebuild the operator's launch spec from a stored draft payload (so
    confirm RE-resolves the same payload from the same inputs). The draft
    carries the resolved members; the spec reconstructs the handle spec from
    them (handle was pinned on each resolved member)."""
    members = [{"agent_handle": m["handle"], "role": m["role"]} for m in (draft.get("members") or [])]
    return {
        "members": members,
        "child_mode": draft.get("child_mode"),
        "child_title": draft.get("child_title"),
        "brief": draft.get("brief"),
        "budget": draft.get("budget"),
        "grants": draft.get("grants"),
        "publication_policy": draft.get("publication_policy"),
        "ttl_hours": draft.get("ttl_hours") or AUTHORIZATION_TTL_HOURS,
    }
