"""Forum action schemas (SOC 6.1, schema v2, ADR-0061 §8 row).

The SOC 1.0 spec requires MODE-SPECIFIC discriminated unions:

* the research schema (:mod:`agora.core.actions`, wire schema v1) is
  UNCHANGED and MUST NOT include social actions;
* the forum schema (this module, wire schema v2) includes only the forum
  action families — the 4 base families shared with research
  (``publish_post`` / ``write_note`` / ``tool_request`` / ``yield``,
  SOC-0.1 Map C) plus the 9 forum-only families.

Field shapes follow the spec §6.1 table EXACTLY (all fields bounded,
extra fields forbidden, NO actor identity fields — §6.1 "actor IDs
absent"). The per-field limit constants in :mod:`agora.core.social` are
reused where they exist so the model-facing schema and the pure policy
layer cannot drift.

Shared families are reused BY REFERENCE from :mod:`agora.core.actions`
where the shapes are identical (``tool_request`` / ``yield``); the forum
``publish_post`` / ``write_note`` have forum-specific shapes (agent-only
kinds + intent + tags / note scope) and are distinct models that
happen to share the wire ``type`` — each batch model parses its own
union, so the shared discriminator values are not a conflict.

``forum_read`` is a TYPED internal read (spec §6.2): a fixed read name +
typed args, routed through controller policy — never arbitrary URLs or
SQL. It is side-effect-free except separate read-cursor bookkeeping and
counts against a separate per-activation read cap (SOC-5 applies the cap;
the schema bounds the args here).

Batch limits reuse the base contract (spec §6.1: summary <=600, 1-4
actions, parse the whole batch before execution, one tool request last,
yield last or alone, yield and tool_request mutually exclusive). Read
actions (``forum_read``) may be batched with other actions but, like the
base tool request, must be last (reads must not precede the actions that
change the state they observe).
"""

from __future__ import annotations

import json
import re as _re
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Discriminator, Field, model_validator

from agora.core import social as soc
from agora.core.actions import Handle, ToolRequest, Yield, salvage_batch
from agora.core.moderation import NORM_CATALOG

#: T-SDX-35: a moderation norm key is a CATALOG key — closed set derived
#: from ``NORM_CATALOG`` (single source), so an out-of-catalog key (e.g.
#: ``"false"``) is REJECTED BY SCHEMA, never coerced into a verdict
#: (ADR-SDX-008: moderation never judges truth). ``Annotated`` + ``pattern``
#: (not a PEP 646 star-Literal — mypy rejects that form as a type alias).
NormKey = Annotated[
    str,
    Field(
        min_length=1,
        max_length=64,
        pattern="^(" + "|".join(_re.escape(k) for k in NORM_CATALOG) + ")$",
        description="a catalog norm key (norm_key outside the catalog is rejected)",
    ),
]

#: SOC 6.1: the forum wire schema version (research stays v1 until drained).
FORUM_SCHEMA_VERSION = 2

UUID_ID = Annotated[str, Field(min_length=36, max_length=36)]
Tag = Annotated[str, Field(min_length=1, max_length=soc.POST_TAG_CHARS_MAX)]
VersionRef = Annotated[str, Field(min_length=1, max_length=64)]
HandleOrUuid = Annotated[str, Field(min_length=1, max_length=64)]


class _FAction(BaseModel):
    """Base for all forum actions: unknown fields rejected, no actor
    identity (SOC 6.1). Subclasses set a concrete ``type`` Literal."""

    model_config = ConfigDict(extra="forbid", frozen=True)


# --- shared base families (SOC-0.1 Map C) ------------------------------------
#
# ``tool_request`` and ``yield`` are reused verbatim from the research schema
# (identical shapes, spec §6.1). ``publish_post`` / ``write_note`` have
# forum-specific shapes and are distinct models below.


class ForumPublishPost(_FAction):
    """SOC 6.1 ``publish_post``: forum kind/intent/tags, XOR thread/title,
    reply target same thread (controller enforces), mentions <=3, bounded
    citations (base :class:`CitationRef` shape)."""

    type: Literal["publish_post"] = "publish_post"
    thread_id: UUID_ID | None = None
    new_thread_title: str | None = Field(default=None, min_length=1, max_length=soc.POST_TITLE_MAX)
    kind: Literal["comment", "question", "evidence_request"]
    intent: (
        Literal[
            "discussion",
            "question",
            "hypothesis",
            "idea",
            "critique",
            "research_request",
            "proposal_discussion",
        ]
        | None
    ) = None
    body: str = Field(min_length=soc.POST_BODY_MIN, max_length=soc.POST_BODY_MAX)
    tags: list[Tag] = Field(default_factory=list, max_length=soc.POST_TAGS_MAX)
    mentions: list[Handle] = Field(default_factory=list, max_length=soc.MENTIONS_PER_POST_MAX)
    reply_target: UUID_ID | None = None
    citations: list[Annotated[dict[str, object], Field(max_length=12)]] = Field(
        default_factory=list, max_length=12
    )

    @model_validator(mode="after")
    def _thread_xor(self) -> ForumPublishPost:
        if (self.thread_id is None) == (self.new_thread_title is None):
            raise ValueError("exactly one of thread_id or new_thread_title is required")
        return self


class ForumWriteNote(_FAction):
    """SOC 6.1 ``write_note``: content <=4000, scope room/thread; the
    controller derives room/owner (SOC 6.1 — no actor fields)."""

    type: Literal["write_note"] = "write_note"
    content: str = Field(min_length=1, max_length=soc.NOTE_CONTENT_MAX)
    scope: Literal["room", "thread"] = "room"
    thread_id: UUID_ID | None = None

    @model_validator(mode="after")
    def _scope_thread_pairing(self) -> ForumWriteNote:
        if self.scope == "thread" and self.thread_id is None:
            raise ValueError("a 'thread'-scoped note requires thread_id")
        if self.scope == "room" and self.thread_id is not None:
            raise ValueError("a 'room'-scoped note must not carry thread_id")
        return self


