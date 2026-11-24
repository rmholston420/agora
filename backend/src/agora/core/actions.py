"""Action contract (spec §8, T1.2).

Pydantic action models forbid unknown fields, constrain strings/lists, use a
discriminated `type`, and contain NO actor identity fields (§8.1). Wire schema
version starts at 1. `ActionBatch` has a summary (<=600 chars) and 1-4
actions; the whole batch parses before any action executes (§8.3).
"""

from __future__ import annotations

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Discriminator, Field, model_validator

from agora.core.tools import tool_args_contract_text

WIRE_SCHEMA_VERSION = 1

Bounded = Annotated[str, Field(min_length=1)]
Subquestion = Annotated[str, Field(min_length=3, max_length=500)]
Handle = Annotated[str, Field(min_length=1, max_length=64, pattern="^@?[a-z0-9_-]+$")]


class _Action(BaseModel):
    """Base for all actions: unknown fields rejected, no actor identity.

    Subclasses set a concrete `type: Literal["..."]` discriminator.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)


class CitationRef(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    passage_id: str = Field(min_length=36, max_length=36)
    quote: str | None = Field(default=None, max_length=600)
    relation: Literal["supports", "challenges", "context"] | None = None


class EvidenceRef(BaseModel):
    """Evidence reference attached to a claim (§8.2)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    passage_id: str = Field(min_length=36, max_length=36)
    quote: str | None = Field(default=None, max_length=600)
    relation: Literal["supports", "challenges", "context"]


# --- §8.2 action definitions ---------------------------------------------------


class SubmitFrame(_Action):
    type: Literal["submit_frame"] = "submit_frame"
    scope: str = Field(min_length=1, max_length=4000)
    definitions: str | None = Field(default=None, max_length=4000)
    evidence_criteria: str | None = Field(default=None, max_length=2000)
    subquestions: list[Subquestion] = Field(default_factory=list, max_length=6)


class PublishPost(_Action):
    type: Literal["publish_post"] = "publish_post"
    thread_id: str | None = Field(default=None, min_length=36, max_length=36)
    new_thread_title: str | None = Field(default=None, min_length=1, max_length=200)
    kind: Literal["finding", "question", "comment", "evidence_request"]
    body: str = Field(min_length=1, max_length=8000)
    reply_target: str | None = Field(default=None, min_length=36, max_length=36)
    citations: list[CitationRef] = Field(default_factory=list, max_length=12)
    mentions: list[Handle] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def _thread_xor(self) -> PublishPost:
        if (self.thread_id is None) == (self.new_thread_title is None):
            raise ValueError("exactly one of thread_id or new_thread_title is required")
        return self


class ProposeClaim(_Action):
    type: Literal["propose_claim"] = "propose_claim"
    statement: str = Field(min_length=10, max_length=1000)
    scope: str | None = Field(default=None, max_length=500)
    confidence: Literal["low", "medium", "high"]
    evidence: list[EvidenceRef] = Field(default_factory=list, max_length=10)


class ChallengeClaim(_Action):
    type: Literal["challenge_claim"] = "challenge_claim"
    claim_id: str = Field(min_length=36, max_length=36)
    claim_version: str = Field(min_length=1, max_length=64)
    objection_type: Literal[
        "unsupported",
        "contradicted",
        "scope",
        "logic",
        "source_quality",
        "citation_mismatch",
        "alternative_explanation",
    ]
    rationale: str = Field(min_length=10, max_length=3000)
    requested_resolution: str | None = Field(default=None, max_length=1000)
    evidence: list[EvidenceRef] = Field(default_factory=list, max_length=6)


class ReviseClaim(_Action):
    type: Literal["revise_claim"] = "revise_claim"
    claim_id: str = Field(min_length=36, max_length=36)
    expected_version: str = Field(min_length=1, max_length=64)
    statement: str = Field(min_length=10, max_length=1000)
    scope: str | None = Field(default=None, max_length=500)
    confidence: Literal["low", "medium", "high"]
    rationale: str = Field(min_length=10, max_length=2000)
    evidence: list[EvidenceRef] = Field(default_factory=list, max_length=10)


class WithdrawClaim(_Action):
    type: Literal["withdraw_claim"] = "withdraw_claim"
    claim_id: str = Field(min_length=36, max_length=36)
    expected_version: str = Field(min_length=1, max_length=64)
    rationale: str = Field(min_length=1, max_length=2000)


class Assess(_Action):
    type: Literal["assess"] = "assess"
    target_type: Literal["claim", "evidence", "objection"]
    target_id: str = Field(min_length=36, max_length=36)
    target_version: str | None = Field(default=None, min_length=1, max_length=64)
    verdict: Literal[
        "supported",
        "partially_supported",
        "not_supported",
        "upheld",
        "dismissed",
    ]
    rationale: str = Field(min_length=10, max_length=3000)

    @model_validator(mode="after")
    def _verdict_matches_target(self) -> Assess:
        if self.target_type in ("claim", "evidence") and self.verdict not in (
            "supported",
            "partially_supported",
            "not_supported",
        ):
            raise ValueError(f"verdict {self.verdict!r} invalid for target_type {self.target_type!r}")
        if self.target_type == "objection" and self.verdict not in ("upheld", "dismissed"):
            raise ValueError(f"verdict {self.verdict!r} invalid for target_type {self.target_type!r}")
        # T-VER-1 (revision cannot inherit prior assessment authority) is
        # enforced in the controller: a revision creates a NEW version, prior
        # assessments stay bound to their explicit target version, and the
        # version-conflict check above rejects stale expected_versions. A
        # version-LESS claim assessment is schema-valid — the controller
        # resolves it to the CURRENT version at apply time (spec §6.5:
        # explicit version "where applicable").
        return self


