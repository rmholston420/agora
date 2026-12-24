"""T2.2 wire schemas (spec §16.2 endpoint contract).

Request/response models for model profiles, agents, rooms, and runs.
Enum values are constrained to the DB enums (T1.1) so the OpenAPI export
carries the exact wire vocabulary.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from agora.db.models import OutputMode, ProtocolRole, RoomMode, RoomStatus, RunState

# §14.2 labels: `auditor` and `critic` are distinct roles (ADR-0003).
_ROLE_ALIASES: dict[str, ProtocolRole] = {
    "chair": ProtocolRole.chair,
    "moderator": ProtocolRole.chair,
    "investigator": ProtocolRole.investigator,
    "critic": ProtocolRole.critic,
    "auditor": ProtocolRole.auditor,
    "synthesizer": ProtocolRole.synthesizer,
    "operator": ProtocolRole.operator,
}


def normalize_role(raw: str) -> ProtocolRole:
    try:
        return _ROLE_ALIASES[raw.lower()]
    except KeyError as exc:
        raise ValueError(f"unknown protocol role: {raw!r}") from exc


# --- model profiles ---------------------------------------------------------------


class ModelProfileCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=128)
    endpoint: str = Field(min_length=1, max_length=512)
    model_id: str = Field(min_length=1, max_length=512)
    temperature: float = Field(default=1.0, ge=0.0, le=2.0)
    top_p: float = Field(default=1.0, ge=0.0, le=1.0)
    # --- Behavioral-diversity spec v2 §7: sampling lattice. All optional /
    # None = not set (omitted from the wire + the fingerprint, ADR-0078).
    top_k: int | None = Field(default=None, ge=1, le=100_000)
    min_p: float | None = Field(default=None, ge=0.0, le=1.0)
    repeat_penalty: float | None = Field(default=None, ge=0.0, le=2.0)
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    chat_template_kwargs: dict[str, Any] | None = Field(default=None)
    # ADR-0078 fail-closed gate: controls required to be behaviorally verified
    # before dispatch (empty = no requirement; existing profiles never block).
    required_verified_controls: list[str] | None = Field(default=None, max_length=32)
    input_limit: int = Field(gt=0, le=2_000_000)
    output_limit: int = Field(gt=0, le=200_000)
    output_mode: OutputMode = OutputMode.chat
    # --- SDX §4.1 (ADR-SDX-002): operator-declared lineage components. All
    # optional; when ``family`` is present the lineage row is computed.
    family: str | None = Field(default=None, min_length=1, max_length=64)
    weights_id: str | None = Field(default=None, min_length=1, max_length=256)
    quant: str | None = Field(default=None, max_length=32)
    runtime: str | None = Field(default=None, max_length=32)
    system_prompt_hash: str | None = Field(default=None, min_length=1, max_length=128)


class SdxLineageUpdate(BaseModel):
    """SDX §4.1: set/correct the operator-declared lineage for a profile.

    A correction creates a NEW lineage row under a new profile version
    (the row is immutable per version). Idempotent per (version, hash).
    """

    model_config = ConfigDict(extra="forbid")

    family: str = Field(min_length=1, max_length=64)
    weights_id: str | None = Field(default=None, min_length=1, max_length=256)
    quant: str | None = Field(default=None, max_length=32)
    runtime: str | None = Field(default=None, max_length=32)
    system_prompt_hash: str | None = Field(default=None, min_length=1, max_length=128)


class ModelProfilePatch(BaseModel):
    """PATCH creates a NEW immutable configuration version (§16.2)."""

    model_config = ConfigDict(extra="forbid")

    endpoint: str | None = Field(default=None, min_length=1, max_length=512)
    model_id: str | None = Field(default=None, min_length=1, max_length=512)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    # ADR-0078: the §7 lattice (PATCH sets a field; null leaves it unchanged).
    top_k: int | None = Field(default=None, ge=1, le=100_000)
    min_p: float | None = Field(default=None, ge=0.0, le=1.0)
    repeat_penalty: float | None = Field(default=None, ge=0.0, le=2.0)
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)
    chat_template_kwargs: dict[str, Any] | None = Field(default=None)
    required_verified_controls: list[str] | None = Field(default=None, max_length=32)
    input_limit: int | None = Field(default=None, gt=0, le=2_000_000)
    output_limit: int | None = Field(default=None, gt=0, le=200_000)
    output_mode: OutputMode | None = None
    expected_version: str = Field(min_length=1, max_length=64)


class ModelProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    enabled: bool
    current_version: str | None
    current_version_id: str | None = None
    current_config: dict[str, Any] | None = None
    # §21.5: capability state (usable/failing/absent) is VISIBLE on the
    # profile itself — the latest fingerprinted report for the current
    # version, or None when no run has completed for this version yet.
    latest_capability_report: dict[str, Any] | None = None


# --- ADR-0079: sampling-control verification records ------------------------------


class ModelControlVerifyIn(BaseModel):
    """One behavioral A/B verdict for a sampling control (ADR-0079).

    The body is exactly the shape
    ``ops/capability/verify_sampling_controls.py`` emits per control (plus the
    lane/model it measured on). Only a ``verified`` verdict can open the
    ADR-0078 gate; ``not_verified`` is stored as the audit trail of what does
    NOT work and never contributes to the verified-set.
    """

    model_config = ConfigDict(extra="forbid")

    control: str = Field(min_length=1, max_length=128)
    verdict: str = Field(pattern=r"^(verified|not_verified)$")
    reason: str = Field(min_length=1)
    evidence: dict[str, Any] = Field(default_factory=dict)
    # The lane (base URL) + model the A/B was measured on. The record only
    # opens a control for a profile version whose endpoint/model match these.
    lane: str = Field(min_length=1, max_length=512)
    model: str = Field(min_length=1, max_length=255)
    run_utc: str = Field(min_length=1, max_length=32)


class ModelControlVerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    profile_version_id: str
    control: str
    verdict: str
    reason: str
    evidence: dict[str, Any]
    lane: str
    model: str
    run_utc: str
    created_at: str

    # The lane/model this record was measured on vs the profile version's
    # dispatch target — a RELEVANCE flag: `True` only when the record's
    # lane/model match the version (the lane/model transfer rule). It is NOT
    # an effect flag — the gate opens a control only when `lane_match` AND
    # `verdict == "verified"`; a `not_verified` record on the correct lane is
    # still `lane_match: true` (relevant evidence concluding "does not work").
    lane_match: bool = True


# --- agents ------------------------------------------------------------------------


class AgentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    handle: str = Field(pattern=r"^[a-z0-9][a-z0-9\-_]{1,63}$")
    display_name: str = Field(min_length=1, max_length=128)
    default_role: str = Field(min_length=1, max_length=32)
    instructions: str | None = Field(default=None, min_length=1)
    profile_version_id: str | None = None
    tool_permissions: dict[str, Any] = Field(default_factory=dict)

    @property
    def role(self) -> ProtocolRole:
        return normalize_role(self.default_role)


class AgentPatch(BaseModel):
    """PATCH creates a NEW immutable instruction version (§16.2)."""

    model_config = ConfigDict(extra="forbid")

    expected_version: str | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=128)
    instructions: str | None = Field(default=None, min_length=1)
    profile_version_id: str | None = None
    tool_permissions: dict[str, Any] | None = None
    enabled: bool | None = None
    #: §15.6: required (and audited) when the `tool_permissions` change
    #: WEAKENS the agent — a tool newly granted, re-enabled, or a numeric
    #: cap raised. Without it the patch is rejected (403 permission_denied)
    #: with the exact `weakened_tools` in the error details. Optional +
    #: nullable like the sibling fields so a plain config edit need not
    #: mention it; absent/None and False are equivalent (no approval).
    require_permission_approval: bool | None = None


class AgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    handle: str
    display_name: str
    default_role: ProtocolRole
    enabled: bool
    current_instruction_version: str | None
    instruction_sha256: str | None = None
    profile_version_id: str | None
    tool_permissions: dict[str, Any]


# --- rooms --------------------------------------------------------------------------


class RoomMemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: str
    role: str = Field(min_length=1, max_length=32)
    #: Stances are assigned ONLY when the operator explicitly supplies them
    #: (§14.2); optional here and rejected for non-investigator debate stances.
    stance: str | None = Field(default=None, min_length=1, max_length=64)
    #: ADR-0081: a muted member is present (counts toward composition / the
    #: ≥3 floor) but is never woken for a social activation — it never posts
    #: or grabs a role. Opt-in (default False) so existing callers are
    #: byte-identical to pre-ADR-0081.
    muted: bool = False
    #: ADR-0083 (B′-platform): OPTIONAL per-member debate seat label
    #: (e.g. "advocate", "evidence-auditor"). When present, the session freezes
    #: it into the member's standing participation and the context loader
    #: renders it into the model's role-instructions line at every activation
    #: (frozen standing identity, not an overridable nudge). NULL for
    #: non-debate rooms (byte-identical to pre-ADR-0083).
    seat: str | None = Field(default=None, min_length=1, max_length=64)
    #: ADR-0083 extension (EXP REQ 02, 2026-12-23): OPTIONAL per-seat
    #: standing brief bound to this member only. Frozen into the member's
    #: standing participation at session-open and rendered into that
    #: member's role-instructions line at every activation. NULL for
    #: non-debate rooms (byte-identical to pre-ADR-0083).
    seat_brief: str | None = Field(default=None, min_length=1, max_length=8000)


class RoomCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=256)
    topic: str | None = Field(default=None, max_length=20000)
    mode: RoomMode
    members: list[RoomMemberIn] = Field(min_length=1)
    #: EXP REQ 02 ``single_agent`` arm: allow a 1-member ``open_forum``
    #: room. Ignored for research/debate (floors never relax).
    single_seat: bool = False


class RoomMemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    agent_id: str
    protocol_role: ProtocolRole
    initial_stance: str | None
    handle: str | None = None
    #: ADR-0081: operator-readable mute state (a muted member is present but
    #: never woken for a social activation).
    muted: bool = False
    #: ADR-0083 (B′-platform): operator-readable seat label (NULL for
    #: non-debate rooms).
    seat: str | None = None
    #: ADR-0083 extension (EXP REQ 02): operator-readable per-seat standing
    #: brief (NULL for non-debate rooms).
    seat_brief: str | None = None


# --- P9.7 / ADR-0042: external consequential actions (read folds into GET room) ---


class ConsequentialActionOut(BaseModel):
    """One row of the operator's external-action catalog (SEC-8 allowlist)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    handle: str
    description: str | None
    method: str
    base_url: str
    path: str
    arg_schema: dict[str, Any] = {}
    created_at: datetime | None = None