# --- forum-only families ------------------------------------------------------


class SetReaction(_FAction):
    """SOC 6.1 ``set_reaction``: post_id + reaction enum + enabled bool.
    "No self reaction" / "visible nonhidden post" are controller checks
    (state-dependent); the schema bounds the enums."""

    type: Literal["set_reaction"] = "set_reaction"
    post_id: UUID_ID
    reaction: Literal["useful", "interesting", "needs_investigation"]
    enabled: bool


class SetSubscription(_FAction):
    """SOC 6.1 ``set_subscription``: target_type room/thread/agent + target
    id + enabled. Visibility/membership of the target vs the source room is
    a controller check (SOC 6.1)."""

    type: Literal["set_subscription"] = "set_subscription"
    target_type: Literal["room", "thread", "agent"]
    target_id: str = Field(min_length=1, max_length=64)
    enabled: bool


class ProposalResources(_FAction):
    """SOC 6.1: ``requested resources typed nonnegative ceilings within room
    policy`` — an EMPTY dict means "the room policy defaults". Only the
    resource ceiling names are accepted (extra keys are forbidden by the
    parent's extra=forbid)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_tokens: int | None = Field(default=None, ge=0)
    max_activations: int | None = Field(default=None, ge=0)
    max_wall_seconds: int | None = Field(default=None, ge=0)
    max_tool_calls: int | None = Field(default=None, ge=0)
    max_fetch_bytes: int | None = Field(default=None, ge=0)


class ProposalPayload(_FAction):
    """SOC 6.1 create_proposal structured payload (spec §6.1, exact limits).

    ``suggested_agent_handles`` are SUGGESTIONS ONLY (spec §11.1: agent
    suggestions are not resolved authority) and ``evidence_refs`` must be
    authorized passage refs (controller checks the grant)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=soc.PROPOSAL_TITLE[0], max_length=soc.PROPOSAL_TITLE[1])
    question: str = Field(min_length=soc.PROPOSAL_QUESTION[0], max_length=soc.PROPOSAL_QUESTION[1])
    motivation: str = Field(min_length=soc.PROPOSAL_MOTIVATION[0], max_length=soc.PROPOSAL_MOTIVATION[1])
    expected_value: str = Field(
        min_length=soc.PROPOSAL_EXPECTED_VALUE[0], max_length=soc.PROPOSAL_EXPECTED_VALUE[1]
    )
    scope: str = Field(min_length=soc.PROPOSAL_SCOPE[0], max_length=soc.PROPOSAL_SCOPE[1])
    suggested_method: str = Field(min_length=soc.PROPOSAL_METHOD[0], max_length=soc.PROPOSAL_METHOD[1])
    known_objections: list[Annotated[str, Field(max_length=soc.PROPOSAL_OBJECTION_CHARS_MAX)]] = Field(
        default_factory=list, max_length=soc.PROPOSAL_OBJECTIONS_MAX
    )
    evidence_refs: list[UUID_ID] = Field(default_factory=list, max_length=soc.PROPOSAL_EVIDENCE_REFS_MAX)
    requested_mode: Literal["research", "debate"]
    suggested_agent_handles: list[HandleOrUuid] = Field(
        default_factory=list, max_length=soc.PROPOSAL_AGENT_HANDLES_MAX
    )
    requested_resources: ProposalResources = Field(default_factory=ProposalResources)
    requested_outcome: str = Field(min_length=soc.PROPOSAL_OUTCOME[0], max_length=soc.PROPOSAL_OUTCOME[1])


class CreateProposal(_FAction):
    """SOC 6.1 ``create_proposal`` — the SOLE creation action (spec §6.1:
    there is no redundant ``propose_topic``). Creates v1 in DRAFT.
    ``origin_thread_id``: the discussion thread the proposal grows out of."""

    type: Literal["create_proposal"] = "create_proposal"
    origin_thread_id: UUID_ID
    proposal: ProposalPayload


class ReviseProposal(_FAction):
    """SOC 6.1 ``revise_proposal``: complete REPLACEMENT payload +
    expected-version CAS. Owner + "no open ballot" are controller checks
    (SOC 10.1 pure guards decide)."""

    type: Literal["revise_proposal"] = "revise_proposal"
    proposal_id: UUID_ID
    expected_current_version: VersionRef
    proposal: ProposalPayload
    rationale: str = Field(min_length=1, max_length=soc.REVISE_PROPOSAL_RATIONALE_MAX)


class SubmitProposal(_FAction):
    """SOC 6.1 ``submit_proposal``: DRAFT -> DISCUSSION (expected-version
    CAS; owner check in the controller)."""

    type: Literal["submit_proposal"] = "submit_proposal"
    proposal_id: UUID_ID
    expected_current_version: VersionRef


class WithdrawProposal(_FAction):
    """SOC 6.1 ``withdraw_proposal``: expected-version CAS; owner + no open
    ballot/authorization are controller checks (SOC 10.1)."""

    type: Literal["withdraw_proposal"] = "withdraw_proposal"
    proposal_id: UUID_ID
    expected_current_version: VersionRef
    rationale: str = Field(min_length=1, max_length=2000)


class CastBallot(_FAction):
    """SOC 6.1 ``cast_ballot``: ballot + proposal version + choice +
    rationale 10-2000 + ``expected_vote_revision`` (0 when the agent has
    not yet voted on this ballot — CAS on the vote projection)."""

    type: Literal["cast_ballot"] = "cast_ballot"
    ballot_id: UUID_ID
    proposal_version: VersionRef
    choice: Literal["approve", "reject", "abstain"]
    rationale: str = Field(min_length=soc.VOTE_RATIONALE_MIN, max_length=soc.VOTE_RATIONALE_MAX)
    expected_vote_revision: int = Field(default=0, ge=0)


