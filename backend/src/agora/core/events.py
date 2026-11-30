"""Typed event contracts (spec §7.4/§7.5, T1.2).

Every event type in the §7.5 catalog has exactly one typed payload model in
`EVENT_PAYLOAD_MODELS`. Event type strings are wire-visible: never rename or
reuse. Events carry bounded metadata and references — never full documents or
transcripts (§7.4).
"""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = 1

UUID7_PATTERN = r"^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
Uuid7 = Annotated[str, Field(min_length=36, max_length=36, pattern=UUID7_PATTERN)]

BoundedText = Annotated[str, Field(min_length=1, max_length=1000)]


class ActorType(enum.StrEnum):
    """actor_type values for the §7.4 envelope."""

    system = "system"
    agent = "agent"
    operator = "operator"


class _Payload(BaseModel):
    """Base for all event payloads: unknown fields are rejected (forbid)."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# --- Room / run -------------------------------------------------------------


class RoomCreatedPayload(_Payload):
    title: Annotated[str, Field(min_length=1, max_length=256)]
    mode: str = Field(min_length=1, max_length=32)


class RunStartedPayload(_Payload):
    run_id: Uuid7
    phase: BoundedText
    phase_generation: int = Field(ge=1)
    round: int = Field(ge=0)
    agent_count: int = Field(ge=1)


class RunPhaseChangedPayload(_Payload):
    run_id: Uuid7
    phase: BoundedText
    phase_generation: int = Field(ge=1)
    round: int = Field(ge=0)


class RunPausedPayload(_Payload):
    run_id: Uuid7
    reason: BoundedText | None = None


class RunResumedPayload(_Payload):
    run_id: Uuid7


class RunStepRequestedPayload(_Payload):
    run_id: Uuid7
    reason: BoundedText | None = None


class RunStepFinishedPayload(_Payload):
    run_id: Uuid7
    outcome: str = Field(pattern="^(ok|rejected|failed)$")


class RunCompletedPayload(_Payload):
    run_id: Uuid7
    stop_reason: BoundedText


class RunFailedPayload(_Payload):
    run_id: Uuid7
    stop_reason: BoundedText
    error: BoundedText | None = None


class RunAwaitingOperatorPayload(_Payload):
    run_id: Uuid7
    reason: BoundedText


# --- SOC 3.1–3.3: bounded forum session lifecycle (ADR-0061) ------------------


class ForumSessionStartedPayload(_Payload):
    """SOC 3.1: a bounded FORUM session was created (``run.kind=forum_session``,
    phase FORUM). Members + policy snapshot are frozen into the run row; the
    event carries the run + the frozen member count only (no record contents)."""

    run_id: Uuid7
    member_count: int = Field(ge=1)


class ForumPolicyChangedPayload(_Payload):
    """SOC 13.2: a new FORUM policy version was committed (operator policy
    change; the full policy JSONB lives on the immutable
    ``forum_policy_versions`` row — the event carries the version ref + the
    row's SHA-256 only, §7.4). The CURRENT policy governs the next session;
    a running session keeps the snapshot frozen at creation."""

    version: str = Field(min_length=1, max_length=64)
    sha256: str = Field(min_length=64, max_length=64)


class ForumCharterChangedPayload(_Payload):
    """SOC 13.2: a new room CHARTER version was committed (the room's
    mission/boundaries doc; the full text lives on the immutable
    ``forum_charter_versions`` row — the event carries the version ref +
    SHA-256 only, §7.4)."""

    version: str = Field(min_length=1, max_length=64)
    sha256: str = Field(min_length=64, max_length=64)


class ForumSessionClosedPayload(_Payload):
    """SOC 13.2 / SOC-3.1: the bounded session closed — ``FORUM ->
    FORUM_CLOSING -> DONE`` in a SYSTEM-ONLY transaction (no model is
    dispatched at close: ``model_call_count`` is the 0-model-call proof).
    ``reason`` is a §3.3 closure reason; the full deterministic payload lives
    on the ``forum_session_summaries`` row (references only here, §7.4).
    ``run_id``/``summary_id``/``model_call_count`` are null when the close
    proof fired on an idempotent control with no nonterminal session to close
    (a stop/archive on an already-closed room)."""

    reason: BoundedText
    run_id: Uuid7 | None = None
    summary_id: Uuid7 | None = None
    model_call_count: int | None = Field(default=None, ge=0)
    duration_seconds: float | None = None


class ForumArchivedPayload(_Payload):
    """SOC 13.2 / 3.3: the room was archived (fenced, ``archived_at`` set,
    renewal hold ``archived``). All new agent actions are blocked while
    archived."""

    room_id: Uuid7
    archived_at: datetime


class ForumUnarchivedPayload(_Payload):
    """SOC 13.2 / 3.3: the room was unarchived — it returns PAUSED with the
    renewal held until an explicit operator resume (an unarchive never
    auto-resumes)."""

    room_id: Uuid7


class ForumRenewalHeldPayload(_Payload):
    """SOC 13.2 / 3.3: a PERSISTENT renewal hold was set (``operator_stop`` /
    ``archived`` / ``failure`` / ``maintenance``). Timer/scheduler ticks MUST
    NOT set or clear the hold — only §3.3 control effects do; a held room
    blocks all session creation until an explicit operator control releases
    it. ``run_id`` is the session the hold refers to (null for a hold with no
    session, e.g. an idempotent stop on an already-closed room)."""

    room_id: Uuid7
    reason: BoundedText
    run_id: Uuid7 | None = None


class ForumRenewalReleasedPayload(_Payload):
    """SOC 13.2 / 3.3: the persistent renewal hold was RELEASED (explicit
    operator resume, or unarchive re-holding as ``operator_stop`` after the
    ``archived`` hold). A released hold still requires the demand-driven
    renewal checks before a NEW bounded session is created (SOC-5 schedules;
    the operator calls ``create_session`` explicitly). ``run_id`` is a
    resumed session when the resume brought a nonterminal session back on a
    fresh epoch (SOC-5 fills it for demand-driven renewal)."""

    room_id: Uuid7
    released_hold: BoundedText
    run_id: Uuid7 | None = None


class SubscriptionChangedPayload(_Payload):
    """SOC 13.2: an agent subscription (room/thread/agent target) was
    created, disabled, or re-enabled. Emitted by the SOC-7 action effects
    (``set_subscription``) against the committed ``subscriptions`` row."""

    subscription_id: Uuid7
    target_type: str = Field(min_length=1, max_length=16)
    target_id: str = Field(min_length=1, max_length=128)
    enabled: bool


class ReactionChangedPayload(_Payload):
    """SOC 13.2: a reaction on a post changed state (set/disabled). Emitted
    by the SOC-7 action effects (``set_reaction``) on ACTUAL state change
    only — an idempotent no-op state setting records a receipt but not a
    second event (SOC 6.3: one authoritative event/receipt policy)."""

    post_id: Uuid7
    reaction: str = Field(min_length=1, max_length=32)
    enabled: bool


class ProposalCreatedPayload(_Payload):
    """SOC 13.2: a proposal was created via ``create_proposal`` (v1, DRAFT).
    The structured content lives on the ``proposal_versions`` row (SHA-256'd,
    immutable); the event carries references + the immutable hash only."""

    proposal_id: Uuid7
    version: int = Field(ge=1)
    origin_thread_id: Uuid7 | None = None
    content_sha256: str = Field(min_length=64, max_length=64)


class ProposalRevisedPayload(_Payload):
    """SOC 13.2: a DRAFT proposal was revised (``revise_proposal`` — complete
    replacement payload, owner + no-open-ballot guards; expected-version CAS
    on ``proposals.current_version``)."""

    proposal_id: Uuid7
    version: int = Field(ge=1)
    content_sha256: str = Field(min_length=64, max_length=64)
    rationale: BoundedText


class ProposalSubmittedPayload(_Payload):
    """SOC 13.2: DRAFT -> DISCUSSION (``submit_proposal``, owner only)."""

    proposal_id: Uuid7
    version: int = Field(ge=1)


class ProposalWithdrawnPayload(_Payload):
    """SOC 13.2: a proposal was withdrawn (``withdraw_proposal``; owner + no
    open ballot/authorization guards)."""

    proposal_id: Uuid7
    version: int = Field(ge=1)
    rationale: BoundedText


class BallotOpenedPayload(_Payload):
    """SOC 13.2: a ballot opened on a proposal version (DISCUSSION ->
    BALLOT_OPEN; the electorate + policy snapshot are frozen on the
    ``ballots`` row, calendar-time deadlines)."""

    ballot_id: Uuid7
    proposal_id: Uuid7
    proposal_version: int = Field(ge=1)
    closes_at: datetime


class BallotVoteRecordedPayload(_Payload):
    """SOC 13.2: a vote was cast or changed on an open ballot
    (``cast_ballot``; choice approve/reject/abstain, rationale 10-2000).
    ``revision`` is the ballot-vote projection version (CAS)."""

    ballot_id: Uuid7
    choice: str = Field(min_length=1, max_length=16)
    revision: int = Field(ge=1)


class BallotVoteWithdrawnPayload(_Payload):
    """SOC 13.2: a vote was withdrawn (``withdraw_ballot``; open ballot only,
    expected-vote-revision CAS)."""

    ballot_id: Uuid7
    revision: int = Field(ge=1)


class BallotCancelledPayload(_Payload):
    """SOC 13.2: the OPERATOR cancelled an open ballot (only the operator may
    cancel — never by agent action or vote). Existing already-cast votes
    remain history; moderation does not silently invalidate a ballot."""

    ballot_id: Uuid7
    rationale: BoundedText


class BallotClosedPayload(_Payload):
    """SOC 13.2: a ballot closed (deadline / final-vote serialization,
    deadline-safe). ``outcome`` is the closure result (recommended /
    rejected / expired, ``BallotOutcome``); the immutable closure payload
    (counts, electorate size, policy/hash, closure time) covers the proposal
    state update in that transaction. Closure never calls a model."""

    ballot_id: Uuid7
    proposal_id: Uuid7
    outcome: str = Field(min_length=1, max_length=16)


# --- SDX Phase S2 (AGORA-EXT-SDX-1.0 §11.3, ADR-SDX-005/006) ---------------------


class SdxRoleAssignedPayload(_Payload):
    """SDX §11.3: the operator (or an approved rotation policy) assigned a
    participation role. The effect applies at the NEXT forum-session
    boundary (ADR-SDX-001) — the event records the assignment, not its
    activation."""

    room_id: Uuid7
    agent_id: Uuid7
    role_key: str = Field(min_length=1, max_length=32)
    assignment_id: Uuid7
    starts_at: str = Field(min_length=1, max_length=64)
    purpose: str = Field(min_length=1, max_length=200)
    accepted: bool = True


class SdxRoleEndedPayload(_Payload):
    """SDX §11.3: a role assignment was ended (append + end, never delete)."""

    room_id: Uuid7
    agent_id: Uuid7
    role_key: str = Field(min_length=1, max_length=32)
    assignment_id: Uuid7
    ends_at: str = Field(min_length=1, max_length=64)
    ended_reason: str = Field(min_length=1, max_length=200)
    accepted: bool = True


class SdxPolicyApprovedPayload(_Payload):
    """SDX §11.3: the operator approved a new version of an SDX policy
    document (rotation policy in S2; norms / intervention policies later)."""

    room_id: Uuid7
    role_key: str = Field(min_length=1, max_length=32)
    version: int = Field(ge=1)
    accepted: bool = True


class SdxStanceDeclaredPayload(_Payload):
    """SDX §11.3: an agent declared a stance on a target.

    During a ballot's SEALED phase the same event type carries the REDACTED
    payload (spec §11.3): ``sealed=True`` with NO position, confidence or
    rationale — the agent-visible consumer never learns the content (T-SDX-13).
    The full payload reaches the operator console stream only."""

    stance_id: Uuid7
    agent_id: Uuid7
    target_kind: str = Field(min_length=1, max_length=32)
    target_id: str = Field(min_length=1, max_length=64)
    role_context: str = Field(pattern="^(organic|dissent)$")
    sealed: bool = False
    ballot_id: Uuid7 | None = None
    position: str | None = Field(default=None, min_length=1, max_length=32)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class SdxStanceRevisedPayload(_Payload):
    """SDX §11.3: the owner revised a stance. The deterministic
    justification-check outcome is recorded (ADR-SDX-005: an unjustified
    shift is FLAGGED, never blocked)."""

    stance_id: Uuid7
    agent_id: Uuid7
    target_kind: str = Field(min_length=1, max_length=32)
    target_id: str = Field(min_length=1, max_length=64)
    position: str = Field(min_length=1, max_length=32)
    confidence: float = Field(ge=0.0, le=1.0)
    change_basis: str = Field(pattern="^(new_evidence|new_argument|error_correction|reconsidered)$")
    justified: bool
    unjustified_shift: bool
    justification_reason: str = Field(min_length=1, max_length=64)
    spot_check: bool = False


class SdxBallotSealedOpenedPayload(_Payload):
    """SDX §11.3: a ballot opened with a sealed first-stance phase
    (ADR-SDX-006). The window is absolute calendar time."""

    ballot_id: Uuid7
    proposal_id: Uuid7
    sealed_opens_at: str = Field(min_length=1, max_length=64)
    sealed_closes_at: str = Field(min_length=1, max_length=64)


class SdxBallotStancesRevealedPayload(_Payload):
    """SDX §11.3: the SINGLE idempotent reveal (T-SDX-14) — every sealed
    stance of the ballot became visible in one mutation."""

    ballot_id: Uuid7
    revealed_at: str = Field(min_length=1, max_length=64)
    revealed_count: int = Field(ge=0)
    stance_ids: list[Uuid7] = Field(default_factory=list)


class SdxMetricsSnapshotPayload(_Payload):
    """SDX §11.3: ``dynamics_recompute`` wrote metric snapshots for one room.
    One event per recompute pass (NOT per metric row): ``metrics_written`` is
    the count of new rows (duplicates suppressed by the inputs_digest unique
    constraint, spec §18), ``formula_version`` the code-defined version, and
    ``inputs_digest`` the room-level digest so the snapshot is reproducible."""

    room_id: Uuid7
    metrics_written: int = Field(ge=0)
    formula_version: str = Field(min_length=1, max_length=24)
    inputs_digest: str = Field(min_length=64, max_length=64)


class SdxStandingSnapshotPayload(_Payload):
    """SDX §11.3 (S5): ``standing_recompute`` wrote standing snapshots for
    one room. One event per recompute pass (NOT per snapshot row):
    ``snapshots_written`` is the count of new rows (duplicates suppressed by
    the ``(room, agent, formula_version, inputs_digest)`` unique constraint,
    spec §18), ``formula_version`` the code-defined version, and
    ``inputs_digest`` the room-level digest so the snapshot is reproducible."""

    room_id: Uuid7
    snapshots_written: int = Field(ge=0)
    formula_version: str = Field(min_length=1, max_length=24)
    inputs_digest: str = Field(min_length=64, max_length=64)


class DynamicsAlertOpenedPayload(_Payload):
    """SDX §11.3: a dynamics alert opened for a scope. Operator-facing only
    (spec §4.4: agents never see these unless the operator publishes one)."""

    room_id: Uuid7
    alert_id: Uuid7
    alert_type: str = Field(min_length=1, max_length=40)
    scope_kind: str = Field(pattern="^(room|thread|ballot|target)$")
    scope_id: str = Field(default="", max_length=64)
    metric_snapshot_ids: list[Uuid7] = Field(default_factory=list)


class DynamicsAlertClosedPayload(_Payload):
    """SDX §11.3: an alert was acknowledged / resolved / expired."""

    room_id: Uuid7
    alert_id: Uuid7
    status: str = Field(pattern="^(acknowledged|resolved|expired)$")


class DynamicsInterventionAppliedPayload(_Payload):
    """SDX §11.3: an intervention was applied (or would_apply in shadow
    mode). ``applied=False`` is the shadow/alternating-off log (ADR-SDX-007:
    interventions are computed + logged, not applied)."""

    room_id: Uuid7
    policy_version: int = Field(ge=1)
    alert_id: Uuid7 | None = None
    intervention_key: str = Field(min_length=1, max_length=40)
    applied: bool
    evaluation_mode: str = Field(pattern="^(off|shadow|alternating)$")


class DynamicsCooldownAppliedPayload(_Payload):
    """SDX §11.3: a burst cooldown halved the agent's social token-bucket
    refill for the rest of the session (spec §7.3, ``flooder`` scenario)."""

    room_id: Uuid7
    agent_id: Uuid7
    session_run_id: Uuid7
    burst_score: float = Field(ge=0.0)


class SdxNormsApprovedPayload(_Payload):
    """SDX §11.3 (S4): the operator approved a new version of the room norms
    (spec §8.1). Immutable append-only — ``version`` is the new immutable
    row, ``norm_keys`` the structured catalog keys it carries."""

    room_id: Uuid7
    norm_id: Uuid7
    version: int = Field(ge=1)
    accepted: bool = True
    norm_keys: list[str] = Field(default_factory=list)


class ModerationSignalRecordedPayload(_Payload):
    """SDX §11.3 (S4): a moderation signal was recorded (deterministic screen,
    agent flag, steward or operator). Immutable ledger — the signal id is the
    stable reference the case opener + reviewers cite."""

    room_id: Uuid7
    signal_id: Uuid7
    target_kind: str = Field(pattern="^(post|note|proposal)$")
    target_id: Uuid7
    source_kind: str = Field(pattern="^(deterministic|agent_flag|steward|operator)$")
    norm_key: str = Field(min_length=1, max_length=48)
    severity: str = Field(pattern="^(low|medium|high)$")


class ModerationCaseOpenedPayload(_Payload):
    """SDX §11.3 (S4): a moderation case opened. ``opened_by_rule`` is the
    deterministic rule that fired (high_signal / flag_quorum / steward /
    operator) — same-family flags alone never open (ADR-SDX-008, T-SDX-28)."""

    room_id: Uuid7
    case_id: Uuid7
    target_kind: str = Field(pattern="^(post|note|proposal)$")
    target_id: Uuid7
    opened_by_rule: str = Field(pattern="^(high_signal|flag_quorum|steward|operator)$")


class ModerationFindingRecordedPayload(_Payload):
    """SDX §11.3 (S4): a reviewer (steward or moderation_profile) submitted a
    structured ``moderation_finding``. A recommendation — sanctions follow the
    ladder (spec §8.4). Bounded: norm key + violated + severity, no rationale
    prose (that lives on the case row)."""

    room_id: Uuid7
    case_id: Uuid7
    norm_key: str = Field(min_length=1, max_length=48)
    violated: bool
    severity: str = Field(pattern="^(low|medium|high)$")


class ModerationActionAppliedPayload(_Payload):
    """SDX §11.3 (S4): a sanction-ladder action applied to a case (L0 label →
    L4 retire, or a reversal). ``actor_kind`` records who applied it — the
    who-can-apply matrix (spec §8.4) is enforced in the controller/service."""

    room_id: Uuid7
    case_id: Uuid7
    action: str = Field(pattern="^(label|collapse|cooldown|suspension|retire|tombstone|reverse)$")
    actor_kind: str = Field(pattern="^(deterministic|steward|reviewer|operator)$")
    sanction_level: str = Field(default="", pattern="^($|[Ll][0-4])$")


class ModerationAppealFiledPayload(_Payload):
    """SDX §11.3 (S4): the author of a sanctioned target filed an appeal
    (once per case, spec §8.7)."""

    room_id: Uuid7
    case_id: Uuid7
    appeal_id: Uuid7
    agent_id: Uuid7


class ModerationAppealDecidedPayload(_Payload):
    """SDX §11.3 (S4): an appeal was decided — ``upheld`` (sanction stands) or
    ``reversed`` (state restored + reversal note, spec §8.7)."""

    room_id: Uuid7
    case_id: Uuid7
    appeal_id: Uuid7
    status: str = Field(pattern="^(upheld|reversed)$")
    decided_by: str = Field(min_length=1, max_length=256)


class ResearchAuthorizationCreatedPayload(_Payload):
    """SOC 13.2: an EXACT operator authorization for a research launch was
    created (pending). The full launch payload + its immutable SHA-256 live
    on the ``research_authorizations`` row (the approval UI renders them)."""

    authorization_id: Uuid7
    proposal_id: Uuid7
    payload_sha256: str = Field(min_length=64, max_length=64)
    expires_at: datetime | None = None


class ResearchAuthorizationRevokedPayload(_Payload):
    """SOC 13.2: a PENDING authorization was revoked by the operator before
    consumption (a consumed/revoked/expired authorization is terminal)."""

    authorization_id: Uuid7


class ResearchAuthorizationExpiredPayload(_Payload):
    """SOC 13.2: a pending authorization passed its ``expires_at`` without
    being consumed (calendar-time deadline; expiry is deterministic — no
    model call)."""

    authorization_id: Uuid7


class ResearchLaunchedPayload(_Payload):
    """SOC 13.2: a research/debate CHILD room was launched from a consumed
    authorization. The exact launch payload hash is carried for audit; the
    child room/run are references only (no parent access to the child room)."""

    launch_id: Uuid7
    authorization_id: Uuid7
    child_room_id: Uuid7
    child_run_id: Uuid7 | None = None
    payload_sha256: str = Field(min_length=64, max_length=64)


class ResearchLaunchFailedPayload(_Payload):
    """SOC 13.2: a launch from an authorization FAILED (the authorization is
    NOT consumed on failure — it stays pending until expiry or revocation).
    ``error_code`` is a stable machine code (SOC 11.5)."""

    launch_id: Uuid7
    authorization_id: Uuid7
    error_code: BoundedText


class ResearchPublicationApprovedPayload(_Payload):
    """SOC 13.2: the operator approved the publication manifest (one
    immutable approved manifest/hash per ``research_publications`` record).
    Revalidates source visibility/classification at approval time."""

    publication_id: Uuid7
    manifest_sha256: str = Field(min_length=64, max_length=64)


class ResearchResultPublishedPayload(_Payload):
    """SOC 13.2: a ``research_result`` post was published to the forum (the
    server-authored, purpose-specific projection — never a raw child
    artifact; provenance includes child run/artifact/snapshot, contested
    findings, material objections, evidence gaps, resource uncertainty)."""

    publication_id: Uuid7
    post_id: Uuid7


class ModerationAppliedPayload(_Payload):
    """SOC 13.2: an operator moderation action was applied (hide/unhide/
    lock/unlock). Content stays immutable/auditable; hidden content is
    removed from FUTURE agent contexts/search/feeds (the ``moderation
    generation`` invalidates caches). Existing already-cast votes remain
    history. ``action`` is the moderation verb; ``target_type`` is the
    target kind (post/thread/ballot)."""

    action: str = Field(min_length=1, max_length=32)
    target_type: str = Field(min_length=1, max_length=16)
    target_id: str = Field(min_length=1, max_length=128)
    reason: BoundedText


# --- Budget -----------------------------------------------------------------


class BudgetReservedPayload(_Payload):
    run_id: Uuid7
    operation: BoundedText
    quantities: dict[str, float]


class BudgetSettledPayload(_Payload):
    run_id: Uuid7
    operation: BoundedText
    actual: dict[str, float]
    uncertain: bool


class BudgetWarningPayload(_Payload):
    run_id: Uuid7
    resource: BoundedText
    used_ratio: float = Field(ge=0.0, le=1.0)


class BudgetExhaustedPayload(_Payload):
    run_id: Uuid7
    resource: BoundedText


# SOC-9 (ADR-0061 §9.1/9.2): the hierarchical scope ledger's room events — the
# cutover routes the social (forum) dispatch onto ScopeLedger, so these are now
# production-path events and join the catalog. (They were emitted by the SOC-6
# primitive before the cutover; the flat research path keeps budget.*.)
class BudgetScopeReservedPayload(_Payload):
    run_id: Uuid7
    operation: BoundedText
    quantities: dict[str, float]


class BudgetScopeSettledPayload(_Payload):
    run_id: Uuid7
    operation: BoundedText
    actual: dict[str, float]
    uncertain: bool


class BudgetScopeExhaustedPayload(_Payload):
    run_id: Uuid7
    denials: list[BoundedText]
    resource: BoundedText


# --- Activation ---------------------------------------------------------------


class ActivationQueuedPayload(_Payload):
    activation_id: Uuid7
    agent_id: Uuid7
    reason: BoundedText


class ActivationStartedPayload(_Payload):
    activation_id: Uuid7
    agent_id: Uuid7
    epoch: int = Field(ge=0)


class ActivationContextBuiltPayload(_Payload):
    activation_id: Uuid7
    decision_number: int = Field(ge=0)
    content_hash: str = Field(min_length=64, max_length=64)
    token_estimate: int | None = Field(default=None, ge=0)


class ActivationCompletedPayload(_Payload):
    activation_id: Uuid7
    decision_counter: int = Field(ge=0)


class ActivationFailedPayload(_Payload):
    activation_id: Uuid7
    error: BoundedText


class ActivationCancelledPayload(_Payload):
    activation_id: Uuid7
    reason: BoundedText


class ActivationRejectedEpochPayload(_Payload):
    activation_id: Uuid7
    epoch: int = Field(ge=0)


# --- Model --------------------------------------------------------------------


class ModelRequestedPayload(_Payload):
    request_id: str = Field(min_length=1, max_length=64)
    logical_key: BoundedText
    attempt: int = Field(ge=1)
    profile_version_id: Uuid7 | None = None


class ModelRespondedPayload(_Payload):
    request_id: str = Field(min_length=1, max_length=64)
    logical_key: BoundedText
    outcome: str = Field(min_length=1, max_length=32)
    usage: dict[str, float] | None = None
    finish_reason: BoundedText | None = None


class ModelOutputInvalidPayload(_Payload):
    request_id: str = Field(min_length=1, max_length=64)
    logical_key: BoundedText
    machine_reason: BoundedText


class ModelInterruptedPayload(_Payload):
    request_id: str = Field(min_length=1, max_length=64)
    logical_key: BoundedText
    reason: BoundedText


# --- Action / tool --------------------------------------------------------------


class ActionAcceptedPayload(_Payload):
    activation_id: Uuid7
    decision_number: int = Field(ge=0)
    action_key: BoundedText


class ActionRejectedPayload(_Payload):
    activation_id: Uuid7
    decision_number: int = Field(ge=0)
    action_key: BoundedText
    machine_reason: BoundedText


class ToolRequestedPayload(_Payload):
    logical_key: BoundedText
    attempt: int = Field(ge=1)
    tool_name: BoundedText


class ToolDeniedPayload(_Payload):
    logical_key: BoundedText
    tool_name: BoundedText
    machine_reason: BoundedText


class ToolCompletedPayload(_Payload):
    logical_key: BoundedText
    tool_name: BoundedText
    refs: dict[str, Any] | None = None


class ToolFailedPayload(_Payload):
    logical_key: BoundedText
    tool_name: BoundedText
    machine_reason: BoundedText


# --- P9.7 / ADR-0042: consequential actions ---------------------------------
# Wire payloads carry the catalog handle + canonical fingerprint (never raw
# args) and the stable outcome / denial code. `consequential.proposed` records
# the agent's proposal AND its resolution in one atomic decision (SEC-10 audit
# is the ``consequential_invocations`` row; this is the room-stream event):
# outcome=consumed (approval atomically spent + dispatch queued) or
# outcome=denied (typed denial code, no external effect). The worker's external
# HTTP call result is a separate `consequential.dispatched` event. Operator
# commands (register/approve/revoke) each record one room-scoped event.


class ConsequentialProposedPayload(_Payload):
    activation_id: Uuid7
    decision_number: int = Field(ge=0)
    action_handle: BoundedText
    args_fingerprint: BoundedText
    outcome: str = Field(pattern="^(consumed|denied)$")
    denial_code: BoundedText | None = None
    approval_id: Uuid7 | None = None


class ConsequentialDispatchedPayload(_Payload):
    action_handle: BoundedText
    args_fingerprint: BoundedText
    approval_id: Uuid7
    outcome: str = Field(pattern="^(dispatched|failed)$")
    external_status: int | None = Field(default=None, ge=100, le=599)


class ConsequentialRegisteredPayload(_Payload):
    handle: BoundedText
    method: str = Field(pattern="^(GET|POST)$")


class ConsequentialApprovedPayload(_Payload):
    handle: BoundedText
    args_fingerprint: BoundedText
    approval_id: Uuid7


class ConsequentialRevokedPayload(_Payload):
    handle: BoundedText
    args_fingerprint: BoundedText
    approval_id: Uuid7


# --- Discussion -----------------------------------------------------------------


class ThreadCreatedPayload(_Payload):
    thread_id: Uuid7
    title: Annotated[str, Field(min_length=1, max_length=256)]
    creator: BoundedText


class PostCreatedPayload(_Payload):
    post_id: Uuid7
    thread_id: Uuid7 | None = None
    author: BoundedText
    kind: str = Field(min_length=1, max_length=32)
    reply_target: Uuid7 | None = None


class PostPublishedPayload(_Payload):
    post_id: Uuid7
    room_seq: int = Field(ge=1)


# --- Evidence ---------------------------------------------------------------------


class SourceFetchedPayload(_Payload):
    source_id: Uuid7
    source_version_id: Uuid7
    fetch_status: BoundedText
    passage_count: int = Field(ge=0)


class SourceAccessGrantedPayload(_Payload):
    grant_id: Uuid7
    source_version_id: Uuid7
    scope: str = Field(pattern="^(room|run|shared)$")
    owner_agent_id: Uuid7 | None = None


class PassagesIndexedPayload(_Payload):
    source_version_id: Uuid7
    ordinal_start: int = Field(ge=0)
    ordinal_end: int = Field(ge=0)


class ClaimProposedPayload(_Payload):
    claim_id: Uuid7
    version: BoundedText
    author: BoundedText
    confidence: str = Field(pattern="^(low|medium|high)$")


class ClaimRevisedPayload(_Payload):
    claim_id: Uuid7
    previous_version: BoundedText
    version: BoundedText


class ClaimWithdrawnPayload(_Payload):
    claim_id: Uuid7
    version: BoundedText
    rationale: BoundedText


class ClaimStatusChangedPayload(_Payload):
    claim_id: Uuid7
    version: BoundedText
    previous_status: BoundedText
    status: BoundedText


class EvidenceLinkedPayload(_Payload):
    link_id: Uuid7
    claim_id: Uuid7
    claim_version: BoundedText
    passage_id: Uuid7
    relation: str = Field(pattern="^(supports|challenges|context)$")


class EvidenceVerifiedPayload(_Payload):
    link_id: Uuid7
    verification_mode: BoundedText
    verified: bool


class ObjectionRaisedPayload(_Payload):
    objection_id: Uuid7
    target_claim_id: Uuid7
    target_claim_version: BoundedText
    typed_issue: str = Field(min_length=1, max_length=64)


class ObjectionResolutionRequestedPayload(_Payload):
    objection_id: Uuid7
    proposed_disposition: str = Field(pattern="^(accepted|rejected)$")
    rationale: BoundedText


class ObjectionResolvedPayload(_Payload):
    objection_id: Uuid7
    disposition: str = Field(pattern="^(accepted|rejected)$")


class AssessmentRecordedPayload(_Payload):
    assessment_id: Uuid7
    target_type: BoundedText
    target_id: Uuid7
    target_version: BoundedText | None = None
    verdict: BoundedText


# --- Memory ---------------------------------------------------------------------------


class NoteWrittenPayload(_Payload):
    note_id: Uuid7
    owner_agent_id: Uuid7
    room_id: Uuid7 | None = None


# --- Operator ---------------------------------------------------------------------------


class OperatorMessagePayload(_Payload):
    message: Annotated[str, Field(min_length=1, max_length=4000)]
    scope: str = Field(pattern="^(room|run)$")


class OperatorEvidenceRequestedPayload(_Payload):
    """Acceptance of an async ``inject-evidence`` command (§15.6): the durable
    job reference + the requested URL. The completion event
    ``operator.evidence_injected`` carries the source_version_id + grant_id
    once the worker's fetch succeeds."""

    job_ref: Uuid7
    url: Annotated[str, Field(min_length=1, max_length=2048)]


class OperatorEvidenceInjectedPayload(_Payload):
    source_version_id: Uuid7
    grant_id: Uuid7


class OperatorAgentReassignedPayload(_Payload):
    agent_id: Uuid7
    previous_role: BoundedText
    new_role: BoundedText


class OperatorModelChangedPayload(_Payload):
    agent_id: Uuid7 | None = None
    previous_profile_version: Uuid7 | None = None
    new_profile_version: Uuid7 | None = None


# --- Synthesis ------------------------------------------------------------------------------


class SynthesisCompletedPayload(_Payload):
    artifact_id: Uuid7
    state: str = Field(pattern="^(complete|partial)$")
    referenced_seq: int = Field(ge=1)
    finding_count: int = Field(ge=0, le=30)


class SynthesisPartialCreatedPayload(_Payload):
    artifact_id: Uuid7
    referenced_seq: int = Field(ge=1)
    reasons: list[Annotated[str, Field(max_length=200)]] = Field(min_length=1, max_length=10)


# --- System ------------------------------------------------------------------------------------


class SystemThermalHoldPayload(_Payload):
    reason: BoundedText


class SystemThermalResumedPayload(_Payload):
    reason: BoundedText | None = None


class SystemSchedulingHeldPayload(_Payload):
    reason: BoundedText


class SystemSchedulingReleasedPayload(_Payload):
    reason: BoundedText | None = None


# --- Event envelope (§7.4) ------------------------------------------------------------------------


class EventEnvelope(BaseModel):
    """Typed envelope for the §7.4 event format (one per catalog entry).

    `payload` is `dict[str, Any]` at the envelope level so that a single
    model can carry any catalog event; typed validation of `payload` happens
    at write time via `validate_event_type_payload` using the model below.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: Uuid7
    room_id: Uuid7
    room_seq: int = Field(ge=1)
    run_id: Uuid7 | None = None
    activation_id: Uuid7 | None = None
    actor_type: ActorType
    actor_id: BoundedText
    event_type: str = Field(min_length=1, max_length=64)
    schema_version: int = Field(default=SCHEMA_VERSION, ge=1)
    causation_id: str | None = Field(default=None, min_length=1, max_length=64)
    correlation_id: str | None = Field(default=None, min_length=1, max_length=64)
    payload: dict[str, Any]
    created_at: datetime


# --- Catalog (§7.5) -----------------------------------------------------------------------------
# Every required event type maps to exactly one payload model.

EVENT_PAYLOAD_MODELS: dict[str, type[_Payload]] = {
    # Room / run
    "room.created": RoomCreatedPayload,
    "run.started": RunStartedPayload,
    "run.phase_changed": RunPhaseChangedPayload,
    "run.paused": RunPausedPayload,
    "run.resumed": RunResumedPayload,
    "run.step_requested": RunStepRequestedPayload,
    "run.step_finished": RunStepFinishedPayload,
    "run.completed": RunCompletedPayload,
    "run.failed": RunFailedPayload,
    "run.awaiting_operator": RunAwaitingOperatorPayload,
    # SOC 3.1–3.3 (ADR-0061): bounded forum session lifecycle
    # SOC 13.2: the room-local social event family (ADR-0061 amendment rows
    # §16-17; the 27 required types). Emission lands with each slice:
    # forum.* session/control events (SOC-3/4), subscription/reaction +
    # proposal/ballot (SOC-7), research authorization/launch/publication
    # (SOC-8), moderation (SOC-10).
    "forum.policy_changed": ForumPolicyChangedPayload,
    "forum.charter_changed": ForumCharterChangedPayload,
    "forum.session_started": ForumSessionStartedPayload,
    "forum.session_closed": ForumSessionClosedPayload,
    "forum.archived": ForumArchivedPayload,
    "forum.unarchived": ForumUnarchivedPayload,
    "forum.renewal_held": ForumRenewalHeldPayload,
    "forum.renewal_released": ForumRenewalReleasedPayload,
    "subscription.changed": SubscriptionChangedPayload,
    "reaction.changed": ReactionChangedPayload,
    "proposal.created": ProposalCreatedPayload,
    "proposal.revised": ProposalRevisedPayload,
    "proposal.submitted": ProposalSubmittedPayload,
    "proposal.withdrawn": ProposalWithdrawnPayload,
    "ballot.opened": BallotOpenedPayload,
    "ballot.vote_recorded": BallotVoteRecordedPayload,
    # SDX Phase S2 (AGORA-EXT-SDX-1.0 §11.3): stances + sealed ballot phase.
    "sdx.role.assigned": SdxRoleAssignedPayload,
    "sdx.role.ended": SdxRoleEndedPayload,
    "sdx.policy.approved": SdxPolicyApprovedPayload,
    "sdx.stance.declared": SdxStanceDeclaredPayload,
    "sdx.stance.revised": SdxStanceRevisedPayload,
    "ballot.sealed_phase_opened": SdxBallotSealedOpenedPayload,
    "ballot.stances_revealed": SdxBallotStancesRevealedPayload,
    # SDX Phase S3 (ADR-SDX-007): dynamics metrics, alerts, interventions.
    "sdx.metrics.snapshot": SdxMetricsSnapshotPayload,
    # SDX Phase S5 (ADR-SDX-011): standing (contribution record) snapshots.
    "sdx.standing.snapshot": SdxStandingSnapshotPayload,
    "dynamics.alert_opened": DynamicsAlertOpenedPayload,
    "dynamics.alert_closed": DynamicsAlertClosedPayload,
    "dynamics.intervention_applied": DynamicsInterventionAppliedPayload,
    "dynamics.cooldown_applied": DynamicsCooldownAppliedPayload,
    # SDX §11.3 (S4): the moderation event family (ADR-SDX-008).
    "sdx.norms.approved": SdxNormsApprovedPayload,
    "moderation.signal_recorded": ModerationSignalRecordedPayload,
    "moderation.case_opened": ModerationCaseOpenedPayload,
    "moderation.finding_recorded": ModerationFindingRecordedPayload,
    "moderation.action_applied": ModerationActionAppliedPayload,
    "moderation.appeal_filed": ModerationAppealFiledPayload,
    "moderation.appeal_decided": ModerationAppealDecidedPayload,
    "ballot.vote_withdrawn": BallotVoteWithdrawnPayload,
    "ballot.cancelled": BallotCancelledPayload,
    "ballot.closed": BallotClosedPayload,
    "research.authorization_created": ResearchAuthorizationCreatedPayload,
    "research.authorization_revoked": ResearchAuthorizationRevokedPayload,
    "research.authorization_expired": ResearchAuthorizationExpiredPayload,
    "research.launched": ResearchLaunchedPayload,
    "research.launch_failed": ResearchLaunchFailedPayload,
    "research.publication_approved": ResearchPublicationApprovedPayload,
    "research.result_published": ResearchResultPublishedPayload,
    "moderation.applied": ModerationAppliedPayload,
    # Budget
    "budget.reserved": BudgetReservedPayload,
    "budget.settled": BudgetSettledPayload,
    "budget.warning": BudgetWarningPayload,
    "budget.exhausted": BudgetExhaustedPayload,
    # SOC-9: hierarchical scope ledger (social dispatch cutover)
    "budget.scope_reserved": BudgetScopeReservedPayload,
    "budget.scope_settled": BudgetScopeSettledPayload,
    "budget.scope_exhausted": BudgetScopeExhaustedPayload,
    # Activation
    "activation.queued": ActivationQueuedPayload,
    "activation.started": ActivationStartedPayload,
    "activation.context_built": ActivationContextBuiltPayload,
    "activation.completed": ActivationCompletedPayload,
    "activation.failed": ActivationFailedPayload,
    "activation.cancelled": ActivationCancelledPayload,
    "activation.rejected_epoch": ActivationRejectedEpochPayload,
    # Model
    "model.requested": ModelRequestedPayload,
    "model.responded": ModelRespondedPayload,
    "model.output_invalid": ModelOutputInvalidPayload,
    "model.interrupted": ModelInterruptedPayload,
    # Action / tool
    "action.accepted": ActionAcceptedPayload,
    "action.rejected": ActionRejectedPayload,
    "tool.requested": ToolRequestedPayload,
    "tool.denied": ToolDeniedPayload,
    "tool.completed": ToolCompletedPayload,
    "tool.failed": ToolFailedPayload,
    # P9.7 / ADR-0042: consequential actions (SEC-7/SEC-8/SEC-10)
    "consequential.proposed": ConsequentialProposedPayload,
    "consequential.dispatched": ConsequentialDispatchedPayload,
    # P9.7 / ADR-0042: operator commands on the consequential catalog/approvals
    "operator.consequential.registered": ConsequentialRegisteredPayload,
    "operator.consequential.approved": ConsequentialApprovedPayload,
    "operator.consequential.revoked": ConsequentialRevokedPayload,
    # Discussion
    "thread.created": ThreadCreatedPayload,
    "post.created": PostCreatedPayload,
    "post.published": PostPublishedPayload,
    # Evidence
    "source.fetched": SourceFetchedPayload,
    "source.access_granted": SourceAccessGrantedPayload,
    "passages.indexed": PassagesIndexedPayload,
    "claim.proposed": ClaimProposedPayload,
    "claim.revised": ClaimRevisedPayload,
    "claim.withdrawn": ClaimWithdrawnPayload,
    "claim.status_changed": ClaimStatusChangedPayload,
    "evidence.linked": EvidenceLinkedPayload,
    "evidence.verified": EvidenceVerifiedPayload,
    "objection.raised": ObjectionRaisedPayload,
    "objection.resolution_requested": ObjectionResolutionRequestedPayload,
    "objection.resolved": ObjectionResolvedPayload,
    "assessment.recorded": AssessmentRecordedPayload,
    # Memory
    "note.written": NoteWrittenPayload,
    # Operator
    "operator.message": OperatorMessagePayload,
    "operator.evidence_requested": OperatorEvidenceRequestedPayload,
    "operator.evidence_injected": OperatorEvidenceInjectedPayload,
    "operator.agent_reassigned": OperatorAgentReassignedPayload,
    "operator.model_changed": OperatorModelChangedPayload,
    # Synthesis
    "synthesis.completed": SynthesisCompletedPayload,
    "synthesis.partial_created": SynthesisPartialCreatedPayload,
    # System
    "system.thermal_hold": SystemThermalHoldPayload,
    "system.thermal_resumed": SystemThermalResumedPayload,
    "system.scheduling_held": SystemSchedulingHeldPayload,
    "system.scheduling_released": SystemSchedulingReleasedPayload,
}


def required_event_types() -> frozenset[str]:
    """The full §7.5 catalog (used by property tests)."""
    return frozenset(EVENT_PAYLOAD_MODELS)


def validate_event_type_payload(event_type: str, payload: dict[str, Any]) -> BaseModel:
    """Validate a raw payload dict against its catalog model. Raises on
    unknown event type or unknown/missing fields (payloads are extra-forbid)."""
    model = EVENT_PAYLOAD_MODELS.get(event_type)
    if model is None:
        raise ValueError(f"unknown event type: {event_type!r}")
    return model.model_validate(payload)