class ConsequentialApprovalOut(BaseModel):
    """One exact-call approval (SEC-7) for this room."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    action_handle: str
    args_fingerprint: str
    run_id: str | None
    agent_id: str
    state: str
    expires_at: datetime | None
    issued_by: str
    created_at: datetime | None = None


class ConsequentialInvocationOut(BaseModel):
    """One audited consequential attempt (SEC-10): executed or denied."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    action_handle: str
    args_fingerprint: str
    args: dict[str, Any] = {}
    run_id: str | None
    agent_id: str
    approval_id: str | None
    outcome: str
    denial_code: str | None
    external_status: int | None
    created_at: datetime | None = None


class RoomConsequential(BaseModel):
    """The consequential surface read from ``GET /api/rooms/{id}``."""

    model_config = ConfigDict(from_attributes=True)

    actions: list[ConsequentialActionOut] = []
    approvals: list[ConsequentialApprovalOut] = []
    invocations: list[ConsequentialInvocationOut] = []


class RoomDetail(BaseModel):
    """Consistent room detail (T2.3).

    ``snapshot_seq`` is the authoritative room-local sequence of the
    consistent view the rest of this payload was read at — the client
    fetches the snapshot, then streams ``after_seq=snapshot_seq`` (§16.3).
    """

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    topic: str | None
    mode: RoomMode
    status: RoomStatus
    control_epoch: int
    last_seq: int
    snapshot_seq: int
    active_run_id: str | None
    step_permit: dict[str, Any] | None = None
    members: list[RoomMemberOut] = []
    frame: dict[str, Any] | None = None
    frame_by: str | None = None
    # P9.7 / ADR-0042: the external-consequential surface for this room.
    # ``actions`` is the global operator allowlist (SEC-8); ``approvals`` and
    # ``invocations`` are room-scoped. Empty by default — pre-P9.7 rooms and
    # runs never see a consequential row, so this is an additive, optional
    # field (no off-table route; the read folds into the existing GET).
    consequential: RoomConsequential = RoomConsequential()