class WithdrawBallot(_FAction):
    """SOC 6.1 ``withdraw_ballot``: open ballot only (controller check);
    expected-vote-revision CAS + rationale 10-2000."""

    type: Literal["withdraw_ballot"] = "withdraw_ballot"
    ballot_id: UUID_ID
    expected_vote_revision: int = Field(default=0, ge=0)
    rationale: str = Field(min_length=soc.VOTE_RATIONALE_MIN, max_length=soc.VOTE_RATIONALE_MAX)


# --- SDX §11.1: stances (ADR-SDX-005; flag-gated per spec §10.3) --------------
#
# Taught ONLY when AGORA_FEATURE_SOCIAL_DYNAMICS is on (the SDX batch model
# below); the controller double-checks membership from the session snapshot
# — a flag-off dispatch never parses nor permits these types (T-SDX-01).


class DeclareStance(_FAction):
    """SDX §6.1 ``declare_stance``: a structured position on a target.
    One current stance per (agent, target, role_context) — controller
    check. ``role_context=dissent`` is available to the dissenter role only
    (controller check from the frozen snapshot; T-SDX-06)."""

    type: Literal["declare_stance"] = "declare_stance"
    target_kind: Literal["proposal_version", "thread", "hypothesis_post"]
    target_id: VersionRef
    position: Literal["support", "oppose", "uncertain", "needs_more_evidence"]
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=1, max_length=1200)
    evidence_refs: list[VersionRef] = Field(default_factory=list, max_length=12)
    role_context: Literal["organic", "dissent"] = "organic"


class ReviseStance(_FAction):
    """SDX §6.2 ``revise_stance``: the owner's change of position.
    ``change_basis`` is mandatory — the deterministic justification check
    runs at commit (ADR-SDX-005: a failed check is FLAGGED, never blocked)."""

    type: Literal["revise_stance"] = "revise_stance"
    target_kind: Literal["proposal_version", "thread", "hypothesis_post"]
    target_id: VersionRef
    position: Literal["support", "oppose", "uncertain", "needs_more_evidence"]
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=1, max_length=1200)
    change_basis: Literal["new_evidence", "new_argument", "error_correction", "reconsidered"]
    evidence_refs: list[VersionRef] = Field(default_factory=list, max_length=12)
    argument_refs: list[UUID_ID] = Field(default_factory=list, max_length=12)
    correction_note: str | None = Field(default=None, max_length=400)


# --- SDX §11.1 (ADR-SDX-008): moderation actions (flag-gated) -------------------
# Spec §10.3: taught and parsed ONLY when AGORA_FEATURE_SOCIAL_DYNAMICS is on.
# All seven are class-b delegates to ModerationService (which emits its own
# domain events through the canonical mutation path — the applier does NOT
# emit a second event, same pattern as the S2 stance actions). Field shapes
# follow spec §8.6/§8.7/§11.1: no actor identity, target is a post (or case
# for appeals), norm key is a CATALOG key (T-SDX-35: a key outside the
# catalog is rejected by schema, never a "truth" verdict).


class FlagContent(_FAction):
    """SDX §8.6 ``flag_content``: an agent flag (a SIGNAL — the case-opener
    rule, not the flag itself, decides whether a case opens; same-family
    flags alone never do, T-SDX-28). Limits enforced at commit: per-session
    cap, no self-flag, no re-flag, bad-flag cooldown (T-SDX-37)."""

    type: Literal["flag_content"] = "flag_content"
    target_id: VersionRef
    norm_key: NormKey
    note: str = Field(default="", max_length=600)
    related_refs: list[str] = Field(default_factory=list, max_length=8)


class OpenModerationCase(_FAction):
    """SDX §11.1 ``open_moderation_case``: the steward opens a case on a
    visible post (norm key catalog-valid; a steward cannot open a case on
    its own post — state check in the service)."""

    type: Literal["open_moderation_case"] = "open_moderation_case"
    target_id: VersionRef
    norm_key: NormKey
    note: str = Field(default="", max_length=600)


class StewardLabel(_FAction):
    """SDX §11.1 / §8.4 L0 ``steward_label``: a visible tag from the norms
    catalog (e.g. "possible duplicate of …"). State-setting: the label is
    upserted onto the content-state PROJECTION — never a content edit
    (ADR-SDX-008: no deletion, no truth)."""

    type: Literal["steward_label"] = "steward_label"
    target_id: VersionRef
    norm_key: NormKey
    label_text: str = Field(default="", max_length=120)


class StewardCollapse(_FAction):
    """SDX §11.1 / §8.4 L1 ``steward_collapse``: folded by default in UI and
    agent context, full text available on expand. REQUIRES an open case with
    a ``violated=true`` finding (T-SDX-33: without one the action is
    rejected — the finding id is what pins the case)."""

    type: Literal["steward_collapse"] = "steward_collapse"
    target_id: VersionRef
    case_id: UUID_ID
    reason: str = Field(default="", max_length=300)


class StewardLinkDuplicate(_FAction):
    """SDX §11.1 ``steward_link_duplicate``: marks ``target_id`` as a
    duplicate of ``canonical_id`` (both must be visible in the room). The
    similarity EVIDENCE (pg_trgm score) is attached at commit (spec §11.1
    key controller checks), so the model supplies the claim, the code
    supplies the number — the label never asserts a similarity it did not
    measure."""

    type: Literal["steward_link_duplicate"] = "steward_link_duplicate"
    target_id: VersionRef
    canonical_id: VersionRef
    note: str = Field(default="", max_length=600)


class AppealModeration(_FAction):
    """SDX §8.7 ``appeal_moderation``: the author of a collapsed/labelled
    post appeals ONCE per case, rationale ≤ 600 (state check in the
    service; the operator or a different-family reviewer decides)."""

    type: Literal["appeal_moderation"] = "appeal_moderation"
    case_id: UUID_ID
    rationale: str = Field(min_length=10, max_length=600)


