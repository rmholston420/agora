"""Social Research Commons — pure domain policies (SOC 1.0 §2–§11, ADR-0061).

Pure module: no database, no clock, no actor identity, no I/O (core/ rule).
SOC-1 introduces the enums, policy defaults, and pure eligibility/closure
guards that the SOC-2+ services, controller, and API will consume. The DB
layer mirrors these enums (controller maps across the boundary, as
``core.policy.Role`` already does for ``db.models.ProtocolRole``).

Authority: ADR-0061 (accepted 2026-11-25, Option A). ADR-0039's unbounded
``OPEN_FORUM`` phase is RETIRED — forum runs execute the bounded
``FORUM -> FORUM_CLOSING -> DONE`` lifecycle; the retained ADR-0039 surface
is the ``open_forum`` room mode, its composition, and the ``scheduled`` wake
reason (repurposed as the demand-driven attention tick source).

Denials are machine-readable stable codes with fixed messages that must not
leak hidden record contents (base §8.4 convention, extended to social
effects by ADR-0061 row 3 / SOC-I03).
"""

from __future__ import annotations

import enum
import hashlib
import json
from datetime import datetime
from typing import Any

# ---------------------------------------------------------------------------
# Run kinds and the bounded forum lifecycle (SOC 3.1, Option A)
# ---------------------------------------------------------------------------


class RunKind(enum.StrEnum):
    """``runs.kind`` (SOC 3.1). Every pre-SOC run is ``research_protocol``;
    the DB column defaults to that value."""

    RESEARCH_PROTOCOL = "research_protocol"
    FORUM_SESSION = "forum_session"


class ForumPhase(enum.StrEnum):
    """Bounded forum session phases (SOC 3.1). Option A: ADR-0039's
    ``OPEN_FORUM`` is deliberately NOT a forum phase — it is retired.

    ``FORUM_CLOSING`` is system-only: it MUST NOT dispatch models
    (SOC 3.1). ``DONE`` is terminal; a completed session lands there with
    ``runs.state=completed`` (SOC 3.2)."""

    FORUM = "FORUM"
    FORUM_CLOSING = "FORUM_CLOSING"
    DONE = "DONE"


#: Phases of a forum session in which agent dispatch is permitted.
FORUM_AGENT_PHASES = frozenset({ForumPhase.FORUM})


def forum_phase_valid(kind: RunKind, phase: str) -> bool:
    """SOC 3.1 cross-field constraint: a ``forum_session`` run may only be in
    a ``ForumPhase`` value; a ``research_protocol`` run may never be in one."""
    if kind is RunKind.FORUM_SESSION:
        return phase in FORUM_PHASE_VALUES
    return phase not in FORUM_PHASE_VALUES


FORUM_PHASE_VALUES = frozenset(p.value for p in ForumPhase)


# ---------------------------------------------------------------------------
# Proposals and ballots (SOC 10)
# ---------------------------------------------------------------------------


class ProposalState(enum.StrEnum):
    """SOC 10.1 proposal lifecycle (deliberation state machine). Values are
    the canonical lowercase wire form (DB ``ck_proposal_state``)."""

    DRAFT = "draft"
    DISCUSSION = "discussion"
    BALLOT_OPEN = "ballot_open"
    RECOMMENDED = "recommended"
    REJECTED = "rejected"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"
    #: SDX ADR-SDX-003: a lineage-guard closure is a CLOSURE, not a deferral —
    #: the proposal leaves BALLOT_OPEN carrying "no recommendation" (the same
    #: treatment as EXPIRED; INV-4: the operator authorizes).
    NO_DECISION_LINEAGE = "no_decision_lineage"


#: SOC 10.1: rejected/expired/recommended proposals WITHOUT pending/consumed
#: launch authorization may be revised to a new version in DRAFT.
REVISABLE_PROPOSAL_STATES = frozenset(
    {ProposalState.REJECTED, ProposalState.EXPIRED, ProposalState.RECOMMENDED}
)

#: SOC 10.1: an open ballot blocks proposal edits and withdrawal.
EDIT_LOCKED_PROPOSAL_STATES = frozenset(
    {ProposalState.BALLOT_OPEN, ProposalState.DRAFT, ProposalState.DISCUSSION}
)


