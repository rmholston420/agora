"""Action contract (spec §8, T1.2).

Pydantic action models forbid unknown fields, constrain strings/lists, use a
discriminated `type`, and contain NO actor identity fields (§8.1). Wire schema
version starts at 1. `ActionBatch` has a summary (<=600 chars) and 1-4
actions; the whole batch parses before any action executes (§8.3).
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Discriminator, Field, model_validator

from agora.core.experiments import experiment_guidance_text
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

    @model_validator(mode="after")
    def _finding_requires_citation(self) -> PublishPost:
        # Evidence-backed findings (2026-12-21): a finding post with no
        # citation is a bare assertion — synthesis can never ground it
        # (§13.1/§18.2), so reject it at the schema layer where the repair
        # loop tells the model exactly what to fix. Other kinds stay free.
        if self.kind == "finding" and not self.citations:
            raise ValueError("kind='finding' requires at least one citation")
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
        "experiment_required",  # ADR-0090: claim only; evidence cannot settle it
    ]
    rationale: str = Field(min_length=10, max_length=3000)

    @model_validator(mode="after")
    def _verdict_matches_target(self) -> Assess:
        if self.target_type in ("claim", "evidence") and self.verdict not in (
            "supported",
            "partially_supported",
            "not_supported",
            "experiment_required",
        ):
            raise ValueError(f"verdict {self.verdict!r} invalid for target_type {self.target_type!r}")
        if self.verdict == "experiment_required" and self.target_type != "claim":
            raise ValueError("experiment_required is valid only for claims (ADR-0090)")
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


class ExperimentArmArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=64)
    params: dict[str, Any] = Field(default_factory=dict)


class ProposeExperiment(_Action):
    """ADR-0090: propose a pre-registered experiment against a claim.

    Persistence only at apply time (state=proposed + feasibility
    denials); approval + freeze happen via the experiments service
    (operator), execution is the GO-gated phase 3 backend.
    """

    type: Literal["propose_experiment"] = "propose_experiment"
    claim_id: str = Field(min_length=36, max_length=36)
    kind: Literal["code", "simulation", "analysis"]
    hypothesis: str = Field(min_length=10, max_length=2000)
    prediction: str = Field(min_length=10, max_length=2000)
    null: str = Field(min_length=10, max_length=2000)
    arms: list[ExperimentArmArgs] = Field(min_length=1, max_length=8)
    metrics: list[str] = Field(min_length=1, max_length=16)
    threshold: float = Field(ge=0.0)
    seeds: list[int] = Field(min_length=1)
    budget_tokens: int = Field(ge=1)
    max_wall_seconds: int = Field(ge=1)
    egress_allowlist: list[str] = Field(default_factory=list, max_length=32)
    gpu_exclusive: bool = False
    sandbox_only: bool = True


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
    | ProposeExperiment
    | Yield
)


Action = Annotated[_ActionUnion, Discriminator("type")]

#: The 14 valid action discriminator values, in union order (§8.2). Each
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
        "HARD LENGTH CAPS — a string over its cap is REJECTED, so keep every value under "
        "its cap (if an idea needs more room, split it across several posts/actions or "
        "trim it, never exceed the limit): 'publish_post' 'body' <=8000 chars; 'yield' "
        "'reason' <=500; 'propose_claim' 'evidence' quotes <=600 each; 'subquestions' "
        "each <=500. "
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
        "A 'publish_post' with kind 'finding' REQUIRES at least one entry in 'citations' — "
        "a citation-less finding is REJECTED by the schema (bare assertions are not findings). "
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
        "Do not emit bare-string claim refs or ids you cannot find in your context. "
        f"{experiment_guidance_text()}"
    )


def _salvage_unescaped_quotes(text: str) -> str | None:
    """String-aware repair of UNESCAPED quotes inside JSON string values.

    The 27B's dominant corruption class (observed live, §23.1 + the 2026-11-24
    smoke run): it emits a structurally-JSON object but leaves literal ``"``
    characters INSIDE string values (quoted phrases in method notes /
    rationales), so ``json.loads`` dies at the first such quote. A naive
    "escape every quote" is wrong — it would destroy every real string
    terminator. This scanner walks the document tracking in-string state
    (backslash escapes respected) and, at each quote that appears to END a
    string, looks ahead to the next non-whitespace character:

    - a structural delimiter (``:``, ``]``, ``}``, ``,``, or an opening ``"``/``{``/
      ``[`` i.e. a new key/value) => a GENUINE terminator; exit the string;
    - anything else (a letter/digit) => the string was never really closed —
      this is an unescaped content quote; escape it and stay in the string.

    Returns the repaired text, or ``None`` when nothing needed repair (the
    caller should then fall through to the unmodified parse result) or when
    the document ends inside an unterminated string (truncation — not
    repairable without fabricating content).
    """
    out: list[str] = []
    in_string = False
    escaped = False
    repaired = False
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if not in_string:
            out.append(ch)
            if ch == '"':
                in_string = True
            i += 1
            continue
        # in_string:
        if escaped:
            out.append(ch)
            escaped = False
            i += 1
            continue
        if ch == "\\":
            out.append(ch)
            escaped = True
            i += 1
            continue
        if ch == '"':
            # Candidate terminator: is the next non-whitespace char structural?
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and (text[j] in ":]},{" or text[j] == '"'):
                # genuine string terminator
                out.append(ch)
                in_string = False
            else:
                # unescaped content quote — escape it (the 27B corruption)
                out.append('\\"')
                repaired = True
            i += 1
            continue
        if ch in "\r\n\t":
            # raw control character inside a string — also a 27B habit;
            # encode it so json.loads accepts it
            out.append({"\n": "\\n", "\t": "\\t", "\r": "\\r"}[ch])
            repaired = True
            i += 1
            continue
        out.append(ch)
        i += 1
    if in_string:
        # document ends inside an unterminated string: truncation, not
        # repairable without inventing content — leave it to the repair loop
        return None
    return "".join(out) if repaired else None


def _tail_closer_run(text: str) -> tuple[int, int] | None:
    """Locate the TAIL closer run: after the final string terminator (or EOF),
    the rest of the document should be nothing but closers (``}``/``]``) and
    whitespace. Returns ``(content_end, first_tail_index)`` — where a clean
    repair boundary is — or None when the tail contains anything else (a
    key, a value, an unterminated string), meaning the break is
    mid-document, not a tail fumble."""
    in_string = False
    escaped = False
    last_string_end = -1
    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
                last_string_end = i + 1
            continue
        if ch == '"':
            in_string = True
            continue
    if in_string:
        return None  # ends inside a string: true truncation
    # find the first closer at/after the last content boundary
    start = last_string_end if last_string_end >= 0 else len(text)
    i = start
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    if i >= len(text):
        return (start, start)  # nothing after the last string: pure append
    if not (i < len(text) and text[i] in "}]"):
        return None  # a non-closer follows the last string: not a tail run
    # from `i` on, only closers + whitespace may appear
    j = i
    while j < len(text):
        if text[j] not in " \t\r\n}]":
            return None
        j += 1
    return (start, i)


def _balance_brackets(text: str) -> str | None:
    """String-aware repair of the TAIL closer run (the 27B's dominant
    corruption class: 69/135 live ``invalid_output`` payloads, 2026-11-24).

    The model completes every string and value, then fumbles the FINAL run of
    closers: transposing them (``"]}}]}`` emitted as ``"}}"``-shaped runs),
    mistyping a list-close (``}`` for ``]``), and/or OMITTING a closer. The
    fumbled run is a PERMUTATION (sometimes truncated) of the true closer
    sequence, so it is repaired as a sequence, not character-by-character:

    1. locate the tail run (after the last string terminator, only closers
       and whitespace may follow — otherwise the break is mid-document and
       the repair refuses);
    2. count the emitted closers per bracket type; the tail is repairable
       iff each type count is ≤ the number of still-open containers of that
       type (extras = real breaks);
    3. re-emit the closers in the CORRECT order (innermost open container
       first) for exactly the counts the document requires.

    It refuses an unterminated final string (true truncation). Acceptance is
    NOT this function alone: the caller validates the candidate through the
    FULL ActionBatch schema, which is the final arbiter (a "repaired"
    document that is not a valid batch is dropped).
    """
    tail = _tail_closer_run(text)
    if tail is None:
        return None
    content_end, first_tail = tail
    # stack state at the clean boundary (string-aware walk of the content)
    stack: list[str] = []
    in_string = False
    escaped = False
    for ch in text[:content_end]:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
            continue
        if ch in "{[":
            stack.append(ch)
            continue
        if ch in "}]":
            if not stack:
                return None
            open_br = stack.pop()
            if (open_br == "{" and ch == "}") or (open_br == "[" and ch == "]"):
                continue
            # a wrong-typed closer BEFORE the tail run: a mid-document break,
            # not a tail fumble — re-emitting only the tail would leave this
            # wrong bracket in place, so refuse.
            return None
    tail_closers = [ch for ch in text[first_tail:] if ch in "}]"]
    need = {"}": 0, "]": 0}
    for open_br in stack:
        need["}" if open_br == "{" else "]"] += 1
    emitted = {"}": tail_closers.count("}"), "]": tail_closers.count("]")}
    if emitted["}"] > need["}"] or emitted["]"] > need["]"]:
        return None  # extra closers: real break, not a fumble
    if emitted["}"] + emitted["]"] == 0 and not stack:
        return None  # nothing to repair
    fixed = list(text[:first_tail].rstrip())
    # emit closers innermost-open first, for the true remaining structure
    for open_br in reversed(stack):
        fixed.append("}" if open_br == "{" else "]")
    return "".join(fixed)


def _salvage_trailing_closers(text: str) -> str | None:
    """String-aware repair of a TRAILING stray-closer run (ADR-SDX-024).

    The 27B's second-dominant forum corruption (15/17 genuine attempt-5
    corruptions): it emits a COMPLETE, valid batch and then one (or a run of)
    EXTRA closers — ``..."}]}`` + ``}``. ``json.loads`` dies with ``Extra
    data``; ``_balance_brackets`` refuses the extra-closer direction (an extra
    closer counts as a real break). Parse the FIRST complete JSON value with
    ``raw_decode``; if the only trailing data is a pure run of bracket closers
    (no other tokens), the batch the model intended is that first value —
    return it. This never swallows a genuine second document (the trailing
    run would then contain ``{``/``"``/other and the repair refuses).
    Acceptance is NOT this function alone: the caller validates the candidate
    through the FULL model, which is the final arbiter (a first value that is
    not a valid batch is discarded).
    """
    import json

    try:
        _, end = json.JSONDecoder().raw_decode(text)
    except (TypeError, ValueError):
        return None
    if end >= len(text):
        return None  # no trailing data — not this corruption
    tail = text[end:]
    if not tail.strip():
        return None  # whitespace only, not a closer run
    if set(tail.strip()) <= set("{}[]"):
        return text[:end]
    return None  # real trailing content — refuse


def salvage_batch(
    raw: object,
    model: type,
    *,
    allow_trailing_closers: bool = False,
) -> object | None:
    """Model-parameterized salvage driver (SOC-4).

    The single salvage engine for BOTH the research (schema v1) and forum
    (schema v2) action batches: it runs the conservative repairs (markdown
    fences, whitespace, then the unescaped-quote scanner and tail bracket
    balance) and validates each candidate with the FULL ``model`` — a
    salvage is accepted ONLY if it is schema-valid (the Pydantic model is the
    final arbiter; a "repaired" document that fails the schema is discarded).
    Returns ``None`` when no repair applies or none produces a valid batch —
    the caller keeps the normal structural-rejection path (the T8.2 repair
    loop still gets its feedback).

    T-ACT-1 is preserved: salvage only RESCUES a batch the model intended;
    it never relaxes any constraint, and an unrepairable document still
    rejects. See ADR-0052 (27B JSON-corruption salvage).

    ``allow_trailing_closers`` (ADR-SDX-024, FORUM path only): when True,
    also attempt to rescue the "complete batch + stray trailing closer run"
    corruption by parsing the FIRST complete JSON value and dropping a
    pure-closer tail. It is OFF by default because the research contract
    (test_salvage_refuses_mid_document_extra_close) explicitly forbids
    guessing on that shape there; the forum path opts in on the strength of
    empirical evidence (16/17 genuine attempt-5 forum corruptions are exactly
    this shape, and a forum model emits exactly one batch).
    """
    if not isinstance(raw, str) or not raw:
        return None
    import json

    from pydantic import BaseModel, ValidationError

    if not (isinstance(model, type) and issubclass(model, BaseModel)):
        raise TypeError("model must be a Pydantic BaseModel subclass")

    text = raw.strip()
    if text.startswith("```"):
        # strip a single markdown fence pair (the model occasionally wraps)
        text = text.strip("`")
        if text.lstrip().lower().startswith("json"):
            text = text.lstrip()[4:]
        text = text.strip()
    candidates: list[str] = []
    try:
        json.loads(text)
        return None  # already parses — any failure is Pydantic-level; no salvage
    except (TypeError, ValueError):
        pass
    candidates.append(text)
    repaired = _salvage_unescaped_quotes(text)
    if repaired is not None:
        candidates.append(repaired)
    balanced = _balance_brackets(text)
    if balanced is not None:
        candidates.append(balanced)
    if allow_trailing_closers:
        # trailing stray-closer run (ADR-SDX-024, forum path): a complete
        # valid batch plus extra closers — parse the first complete value and
        # drop the tail run (never a genuine second document, see the helper).
        trailing = _salvage_trailing_closers(text)
        if trailing is not None:
            candidates.append(trailing)
        if repaired is not None:
            combined_trailing = _salvage_trailing_closers(repaired)
            if combined_trailing is not None:
                candidates.append(combined_trailing)
    # combined: escape unescaped quotes, then balance the tail brackets
    if repaired is not None:
        combined = _balance_brackets(repaired)
        if combined is not None:
            candidates.append(combined)

    for candidate in candidates:
        try:
            obj = json.loads(candidate)
        except (TypeError, ValueError):
            continue
        try:
            return model.model_validate(obj)
        except ValidationError:
            continue
    return None


def salvage_action_batch(raw: object) -> ActionBatch | None:
    """Best-effort salvage of a corrupted RESEARCH action-batch document
    (schema v1). Thin alias over :func:`salvage_batch` with
    :class:`ActionBatch` as the arbiter — behavior is byte-identical to the
    pre-SOC-4 implementation (the T-ACT-1 salvage tests pin it)."""
    result = salvage_batch(raw, ActionBatch)
    return result if isinstance(result, ActionBatch) else None