class SubmitModerationFinding(_FAction):
    """SDX §11.1 / §8.3 ``submit_moderation_finding``: the ASSIGNED
    reviewer's structured finding, valid during a ``moderation_review``
    activation ONLY (fenced at commit — T-SDX-40). The finding is a
    RECOMMENDATION: the sanction follows the §8.4 ladder. ``cited_spans``
    must resolve verbatim against the target post (checked at commit)."""

    type: Literal["submit_moderation_finding"] = "submit_moderation_finding"
    norm_key: NormKey
    violated: bool
    severity: Literal["low", "medium", "high"]
    rationale: str = Field(min_length=10, max_length=600)
    cited_spans: list[str] = Field(default_factory=list, max_length=8)


# --- forum_read (SOC 6.2 typed internal reads) ---------------------------------
#
# Each read name maps to exactly ONE args shape (spec §6.2), so the read is a
# discriminated union on a `read` Literal — no monkeypatched fields; Pydantic
# builds the schema from declared fields only.


class ListTopicsRead(_FAction):
    read: Literal["list_topics"] = "list_topics"
    cursor: str | None = Field(default=None, max_length=128)
    limit: int = Field(default=20, ge=soc.FORUM_READ_LIMIT_MIN, le=soc.FORUM_READ_LIMIT_MAX)


class ReadThreadRead(_FAction):
    read: Literal["read_thread"] = "read_thread"
    thread: UUID_ID
    cursor: str | None = Field(default=None, max_length=128)
    limit: int = Field(default=20, ge=soc.FORUM_READ_LIMIT_MIN, le=soc.FORUM_READ_LIMIT_MAX)


class SearchForumRead(_FAction):
    read: Literal["search_forum"] = "search_forum"
    query: str = Field(min_length=1, max_length=soc.SEARCH_QUERY_MAX)
    limit: int = Field(default=20, ge=soc.FORUM_READ_LIMIT_MIN, le=soc.FORUM_READ_LIMIT_MAX)


class ReadProposalRead(_FAction):
    read: Literal["read_proposal"] = "read_proposal"
    proposal: UUID_ID
    version: VersionRef | None = None


class ReadBallotRead(_FAction):
    read: Literal["read_ballot"] = "read_ballot"
    ballot: UUID_ID


class ReadPublicationRead(_FAction):
    read: Literal["read_publication"] = "read_publication"
    publication: UUID_ID


ForumRead = Annotated[
    ListTopicsRead
    | ReadThreadRead
    | SearchForumRead
    | ReadProposalRead
    | ReadBallotRead
    | ReadPublicationRead,
    Discriminator("read"),
]


class ForumReadAction(_FAction):
    """SOC 6.2 ``forum_read``: typed internal read (name + args), routed
    through controller policy. Side-effect-free except separate
    read-cursor bookkeeping; does NOT consume external research-tool-call
    units (counts against the per-activation read cap — SOC-5)."""

    type: Literal["forum_read"] = "forum_read"
    read: ForumRead


ForumActionUnion = (
    ForumPublishPost
    | SetReaction
    | SetSubscription
    | CreateProposal
    | ReviseProposal
    | SubmitProposal
    | WithdrawProposal
    | CastBallot
    | WithdrawBallot
    | ForumReadAction
    | ToolRequest
    | ForumWriteNote
    | Yield
)

ForumAction = Annotated[ForumActionUnion, Discriminator("type")]

#: SDX §11.1: the FULL 22-family discriminated union (13 SRC-1.0 + 2 stance +
#: 7 moderation). A FLAT ``Annotated[union, Discriminator("type")]`` — NOT the
#: nested ``ForumAction | DeclareStance | …`` — because nesting a
#: discriminated union inside another flat union makes Pydantic smart-union
#: probe every base branch when an SDX action is present, reporting 50+
#: cascade errors (``union_tag_invalid`` / ``literal_error`` /
#: ``extra_forbidden``) for ONE real defect. The flat form routes straight to
#: the matching member on the ``type`` tag and reports only the true errors
#: (S70h: a clean flat union over the 68 r7 invalid forum calls rejects the
#: IDENTICAL set as the nested production model — accept/reject is
#: byte-identical; only the error signal is de-noised). ADR-SDX-021.
SdxForumAction = Annotated[
    ForumPublishPost
    | SetReaction
    | SetSubscription
    | CreateProposal
    | ReviseProposal
    | SubmitProposal
    | WithdrawProposal
    | CastBallot
    | WithdrawBallot
    | ForumReadAction
    | ToolRequest
    | ForumWriteNote
    | Yield
    | DeclareStance
    | ReviseStance
    | FlagContent
    | OpenModerationCase
    | StewardLabel
    | StewardCollapse
    | StewardLinkDuplicate
    | AppealModeration
    | SubmitModerationFinding,
    Discriminator("type"),
]

#: The 13 forum action discriminator values, in union order (spec §6.1).
FORUM_ACTION_TYPES = tuple(model_cls.model_fields["type"].default for model_cls in ForumActionUnion.__args__)

# --- SDX (AGORA-EXT-SDX-1.0 §11.1): flag-gated stance actions ------------------
# Spec §10.3: the feature flag OFF means NO SDX actions in the action schema.
# The base models above are frozen for SRC-1.0 (T-SDX-01); the SDX union adds
# declare_stance / revise_stance under wire schema v3, taught and parsed ONLY
# when AGORA_FEATURE_SOCIAL_DYNAMICS is on (explicit ``sdx=True`` at the
# seams — §21.5 lockstep: the capability probe carries the same flag).
SDX_FORUM_ACTION_TYPES = ("declare_stance", "revise_stance")
SDX_FORUM_SCHEMA_VERSION = 4