class ExecutionState(enum.StrEnum):
    """SOC 10.1 execution state — DERIVED from authorization/launch records,
    never a duplicated mutable authority on the proposal row."""

    NONE = "none"
    AWAITING_OPERATOR = "awaiting_operator"
    AUTHORIZED = "authorized"
    LAUNCHED = "launched"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class BallotChoice(enum.StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    ABSTAIN = "abstain"


class BallotState(enum.StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class BallotOutcome(enum.StrEnum):
    RECOMMENDED = "recommended"
    REJECTED = "rejected"
    EXPIRED = "expired"
    #: SDX §4.3 / ADR-SDX-003: optional lineage quorum guard — the electorate
    #: had fewer distinct families than ``min_distinct_families`` (off by
    #: default; T-SDX-09).
    NO_DECISION_LINEAGE = "no_decision_lineage"


# ---------------------------------------------------------------------------
# Posts, intents, reactions, subscriptions (SOC 2.1 / 4.2 / 6.1)
# ---------------------------------------------------------------------------


class PostKind(enum.StrEnum):
    """SOC 4.2 allowed forum post kinds. Agent actions may create only the
    first three; ``operator_note`` / ``research_result`` are server-origin
    through dedicated services."""

    COMMENT = "comment"
    QUESTION = "question"
    EVIDENCE_REQUEST = "evidence_request"
    OPERATOR_NOTE = "operator_note"
    RESEARCH_RESULT = "research_result"


#: The kinds an agent action may create (SOC 4.2). An agent cannot create
#: finding/synthesis/framing/ledger objections in FORUM — they do not exist
#: in this enum at all.
AGENT_POST_KINDS = frozenset({PostKind.COMMENT, PostKind.QUESTION, PostKind.EVIDENCE_REQUEST})
SERVER_POST_KINDS = frozenset({PostKind.OPERATOR_NOTE, PostKind.RESEARCH_RESULT})


class PostIntent(enum.StrEnum):
    """SOC 4.2 intent labels. These do NOT establish support status."""

    DISCUSSION = "discussion"
    QUESTION = "question"
    HYPOTHESIS = "hypothesis"
    IDEA = "idea"
    CRITIQUE = "critique"
    RESEARCH_REQUEST = "research_request"
    PROPOSAL_DISCUSSION = "proposal_discussion"


class Reaction(enum.StrEnum):
    """SOC-R02 reactions."""

    USEFUL = "useful"
    INTERESTING = "interesting"
    NEEDS_INVESTIGATION = "needs_investigation"


class SubscriptionTarget(enum.StrEnum):
    ROOM = "room"
    THREAD = "thread"
    AGENT = "agent"


# ---------------------------------------------------------------------------
# Participation roles (SOC 4.2)
# ---------------------------------------------------------------------------


class ForumRole(enum.StrEnum):
    """SOC 4.2: ``participant`` (granular flags) and ``observer`` (no agent
    scheduling/actions). The human operator is a separate authenticated
    actor, NOT a forum role."""

    PARTICIPANT = "participant"
    OBSERVER = "observer"


class PermissionFlag(enum.StrEnum):
    POST = "post"
    REACT = "react"
    SUBSCRIBE = "subscribe"
    PROPOSE = "propose"
    VOTE = "vote"
    BROWSE = "browse"
    USE_LIBRARY = "use_library"
    USE_WEB = "use_web"


#: SOC 4.2: default = all flags except ``use_web`` enabled.
PARTICIPANT_DEFAULT_PERMISSIONS = frozenset(f for f in PermissionFlag if f is not PermissionFlag.USE_WEB)


#: SOC 4.2: observer has no agent scheduling/actions.
OBSERVER_PERMISSIONS: frozenset[PermissionFlag] = frozenset()


def participant_permissions(flags: dict[str, bool] | None) -> frozenset[PermissionFlag]:
    """Resolve a participant's effective permission set. ``None``/absent
    flags fall back to the §4.2 defaults; only explicit boots apply."""
    resolved: set[PermissionFlag] = set()
    for flag in PermissionFlag:
        explicit = (flags or {}).get(flag.value)
        if isinstance(explicit, bool):
            if explicit:
                resolved.add(flag)
        elif flag in PARTICIPANT_DEFAULT_PERMISSIONS:
            resolved.add(flag)
    return frozenset(resolved)


def participation_identity(
    participation: dict[str, object] | None,
) -> tuple[ForumRole, dict[str, bool] | None]:
    """ADR-0066: the single mapping from a stored ``forum_participation``
    (``{"role": <ForumRole.value>, "permissions": [<flag values>]}`` — the
    shape ``create_session`` writes) to the (forum role, flag dict) pair the
    pure forum policy consumes. ``None`` participation → (participant, None
    flags = §4.2 defaults). An unknown role string degrades to participant
    (fail-safe for a corrupted row: the role still has its stored flags)."""
    if not participation:
        return ForumRole.PARTICIPANT, None
    try:
        role = ForumRole(str(participation.get("role", ForumRole.PARTICIPANT.value)))
    except ValueError:
        role = ForumRole.PARTICIPANT
    raw = participation.get("permissions")
    if raw is None:
        return role, None
    flags_list = raw if isinstance(raw, list) else [raw]
    flags = {flag.value: (flag.value in flags_list) for flag in PermissionFlag}
    return role, flags


def role_allows(role: ForumRole, flags: dict[str, bool] | None, action_flag: PermissionFlag) -> bool:
    """SOC 4.2: does the role (with its stored flags) permit the action?
    Observers permit nothing; the operator is never resolved here."""
    if role is ForumRole.OBSERVER:
        return False
    return action_flag in participant_permissions(flags)


# ---------------------------------------------------------------------------
# Forum policy defaults (SOC 4.1) — ceilings, not scheduling promises
# ---------------------------------------------------------------------------


class ForumPolicyDefaults:
    """SOC 4.1 required configurable defaults. ``ballot_approval_fraction``
    is stored as an EXACT integer (numerator, denominator) pair — the closure
    math uses integer arithmetic, never float rounding (SOC 10.3)."""

    auto_renew: bool = False
    session_max_wall_seconds: int = 3600
    session_max_tokens: int = 50_000
    session_max_activations: int = 12
    session_max_tool_calls: int = 0
    session_max_fetch_bytes: int = 0
    global_social_tokens_per_utc_day: int = 200_000
    room_social_tokens_per_utc_day: int = 200_000
    room_social_activations_per_utc_day: int = 24
    # 30_000 admitted only ONE mu_d decision per agent per day (reservation
    # ~26.4k = context + 16k output cap; forum smoke 20261221a). 100_000
    # admits all social_decisions_per_activation (3) reservations.
    agent_social_tokens_per_utc_day: int = 100_000
    agent_social_activations_per_utc_day: int = 8
    new_threads_per_agent_per_utc_day: int = 2
    posts_per_agent_per_utc_day: int = 12
    new_proposals_per_agent_per_utc_day: int = 2
    reaction_changes_per_agent_per_utc_day: int = 40
    subscription_changes_per_agent_per_utc_day: int = 20
    social_agent_cooldown_seconds: int = 300
    exploration_interval_seconds: int = 3600
    social_decisions_per_activation: int = 3
    mentions_per_social_post: int = 3
    event_wake_recipients_max: int = 3
    thread_activations_per_15_minutes: int = 6
    causal_activation_depth_max: int = 6
    pending_attention_groups_per_agent_room: int = 100
    proposal_ballot_duration_seconds: int = 86_400
    ballot_min_participation: int = 3
    ballot_approval_fraction: tuple[int, int] = (2, 3)
    proposal_vote_rationale_chars: tuple[int, int] = (10, 2000)
    # --- SDX (AGORA-EXT-SDX-1.0 §6.3 / §4.3, ADR-SDX-003/006) ----------------
    # Optional commit–reveal: OFF by default; when on, the ballot carries a
    # sealed first-stance window (max(1 forum session, 12h) per §6.3) before
    # OPEN_VOTING. ``min_distinct_families`` is the lineage quorum guard —
    # None = guard disabled (SRC-1.0 outcome arithmetic unchanged, T-SDX-10).
    sealed_first_stance: bool = False
    sealed_window_seconds: int = 43_200
    min_distinct_families: int | None = None


def default_policy() -> dict[str, object]:
    """A fresh copy of the §4.1 default table (frozen per session)."""
    return {
        name: value
        for name, value in vars(ForumPolicyDefaults).items()
        if not name.startswith("_") and not callable(value)
    }


#: §4.1 fields stored as an EXACT (first, second) integer pair (SOC 10.3
#: integer-arity ballot math). JSON round-trips turn tuples into lists, so
#: ``validate_policy`` accepts ``list[int, int]`` and normalizes to tuple.
POLICY_FRACTION_FIELDS = frozenset({"ballot_approval_fraction", "proposal_vote_rationale_chars"})


def validate_policy(overrides: dict[str, object]) -> dict[str, object]:
    """SOC 5.3 / ADR-0076: the PURE policy-version validator.

    Starts from a fresh :func:`default_policy`, applies ``overrides``, and
    enforces: (a) every override key must be a known §4.1 field (unknown key
    -> ``ValueError`` with a stable message); (b) the type must match the
    default's type EXACTLY (bool for bool fields; int for int fields — bool
    is rejected for int fields; ``tuple[int, int]`` for the fraction fields,
    accepting ``list[int, int]`` from JSON and normalizing to tuple);
    (c) every int >= 0 (including the two elements of a fraction pair);
    (d) for ``ballot_approval_fraction`` and ``proposal_vote_rationale_chars``:
    0 < first and first <= second. Returns the FULL validated policy dict
    (defaults + overrides applied). Pure: no I/O, no settings, no clock.
    """
    if not isinstance(overrides, dict):
        raise ValueError("policy overrides must be a dict")
    policy = default_policy()
    for key, value in overrides.items():
        if key not in policy:
            raise ValueError(f"unknown policy field: {key}")
        expected = policy[key]
        if expected is None:
            # Field whose default is null (``min_distinct_families``): the
            # override must be null (a no-op) or a nonnegative int.
            if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
                raise ValueError(f"policy field must be null or a nonnegative int: {key}")
            policy[key] = value
            continue
        if key in POLICY_FRACTION_FIELDS:
            if isinstance(value, list):
                value = tuple(value)
            if not (
                isinstance(value, tuple)
                and len(value) == 2
                and all(isinstance(part, int) and not isinstance(part, bool) and part >= 0 for part in value)
            ):
                raise ValueError(f"policy field must be an (int, int) pair: {key}")
            first, second = value
            if first <= 0 or first > second:
                raise ValueError(f"policy field requires 0 < first <= second: {key}")
            policy[key] = (first, second)
            continue
        if type(expected) is not type(value):
            raise ValueError(f"policy field type mismatch: {key}")
        if isinstance(value, int) and value < 0:
            raise ValueError(f"policy field must be >= 0: {key}")
        policy[key] = value
    return policy


def canonical_policy_sha256(policy: dict[str, object]) -> str:
    """ADR-0076: deterministic SHA-256 over the validated policy (canonical
    JSON: sorted keys, compact separators). Stored on the immutable
    ``forum_policy_versions.sha256``; recomputed by audits and drift checks."""
    canon = json.dumps(policy, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Forum action limits (SOC 6.1) — pure constants + payload validators
# ---------------------------------------------------------------------------

#: SOC 6.1: the forum action families (schema v2, mode-specific). Research
#: schema MUST NOT include any of these (ADR-0061 row: versioned forum
#: action schemas without broadening research action permissions).
FORUM_ACTIONS = frozenset(
    {
        "publish_post",
        "set_reaction",
        "set_subscription",
        "create_proposal",
        "revise_proposal",
        "submit_proposal",
        "withdraw_proposal",
        "cast_ballot",
        "withdraw_ballot",
        "forum_read",
        "tool_request",
        "write_note",
        "yield",
    }
)

#: Base action-union families shared with research (SOC-0.1 Map C).
SHARED_WITH_RESEARCH = frozenset({"publish_post", "write_note", "tool_request", "yield"})

#: Forum-only families (not in the research union).
FORUM_ONLY_ACTIONS = FORUM_ACTIONS - SHARED_WITH_RESEARCH

#: SDX §11.1 (ADR-SDX-005): stance families — forum-only, taught and
#: permitted ONLY when AGORA_FEATURE_SOCIAL_DYNAMICS is on (spec §10.3).
SDX_STANCE_ACTIONS = frozenset({"declare_stance", "revise_stance"})

#: SDX §11.1 (ADR-SDX-008): moderation families — forum-only, flag-gated.
#: The PURE gate (below) checks flag + POST permission only; the
#: state-dependent checks (frozen steward role, open case with violated
#: finding, reviewer activation, author-once-per-case) live in the
#: appliers / ModerationService (ADR-0066 pattern, mirroring the S2
#: dissenter-role check in the stance applier).
SDX_MODERATION_ACTIONS = frozenset(
    {
        "flag_content",
        "open_moderation_case",
        "steward_label",
        "steward_collapse",
        "steward_link_duplicate",
        "appeal_moderation",
        "submit_moderation_finding",
    }
)

#: Shared ActionBatch limits (SOC 6.1 reuses the base batch contract).
BATCH_SUMMARY_MAX = 600
BATCH_ACTIONS_MIN = 1
BATCH_ACTIONS_MAX = 4

# Per-field limits (SOC 6.1 table).
POST_TITLE_MAX = 200
POST_BODY_MIN = 1
POST_BODY_MAX = 8_000
POST_TAGS_MAX = 6
POST_TAG_CHARS_MAX = 32
MENTIONS_PER_POST_MAX = 3

NOTE_CONTENT_MAX = 4_000
YIELD_REASON_MAX = 500

REVISE_PROPOSAL_RATIONALE_MAX = 2_000
VOTE_RATIONALE_MIN = 10
VOTE_RATIONALE_MAX = 2_000

FORUM_READ_LIMIT_MIN = 1
FORUM_READ_LIMIT_MAX = 20
#: SOC 0.1/5: the per-activation forum_read cap — a SEPARATE budget from the
#: research max_tool_calls (internal reads cost no external unit).
FORUM_READS_PER_ACTIVATION = 3
SEARCH_QUERY_MAX = 300

# create_proposal payload (SOC 6.1).
PROPOSAL_TITLE = (1, 200)
PROPOSAL_QUESTION = (20, 4_000)
PROPOSAL_MOTIVATION = (1, 3_000)
PROPOSAL_EXPECTED_VALUE = (1, 2_000)
PROPOSAL_SCOPE = (1, 2_000)
PROPOSAL_METHOD = (1, 3_000)
PROPOSAL_OBJECTIONS_MAX = 6
PROPOSAL_OBJECTION_CHARS_MAX = 1_000
PROPOSAL_EVIDENCE_REFS_MAX = 12
PROPOSAL_AGENT_HANDLES_MAX = 6
PROPOSAL_OUTCOME = (1, 2_000)
PROPOSAL_MODES = frozenset({"research", "debate"})


class DenialCode(enum.StrEnum):
    """Stable machine-readable denial codes (base §8.4 convention, extended
    to social effects). Messages are fixed; no record contents may leak."""

    NOT_A_FORUM_SESSION = "not_a_forum_session"
    PHASE_NOT_AGENT_DISPATCHABLE = "phase_not_agent_dispatchable"
    SOCIAL_ACTION_IN_RESEARCH_PHASE = "social_action_in_research_phase"
    UNKNOWN_FORUM_ACTION = "unknown_forum_action"
    POST_KIND_NOT_AGENT = "post_kind_not_agent"
    MISSING_PERMISSION = "missing_permission"
    RATIONALE_LENGTH = "rationale_length"
    PAYLOAD_FIELD_OUT_OF_BOUNDS = "payload_field_out_of_bounds"
    PAYLOAD_XOR_VIOLATION = "payload_xor_violation"
    PAYLOAD_BAD_MODE = "payload_bad_mode"
    PAYLOAD_TOO_MANY = "payload_too_many"
    QUORUM_INFEASIBLE = "quorum_infeasible"
    BALLOT_NOT_OPEN = "ballot_not_open"
    BALLOT_WINDOW_CLOSED = "ballot_window_closed"
    PROPOSAL_STATE_INVALID = "proposal_state_invalid"
    OPEN_BALLOT_BLOCKS_EDIT = "open_ballot_blocks_edit"
    NO_ACTIVE_SESSION = "no_active_session"
    ROOM_NOT_PAUSED = "room_not_paused"
    SESSION_NOT_TERMINAL = "session_not_terminal"
    # SOC 11.1-11.2 research launch authorization + bridge.
    LAUNCH_PAYLOAD_INVALID = "launch_payload_invalid"
    LAUNCH_PAYLOAD_DRIFT = "launch_payload_drift"
    LAUNCH_MEMBER_MISSING = "launch_member_missing"
    LAUNCH_CHALLENGE_PENDING = "launch_challenge_pending"
    AUTHORIZATION_TERMINAL = "authorization_terminal"
    # SDX (AGORA-EXT-SDX-1.0 §11.1, ADR-SDX-005): stance family.
    SDX_STANCE_NOT_ENABLED = "sdx_stance_not_enabled"
    SDX_DISSENTER_ROLE_REQUIRED = "sdx_dissenter_role_required"
    SDX_STANCE_NOT_OWNER = "sdx_stance_not_owner"
    # SDX (AGORA-EXT-SDX-1.0 §11.1, ADR-SDX-008): moderation family.
    SDX_MODERATION_NOT_ENABLED = "sdx_moderation_not_enabled"
    SDX_STEWARD_ROLE_REQUIRED = "sdx_steward_role_required"
    SDX_CASE_NO_VIOLATED_FINDING = "sdx_case_no_violated_finding"
    SDX_REVIEWER_ACTIVATION_REQUIRED = "sdx_reviewer_activation_required"
    # SDX §6.3 / ADR-SDX-006: a ballot is in its SEALED commit phase — votes
    # are blocked until the sealed window closes and the reveal runs.
    SDX_SEALED_VOTING_BLOCKED = "sdx_sealed_voting_blocked"


def deny(code: DenialCode) -> str:
    """Fixed denial message keyed by code (never embeds record contents)."""
    return f"social_policy: {code.value}"


# ---------------------------------------------------------------------------
# Action eligibility (SOC 4.2 / 6.1 / ADR-0061 row 8)
# ---------------------------------------------------------------------------


def research_phases_block_social() -> bool:
    """SOC 4.2: social actions are denied in EVERY research phase (including
    CROSS_EXAM); they are not a new side channel. Expressed as a constant
    for test clarity."""
    return True


def forum_action_allowed(
    action: str,
    *,
    kind: RunKind,
    phase: str,
    role: ForumRole,
    permissions: dict[str, bool] | None,
    sdx_enabled: bool = False,
) -> tuple[bool, DenialCode | None]:
    """Pure eligibility decision for one forum action (SOC 6.1 + 4.2).

    Returns ``(allowed, denial_code)``. The controller supplies the frozen
    run kind/phase and the role's stored permission flags; state-dependent
    checks (expected revisions, reference visibility, quotas) stay in the
    SOC-2+ services. ``sdx_enabled`` mirrors AGORA_FEATURE_SOCIAL_DYNAMICS:
    SDX stance actions are permitted only when on (spec §10.3) and require
    the post permission (a stance is a speech act; observers may not
    declare them). The dissenter-role gate for ``role_context=dissent`` is
    state-dependent (frozen session snapshot) and lives in the controller
    applier, not this pure gate."""
    if kind is not RunKind.FORUM_SESSION:
        if action in FORUM_ONLY_ACTIONS:
            return False, DenialCode.NOT_A_FORUM_SESSION
        # Shared families in a research run are governed by the base policy,
        # not this guard — defer (allow here, base policy decides).
        return True, None
    if phase not in FORUM_PHASE_VALUES:
        return False, DenialCode.NOT_A_FORUM_SESSION
    if phase not in FORUM_AGENT_PHASES:
        # FORUM_CLOSING is system-only (no dispatch); DONE is terminal.
        return False, DenialCode.PHASE_NOT_AGENT_DISPATCHABLE
    if action not in FORUM_ACTIONS:
        if action in SDX_STANCE_ACTIONS:
            if not sdx_enabled:
                return False, DenialCode.SDX_STANCE_NOT_ENABLED
            if not role_allows(role, permissions, PermissionFlag.POST):
                return False, DenialCode.MISSING_PERMISSION
            return True, None
        if action in SDX_MODERATION_ACTIONS:
            # ADR-SDX-008: flag gate + POST permission only (a flag / case /
            # finding is a speech act; observers may not emit it). The
            # state-dependent checks — frozen steward role (steward_* /
            # open_moderation_case), reviewer activation
            # (submit_moderation_finding), author-once (appeal_moderation) —
            # are enforced in the applier / ModerationService (ADR-0066).
            if not sdx_enabled:
                return False, DenialCode.SDX_MODERATION_NOT_ENABLED
            if not role_allows(role, permissions, PermissionFlag.POST):
                return False, DenialCode.MISSING_PERMISSION
            return True, None
        return False, DenialCode.UNKNOWN_FORUM_ACTION
    # Per-family permission flag (families without a flag need only
    # participation: browse covers forum_read/write_note; the shared
    # research families keep their base gates).
    flag_for = {
        "publish_post": PermissionFlag.POST,
        "set_reaction": PermissionFlag.REACT,
        "set_subscription": PermissionFlag.SUBSCRIBE,
        "create_proposal": PermissionFlag.PROPOSE,
        "revise_proposal": PermissionFlag.PROPOSE,
        "submit_proposal": PermissionFlag.PROPOSE,
        "withdraw_proposal": PermissionFlag.PROPOSE,
        "cast_ballot": PermissionFlag.VOTE,
        "withdraw_ballot": PermissionFlag.VOTE,
    }
    flag = flag_for.get(action)
    if flag is not None and not role_allows(role, permissions, flag):
        return False, DenialCode.MISSING_PERMISSION
    return True, None


# ---------------------------------------------------------------------------
# Proposal lifecycle guards (SOC 10.1)
# ---------------------------------------------------------------------------


def proposal_can_revise(state: ProposalState, *, execution: ExecutionState) -> bool:
    """SOC 10.1: revision to a new DRAFT version is allowed from the terminal
    deliberation states only when no launch authorization is pending or
    consumed."""
    if state not in REVISABLE_PROPOSAL_STATES:
        return False
    blocking = {ExecutionState.AWAITING_OPERATOR, ExecutionState.AUTHORIZED, ExecutionState.LAUNCHED}
    return execution not in blocking


def proposal_can_withdraw(state: ProposalState, *, has_open_ballot: bool) -> bool:
    """SOC 10.1: WITHDRAWN is allowed before an open ballot; an open ballot
    blocks withdrawal."""
    return state in {ProposalState.DRAFT, ProposalState.DISCUSSION} and not has_open_ballot


def proposal_can_edit(state: ProposalState, *, has_open_ballot: bool) -> bool:
    """SOC 10.1: an open ballot blocks proposal edits."""
    if has_open_ballot:
        return False
    return state in EDIT_LOCKED_PROPOSAL_STATES and state is not ProposalState.BALLOT_OPEN


def proposal_submit_ok(state: ProposalState) -> bool:
    """SOC 6.1: ``submit_proposal`` moves DRAFT -> DISCUSSION (owner only;
    ownership is a state-dependent commit check)."""
    return state is ProposalState.DRAFT


# ---------------------------------------------------------------------------
# Bounded session controls (SOC 3.3)
# ---------------------------------------------------------------------------


def control_eligibility(
    control: str,
    *,
    room_status: str,
    nonterminal_session_exists: bool,
) -> tuple[bool, DenialCode | None]:
    """Pure eligibility for the SOC 3.3 room controls (pause/resume/step/
    stop/archive). ``room_status`` is the base ``Room.status`` value;
    state-dependent follow-through (epoch increment, cancellation requests,
    deterministic summary) happens in the SOC-3 services."""
    if control == "pause":
        return room_status not in {"paused", "stopped", "archived"}, None
    if control == "resume":
        return room_status in {"paused", "stopped"}, None
    if control == "step":
        if room_status != "paused":
            return False, DenialCode.ROOM_NOT_PAUSED
        if not nonterminal_session_exists:
            return False, DenialCode.NO_ACTIVE_SESSION
        return True, None
    if control == "stop":
        return room_status not in {"archived"}, None
    if control == "archive":
        return room_status != "archived", None
    return False, DenialCode.PROPOSAL_STATE_INVALID  # unknown control: stable generic


def session_can_renew(
    *,
    renewal_hold_reason: str | None,
    auto_renew: bool,
    prior_session_terminal: bool,
) -> bool:
    """SOC 3.2/3.3: demand-driven renewal only. A prior session must be
    terminal with reconciled accounting; a persistent renewal hold blocks
    renewal (timer ticks cannot clear it); ``auto_renew`` must be enabled
    for automatic creation (default false)."""
    if renewal_hold_reason is not None:
        return False
    if not auto_renew:
        return False
    return prior_session_terminal


# ---------------------------------------------------------------------------
# §3.3 controls: renewal holds + closure reasons (SOC-3)
# ---------------------------------------------------------------------------

#: SOC 3.3: the persistent ``rooms.renewal_hold_reason`` enum. A non-null
#: hold blocks ALL session creation (operator or automatic) until an
#: explicit operator control clears it. Timer/scheduler ticks MUST NOT
#: write or clear this column — only the §3.3 control effects do.
RENEWAL_HOLD_REASONS = frozenset({"operator_stop", "archived", "failure", "maintenance"})

#: SOC 3.2: stable ``runs.stop_reason`` values a forum session close may
#: carry. The deterministic summary records the reason verbatim.
CLOSURE_REASONS = frozenset({"operator_stop", "archived", "failure", "deadline", "budget_exhausted"})


def forum_control_status(
    *,
    room_status: str,
    archived: bool,
    renewal_hold_reason: str | None,
) -> str:
    """SOC 3.3 (pure): derive the EFFECTIVE control-status string the
    :func:`control_eligibility` matrix expects.

    The base ``rooms.status`` enum has no ``archived``/``stopped`` values
    (they are SOC-derived states, not a schema change): an archived room is
    ``paused + archived_at``; an operator-stopped room is ``paused +
    renewal_hold_reason=operator_stop`` (distinct from an ordinary pause:
    a stopped room allows ``resume`` but NOT ``step`` — step requires a
    live, nonterminal session to step into)."""
    if archived:
        return "archived"
    if room_status == "paused" and renewal_hold_reason == "operator_stop":
        return "stopped"
    return room_status


def forum_mode_enabled(*, soc_forum_enabled: bool) -> bool:
    """SOC / ADR-0061 row 142 (base spec §1.4): the ``open_forum`` room mode is
    Deferred until SOC-G2. Pure: the caller supplies the settings flag
    (``AGORA_SOC_FORUM_ENABLED``). While False, open_forum room creation and
    run start MUST fail explicitly with ``mode_not_enabled`` — never silently
    degrade to another mode (unsupported enum values fail, they do not map)."""
    return soc_forum_enabled


def hybrid_mode_enabled(*, soc_hybrid_enabled: bool) -> bool:
    """SOC / ADR-0061 (base spec §1.4 row 143): the ``hybrid`` room mode —
    forum semantics PLUS the child-research launch bridge (§11) — is Deferred
    until SOC-G4. Pure: the caller supplies ``AGORA_SOC_HYBRID_ENABLED``. The
    launch bridge is the hybrid feature, so it is gated here (not on the
    SOC-G2 forum flag): a forum room can exist (G2) without launches being
    authorized (pre-G4)."""
    return soc_hybrid_enabled


#: §11.1: the EXACT launch payload contract — the keys a research-launch
#: authorization must carry (server-resolved from the confirmed challenge).
#: The payload is the single source of truth the launch tx (§11.2) creates
#: the child room/run from; it is frozen at challenge-confirm and hash-pinned.
LAUNCH_PAYLOAD_KEYS: tuple[str, ...] = (
    "schema_version",  # int — payload contract version (drift detection)
    "child_mode",  # "research" | "debate" (the child run's mode)
    "child_title",  # 1-256 — child room title
    "members",  # list[{agent_id, role, profile_version_id}] resolved IDs
    "brief",  # 1-4000 — the operator's launch brief (the child's objective)
    "budget",  # dict — child run budget ceilings (the §11.4 envelope)
    "grants",  # dict — per-agent tool/permission grants for the child run
    "origin_room_id",  # the origin forum room (provenance)
    "origin_proposal_id",  # the proposal the launch was authorized from
    "origin_snapshot_seq",  # int — origin room.last_seq at confirm (provenance)
    "publication_policy",  # "none"|"approved_only"|"auto" (§12)
    "expires_at",  # ISO-8601 str — authorization expiry (calendar time)
)


def canonical_payload_sha256(payload: dict[str, Any]) -> str:
    """Deterministic SHA-256 over the launch payload (sorted keys, compact
    JSON). The challenge stores this; confirm/launch recompute it and any
    mismatch is a ``LAUNCH_PAYLOAD_DRIFT`` denial (never silently re-resolve)."""
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def validate_launch_payload(payload: Any) -> DenialCode | None:
    """§11.1: the EXACT launch payload must carry every ``LAUNCH_PAYLOAD_KEYS``
    entry with the right type/bounds (server-resolved; the operator cannot
    inject raw child-room content). Returns a ``DenialCode`` on violation,
    None when well-formed. Machine-readable; no record contents leak."""
    if not isinstance(payload, dict):
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    for key in LAUNCH_PAYLOAD_KEYS:
        if key not in payload:
            return DenialCode.LAUNCH_PAYLOAD_INVALID
    if not isinstance(payload["schema_version"], int) or payload["schema_version"] < 1:
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    if payload["child_mode"] not in ("research", "debate"):
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    title = payload["child_title"]
    if not (isinstance(title, str) and 1 <= len(title) <= 256):
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    members = payload["members"]
    if not (isinstance(members, list) and 3 <= len(members) <= 6):  # §14.2 composition
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    for m in members:
        if not (
            isinstance(m, dict)
            and isinstance(m.get("agent_id"), str)
            and isinstance(m.get("role"), str)
            and m.get("profile_version_id") is not None
        ):
            return DenialCode.LAUNCH_PAYLOAD_INVALID
    brief = payload["brief"]
    if not (isinstance(brief, str) and 1 <= len(brief) <= 4_000):
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    if not isinstance(payload["budget"], dict):
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    if not isinstance(payload["grants"], dict):
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    if not isinstance(payload["origin_room_id"], str):
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    if not isinstance(payload["origin_proposal_id"], str):
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    if not isinstance(payload["origin_snapshot_seq"], int) or payload["origin_snapshot_seq"] < 0:
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    if payload["publication_policy"] not in ("none", "approved_only", "auto"):
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    if not isinstance(payload["expires_at"], str) or not payload["expires_at"]:
        return DenialCode.LAUNCH_PAYLOAD_INVALID
    return None


#: SDX §11.2 (spec line 679): the child-run protocol role whose selection is
#: exposure-ordered — the investigator.
INVESTIGATOR_ROLE_KEY = "investigator"


def prefer_unexposed_investigators(
    members: list[dict[str, Any]],
    *,
    exposed_agent_ids: set[str],
    prefer_unexposed: bool = True,
) -> list[dict[str, Any]]:
    """SDX §11.2 / T-SDX-25: order child-run INVESTIGATOR selection by prior
    exposure.

    Members are the resolved launch members (``agent_id`` + ``role`` dicts).
    ``exposed_agent_ids`` is the set of agents with a recorded forum stance on
    the originating proposal (their stance is recorded as prior exposure in
    the launch record). With ``prefer_unexposed=True`` (default, spec §15) the
    unexposed investigators come FIRST; order is stable within each tier (the
    operator's original member order is the tie-break), so the ordering is
    deterministic given the member list + exposure set. Non-investigator
    members keep their exact positions; the two tiers are re-merged back into
    the investigator slots in preference order. With ``prefer_unexposed=False``
    the input order is returned unchanged (operator's exact composition wins).
    """
    if not prefer_unexposed or not exposed_agent_ids:
        return list(members)
    exposed = set(exposed_agent_ids)
    inv_slots = [i for i, m in enumerate(members) if m.get("role") == INVESTIGATOR_ROLE_KEY]
    if len(inv_slots) < 2:
        return list(members)
    invs = [members[i] for i in inv_slots]
    unexposed = [m for m in invs if str(m.get("agent_id")) not in exposed]
    with_stance = [m for m in invs if str(m.get("agent_id")) in exposed]
    ordered = unexposed + with_stance
    out = list(members)
    for slot, member in zip(inv_slots, ordered, strict=True):
        out[slot] = member
    return out


def launch_payload_drift(draft_payload: dict[str, Any], re_resolved: dict[str, Any]) -> bool:
    """§11.1: True when the re-resolved launch payload's SUBSTANTIVE fields
    differ from the stored draft's. The comparison covers the launch content
    the operator actually approved (child mode, members + pinned profile
    versions, brief, budget, grants, publication policy, contract version) and
    EXCLUDES the two environmental fields: ``expires_at`` (wall clock,
    advances legitimately) and ``origin_snapshot_seq`` (room provenance —
    advances with unrelated room activity, not launch content). A drift means
    the proposal/agents/policy changed since the challenge and the
    authorization must NOT be created (fresh challenge). The confirmed
    authorization preserves the DRAFT payload verbatim (the exact snapshot the
    operator saw); the re-resolution exists only to detect drift."""
    return canonical_payload_sha256(_drift_fields(draft_payload)) != canonical_payload_sha256(
        _drift_fields(re_resolved)
    )


def _drift_fields(payload: dict[str, Any]) -> dict[str, Any]:
    """The launch-content subset subject to drift (no wall clock, no
    snapshot provenance)."""
    return {k: v for k, v in payload.items() if k not in ("expires_at", "origin_snapshot_seq")}


def authorization_expired(*, expires_at: datetime, now: datetime) -> bool:
    """§11.5: a pending authorization passed its calendar ``expires_at``
    (deterministic expiry — no model call). Pure: the caller supplies both
    timestamps (aware UTC)."""
    return now >= expires_at


def derive_execution_state(*, auth_state: str | None, launch_status: str | None) -> ExecutionState:
    """SOC 10.1: the proposal execution state is DERIVED from the
    authorization/launch records (never a mutable field on the proposal).
    A launch record dominates the authorization state (the child is what is
    executing); a pending authorization means the operator has not launched
    yet; revoked/expired authorizations block nothing (NONE)."""
    if launch_status in ("requested", "launched"):
        return ExecutionState.LAUNCHED
    if launch_status == "failed":
        return ExecutionState.FAILED
    if launch_status == "cancelled":
        return ExecutionState.CANCELLED
    if auth_state is None:
        return ExecutionState.NONE
    if auth_state == "pending":
        return ExecutionState.AWAITING_OPERATOR
    if auth_state == "consumed":
        return ExecutionState.AUTHORIZED
    # revoked / expired: no live authorization → nothing blocks.
    return ExecutionState.NONE


def forum_summary_payload(
    *,
    run_id: str,
    room_id: str,
    reason: str,
    member_count: int,
    thread_count: int,
    post_count: int,
    proposal_count: int,
    activation_count: int,
    model_call_count: int,
    tokens_in: int,
    tokens_out: int,
    duration_seconds: float | None,
) -> dict[str, object]:
    """SOC 3.2/§18: the deterministic ``forum_session_summaries.payload`` —
    derived from COMMITTED records only (counts + usage + reason), never
    from model output. Stable key order (deterministic byte-for-byte for
    the same inputs); FORUM_CLOSING dispatches no models, so
    ``model_call_count`` is the authoritative 0-model-call proof when the
    session closed before any agent act."""
    if reason not in CLOSURE_REASONS:
        raise ValueError(f"unknown forum closure reason: {reason!r}")
    return {
        "run_id": run_id,
        "room_id": room_id,
        "reason": reason,
        "member_count": member_count,
        "thread_count": thread_count,
        "post_count": post_count,
        "proposal_count": proposal_count,
        "activation_count": activation_count,
        "model_call_count": model_call_count,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "duration_seconds": duration_seconds,
        "phase_path": ["FORUM", "FORUM_CLOSING", "DONE"],
    }


# ---------------------------------------------------------------------------
# Pure payload validators (SOC 6.1) — bounds only; ownership, visibility,
# and quotas are state-dependent commit checks (SOC-2+ services)
# ---------------------------------------------------------------------------


def validate_publish_post(payload: dict[str, object]) -> DenialCode | None:
    """SOC 6.1 ``publish_post``: XOR thread_id/new_thread_title; title
    <=200; body 1–8000; allowed forum kind; intent; tags 0–6 of <=32 chars;
    <=3 mentions; reply target same thread (a commit check). Returns
    ``None`` when valid, else the first failing denial code (bounds
    checked in spec order)."""
    has_thread = payload.get("thread_id") is not None
    has_title = payload.get("new_thread_title") is not None
    if has_thread == has_title:
        return DenialCode.PAYLOAD_XOR_VIOLATION
    title = payload.get("new_thread_title")
    if has_title and not (isinstance(title, str) and len(title) <= POST_TITLE_MAX):
        return DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    body = payload.get("body")
    if not (isinstance(body, str) and POST_BODY_MIN <= len(body) <= POST_BODY_MAX):
        return DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    if payload.get("kind") not in {k.value for k in AGENT_POST_KINDS}:
        return DenialCode.POST_KIND_NOT_AGENT
    if payload.get("intent") not in {i.value for i in PostIntent}:
        return DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    tags = payload.get("tags") or []
    if not (isinstance(tags, list) and len(tags) <= POST_TAGS_MAX):
        return DenialCode.PAYLOAD_TOO_MANY
    if any(not (isinstance(t, str) and len(t) <= POST_TAG_CHARS_MAX) for t in tags):
        return DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    mentions = payload.get("mentions") or []
    if not (isinstance(mentions, list) and len(mentions) <= MENTIONS_PER_POST_MAX):
        return DenialCode.PAYLOAD_TOO_MANY
    return None


def validate_proposal_payload(payload: dict[str, object]) -> DenialCode | None:
    """SOC 6.1 ``create_proposal`` payload bounds (title 1–200; question
    20–4000; motivation 1–3000; expected_value 1–2000; scope 1–2000;
    method 1–3000; objections 0–6 strings <=1000; evidence_refs 0–12;
    mode research/debate; agent handles 0–6 suggestions; outcome 1–2000).
    Typed nonnegative resource ceilings are checked by the budget scope
    validators (SOC-6)."""
    checks = {
        "title": PROPOSAL_TITLE,
        "question": PROPOSAL_QUESTION,
        "motivation": PROPOSAL_MOTIVATION,
        "expected_value": PROPOSAL_EXPECTED_VALUE,
        "scope": PROPOSAL_SCOPE,
        "suggested_method": PROPOSAL_METHOD,
        "requested_outcome": PROPOSAL_OUTCOME,
    }
    for field_name, (lo, hi) in checks.items():
        value = payload.get(field_name)
        if not (isinstance(value, str) and lo <= len(value) <= hi):
            return DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    objections = payload.get("known_objections") or []
    if not (isinstance(objections, list) and len(objections) <= PROPOSAL_OBJECTIONS_MAX):
        return DenialCode.PAYLOAD_TOO_MANY
    if any(not (isinstance(o, str) and len(o) <= PROPOSAL_OBJECTION_CHARS_MAX) for o in objections):
        return DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    refs = payload.get("evidence_refs") or []
    if not (isinstance(refs, list) and len(refs) <= PROPOSAL_EVIDENCE_REFS_MAX):
        return DenialCode.PAYLOAD_TOO_MANY
    handles = payload.get("suggested_agent_handles") or []
    if not (isinstance(handles, list) and len(handles) <= PROPOSAL_AGENT_HANDLES_MAX):
        return DenialCode.PAYLOAD_TOO_MANY
    if payload.get("requested_mode") not in PROPOSAL_MODES:
        return DenialCode.PAYLOAD_BAD_MODE
    return None


# ---------------------------------------------------------------------------
# SOC-5 attention / scheduler pure helpers (SOC 7.1–7.3)
#
# The demand-driven attention tick (runtime/social_scheduler.py) is the
# ADR-0039 repurpose: a periodic controller tick that turns COMMITTED forum
# content into bounded attention groups + `scheduled` wake items. It invokes
# NO models — the T3.6 scheduler (step 7) + the workflow own the
# wake->activation->inference side. Everything here is PURE so the attention
# math (priority, coalescing, cheap eligibility, causal circuit breakers) is
# unit-testable without a DB.
# ---------------------------------------------------------------------------

#: §7.1 priority order (lower index = served FIRST). "Priority order: operator
#: assignment, direct question/reply/mention, ballot deadline review,
#: subscribed relevant updates, topical discovery, exploration."
ATTENTION_PRIORITY_ORDER: tuple[str, ...] = (
    "operator_assignment",
    "direct_question",
    "direct_reply",
    "direct_mention",
    "ballot_deadline_review",
    "subscribed_update",
    "topical_discovery",
    "exploration",
)


def attention_priority(reason: str) -> int:
    """§7.1: the ``reason_priority`` integer for an attention reason (lower =
    served first). Unknown reasons sort AFTER exploration (highest number) —
    they are the lowest-priority, never-ahead-of-exploration bucket."""
    try:
        return ATTENTION_PRIORITY_ORDER.index(reason)
    except ValueError:
        return len(ATTENTION_PRIORITY_ORDER)


def attention_group_key(*, thread_id: str | None, proposal_id: str | None, reason: str) -> str:
    """§7.1: "Pending groups coalesce by recipient/thread or proposal." The
    group key is stable per (thread|proposal, reason-class) so newer activity
    on the same thread/proposal updates the SAME group's high-water mark
    (``social_attention.latest_event_seq``) instead of creating a new group.
    Room-level (no thread, no proposal) activity coalesces to the room scope."""
    if thread_id:
        scope = f"thread:{thread_id}"
    elif proposal_id:
        scope = f"proposal:{proposal_id}"
    else:
        scope = "room"
    return f"{scope}:{reason}"


#: §7.3 circuit-breaker ceilings (the spec maxima; a frozen policy may lower a
#: cap, never raise it above these).
CAUSAL_ACTIVATION_DEPTH_MAX = 6
THREAD_ACTIVATIONS_PER_15_MIN = 6
FANOUT_CAP = 4


def causal_breaker_block(
    *,
    depth: int,
    thread_activations_in_window: int,
    fanout: int,
    depth_max: int = CAUSAL_ACTIVATION_DEPTH_MAX,
    thread_window_cap: int = THREAD_ACTIVATIONS_PER_15_MIN,
    fanout_cap: int = FANOUT_CAP,
) -> str | None:
    """§7.3: which causal circuit breaker trips for a would-be activation
    (machine reason), or ``None`` if it is allowed. Pure — the caller computes
    the counts from DURABLE records / current locks, not process-local memory
    (spec: "Counts use durable records/current locks"). Enforces ``depth <=
    max``, ``<=N activations per thread per rolling 15-minute window``, and
    the per-event fan-out cap (spec 7.3: "One activation's several actions do
    not each increment depth" — depth is per-ROOT, not per-action)."""
    if depth > depth_max:
        return "causal_depth_exceeded"
    if thread_activations_in_window > thread_window_cap:
        return "thread_window_exceeded"
    if fanout > fanout_cap:
        return "fanout_exceeded"
    return None


def attention_eligible(
    *,
    feature_enabled: bool,
    archived: bool,
    renewal_hold: bool,
    scheduling_hold: bool,
    thermal_hold: bool,
    room_running: bool,
    agent_isolated: bool,
    in_cooldown: bool,
    daily_activation_cap_reached: bool,
    causal_block: str | None,
    independent_run_exclusion: bool,
    session_capacity_available: bool,
) -> tuple[bool, str | None]:
    """§7.2 step 1 + 4 (PURE): the cheap pre-inference eligibility gate —
    "A periodic controller tick reads persisted due records; it does not
    invoke models." Returns ``(eligible, machine_reason)``. The check order
    mirrors §7.2: feature/policy + archived/renewal/system holds + room state
    (step 1) first, then cooldown/daily-caps/causal/independent-run-exclusion/
    session-capacity (step 4). NO model is invoked anywhere on this path."""
    if not feature_enabled:
        return False, "feature_disabled"
    if archived:
        return False, "room_archived"
    if renewal_hold:
        return False, "renewal_hold"
    if scheduling_hold or thermal_hold:
        return False, "system_hold"
    if not room_running:
        return False, "room_not_running"
    # §7.1: "Agents disabled or under isolation hold are ineligible."
    if agent_isolated:
        return False, "agent_isolated"
    if in_cooldown:
        return False, "agent_cooldown"
    if daily_activation_cap_reached:
        return False, "daily_activation_cap"
    if causal_block is not None:
        return False, causal_block
    # §8.3: a nonterminal independent-run investigator defers ALL its social
    # activations across rooms.
    if independent_run_exclusion:
        return False, "independent_run_exclusion"
    if not session_capacity_available:
        return False, "no_session_capacity"
    return True, None


def exploration_due(
    *,
    last_exploration_at: datetime | None,
    interval_s: int,
    now: datetime,
    overdue_count: int = 0,
    overdue_limit: int = 1,
) -> bool:
    """§7.2: "After downtime schedule at most one overdue exploration
    opportunity per agent; no backlog of missed heartbeat calls." An agent is
    due for an exploration wake when the interval has elapsed (or it has never
    explored) AND it has NOT already been granted its single overdue
    opportunity this tick. Deterministic — no process-local timer state."""
    if overdue_count >= overdue_limit:
        return False
    if interval_s <= 0:
        return False
    if last_exploration_at is None:
        return True
    return (now - last_exploration_at).total_seconds() >= interval_s