# --- runs -----------------------------------------------------------------------------


class RunStart(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget: dict[str, Any] = Field(default_factory=dict)
    phase_caps: dict[str, int] = Field(default_factory=dict)
    #: T4.6 / §14.5: let the worker's phase-exit driver advance this run
    #: phase-to-phase to an (explicitly partial) synthesis closure. Off by
    #: default — parked runs (pause/step/kill acceptance) stay where they are.
    auto_phase_exit: bool = False
    #: T9.2 / ADR-0037 (P9.2): per-run profile override. Key = the member's
    #: agent HANDLE (unique per room), value = a model_profile_versions.id to
    #: bind THAT member to for this run only. Members without an override fall
    #: back to the agent's current_profile_version (unchanged default). A run
    #: may thus span multiple profile families.
    profile_overrides: dict[str, str] = Field(default_factory=dict)


class RunListItem(BaseModel):
    """U05: authoritative per-room run history — the source of truth for
    rediscovering completed results after reload (active_run_id is cleared
    when a run finishes)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    room_id: str
    state: RunState
    phase: str
    round: int
    kind: str
    started_at: datetime | None
    ended_at: datetime | None
    stop_reason: str | None
    created_at: str


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    room_id: str
    state: RunState
    phase: str
    round: int
    config_snapshot: dict[str, Any]
    budget: dict[str, Any]
    spent: dict[str, Any]
    reserved: dict[str, Any]
    uncertain: dict[str, Any]
    started_at: datetime | None
    stop_reason: str | None
    members: list[dict[str, Any]] = []


# --- SOC-10 (10b): social (proposals + ballots) wire schemas -----------------------
# The bounds mirror the SOC 6.1 payload validation (`core.social` PROPOSAL_* /
# vote rationale bounds) so the OpenAPI contract carries the exact wire vocabulary;
# the service re-validates (defense in depth — the route never re-implements it).


class ProposalIn(BaseModel):
    """§10.1 / SOC 6.1 `create_proposal` content fields (the immutable
    `content` of proposal version 1; the service SHA-256's this dict)."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    question: str = Field(min_length=20, max_length=4000)
    motivation: str = Field(min_length=1, max_length=3000)
    expected_value: str = Field(min_length=1, max_length=2000)
    scope: str = Field(min_length=1, max_length=2000)
    suggested_method: str = Field(min_length=1, max_length=3000)
    requested_outcome: str = Field(min_length=1, max_length=2000)
    known_objections: list[Annotated[str, Field(max_length=1000)]] = Field(default_factory=list, max_length=6)
    evidence_refs: list[str] = Field(default_factory=list, max_length=12)
    suggested_agent_handles: list[str] = Field(default_factory=list, max_length=6)
    requested_mode: Literal["research", "debate"]

    def to_payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class ProposalReviseIn(BaseModel):
    """§10.1 / SOC 6.1 `revise_proposal`: a NEW DRAFT version. Same content
    fields as creation + the owner's rationale + the CAS expected version
    (optimistic concurrency on `current_version`)."""

    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(min_length=1)
    rationale: str = Field(min_length=1, max_length=1000)
    expected_version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=200)
    question: str = Field(min_length=20, max_length=4000)
    motivation: str = Field(min_length=1, max_length=3000)
    expected_value: str = Field(min_length=1, max_length=2000)
    scope: str = Field(min_length=1, max_length=2000)
    suggested_method: str = Field(min_length=1, max_length=3000)
    requested_outcome: str = Field(min_length=1, max_length=2000)
    known_objections: list[Annotated[str, Field(max_length=1000)]] = Field(default_factory=list, max_length=6)
    evidence_refs: list[str] = Field(default_factory=list, max_length=12)
    suggested_agent_handles: list[str] = Field(default_factory=list, max_length=6)
    requested_mode: Literal["research", "debate"]


class ProposalCreateIn(BaseModel):
    """§10.1 `create_proposal`: the acting participant (the operator names the
    member who authored it) + the immutable version-1 content. `agent_id` is
    kept OUT of `content` so it never enters the content SHA-256 (the actor is
    provenance, not content)."""

    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(min_length=1)
    content: ProposalIn
    origin_thread_id: str | None = None


class ProposalSubmitIn(BaseModel):
    """The acting participant for `submit_proposal` (DRAFT -> DISCUSSION, owner
    only — the service enforces ownership)."""

    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(min_length=1)


class ProposalWithdrawIn(BaseModel):
    """§10.1 `withdraw_proposal`: the owner + a rationale (owner +
    DRAFT/DISCUSSION + no open ballot)."""

    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(min_length=1)
    rationale: str = Field(min_length=1, max_length=1000)


class BallotOpenIn(BaseModel):
    """§10.2 `open_ballot`: operator-only. Optional calendar window (seconds
    from now); the service snapshots the electorate + exact policy."""

    model_config = ConfigDict(extra="forbid")

    duration_seconds: int | None = Field(default=None, ge=1, le=31_536_000)


class BallotVoteIn(BaseModel):
    """§10.2 `cast_ballot`: the operator casts/changes ONE member's vote on an
    OPEN ballot (choice + rationale + the CAS expected vote revision)."""

    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(min_length=1)
    choice: Literal["approve", "reject", "abstain"]
    rationale: str = Field(min_length=10, max_length=2000)
    expected_vote_revision: int = Field(ge=0)


class BallotVoteWithdrawIn(BaseModel):
    """§10.2 `withdraw_ballot_vote`: withdraw ONE member's vote (open ballot
    only)."""

    model_config = ConfigDict(extra="forbid")

    rationale: str = Field(min_length=10, max_length=2000)
    expected_vote_revision: int = Field(ge=0)


class BallotCancelIn(BaseModel):
    """§10.4 `cancel_ballot`: operator-only (a ballot is never cancelled by an
    agent action); the proposal returns to DISCUSSION."""

    model_config = ConfigDict(extra="forbid")

    rationale: str = Field(min_length=1, max_length=1000)


# --- SDX (ADR-SDX-001): participation roles ----------------------------------


class SdxRoleAssignIn(BaseModel):
    """Spec §11.2: operator role assignment. Takes effect at the next
    forum-session boundary (never mid-session)."""

    model_config = ConfigDict(extra="forbid")

    agent_id: str = Field(min_length=1, max_length=64)
    role_key: str = Field(min_length=1, max_length=32)


class SdxRoleEndIn(BaseModel):
    """End an active role assignment (assignment_id comes from the URL path)."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=64)


class SdxRoleRotationPolicyIn(BaseModel):
    """Spec §11.2/§13: approve a NEW version of a role's rotation policy."""

    model_config = ConfigDict(extra="forbid")

    role_key: str = Field(min_length=1, max_length=32)
    rule: dict[str, Any] = Field(default_factory=dict)


# --- SDX S3 (ADR-SDX-007): intervention policies + alert triage ----------------


class SdxInterventionPolicyIn(BaseModel):
    """Spec §13 / T3.4: approve a NEW version of the room's intervention
    policy (append-only — a wording or threshold change is a new version,
    never an edit). ``rules`` carries the thresholds + the enabled_interventions
    list; ``evaluation_mode`` is the A/B harness knob (off / shadow /
    alternating) and ``seed`` the alternating seed (required when
    ``alternating``)."""

    model_config = ConfigDict(extra="forbid")

    rules: dict[str, Any] = Field(default_factory=dict)
    evaluation_mode: str = Field(default="off", min_length=3, max_length=16)
    seed: str = Field(default="", min_length=0, max_length=24)


class SdxAlertAckIn(BaseModel):
    """Spec §13: operator triage of a dynamics alert — acknowledge it (keep
    it open, operator has seen it) or resolve it (clear the condition; any
    live effect the alert still owns is deactivated)."""

    model_config = ConfigDict(extra="forbid")

    action: str = Field(min_length=4, max_length=12)


# --- SDX S4 (ADR-SDX-008): moderation queue (spec §11.2 / §13 / §14.4) -----------


class SdxNormsApproveIn(BaseModel):
    """Spec §8.1/§13: approve a NEW immutable norms version (T4.1). ``body_md``
    is the operator's normative text; ``norm_keys`` selects the catalog norms
    the version covers (default: the whole catalog). Out-of-catalog keys are
    rejected by the service (T-SDX-35) — never coerced."""

    model_config = ConfigDict(extra="forbid")

    body_md: str = Field(min_length=1, max_length=20000)
    norm_keys: list[str] = Field(default_factory=list, max_length=32)


class SdxCaseActionIn(BaseModel):
    """Spec §13 ``POST /moderation/cases/{id}/actions`` (T4.7): one operator
    ladder sanction (or ``reverse``). The reason is REQUIRED — every operator
    action is audited with it (spec §14.4). ``label`` additionally carries the
    label text + a catalog norm key."""

    model_config = ConfigDict(extra="forbid")

    sanction: str = Field(min_length=3, max_length=16)
    reason: str = Field(min_length=1, max_length=512)
    label_text: str | None = Field(default=None, max_length=200)
    norm_key: str | None = Field(default=None, max_length=64)


class SdxAppealDecideIn(BaseModel):
    """Spec §13 ``POST /moderation/appeals/{id}:decide``: the operator's
    appeal decision — ``upheld`` (the sanction stands) or ``reversed``
    (the content-state projection is restored + every flagger's bad-flag
    cooldown is re-evaluated)."""

    model_config = ConfigDict(extra="forbid")

    outcome: Literal["upheld", "reversed"]


# --- SDX S5 (ADR-SDX-011): standing + operator ratings (spec §9.2 / §13) ---------


class SdxRatingIn(BaseModel):
    """Spec §13 ``POST /ratings``: one operator 3-point content rating
    (§9.2: never shown to agents, never feeds standing directly). The target
    is a post or a thread digest in the given room; the current rating is the
    latest by ``rated_at`` (append-only history)."""

    model_config = ConfigDict(extra="forbid")

    room_id: str = Field(min_length=1, max_length=64)
    target_kind: Literal["post", "thread_digest"]
    target_id: str = Field(min_length=1, max_length=64)
    rating: Literal["not_useful", "somewhat", "useful"]


# --- SOC-10 (10c): research authorization + launch -------------------------------


class LaunchMemberIn(BaseModel):
    """One launch member: the member's agent handle + its child-run role."""

    model_config = ConfigDict(extra="forbid")

    agent_handle: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=40)