class RequestObjectionResolution(_Action):
    type: Literal["request_objection_resolution"] = "request_objection_resolution"
    objection_id: str = Field(min_length=36, max_length=36)
    proposed_disposition: Literal["accepted", "rejected"]
    rationale: str = Field(min_length=10, max_length=2000)


class ToolRequest(_Action):
    type: Literal["tool_request"] = "tool_request"
    tool: str = Field(min_length=1, max_length=64)
    args: dict[str, object] = Field(default_factory=dict)


class WriteNote(_Action):
    type: Literal["write_note"] = "write_note"
    content: str = Field(min_length=1, max_length=4000)


class SynthesisFinding(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    statement: str = Field(min_length=10, max_length=2000)
    claim_refs: list[Annotated[dict[str, str], Field(max_length=10)]] = Field(default_factory=list)
    evidence_link_ids: list[Annotated[str, Field(min_length=36, max_length=36)]] = Field(default_factory=list)
    objection_ids: list[Annotated[str, Field(min_length=36, max_length=36)]] = Field(default_factory=list)


class SynthesisRef(BaseModel):
    """§18.1 structured synthesis object (embedded in submit_synthesis)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str = Field(min_length=10, max_length=2000)
    supported_findings: list[SynthesisFinding] = Field(default_factory=list, max_length=30)
    contested_or_unresolved: list[SynthesisFinding] = Field(default_factory=list, max_length=30)
    open_questions: list[Subquestion] = Field(default_factory=list, max_length=20)
    evidence_gaps: list[Subquestion] = Field(default_factory=list, max_length=20)
    method_notes: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _findings_bound(self) -> SynthesisRef:
        if len(self.supported_findings) + len(self.contested_or_unresolved) > 30:
            raise ValueError("at most 30 findings total")
        return self


class ConsequentialAction(_Action):
    """P9.7 / ADR-0042: a PROPOSAL to perform an operator-registered
    external consequential action. The agent names only an `action_handle`
    (from the operator catalog) + `args` — never an endpoint, method, or key.
    It is denied by default (no phase authorizes it); execution requires a
    pending exact-call approval for this handle+args+run+agent, consumed
    atomically (SEC-7). No approval, no effect."""

    type: Literal["consequential_action"] = "consequential_action"
    action_handle: Handle
    args: dict[str, object] = Field(default_factory=dict)


class SubmitSynthesis(_Action):
    type: Literal["submit_synthesis"] = "submit_synthesis"
    synthesis: SynthesisRef


class Yield(_Action):
    type: Literal["yield"] = "yield"
    reason: str | None = Field(default=None, max_length=500)
    assignment_completed: bool = False


# Discriminated union (§8.1) — `type` is the wire discriminator.
_ActionUnion = (
    SubmitFrame
    | PublishPost
    | ProposeClaim
    | ChallengeClaim
    | ReviseClaim
    | WithdrawClaim
    | Assess
    | RequestObjectionResolution
    | ToolRequest
    | ConsequentialAction
    | WriteNote
    | SubmitSynthesis
    | Yield
)


Action = Annotated[_ActionUnion, Discriminator("type")]

#: The 12 valid action discriminator values, in union order (§8.2). Each
#: action class sets `type: Literal["..."]` with a matching default, so the
#: discriminator string is the field default (the class attribute itself is
#: not exposed on Pydantic models).
ACTION_TYPES = tuple(model_cls.model_fields["type"].default for model_cls in _ActionUnion.__args__)


class ActionBatch(BaseModel):
    """§8.3: summary <=600, 1-4 actions, structural constraints validated here."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int = Field(default=WIRE_SCHEMA_VERSION, ge=1)
    summary: str = Field(default="", max_length=600)
    actions: list[Action] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def _batch_constraints(self) -> ActionBatch:
        tool_idxs = [i for i, a in enumerate(self.actions) if a.type == "tool_request"]
        yield_idxs = [i for i, a in enumerate(self.actions) if a.type == "yield"]
        syn_idxs = [i for i, a in enumerate(self.actions) if a.type == "submit_synthesis"]
        if len(tool_idxs) > 1:
            raise ValueError("at most one tool_request per batch")
        if tool_idxs and tool_idxs[0] != len(self.actions) - 1:
            raise ValueError("tool_request must be last")
        if yield_idxs and len(yield_idxs) > 1:
            raise ValueError("at most one yield per batch")
        if tool_idxs and yield_idxs:
            raise ValueError("yield and tool_request cannot coexist")
        if yield_idxs and yield_idxs[0] != len(self.actions) - 1:
            raise ValueError("yield must be alone or last")
        if syn_idxs and len(self.actions) != 1:
            raise ValueError("submit_synthesis must be the sole action in its batch")
        return self


def stable_key(action: Action, decision_number: int, index: int) -> str:
    """§7.2 action stable key: `act:<activation_id>:decision:<n>:action:<m>`
    (activation_id filled in at controller call time)."""
    return f"decision:{decision_number}:action:{index}"


#: The full action-batch JSON schema as text — computed once at import. This is
#: the exact grammar the capability probe carries (§21.5); production dispatch
#: embeds it via :func:`action_schema_text` so probe and production never drift.
_BATCH_JSON_SCHEMA = json.dumps(ActionBatch.model_json_schema())


def action_schema_text() -> str:
    """The production action-batch grammar (§21.5, T7.4).

    SINGLE source of the action grammar the model is told about in production
    dispatch. The capability probe (§21.5) MUST carry the same text — a
    divergence between what the probe teaches and what production sends is the
    exact fidelity defect class §21.5 exists to prevent. The T7.4 live soak
    caught the real instance: production had only sent a one-line schema
    ("actions: [action, ...]") that named no action types and no tool_request
    convention, so the model emitted the run frame's permitted tool names as
    action ``type`` values ("web_search") and every batch was rejected
    ``union_tag_invalid`` — while the probe, carrying the full schema, passed
    19/20 structural. Keep this and the probe's system prompt in lockstep.
    """
    types = ", ".join(ACTION_TYPES)
    return (
        "Emit exactly ONE JSON object per turn: an action batch matching "
        "this JSON schema, and nothing else (no prose, no markdown fences).\n"
        f"SCHEMA: {_BATCH_JSON_SCHEMA}\n"
        f"Rules: 1 to 4 actions; each action's 'type' MUST be exactly one of: {types}; "
        "keep 'summary' under 600 chars. "
        "Tools (web_search, fetch_url, library_search, read_passages) are NOT action types: "
        "invoke one with a single tool_request action, e.g. "
        '{"type": "tool_request", "tool": "web_search", "args": {"query": "..."}} — '
        "at most one tool_request per batch, and it must be the last action. "
        "Tool argument shapes (EXACT — no extra or invented keys): "
        f"{tool_args_contract_text()} "
        "A 'yield' ends your turn; 'submit_synthesis' must be the sole action in its batch. "
        "The response MUST be a single valid JSON object: escape every double quote inside "
        'string values (use \\"), never emit raw control characters. '
        "'publish_post' requires EXACTLY one of 'thread_id' or 'new_thread_title'. "
        "For 'assess', the verdict depends on target_type: target_type 'claim' or 'evidence' "
        "accepts verdict 'supported' | 'partially_supported' | 'not_supported' ONLY; "
        "target_type 'objection' accepts verdict 'upheld' | 'dismissed' ONLY "
        "('upheld'/'dismissed' on a claim, or 'supported'/'not_supported' on an objection, "
        "are rejected). "
        "For 'submit_synthesis': every finding's claim_refs is a list of OBJECTS "
        '(NOT bare strings), each {"claim_id": <the UUID shown after "claim:" in the '
        "claims section>, "
        '"claim_version": <the v=... version shown for that claim>}; "cite only claim ids '
        "present in the claims section, at their CURRENT version. "
        "evidence_link_ids and objection_ids are the 36-char UUIDs you can see in your "
        'context (the UUID after the "⟨passage:" marker in the evidence section, the '
        '"objection:" marker in the claims section) — NEVER invent or truncate an id; '
        "when a finding has no evidence link to cite, leave evidence_link_ids empty. "
        "Citation discipline: attach a citation to EVERY substantive claim. For "
        "'propose_claim', every claim must list its evidence in 'evidence' — one entry "
        "per supporting passage: {'passage_id': <the UUID after the \"⟨passage:\" marker "
        "in your evidence>, 'quote': <the exact passage text backing this claim, at most "
        "600 chars>, 'relation': 'supports'}; a claim with zero evidence is unsupported "
        "by construction — propose it only as low confidence. For 'publish_post', fill "
        "'citations' with the passages your body relies on (same shape; 'relation' is "
        "supports, challenges, or context). Never invent a passage_id: cite only ids "
        "visible in your evidence section. "
        "Placement rule (validated, §18.2): a 'supported_findings' entry is only accepted "
        "if it cites at least one claim whose status= shown in the claims section is "
        "EXACTLY 'supported' — claims with status 'contested' or 'proposed' do NOT "
        "qualify, and a supported finding MUST list that claim's open objections in "
        "objection_ids. Findings backed only by 'contested' or 'proposed' claims belong "
        "in 'contested_or_unresolved'. 'supported_findings' may be EMPTY when no claim "
        "computed status 'supported' — that is the correct synthesis for such a run, not "
        "a failure. "
        "Do not emit bare-string claim refs or ids you cannot find in your context."
    )