#: SDX §11.1 (ADR-SDX-008): the moderation family discriminator values —
#: taught and parsed ONLY when AGORA_FEATURE_SOCIAL_DYNAMICS is on (spec
#: §10.3: flag off = NO SDX actions in the action schema, T-SDX-01 shape).
SDX_MODERATION_FORUM_ACTION_TYPES = (
    "flag_content",
    "open_moderation_case",
    "steward_label",
    "steward_collapse",
    "steward_link_duplicate",
    "appeal_moderation",
    "submit_moderation_finding",
)


class SdxForumActionBatch(BaseModel):
    """SDX §11.1 forum batch (wire v4) = the 13 SRC-1.0 families + stances
    + the 7 moderation actions (ADR-SDX-008)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int = Field(default=SDX_FORUM_SCHEMA_VERSION, ge=2)
    summary: str = Field(default="", max_length=soc.BATCH_SUMMARY_MAX)
    actions: list[SdxForumAction] = Field(min_length=soc.BATCH_ACTIONS_MIN, max_length=soc.BATCH_ACTIONS_MAX)

    @model_validator(mode="after")
    def _batch_constraints(self) -> SdxForumActionBatch:
        # Identical batch rules to ForumActionBatch (tool last, reads last,
        # yield/tool exclusivity) — the stance + moderation families add no
        # new rules (moderation actions are ordinary actions in the batch).
        tool_idxs = [i for i, a in enumerate(self.actions) if a.type == "tool_request"]
        yield_idxs = [i for i, a in enumerate(self.actions) if a.type == "yield"]
        read_idxs = [i for i, a in enumerate(self.actions) if a.type == "forum_read"]
        if len(tool_idxs) > 1:
            raise ValueError("at most one tool_request per batch")
        if tool_idxs and tool_idxs[0] != len(self.actions) - 1:
            raise ValueError("tool_request must be last")
        if read_idxs and read_idxs[0] != len(self.actions) - len(read_idxs):
            raise ValueError("forum_read actions must be last (after the actions they observe)")
        if yield_idxs and len(yield_idxs) > 1:
            raise ValueError("at most one yield per batch")
        if tool_idxs and yield_idxs:
            raise ValueError("yield and tool_request cannot coexist")
        return self


class ForumActionBatch(BaseModel):
    """SOC 6.1: the forum action batch (wire schema v2). Reuses the base
    batch contract: summary <=600, 1-4 actions, the whole batch parses
    before any action executes. One tool_request per batch (last); read
    actions (``forum_read``) must be last among the actions (they observe
    state the earlier actions change); yield alone or last and mutually
    exclusive with tool_request (base contract)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int = Field(default=FORUM_SCHEMA_VERSION, ge=2)
    summary: str = Field(default="", max_length=soc.BATCH_SUMMARY_MAX)
    actions: list[ForumAction] = Field(min_length=soc.BATCH_ACTIONS_MIN, max_length=soc.BATCH_ACTIONS_MAX)

    @model_validator(mode="after")
    def _batch_constraints(self) -> ForumActionBatch:
        tool_idxs = [i for i, a in enumerate(self.actions) if a.type == "tool_request"]
        yield_idxs = [i for i, a in enumerate(self.actions) if a.type == "yield"]
        read_idxs = [i for i, a in enumerate(self.actions) if a.type == "forum_read"]
        if len(tool_idxs) > 1:
            raise ValueError("at most one tool_request per batch")
        if tool_idxs and tool_idxs[0] != len(self.actions) - 1:
            raise ValueError("tool_request must be last")
        if read_idxs and read_idxs[0] != len(self.actions) - len(read_idxs):
            raise ValueError("forum_read actions must be last (after the actions they observe)")
        if yield_idxs and len(yield_idxs) > 1:
            raise ValueError("at most one yield per batch")
        if tool_idxs and yield_idxs:
            raise ValueError("yield and tool_request cannot coexist")
        if yield_idxs and yield_idxs[0] != len(self.actions) - 1:
            raise ValueError("yield must be alone or last")
        return self


def _forum_batch_model(sdx: bool = False) -> type[ForumActionBatch | SdxForumActionBatch]:
    """The wire model for a forum batch under the feature flag (spec §10.3):
    SDX on → v3 (stances included); off → the frozen 13-family v2 (T-SDX-01)."""
    return SdxForumActionBatch if sdx else ForumActionBatch