class ChallengeSpecIn(BaseModel):
    """§11.1 the operator's launch spec (a RECOMMENDED proposal's research
    envelope). The service re-validates every bound authoritatively; this model
    mirrors §14.2/§11.1 so a malformed spec 422s at the edge instead of
    round-tripping a service denial."""

    members: list[LaunchMemberIn] = Field(min_length=3, max_length=6)
    child_mode: Literal["research", "debate"]
    child_title: str | None = Field(default=None, max_length=200)
    brief: str = Field(min_length=1, max_length=4000)
    budget: dict[str, Any] | None = None
    grants: dict[str, Any] | None = None
    publication_policy: Literal["none", "approved_only", "auto"] = "approved_only"
    ttl_hours: float | None = Field(default=None, gt=0)


class ChallengeCreateIn(BaseModel):
    """§11.1 `create_challenge`: the RECOMMENDED proposal + the launch spec."""

    model_config = ConfigDict(extra="forbid")

    proposal_id: str = Field(min_length=1)
    spec: ChallengeSpecIn


class PublicationApproveIn(BaseModel):
    """§12 `approve_publication`: the child artifact to publish (the launch is
    the route's path param; the service revalidates the source at approval
    time — the artifact must belong to the launch's child run)."""

    model_config = ConfigDict(extra="forbid")

    artifact_id: str = Field(min_length=1)


# --- SOC 5.3 / ADR-0076: forum policy versions ------------------------------------


class PolicyVersionCreateIn(BaseModel):
    """SOC 5.3: the operator's OVERRIDES for the room's NEXT immutable policy
    version (create-and-activate in one call). A field set to ``None`` means
    "keep the §4.1 default" — the edge model mirrors :class:`soc.ForumPolicyDefaults`
    field-for-field, and the service re-validates the override set
    authoritatively through the PURE ``soc.validate_policy`` (the
    authoritative type/bounds/arity checks — a malformed value 422s either at
    the edge or as a stable ``validation_error`` from the service). Unknown
    fields are rejected (``extra="forbid"``). The two fraction fields accept
    either a two-int tuple or a two-int JSON list (the validator normalizes
    to tuple)."""

    model_config = ConfigDict(extra="forbid", strict=True)

    auto_renew: bool | None = None
    session_max_wall_seconds: int | None = Field(default=None, ge=0)
    session_max_tokens: int | None = Field(default=None, ge=0)
    session_max_activations: int | None = Field(default=None, ge=0)
    session_max_tool_calls: int | None = Field(default=None, ge=0)
    session_max_fetch_bytes: int | None = Field(default=None, ge=0)
    global_social_tokens_per_utc_day: int | None = Field(default=None, ge=0)
    room_social_tokens_per_utc_day: int | None = Field(default=None, ge=0)
    room_social_activations_per_utc_day: int | None = Field(default=None, ge=0)
    agent_social_tokens_per_utc_day: int | None = Field(default=None, ge=0)
    agent_social_activations_per_utc_day: int | None = Field(default=None, ge=0)
    new_threads_per_agent_per_utc_day: int | None = Field(default=None, ge=0)
    posts_per_agent_per_utc_day: int | None = Field(default=None, ge=0)
    new_proposals_per_agent_per_utc_day: int | None = Field(default=None, ge=0)
    reaction_changes_per_agent_per_utc_day: int | None = Field(default=None, ge=0)
    subscription_changes_per_agent_per_utc_day: int | None = Field(default=None, ge=0)
    social_agent_cooldown_seconds: int | None = Field(default=None, ge=0)
    exploration_interval_seconds: int | None = Field(default=None, ge=0)
    social_decisions_per_activation: int | None = Field(default=None, ge=0)
    mentions_per_social_post: int | None = Field(default=None, ge=0)
    event_wake_recipients_max: int | None = Field(default=None, ge=0)
    thread_activations_per_15_minutes: int | None = Field(default=None, ge=0)
    causal_activation_depth_max: int | None = Field(default=None, ge=0)
    pending_attention_groups_per_agent_room: int | None = Field(default=None, ge=0)
    proposal_ballot_duration_seconds: int | None = Field(default=None, ge=0)
    ballot_min_participation: int | None = Field(default=None, ge=0)
    ballot_approval_fraction: tuple[int, int] | None = None
    proposal_vote_rationale_chars: tuple[int, int] | None = None
    sealed_first_stance: bool | None = None
    sealed_window_seconds: int | None = Field(default=None, ge=0)
    min_distinct_families: int | None = Field(default=None, ge=0)