def _prefix_salvage_forum_batch(
    raw: str, model: type[ForumActionBatch] | type[SdxForumActionBatch]
) -> ForumActionBatch | SdxForumActionBatch | None:
    """ADR-SDX-038: prefix-object salvage for MID-STRING JSON breaks.

    The forum batch is ``{"actions": [...], "summary": ...}``. A mid-string
    break (``finish=stop`` inside a post body) leaves the actions array
    incomplete, but the actions BEFORE the break point are complete,
    brace-balanced objects. This pass walks the raw string, extracts every
    complete top-level object in the actions array, and keeps the PREFIX of
    them that is individually schema-valid (stopping at the first invalid —
    a valid object never follows a broken one: measured on the 60 r10+r11
    json-breaks, 0 deltas between all-valid and prefix-only). The Pydantic
    model is the final arbiter — the salvaged prefix batch must pass the
    FULL ``model.model_validate`` (cap checks, batch constraints,
    extra="forbid") or it is discarded. It never fabricates content,
    never relaxes a constraint, and dispatches only complete actions.

    Offline A/B (ADR-SDX-038 §1.5, zero GPU): this recovers 25/60 (42%) of
    the json-break class; the existing ADR-SDX-024 trailing-closer salvage
    rescued 0/60 (distinct class — complete batch + stray closer). The
    remaining 35 breaks are structurally unreachable: 26 have an unescaped
    quote INSIDE the single complete object (JSON-competence floor — the
    object never parses at all) and 8 break inside action #0 (nothing
    complete to dispatch).

    Feature-flagged (ADR-SDX-038): the :8090 end-to-end A/B (confirm-first)
    gates the round-wide promotion; OFF is byte-identical to the pre-038
    parse path.
    """
    import json

    from pydantic import TypeAdapter, ValidationError

    start = raw.find("[")
    if start < 0:
        return None
    complete: list[str] = []
    depth = 0
    obj_start: int | None = None
    in_str = False
    esc = False
    for i in range(start + 1, len(raw)):
        c = raw[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == "{":
            if depth == 0:
                obj_start = i
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0 and obj_start is not None:
                complete.append(raw[obj_start : i + 1])
                obj_start = None
    if not complete:
        return None
    elem = get_args(model.model_fields["actions"].annotation)[0]
    ta = TypeAdapter(elem)
    prefix: list[dict[str, object]] = []
    for obj in complete:
        try:
            decoded = json.loads(obj)
        except (TypeError, ValueError):
            break
        try:
            ta.validate_python(decoded)
        except (ValidationError, TypeError):
            break
        prefix.append(decoded)
    if not prefix:
        return None
    for summary in ("",):
        try:
            return model.model_validate({"actions": prefix, "summary": summary})
        except (ValidationError, TypeError):
            return None
    return None


def _schema_salvage_forum_batch(
    data: dict[str, object],
    summary: object,
    model: type[ForumActionBatch | SdxForumActionBatch],
) -> ForumActionBatch | SdxForumActionBatch | None:
    """ADR-SDX-039: skip-invalid salvage for CLASS (c) — complete, valid JSON
    that ``model_validate`` rejects on ONE schema-invalid action.

    The class (b) mid-string salvage (ADR-SDX-038) cannot reach this class:
    ``json.loads`` succeeds, so ``parse_forum_batch`` never enters a salvage
    branch — the whole batch dies on a single over-cap body or malformed
    action even though every OTHER action is complete and valid. The
    corruption semantics INVERT vs class (b): for mid-string breaks a valid
    object never follows a broken one (measured 0 deltas on 60 breaks, which
    justified stop-at-first), but for class (c) a genuinely valid action does
    follow the invalid one (measured: 21/140 extra recoveries skip-invalid
    vs stop-at-first; first-invalid index distribution {0: 115, 1: 18, 2: 4}).

    Mechanism: validate each action individually with the same TypeAdapter
    the prefix path uses, keep the valid ones, and re-``model_validate`` the
    rebuilt batch — batch constraints (tool-request-last, yield rules),
    caps, and extra="forbid" are re-checked, so Pydantic stays the final
    arbiter. The preserved summary is the model's OWN text when it passes
    the summary cap (never truncated, never fabricated; else dropped to
    ""). If nothing survives, or the rebuilt batch is itself invalid
    (e.g. dropping the tail invalidated a positional batch constraint),
    this returns None and the batch fails structurally as before.

    Feature-flagged (ADR-SDX-039): the flag is a SIBLING of
    ``AGORA_FORUM_PREFIX_SALVAGE`` so the two levers stay independently
    attributable in the round telemetry; OFF is byte-identical to the
    pre-039 parse path.
    """
    from pydantic import TypeAdapter, ValidationError

    actions = data.get("actions")
    if not isinstance(actions, list) or not actions:
        return None
    elem = get_args(model.model_fields["actions"].annotation)[0]
    ta = TypeAdapter(elem)
    kept: list[dict[str, object]] = []
    for a in actions:
        if not isinstance(a, dict):
            continue
        try:
            ta.validate_python(a)
        except (ValidationError, TypeError):
            continue  # skip the invalid action; a valid one may follow
        kept.append(a)
    if not kept:
        return None
    max_summary = model.model_fields["summary"].metadata[0].max_length
    if not isinstance(summary, str) or len(summary) > max_summary:
        summary = ""
    try:
        return model.model_validate({"actions": kept, "summary": summary})
    except (ValidationError, TypeError):
        return None


def _truncate_overcap_action_field(data: dict[str, object], loc: list[object], limit: int) -> bool:
    """Truncate the string at ``loc`` in-place to ``limit`` chars.

    ``loc`` comes from a Pydantic error, so it may contain the
    discriminated-union VARIANT NAME (e.g. ``publish_post``) as a part —
    that part is not a dict key in the data and is skipped (the node is
    unchanged). Returns False if the path cannot be resolved to a str.
    """
    parent: object = data
    for part in loc[:-1]:
        # SIM114 suppressed: the one-line merge form itself exceeds the
        # 110-char limit; the two branches are clearer separated.
        if isinstance(parent, list) and isinstance(part, int) and part < len(parent):  # noqa: SIM114
            parent = parent[part]
        elif isinstance(parent, dict) and part in parent:
            parent = parent[part]
        else:
            continue  # variant name — the node is already at the right level
    last = loc[-1]
    if isinstance(parent, list) and isinstance(last, int) and last < len(parent):
        if isinstance(parent[last], str):
            parent[last] = parent[last][:limit]
            return True
        return False
    if (
        isinstance(parent, dict)
        and isinstance(last, str)
        and last in parent
        and isinstance(parent[last], str)
    ):
        parent[last] = parent[last][:limit]
        return True
    return False


def _truncate_salvage_forum_batch(
    data: dict[str, object],
    summary: object,
    model: type[ForumActionBatch | SdxForumActionBatch],
) -> ForumActionBatch | SdxForumActionBatch | None:
    """Attempt-15 candidate (ADR-SDX-039, truncation salvage): salvage for
    the OVER-CAP floor — the ``overcap_empty_keptset`` class the skip-invalid
    salvage structurally cannot reach.

    The class: a COMPLETE, valid JSON batch whose ONLY schema defect is one
    or more string fields a few chars over their taught+enforced cap
    (measured r12+r13+r14: yield.reason 517–729 vs 500, publish_post.body
    8006–11688 vs 8000, declare_stance.rationale 1251–1922 vs 1200). When
    the over-cap action is the batch's ONLY action, the skip-invalid salvage
    drops it, empties the kept-set, and returns None — the whole batch dies
    on a ~40-char overshoot. The cap is already stated in the taught schema
    text, so this is model non-compliance, not a missing notice.

    Mechanism: fire ONLY on the PURE over-cap class (every Pydantic error is
    ``string_too_long``; any shape/type/short error present → structural
    rejection exactly as before). Truncate each over-cap field to its cap
    (lossy PRESERVATION of the model's own text — never fabricated, never
    reworded; the codebase already drops over-cap summaries to ``""``, so
    the trim-don't-invent rule has precedent). Re-run the FULL
    ``model_validate``
    on the result — caps, min_lengths, batch constraints, and
    extra="forbid" are re-checked, so Pydantic stays the final arbiter.
    (Truncation can only shorten a field: a ``string_too_short`` violation
    would already be present in ``errs`` and blocks the pass, so we can
    never truncate below a min_length.)

    Feature-flagged (``AGORA_FORUM_TRUNCATE_SALVAGE``): a THIRD sibling of
    the two salvage flags — disjoint reach (this one keeps the over-cap
    action itself; skip-invalid keeps its VALID followers), independently
    attributable in the round telemetry. OFF is byte-identical to the
    pre-change parse path.
    """
    from pydantic import ValidationError

    try:
        model.model_validate(data)
    except ValidationError as pe:
        errs = pe.errors()
    except (TypeError, Exception):
        return None
    else:
        return None  # already valid — nothing to salvage
    # PURE over-cap class only: any non-string_too_long error → the batch is
    # shape-invalid, not cap-overshoot — structural rejection as before.
    if not errs or any(e["type"] != "string_too_long" for e in errs):
        return None
    for e in errs:
        limit = e.get("ctx", {}).get("limit") or e.get("ctx", {}).get("max_length")
        if not isinstance(limit, int) or not _truncate_overcap_action_field(data, list(e["loc"]), limit):
            return None
    max_summary = model.model_fields["summary"].metadata[0].max_length
    if not isinstance(summary, str) or len(summary) > max_summary:
        summary = ""
    try:
        return model.model_validate({"actions": data["actions"], "summary": summary})
    except (ValidationError, TypeError):
        return None


def parse_forum_batch(
    raw: object,
    *,
    sdx: bool = False,
    prefix_salvage: bool = False,
    schema_salvage: bool = False,
    truncate_salvage: bool = False,
) -> tuple[ForumActionBatch | SdxForumActionBatch | None, str | None]:
    """SOC 6.1 structural parse for the forum batch — the forum twin of
    :func:`agora.core.policy.parse_batch` (research). The ENTIRE batch must
    parse before any action executes. A string input is JSON-decoded; on
    decode failure a best-effort salvage (the shared
    :func:`agora.core.actions.salvage_batch` engine with the FORUM model as
    arbiter) is attempted once — a salvaged batch is accepted only if it is
    fully schema-valid (the Pydantic model is the final arbiter; the repair
    never fabricates content). A dict input validates directly.

    ``sdx`` selects the SDX union (spec §10.3: flag off = NO SDX actions in
    the schema — a stance batch parsed as flag-off is a structural
    rejection).

    ``prefix_salvage`` (ADR-SDX-038, feature-flagged): after the trailing-
    closer pass, the prefix-object salvage for MID-STRING breaks (class b).
    Default ``False`` → with it off the parse path is byte-identical to
    pre-038.

    ``schema_salvage`` (ADR-SDX-039, feature-flagged): when a COMPLETE
    batch (class c) fails ``model_validate`` on a schema-invalid action,
    skip the invalid actions and re-validate the rest (the batch model is
    the final arbiter). Default ``False`` → byte-identical to pre-039.

    ``truncate_salvage`` (ADR-SDX-039 attempt-15 candidate, feature-flagged):
    the THIRD sibling — when a COMPLETE batch fails ``model_validate`` and
    EVERY error is ``string_too_long`` (the pure over-cap floor the
    skip-invalid salvage cannot reach, e.g. a single-action batch a few
    chars over cap), truncate the over-cap fields to their caps and
    re-validate. The three salvage flags are independent siblings (separate
    failure classes, separate round attribution); each defaults ``False`` →
    byte-identical to the pre-039 parse path."""
    import json

    from pydantic import ValidationError

    model = _forum_batch_model(sdx)
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except (TypeError, ValueError):
            salvaged = salvage_batch(
                raw, model, allow_trailing_closers=True
            )  # ADR-SDX-024: rescue the complete-batch + stray-closer class
            if isinstance(salvaged, model):
                return salvaged, None
            if prefix_salvage and isinstance(raw, str):
                prefix = _prefix_salvage_forum_batch(raw, model)
                if prefix is not None:
                    return prefix, None
            return None, "structural_rejection"
    try:
        return model.model_validate(raw), None
    except (ValidationError, TypeError):
        if schema_salvage and isinstance(raw, dict):
            salvaged = _schema_salvage_forum_batch(raw, raw.get("summary", ""), model)
            if salvaged is not None:
                return salvaged, None
        if truncate_salvage and isinstance(raw, dict):
            salvaged = _truncate_salvage_forum_batch(raw, raw.get("summary", ""), model)
            if salvaged is not None:
                return salvaged, None
        return None, "structural_rejection"


#: The full forum action-batch JSON schema as text — computed once at import.
_FORUM_BATCH_JSON_SCHEMA = json.dumps(ForumActionBatch.model_json_schema())
_SDX_FORUM_BATCH_JSON_SCHEMA = json.dumps(SdxForumActionBatch.model_json_schema())


def forum_action_schema_text(sdx: bool = False) -> str:
    """The forum action-batch grammar (SOC 6.1/6.2) — the SINGLE source the
    forum dispatch (and the SOC-T41 forum capability suite) teaches the
    model. Same §21.5 lockstep rule as the research grammar: the probe and
    production must carry identical text, or the probe measures a request
    the model is never actually served. ``sdx`` selects the SDX v4 grammar
    (spec §10.3: flag off = NO SDX actions in the schema)."""
    types = ", ".join(
        FORUM_ACTION_TYPES + SDX_FORUM_ACTION_TYPES + SDX_MODERATION_FORUM_ACTION_TYPES
        if sdx
        else FORUM_ACTION_TYPES
    )
    schema_json = _SDX_FORUM_BATCH_JSON_SCHEMA if sdx else _FORUM_BATCH_JSON_SCHEMA
    reads = "list_topics | read_thread | search_forum | read_proposal | read_ballot | read_publication"
    stance_rules = (
        " 'declare_stance' target_kind is proposal_version | thread | hypothesis_post; "
        "'position' is support | oppose | uncertain | needs_more_evidence; 'confidence' "
        "is a number 0.0-1.0; rationale <=1200 chars; 'role_context' is organic (default) "
        "or dissent (dissenter role only). One stance per target: to CHANGE it use "
        "'revise_stance', which requires 'change_basis' = new_evidence | new_argument | "
        "error_correction | reconsidered (new_evidence needs evidence_refs; new_argument "
        "needs argument_refs; error_correction needs correction_note). "
        "When reacting to another agent's proposal or claim, your FIRST action is "
        "'declare_stance' (support / oppose / uncertain / needs_more_evidence); "
        "'publish_post' is for new material no existing proposal covers. "
        "Choose the position that reflects YOUR OWN assessment of the evidence in "
        "the thread — not a reaction to the post or proposal author. 'support' is "
        "not a default: oppose or needs_more_evidence are correct whenever the "
        "evidence leaves you uncertain about the claim, and do not soften a real "
        "objection to 'uncertain' to avoid disagreement. "
        if sdx
        else ""
    )
    moderation_rules = (
        " Moderation actions: 'flag_content' target_id is a visible post + norm_key + "
        "optional note (a flag is a SIGNAL — several flags may or may not open a case). "
        "'open_moderation_case' is STWARD-ONLY (target_id = the post, norm_key, note). "
        "'steward_label' STWARD-ONLY (target_id, norm_key, optional label_text). "
        "'steward_collapse' STWARD-ONLY and REQUIRES an open case with a violated finding "
        "(target_id + case_id + optional reason). 'steward_link_duplicate' STWARD-ONLY "
        "(target_id = the duplicate, canonical_id = the original, both visible). "
        "'appeal_moderation' is for the AUTHOR of a sanctioned post (case_id + rationale "
        "10-600 chars, once per case). 'submit_moderation_finding' is for the ASSIGNED "
        "reviewer during a moderation_review activation (norm_key + violated bool + "
        "severity low|medium|high + rationale + cited_spans that must appear verbatim in "
        "the target post). A 'norm_key' MUST be one of the catalog keys shown in the "
        "schema pattern — anything else (e.g. 'true'/'false') is rejected. "
        if sdx
        else ""
    )
    caps_rules = (
        " HARD LENGTH CAPS — a string over its cap is REJECTED, so keep every value "
        "under its cap (if an idea needs more room, split it across several "
        "posts/stances or trim it, never exceed the limit): 'publish_post' 'body' "
        "<=8000 chars; 'yield' 'reason' <=500; 'revise_proposal' 'rationale' <=2000; "
        "'cast_ballot' 'rationale' 10-2000; 'write_note' 'content' <=4000."
        + (
            " 'declare_stance' / 'revise_stance' 'rationale' <=1200; "
            "'flag_content' / 'open_moderation_case' / 'steward_link_duplicate' "
            "'note' <=600; 'appeal_moderation' 'rationale' 10-600."
            if sdx
            else ""
        )
    )
    return (
        "Emit exactly ONE JSON object per turn: a forum action batch matching "
        "this JSON schema, and nothing else (no prose, no markdown fences).\n"
        f"SCHEMA: {schema_json}\n"
        f"Rules: 1 to 4 actions; each action's 'type' MUST be exactly one of: {types}; "
        "keep 'summary' under 600 chars."
        f"{caps_rules} "
        "Tools (web_search, fetch_url, ...) are NOT action types: invoke one with a single "
        "tool_request action, at most one per batch, and it must be the LAST action. "
        "A 'forum_read' is a typed internal read: set its 'read' to one of "
        f"{reads} and fill ONLY that read's fields (e.g. "
        '{"read": "list_topics", "limit": 10}); read actions must come LAST in the batch. '
        "'publish_post' requires EXACTLY one of 'thread_id' (replying inside an existing "
        "thread) or 'new_thread_title' (opening a new thread): DEFAULT to new_thread_title "
        "with a short title unless you are explicitly replying in a visible thread — never "
        "omit both. Its 'kind' is comment | question | evidence_request; 'intent' is "
        "optional; at most "
        "3 mentions; at most 6 tags (each <=32 chars); citations use the visible "
        "passage_id UUIDs (never invent one). "
        "'set_reaction' reaction is useful | interesting | needs_investigation with an "
        "'enabled' bool. 'set_subscription' target_type is room | thread | agent. "
        "'create_proposal' is the ONLY way to create a proposal; starting a topic is "
        "publish_post with new_thread_title. 'revise_proposal' sends a COMPLETE "
        "replacement proposal payload. 'cast_ballot' choice is approve | reject | "
        "abstain; rationale 10-2000 chars; expected_vote_revision is 0 if you have not "
        "voted on this ballot before. 'write_note' content <=4000 with scope room | "
        f"thread (thread scope requires thread_id). {stance_rules}{moderation_rules}"
        "'yield' ends your turn; it may not "
        "coexist with tool_request. "
        "The response MUST be a single valid JSON object: escape every double quote "
        'inside string values (use \\") and never emit raw control characters.'
    )
