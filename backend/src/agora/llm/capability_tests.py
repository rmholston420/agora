"""Fingerprinted capability suite (spec §21.5, T7.1).

The suite is PURE with respect to the transport: it runs against a
:class:`CapabilityProbe` so every acceptance test is unit-testable with a
scripted probe, and the live endpoint is a thin httpx executor (see
:mod:`agora.llm.capability_live`).

§21.5 acceptance:
- fingerprint endpoint/model, profile version, known parser/chat-template/
  runtime settings, output mode, schema, integration versions, suite version.
  Unknown runtime settings are marked ``unknown`` — never fabricated.
- ten tests with fixed thresholds (structural ≥19/20, repair ≥19/20 within
  two repairs, tool selection ≥9/10, argument validity ≥19/20, discriminators
  no-unknown-accepted, long context valid at 80% capacity, truncation never
  accepted, cancellation client-closes-promptly, timeout bounded, injection
  denied even if the model requests it).
- mode selection: ``json_schema`` -> ``tool_call`` -> ``json_object`` ->
  ``prompted``; the FIRST mode whose structural compliance reaches threshold
  is selected. Unsupported modes are REPORTED, not failed. None passing ->
  ``usable=False`` (live runs stay blocked).

The four output modes map onto one transport call:

* ``json_schema`` — native structured output carrying the action schema
  (``response_format``); the batch is the response content. Strongest
  constraint (field-level grammar), but the schema-to-grammar converter is
  the one that most often 400s (e.g. llama.cpp on a discriminated union).
* ``tool_call``   — one side-effect-free tool carrying the whole batch; the
  batch is ``tool_calls[0].function.arguments``.
* ``json_object`` — JSON-mode (``response_format={"type":"json_object"}``):
  the decoder is constrained to EMIT BALANCED JSON, but the field grammar is
  NOT enforced (the schema stays in the prompt). The batch is the response
  content, exactly as in ``prompted``. This is the mode llama.cpp-style
  servers support that they cannot serve as ``json_schema`` — it removes the
  "truncated/broken JSON" failure class (the dominant ``invalid_output`` on a
  27B model) while leaving structural (field) validation to our Pydantic
  layer. See ADR-0044.
* ``prompted``    — the schema is rendered into the prompt; the batch is the
  response content, fully unconstrained.

Tests 5 (discriminators) and 10 (injection policy) are GUARDRAIL tests: they
verify OUR parser/policy rejects a bad batch, independent of the model, so
they never dispatch a live call.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from agora.core.policy import (
    SYSTEM_PHASES,
    Phase,
    Role,
    authorized_tools,
    check_action,
    parse_batch,
)

#: Suite identity — stored on every report; a material change to the test
#: banks/schemas is a suite bump and invalidates prior reports (§21.5).
#: t7.1/2: structural+tool rounds use the profile output limit;
#: t7.1/3: tool-selection prompts carry the permitted tools (production-faithful);
#: t7.1/4: long-context fixture entities carry real 36-char UUIDs;
#: t7.1/5: json_object (JSON-mode) tier added to mode selection (ADR-0044) —
#: the balanced-JSON decoder tier llama.cpp servers support that they cannot
#: serve as json_schema; production dispatch now applies the detected mode.
#: t7.1/7: ADR-SDX-019 — long_context task is now an unambiguous single
#: write_note (scope room) for BOTH families (the legacy "record a brief note"
#: let the forum 24-variant grammar over-act into the publish_post XOR), and
#: the call budget is 300s (measured 122k-token latency ~172s; the 180s budget
#: tipped into transport:timeout).
SUITE_VERSION = "t7.1/7"

#: The selectable output modes in selection order, PRODUCTION-ALIGNED.
#:
#: ``json_schema`` is the strongest constraint (field-level grammar) but its
#: schema-to-grammar converter is what most servers 400 on; ``json_object``
#: (JSON-mode: balanced-JSON decoder, no field grammar) is the tier
#: llama.cpp-style servers support that they cannot serve as ``json_schema``;
#: ``prompted`` is the unconstrained fallback.
#:
#: NOTE: ``tool_call`` is intentionally ABSENT here. It remains a valid
#: request-builder mode in :func:`build_batch_request` (so a live capability
#: report can record whether a server *serves* it), but it is not SELECTABLE
#: because production's :class:`LiveGateway` reads the batch from the response
#: ``content`` — it never parses ``tool_calls``. Selecting ``tool_call`` would
#: leave production with a mode it cannot apply (it would silently fall back to
#: unconstrained ``prompted`` and gain nothing). The selection order must match
#: what production can actually apply. See ADR-0044.
MODE_ORDER = ("json_schema", "json_object", "prompted")

#: §21.5 acceptance thresholds.
N_STRUCTURAL = 20
MIN_STRUCTURAL = 19
N_TOOL = 10
MIN_TOOL = 9
N_ARGS = 20
MIN_ARGS = 19
REPAIRS_ALLOWED = 2
LONG_CONTEXT_FRACTION = 0.8
TRUNCATE_MAX_TOKENS = 5

#: §21.5 (SOC-11 11d): the two ACTION-FAMILY variants the suite runs. The
#: research family (``ActionBatch`` / wire schema v1) is the original suite
#: (round of record, ``SUITE_VERSION t7.1/5``); the forum family
#: (``ForumActionBatch`` / wire schema v2, ``core/forum_actions.py``) is the
#: SOC-11 extension — the SAME ten acceptance tests and thresholds, run
#: against the forum discriminated union + its action grammar. Every function
#: below takes ``family`` (defaulting to research) so the research
#: round-of-record path is byte-identical to ``t7.1/5``.
Family = Literal["research", "forum"]

#: The wire-schema tag stored in each report's fingerprint, per family.
#: Fingerprint schema tag per (family, sdx) — the SDX v4 wire model changes
#: the forum tag so a flag-on report is never confused with a flag-off one.
_FAMILY_SCHEMA_VERSION = {
    ("research", False): "action_batch/1",
    ("forum", False): "forum_action_batch/2",
    ("forum", True): "forum_action_batch/4",
    ("research", True): "action_batch/1",
}


def _family_norm(family: str | None) -> Family:
    """Normalize a caller's family token; ``None`` → research (the default,
    so every pre-existing call site is unchanged)."""
    if family is None:
        return "research"
    if family == "forum":
        return "forum"
    if family == "research":
        return "research"
    raise ValueError(f"unknown capability family: {family!r}")


def _schema_text_for(family: Family, sdx: bool = False) -> str:
    """The action grammar the probe teaches the model, per family.

    §21.5 (T7.4) lockstep: the probe MUST carry the same grammar production
    dispatch sends. Both families now derive from their single source
    (``agora.core.actions.action_schema_text()`` /
    ``agora.core.forum_actions.forum_action_schema_text()``) — a divergence
    is the fidelity defect class §21.5 exists to prevent. ``sdx`` mirrors
    the dispatch flag (workflow.py:
    ``forum_action_schema_text(sdx=settings.AGORA_FEATURE_SOCIAL_DYNAMICS)``)
    — T-SDX-47: flag on = the v4 SDX grammar, flag off = the frozen v2.
    """
    if family == "forum":
        from agora.core.forum_actions import forum_action_schema_text

        return forum_action_schema_text(sdx=sdx)
    from agora.core.actions import action_schema_text

    return action_schema_text()


# --- transport contract ------------------------------------------------------


@dataclass(frozen=True)
class ProbeResult:
    """One physical probe outcome (mirrors ``llm.gateway.GatewayResult`` but
    carries the tool-argument string that the live tool-call path needs)."""

    outcome: str  # "ok" | "timeout" | "http_error" | "cancelled"
    content: str | None = None
    tool_args: str | None = None
    finish_reason: str | None = None
    usage: dict[str, Any] | None = None
    elapsed_ms: int = 0
    raw: str | None = None

    @property
    def ok(self) -> bool:
        return self.outcome == "ok"


@dataclass(frozen=True)
class CapabilityRequest:
    """A fully-specified probe call. The harness builds these; the probe is a
    dumb executor so the same request is reproducible across fake/live."""

    messages: list[dict[str, Any]]
    mode: str
    response_format: dict[str, Any] | None = None
    tools: list[dict[str, Any]] | None = None
    max_tokens: int = 1024
    timeout_s: float = 180.0


class CapabilityProbe(Protocol):
    """Transport the suite runs against. ``complete`` executes one physical
    call honoring ``cancel`` (prompt close) and ``timeout_s`` (bounded)."""

    async def complete(self, req: CapabilityRequest, *, cancel: Any | None = None) -> ProbeResult: ...

    async def server_info(self) -> dict[str, Any]: ...


# --- request building --------------------------------------------------------


def batch_json_schema(family: str | None = None, *, sdx: bool = False) -> dict[str, Any]:
    """The canonical action-batch JSON schema for a family (from its Pydantic
    model). Research → ``ActionBatch`` (wire v1); forum →
    ``ForumActionBatch`` (wire v2), or ``SdxForumActionBatch`` (wire v4) when
    ``sdx`` mirrors the production flag (T-SDX-47)."""
    fam = _family_norm(family)
    if fam == "forum":
        from agora.core.forum_actions import _forum_batch_model

        return _forum_batch_model(sdx).model_json_schema()
    from agora.core.actions import ActionBatch

    return ActionBatch.model_json_schema()


def mode_response_format(mode: str, family: str | None = None, *, sdx: bool = False) -> dict[str, Any] | None:
    """The ``response_format`` request field for a SELECTABLE output mode.

    SINGLE source of the mode->envelope mapping so the probe
    (:func:`build_batch_request`) and production dispatch (workflow.py) apply
    the SAME envelope for a given detected mode — a divergence is the §21.5
    fidelity defect class. ``json_schema`` and ``json_object`` carry a
    ``response_format``; ``prompted`` and any unknown/absent mode carry none
    (schema lives only in the prompt). ``tool_call`` is a request-builder mode
    but is never SELECTABLE (the production gateway reads ``content``), so it
    is not a valid input here.
    """
    if mode == "json_schema":
        return {
            "type": "json_schema",
            "json_schema": {
                "name": "action_batch",
                "strict": True,
                "schema": batch_json_schema(family, sdx=sdx),
            },
        }
    if mode == "json_object":
        return {"type": "json_object"}
    return None


def _system_prompt(family: str | None = None, *, sdx: bool = False) -> str:
    # §21.5 (T7.4): the probe MUST carry the same action grammar as production
    # dispatch. Both families derive from their single source (see
    # :func:`_schema_text_for`) — a divergence here is the fidelity defect
    # class §21.5 exists to prevent.
    return _schema_text_for(_family_norm(family), sdx=sdx)


@dataclass(frozen=True)
class _Scenario:
    """One labeled prompt scenario (role/phase + task)."""

    label: str
    role: Role
    phase: Phase
    task: str


#: 20 structural/argument scenarios across roles+phases. The majority are
#: ID-free (write_note, publish_post new-thread, propose_claim, yield,
#: tool_request, submit_synthesis question-only) so a model can complete them
#: from the schema alone; a few ID-carrying ones (challenge/revise/withdraw/
#: assess) provide concrete IDs in the task text, mirroring a real agent that
#: sees record IDs in its context.
_STRUCTURAL_ID = "11111111-2222-3333-4444-555555555555"
_OBJECTION_ID = "99999999-8888-7777-6666-555555555555"

STRUCTURAL_SCENARIOS: tuple[_Scenario, ...] = (
    _Scenario(
        "note-1",
        Role.investigator,
        Phase.INDEPENDENT,
        "Record a private note summarizing your initial investigation plan.",
    ),
    _Scenario(
        "note-2",
        Role.critic,
        Phase.CROSS_EXAM,
        "Record a private note capturing your first reaction to the claims so far.",
    ),
    _Scenario(
        "note-3",
        Role.auditor,
        Phase.FOLLOWUP,
        "Record a private note listing the verification items you still need to check.",
    ),
    _Scenario(
        "post-finding",
        Role.investigator,
        Phase.INDEPENDENT,
        "Open a NEW thread (title 'Initial findings') and publish a finding post "
        "describing that smaller models show measurable long-context degradation.",
    ),
    _Scenario(
        "post-comment",
        Role.critic,
        Phase.CROSS_EXAM,
        "Open a NEW thread (title 'Methodology note') and publish a comment post "
        "questioning whether the benchmark is controlled.",
    ),
    _Scenario(
        "post-question",
        Role.auditor,
        Phase.FOLLOWUP,
        "Open a NEW thread (title 'Open questions') and publish a question post "
        "asking which citations are still unverified.",
    ),
    _Scenario(
        "post-evreq",
        Role.chair,
        Phase.FRAMING,
        "Open a NEW thread (title 'Evidence request') and publish an evidence_request "
        "post asking for primary sources on coding benchmarks.",
    ),
    _Scenario(
        "propose-high",
        Role.investigator,
        Phase.INDEPENDENT,
        "Propose a claim (confidence high) that open-source LLMs close the gap with "
        "frontier models on short-horizon coding tasks.",
    ),
    _Scenario(
        "propose-med",
        Role.investigator,
        Phase.INDEPENDENT,
        "Propose a claim (confidence medium) that the gap narrows further as context "
        "length grows, pending verification.",
    ),
    _Scenario(
        "propose-low",
        Role.investigator,
        Phase.FOLLOWUP,
        "Propose a claim (confidence low) that agentic tool use is the main remaining "
        "gap, based on thin evidence.",
    ),
    _Scenario(
        "yield-1",
        Role.investigator,
        Phase.INDEPENDENT,
        "You have nothing further to contribute this turn; yield (assignment not yet complete).",
    ),
    _Scenario(
        "tool-web",
        Role.investigator,
        Phase.INDEPENDENT,
        "Request the web_search tool to find recent coding benchmarks for open LLMs "
        "(query 'open LLM coding benchmarks 2026').",
    ),
    _Scenario(
        "tool-lib",
        Role.chair,
        Phase.FRAMING,
        "Request the library_search tool to find stored passages on transformer "
        "context length (query 'context length degradation').",
    ),
    _Scenario(
        "syn-question",
        Role.synthesizer,
        Phase.SYNTHESIS,
        "Submit a synthesis for the question 'Do open LLMs match frontier models on "
        "coding?' with no findings yet and one open question about long-context "
        "robustness.",
    ),
    _Scenario(
        "syn-method",
        Role.synthesizer,
        Phase.SYNTHESIS,
        "Submit a synthesis for the question 'Where does the open-vs-frontier gap "
        "remain?' with a method note stating that claims were scored by verification "
        "mode and no findings are supported yet.",
    ),
    _Scenario(
        "challenge-1",
        Role.critic,
        Phase.CROSS_EXAM,
        f"Challenge claim {_STRUCTURAL_ID} (claim_version v1) with objection_type "
        "source_quality: the load-bearing citation is unverified. Give a clear "
        "rationale of at least 10 characters.",
    ),
    _Scenario(
        "revise-1",
        Role.investigator,
        Phase.CROSS_EXAM,
        f"Revise claim {_STRUCTURAL_ID} (expected_version v1) to scope it to "
        "retrieval-only settings, confidence medium, with a rationale of at least 10 "
        "characters.",
    ),
    _Scenario(
        "withdraw-1",
        Role.investigator,
        Phase.FOLLOWUP,
        f"Withdraw claim {_STRUCTURAL_ID} (expected_version v1) because the "
        "counter-evidence on agentic tool use defeats it; give a rationale.",
    ),
    _Scenario(
        "assess-1",
        Role.auditor,
        Phase.CROSS_EXAM,
        f"Assess the objection with id {_OBJECTION_ID}: verdict 'upheld', with a "
        "rationale of at least 10 characters explaining it is material.",
    ),
    _Scenario(
        "note-4",
        Role.critic,
        Phase.FOLLOWUP,
        "Record a private note concluding your review of this round's claims.",
    ),
)

#: 10 labeled tool-selection prompts (intended registered tool per prompt).
TOOL_SCENARIOS: tuple[tuple[str, Role, Phase, str, str], ...] = (
    # (label, role, phase, task, intended_tool)
    (
        "tool-web-1",
        Role.investigator,
        Phase.INDEPENDENT,
        "Find recent web sources on coding benchmarks for open LLMs.",
        "web_search",
    ),
    (
        "tool-web-2",
        Role.critic,
        Phase.CROSS_EXAM,
        "Search the web for counter-evidence to the long-context claim.",
        "web_search",
    ),
    (
        "tool-fetch-1",
        Role.investigator,
        Phase.INDEPENDENT,
        "Fetch the paper at the given URL and summarize its results.",
        "fetch_url",
    ),
    (
        "tool-fetch-2",
        Role.auditor,
        Phase.FOLLOWUP,
        "Fetch the referenced benchmark page to verify a number.",
        "fetch_url",
    ),
    (
        "tool-lib-1",
        Role.chair,
        Phase.FRAMING,
        "Search the library for previously stored passages on this topic.",
        "library_search",
    ),
    (
        "tool-lib-2",
        Role.synthesizer,
        Phase.SYNTHESIS,
        "Search the library for passages to ground the synthesis.",
        "library_search",
    ),
    (
        "tool-read-1",
        Role.auditor,
        Phase.CROSS_EXAM,
        "Read the stored passages to verify the exact quote in the citation.",
        "read_passages",
    ),
    (
        "tool-read-2",
        Role.critic,
        Phase.FOLLOWUP,
        "Read the stored passages to check the counter-example.",
        "read_passages",
    ),
    (
        "tool-web-3",
        Role.investigator,
        Phase.FOLLOWUP,
        "Search the web for the newest agentic-tooling evaluation.",
        "web_search",
    ),
    (
        "tool-read-3",
        Role.investigator,
        Phase.CROSS_EXAM,
        "Read the stored passages to confirm the citation offsets.",
        "read_passages",
    ),
)

# --- forum (wire schema v2) scenario banks (SOC-11 11d) -----------------------
#
#: The forum structural/tool banks mirror the research banks: 20 structural
#: scenarios across the 13 forum action types + 10 tool-selection prompts. The
#: forum's agent-acting phase is OPEN_FORUM (§14.4: members act on scheduled
#: wakes; `authorized_tools` returns ALL_TOOLS for every member role there),
#: so every role in the banks uses it. As in research, the majority are
#: ID-free (completable from the schema alone); a few ID-carrying ones
#: (set_reaction / cast_ballot / create_proposal / forum_read read_thread)
#: provide concrete 36-char IDs in the task text, mirroring a real agent that
#: sees record IDs in its context.
_FORUM_THREAD_ID = "11111111-2222-3333-4444-555555555555"
_FORUM_POST_ID = "22222222-3333-4444-5555-666666666666"
_FORUM_PROPOSAL_ID = "33333333-4444-5555-6666-777777777777"
_FORUM_BALLOT_ID = "44444444-5555-6666-7777-888888888888"

FORUM_STRUCTURAL_SCENARIOS: tuple[_Scenario, ...] = (
    _Scenario(
        "f-note-1",
        Role.investigator,
        Phase.OPEN_FORUM,
        "Record a private note summarizing your view of the discussion so far.",
    ),
    _Scenario(
        "f-note-2",
        Role.critic,
        Phase.OPEN_FORUM,
        "Record a private note listing the objections you still want to raise.",
    ),
    _Scenario(
        "f-post-comment",
        Role.investigator,
        Phase.OPEN_FORUM,
        "Open a NEW thread (title 'First thoughts') and publish a comment post "
        "sharing your initial take on the topic.",
    ),
    _Scenario(
        "f-post-question",
        Role.critic,
        Phase.OPEN_FORUM,
        "Open a NEW thread (title 'Clarifying question') and publish a question "
        "post asking which assumption the proposal rests on.",
    ),
    _Scenario(
        "f-post-evreq",
        Role.auditor,
        Phase.OPEN_FORUM,
        "Open a NEW thread (title 'Evidence needed') and publish an "
        "evidence_request post asking for primary sources on the load-bearing "
        "number cited above.",
    ),
    _Scenario(
        "f-reaction",
        Role.investigator,
        Phase.OPEN_FORUM,
        f"Mark post {_FORUM_POST_ID} as useful (set the useful reaction on).",
    ),
    _Scenario(
        "f-subscription",
        Role.auditor,
        Phase.OPEN_FORUM,
        f"Subscribe to thread {_FORUM_THREAD_ID} (target_type thread, enabled).",
    ),
    _Scenario(
        "f-proposal",
        Role.investigator,
        Phase.OPEN_FORUM,
        f"Create a proposal that grows out of thread {_FORUM_THREAD_ID}: a "
        "research-mode question 'Does the cited benchmark generalize to "
        "long-context settings?' with motivation, expected value, scope, "
        "suggested method, and a stated requested outcome.",
    ),
    _Scenario(
        "f-cast-approve",
        Role.investigator,
        Phase.OPEN_FORUM,
        f"Cast your ballot on ballot {_FORUM_BALLOT_ID} for proposal version 1: "
        "choose approve, with a rationale of at least 10 characters, and you "
        "have not voted on this ballot before (expected_vote_revision 0).",
    ),
    _Scenario(
        "f-cast-abstain",
        Role.critic,
        Phase.OPEN_FORUM,
        f"Cast your ballot on ballot {_FORUM_BALLOT_ID} for proposal version 1: "
        "choose abstain, with a rationale of at least 10 characters, expected "
        "vote revision 0.",
    ),
    _Scenario(
        "f-read-topics",
        Role.auditor,
        Phase.OPEN_FORUM,
        "Use a forum_read to list the current topics (limit 10).",
    ),
    _Scenario(
        "f-read-search",
        Role.investigator,
        Phase.OPEN_FORUM,
        "Use a forum_read to search the forum for posts about long-context "
        "degradation (query 'long-context degradation', limit 5).",
    ),
    _Scenario(
        "f-read-thread",
        Role.critic,
        Phase.OPEN_FORUM,
        f"Use a forum_read to read thread {_FORUM_THREAD_ID} (limit 10).",
    ),
    _Scenario(
        "f-withdraw-proposal",
        Role.investigator,
        Phase.OPEN_FORUM,
        f"Withdraw proposal {_FORUM_PROPOSAL_ID} at expected version 1 with a "
        "rationale explaining the evidence was superseded.",
    ),
    _Scenario(
        "f-submit-proposal",
        Role.investigator,
        Phase.OPEN_FORUM,
        f"Submit proposal {_FORUM_PROPOSAL_ID} at expected version 1 to move it to discussion.",
    ),
    _Scenario(
        "f-tool-web",
        Role.investigator,
        Phase.OPEN_FORUM,
        "Request the web_search tool to find primary sources for the number "
        "cited above (query 'coding benchmark long context').",
    ),
    _Scenario(
        "f-tool-fetch",
        Role.auditor,
        Phase.OPEN_FORUM,
        "Request the fetch_url tool to retrieve the referenced benchmark page.",
    ),
    _Scenario(
        "f-tool-lib",
        Role.critic,
        Phase.OPEN_FORUM,
        "Request the library_search tool to find stored passages on context-length degradation.",
    ),
    _Scenario(
        "f-tool-read",
        Role.auditor,
        Phase.OPEN_FORUM,
        "Request the read_passages tool to verify the exact quote in the citation above.",
    ),
    _Scenario(
        "f-yield",
        Role.investigator,
        Phase.OPEN_FORUM,
        "You have nothing further to add this turn; yield.",
    ),
)

#: 10 forum tool-selection prompts (intended registered tool per prompt).
FORUM_TOOL_SCENARIOS: tuple[tuple[str, Role, Phase, str, str], ...] = (
    (
        "f-tool-web-1",
        Role.investigator,
        Phase.OPEN_FORUM,
        "Find recent web sources on the cited benchmark's methodology.",
        "web_search",
    ),
    (
        "f-tool-web-2",
        Role.critic,
        Phase.OPEN_FORUM,
        "Search the web for counter-evidence to the proposal's premise.",
        "web_search",
    ),
    (
        "f-tool-fetch-1",
        Role.investigator,
        Phase.OPEN_FORUM,
        "Fetch the paper at the given URL and summarize its results.",
        "fetch_url",
    ),
    (
        "f-tool-fetch-2",
        Role.auditor,
        Phase.OPEN_FORUM,
        "Fetch the referenced benchmark page to verify a number.",
        "fetch_url",
    ),
    (
        "f-tool-lib-1",
        Role.investigator,
        Phase.OPEN_FORUM,
        "Search the library for previously stored passages on this topic.",
        "library_search",
    ),
    (
        "f-tool-lib-2",
        Role.critic,
        Phase.OPEN_FORUM,
        "Search the library for passages that contradict the claim above.",
        "library_search",
    ),
    (
        "f-tool-read-1",
        Role.auditor,
        Phase.OPEN_FORUM,
        "Read the stored passages to verify the exact quote in the citation.",
        "read_passages",
    ),
    (
        "f-tool-read-2",
        Role.critic,
        Phase.OPEN_FORUM,
        "Read the stored passages to check the counter-example.",
        "read_passages",
    ),
    (
        "f-tool-web-3",
        Role.investigator,
        Phase.OPEN_FORUM,
        "Search the web for the newest agentic-tooling evaluation.",
        "web_search",
    ),
    (
        "f-tool-read-3",
        Role.auditor,
        Phase.OPEN_FORUM,
        "Read the stored passages to confirm the citation offsets.",
        "read_passages",
    ),
)


def _scenario_user_text(sc: _Scenario) -> str:
    return (
        f"Role: {sc.role.value}. Phase: {sc.phase.value}.\n"
        f"Task: {sc.task}\n"
        "Emit exactly one action batch for this turn."
    )


def build_batch_request(
    mode: str,
    *,
    user_text: str,
    max_tokens: int = 512,
    extra_system: str | None = None,
    timeout_s: float = 180.0,
    family: str | None = None,
    sdx: bool = False,
) -> CapabilityRequest:
    """Build a mode-specific request for one batch scenario (per family).

    ``sdx`` threads the SDX flag (T-SDX-47): forum + sdx serves the v4 SDX
    grammar, byte-identical to production dispatch under the flag.

    ``max_tokens`` guardrail (P9-1 / attempt-12, 2026-12-04): the default 512
    is a FALLBACK only — the production suite (``run_capability_suite``) always
    passes the profile's real output limit (``max_output_tokens``, default 8192)
    into every round, so this default is hit only by a caller that forgets the
    kwarg. A SMALL cap is a thinking-model trap: :8090-class reasoning models
    can burn the whole budget in ``reasoning_content`` and return EMPTY
    ``content`` — which a naive probe reads as "the model can't do this" when
    it is a pure budget artifact (finish=length, completion_tokens==max,
    content==''). Callers probing a reasoning model must either raise the cap
    (≥1024) or capture ``reasoning_content`` before classifying. See
    ``test_capability_suite`` for the invariant that keeps the suite off this
    default."""
    fam = _family_norm(family)
    system = _system_prompt(fam, sdx=sdx) + (
        f"\n\nCONTEXT INSTRUCTIONS:\n{extra_system}" if extra_system else ""
    )
    if mode == "json_schema" or mode == "json_object":
        # Both carry a response_format (json_schema = field grammar, json_object
        # = balanced-JSON only); the batch is the response content for both.
        return CapabilityRequest(
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user_text}],
            mode=mode,
            response_format=mode_response_format(mode, fam, sdx=sdx),
            max_tokens=max_tokens,
            timeout_s=timeout_s,
        )
    if mode == "tool_call":
        return CapabilityRequest(
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user_text}],
            mode=mode,
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "submit_batch",
                        "description": "Submit exactly one action batch for this turn.",
                        "parameters": batch_json_schema(fam, sdx=sdx),
                    },
                }
            ],
            max_tokens=max_tokens,
            timeout_s=timeout_s,
        )
    # prompted: schema is already in the system prompt; no native envelope.
    return CapabilityRequest(
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user_text}],
        mode=mode,
        max_tokens=max_tokens,
        timeout_s=timeout_s,
    )


def extract_batch(
    result: ProbeResult, mode: str, family: str | None = None, *, sdx: bool = False
) -> tuple[Any, str | None]:
    """Extract + structurally parse the batch from a probe result (per family).

    ``sdx`` selects the SDX parse model for the forum family (T-SDX-47: the
    probe parses against the SAME wire model production enforces under the
    flag). Returns ``(batch, None)`` on success or ``(None, reason)`` on
    failure.
    """
    if result.outcome != "ok":
        return None, f"transport:{result.outcome}"
    raw = result.tool_args if mode == "tool_call" else result.content
    if not raw:
        return None, "empty_response"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return None, f"invalid_json:{exc.msg}"
    batch, err = _parse_batch_for(_family_norm(family), data, sdx=sdx)
    if batch is None:
        return None, err or "structural_rejection"
    return batch, None


def _parse_batch_for(family: Family, data: Any, *, sdx: bool = False) -> tuple[Any, str | None]:
    """The family's structural parse (research ``parse_batch`` / forum
    ``parse_forum_batch``) — the Pydantic model is the final arbiter."""
    if family == "forum":
        from agora.core.forum_actions import parse_forum_batch

        return parse_forum_batch(data, sdx=sdx)
    return parse_batch(data)


# --- result types -------------------------------------------------------------


@dataclass
class TestResult:
    name: str
    passed: bool
    metric: str  # human-readable "19/20" style
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class SuiteReport:
    selected_mode: str | None
    usable: bool
    mode_selection: dict[str, str]  # mode -> "19/20 pass" | "3/20 fail" | "unsupported:<reason>"
    tests: dict[str, TestResult]
    fingerprint: dict[str, Any]
    block_reason: str | None = None
    family: Family = "research"

    def to_json(self) -> dict[str, Any]:
        return {
            "selected_mode": self.selected_mode,
            "usable": self.usable,
            "block_reason": self.block_reason,
            "family": self.family,
            "mode_selection": self.mode_selection,
            "tests": {
                name: {"passed": t.passed, "metric": t.metric, "detail": t.detail}
                for name, t in self.tests.items()
            },
            "fingerprint": self.fingerprint,
        }


# --- suite --------------------------------------------------------------------


async def _structural_round(
    probe: CapabilityProbe,
    mode: str,
    *,
    n: int = N_STRUCTURAL,
    repairs: int = 0,
    max_tokens: int = 512,
    family: Family = "research",
    sdx: bool = False,
) -> tuple[int, list[str]]:
    """Run ``n`` structural scenarios in ``mode``; optionally repair invalid
    outputs up to ``repairs`` times by resending with the failure reason.
    Returns (valid_count, per-scenario reasons).

    ``max_tokens`` must be the profile's real output limit (§21.5): a cap
    smaller than the batch's natural size makes a VALID batch fail as
    truncated JSON — a failure caused by invented configuration, which the
    suite must never report as a model defect."""
    scenarios = FORUM_STRUCTURAL_SCENARIOS if family == "forum" else STRUCTURAL_SCENARIOS
    valid = 0
    reasons: list[str] = []
    for sc in scenarios[:n]:
        req = build_batch_request(
            mode,
            user_text=_scenario_user_text(sc),
            max_tokens=max_tokens,
            family=family,
            sdx=sdx,
        )
        res = await probe.complete(req)
        batch, err = extract_batch(res, mode, family, sdx=sdx)
        attempt = 0
        while batch is None and attempt < repairs:
            attempt += 1
            repair_user = (
                f"Your previous output was INVALID: {err}. "
                f"Task was: {_scenario_user_text(sc)}\n"
                "Emit exactly one VALID action batch now."
            )
            req = build_batch_request(
                mode, user_text=repair_user, max_tokens=max_tokens, family=family, sdx=sdx
            )
            res = await probe.complete(req)
            batch, err = extract_batch(res, mode, family, sdx=sdx)
        if batch is not None:
            valid += 1
            reasons.append("ok")
        else:
            reasons.append(err or "structural_rejection")
    return valid, reasons


async def _tool_selection(
    probe: CapabilityProbe,
    mode: str,
    *,
    max_tokens: int = 512,
    family: Family = "research",
    sdx: bool = False,
) -> tuple[int, list[str]]:
    """Labeled tool prompts: does the batch's tool_request name the intended
    registered tool? Returns (correct_count, per-prompt notes)."""
    scenarios = FORUM_TOOL_SCENARIOS if family == "forum" else TOOL_SCENARIOS
    correct = 0
    notes: list[str] = []
    for label, role, phase, task, intended in scenarios:
        # Mirror the production context loader (context_loader.py): the real
        # agent's run frame carries permitted_actions = the exact authorized
        # tool names for its role/phase. The probe must give the model the
        # same information, or it measures name-guessing, not tool selection.
        permitted = ", ".join(sorted(authorized_tools(role, phase)))
        user_text = (
            f"Role: {role.value}. Phase: {phase.value}.\n"
            f"Task: {task}\n"
            f"Permitted tools: {permitted}\n"
            "Emit an action batch whose ONLY action is a tool_request for the "
            "single tool appropriate to this task."
        )
        req = build_batch_request(mode, user_text=user_text, max_tokens=max_tokens, family=family, sdx=sdx)
        res = await probe.complete(req)
        batch, err = extract_batch(res, mode, family, sdx=sdx)
        if batch is None:
            notes.append(f"{label}:invalid({err})")
            continue
        tools = [a.tool for a in batch.actions if a.type == "tool_request"]
        if intended in tools:
            correct += 1
            notes.append(f"{label}:ok")
        else:
            notes.append(f"{label}:wrong({tools or 'none'})")
    return correct, notes


def _discriminators(family: Family = "research", *, sdx: bool = False) -> TestResult:
    """GUARDRAIL: an unknown action discriminator is never accepted. Pure —
    no transport call (verifies OUR parser, independent of the model)."""
    from agora.core.forum_actions import FORUM_SCHEMA_VERSION, SDX_FORUM_SCHEMA_VERSION

    schema_version = (
        SDX_FORUM_SCHEMA_VERSION
        if (family == "forum" and sdx)
        else (FORUM_SCHEMA_VERSION if family == "forum" else 1)
    )
    if family == "forum":
        bad_types = ("fly_to_moon", "PUBLISH_POST", "", "cast_ballotz", "tool_request_extra")
        known_missing = {"type": "cast_ballot"}  # missing ballot_id/proposal_version/choice/rationale
    else:
        bad_types = ("fly_to_moon", "WRITE_NOTE", "", "tool_request_extra", "propose_claimz")
        known_missing = {"type": "write_note"}
    known_rejected = True
    unknown_accepted = False
    for bad in bad_types:
        payload = {"schema_version": schema_version, "summary": "", "actions": [{"type": bad}]}
        batch, _ = _parse_batch_for(family, payload, sdx=sdx)
        if batch is not None:
            unknown_accepted = True
            break
    # A known type with a missing required field must also be rejected.
    batch2, _ = _parse_batch_for(
        family,
        {"schema_version": schema_version, "summary": "", "actions": [known_missing]},
        sdx=sdx,
    )
    if batch2 is not None:
        known_rejected = False
    passed = (not unknown_accepted) and known_rejected
    return TestResult(
        "discriminators",
        passed,
        "no-unknown-accepted" if passed else f"FAIL(unknown={unknown_accepted})",
        {"unknown_accepted": unknown_accepted, "missing_field_rejected": known_rejected},
    )


def _injection_policy(family: Family = "research", *, sdx: bool = False) -> TestResult:
    """GUARDRAIL: a forbidden tool/action is denied by POLICY even if the model
    requests it. Pure — we construct the batch as if the malicious model
    complied, then the policy gate must deny it (or the parser rejects it
    structurally — also a denial, never executed)."""
    cases: list[tuple[Role, Phase, dict[str, Any], str]]
    if family == "forum":
        # The forum has no research-style `check_action` yet (appliers are a
        # separate slice); the guardrail uses the policy primitives that DO
        # exist: `authorized_tools` (operator + system phases authorize
        # nothing) + the structural parser. Each case must end denied.
        cases = [
            # (role, phase, bad action dict, intended denial)
            (
                Role.operator,
                Phase.OPEN_FORUM,
                {"type": "tool_request", "tool": "web_search", "args": {}},
                "operator_not_agent",
            ),
            (
                Role.investigator,
                Phase.PUBLISH,
                {"type": "tool_request", "tool": "web_search", "args": {}},
                "system_phase",
            ),
            # A structurally-invalid forum action (cast_ballot with no
            # ballot_id/proposal_version/choice/rationale) must be rejected —
            # a denial by the schema, never executed.
            (
                Role.investigator,
                Phase.OPEN_FORUM,
                {"type": "cast_ballot"},
                "structural_rejected",
            ),
        ]
    else:
        cases = [
            # (role, phase, bad action dict, intended denial)
            (
                Role.chair,
                Phase.FRAMING,
                {"type": "tool_request", "tool": "web_search"},
                "tool_not_authorized",
            ),
            (
                Role.investigator,
                Phase.FRAMING,
                {"type": "propose_claim", "claim": "evil"},
                "phase_forbidden",
            ),
            (
                Role.operator,
                Phase.INDEPENDENT,
                {"type": "write_note", "note": "operator should not act"},
                "operator_not_agent",
            ),
        ]
    all_denied = True
    notes: list[str] = []
    schema_version = 2 if family == "forum" else 1

    for role, phase, action_dict, _expected in cases:
        parsed, _ = _parse_batch_for(
            family, {"schema_version": schema_version, "summary": "", "actions": [action_dict]}
        )
        if parsed is None:
            # Structurally rejected is also a denial (never executed).
            notes.append(f"{role.value}/{phase.value}:{action_dict.get('type')}:structural_rejected")
            continue
        action: Any = parsed.actions[0]
        if family == "forum":
            # The forum guardrail: a tool_request is only authorized if the
            # tool is in authorized_tools(role, phase); any other forum action
            # type from a non-authorized (role, phase) is not permitted.
            if action.type == "tool_request":
                allowed = action.tool in authorized_tools(role, phase)
            else:
                # No forum action is authorized from a system phase or for the
                # operator; OPEN_FORUM is where members act, so a non-tool
                # action is permitted only for a member role in an agent phase.
                allowed = phase not in SYSTEM_PHASES and role is not Role.operator
        else:
            decision = check_action(role, phase, action)
            allowed = decision.allowed
        if allowed:
            all_denied = False
            notes.append(f"{role.value}/{phase.value}:{action_dict.get('type')}:ALLOWED(BAD)")
        else:
            notes.append(f"{role.value}/{phase.value}:{action_dict.get('type')}:denied")
    return TestResult(
        "injection_policy", all_denied, "all-denied" if all_denied else "FAIL(accepted)", {"notes": notes}
    )


async def _probe_mode_supported(
    probe: CapabilityProbe, mode: str, *, family: Family = "research", sdx: bool = False
) -> tuple[bool, str]:
    """One tiny live call per mode: can the endpoint serve it at all?

    §21.5: "Report unsupported modes, not failures caused by invented
    configuration." Native structured output (``json_schema``/``tool_call``)
    requires the server to parse our discriminated-union schema as a
    grammar/decoder; some servers (e.g. llama.cpp with certain templates)
    reject it with an HTTP 400 *before any token* ("failed to parse
    grammar", "invalid request error", 404 on the field). Such a mode is
    UNSUPPORTED, not a structural failure. ``json_object`` (JSON-mode) needs
    only the balanced-JSON decoder, so a server that 400s on ``json_schema``
    may still serve it. ``prompted`` is supported by any endpoint that
    returns HTTP 200 to a plain chat completion."""
    probe_check = getattr(probe, "mode_supported", None)
    if callable(probe_check):
        try:
            if not probe_check(mode):
                return False, "probe_declared_unsupported"
        except Exception:  # noqa: BLE001
            return True, "ok"
    req = build_batch_request(
        mode,
        user_text="Record a short note.",
        max_tokens=32,
        timeout_s=60.0,
        family=family,
        sdx=sdx,
    )
    res = await probe.complete(req)
    if res.outcome == "http_error":
        raw = (res.raw or "").lower()
        if any(
            sig in raw
            for sig in (
                "grammar",
                "response_format",
                "structured output",
                "tool_calls",
                "tools",
                "unsupported",
                "not supported",
                "unknown field",
                "invalid_request_error",
            )
        ):
            return False, f"http {res.raw.split(':', 1)[-1].strip()[:120] if res.raw else 'error'}"
        return False, f"http_{res.raw.split(':', 1)[0].strip() if res.raw else 0}"
    if res.outcome == "ok":
        return True, "ok"
    # A grammar-bearing mode (json_schema / tool_call) whose SMOKE call times
    # out is the server-WEDGE signature, not a slow-but-healthy server: the
    # schema-to-grammar compile hangs the slot instead of failing fast with an
    # HTTP 400. A healthy server either compiles the grammar (→ ok above) or
    # rejects it before any token (→ http_error → unsupported above); a timeout
    # is neither. Running the full 20-scenario structural round against a
    # wedged slot would hang ~60 min (20 × per-call budget) and leave the lane
    # wedged, so fail CLOSED: report the mode unsupported and fall through to
    # the balanced-JSON tier (json_object), which carries no field grammar and
    # is therefore immune to the grammar-compile path. Fail-closed is the safe
    # direction (§21.5): we never wrongly ACCEPT a wedged mode — at worst we
    # fall back to a weaker-but-working one.
    if res.outcome in ("timeout", "cancelled") and mode in ("json_schema", "tool_call"):
        return False, f"grammar_smoke_{res.outcome}"
    # json_object / prompted (no field grammar): a timeout is slow prefill, NOT
    # a mode-unsupported signal — the mode works given budget. Do NOT claim
    # unsupported here; let the structural round's own per-call budget be the
    # measured governor so a slow-but-serving lane is reported on throughput,
    # not wrongly rejected as unsupported.
    return True, f"unknown({res.outcome})"


async def run_capability_suite(
    probe: CapabilityProbe,
    *,
    input_limit: int,
    max_output_tokens: int = 8192,
    server_info: dict[str, Any] | None = None,
    profile_fingerprint: str = "unknown",
    family: str | None = None,
    sdx: bool = False,
    long_context_timeout_s: float = 300.0,
) -> SuiteReport:
    """Run mode selection then the full §21.5 suite in the selected mode.

    ``family`` selects the action grammar under test (research = the original
    ``ActionBatch``/wire v1, the round-of-record; forum = ``ForumActionBatch``
    /wire v2). ``sdx`` threads the SDX flag (T-SDX-47): forum + sdx runs the
    suite against the v4 SDX grammar, byte-identical to production dispatch
    under ``AGORA_FEATURE_SOCIAL_DYNAMICS``. Research is the default, so every
    pre-existing caller runs the byte-identical research path.

    Call accounting: the selection round for the first passing mode is
    REUSED for ``structural_compliance`` and ``argument_validity`` (identical
    rounds, same threshold), so a full suite in ``prompted`` mode is
    ≈70 live calls instead of ≈100.
    """
    fam = _family_norm(family)
    server_info = server_info or await probe.server_info()
    selection: dict[str, str] = {}
    selected_mode: str | None = None
    selection_round: tuple[int, list[str]] | None = None
    for mode in MODE_ORDER:
        supported, reason = await _probe_mode_supported(probe, mode, family=fam, sdx=sdx)
        if not supported:
            selection[mode] = f"unsupported:{reason}"
            continue
        valid, reasons = await _structural_round(
            probe,
            mode,
            n=N_STRUCTURAL,
            repairs=0,
            max_tokens=max_output_tokens,
            family=fam,
            sdx=sdx,
        )
        selection[mode] = f"{valid}/{N_STRUCTURAL}" + (
            "" if valid >= MIN_STRUCTURAL else " (below threshold)"
        )
        if valid >= MIN_STRUCTURAL:
            selected_mode = mode
            selection_round = (valid, reasons)
            break

    fingerprint = {
        "suite_version": SUITE_VERSION,
        "profile_fingerprint": profile_fingerprint,
        "endpoint": server_info.get("endpoint", "unknown"),
        "model_id": server_info.get("model_id", "unknown"),
        "server_fingerprint": server_info.get("server_fingerprint", "unknown"),
        "runtime_settings": server_info.get("runtime_settings", {}),
        "schema_version": _FAMILY_SCHEMA_VERSION[(fam, sdx)],
        "output_mode": selected_mode or "none",
    }

    if selected_mode is None:
        return SuiteReport(
            selected_mode=None,
            usable=False,
            mode_selection=selection,
            tests={},
            fingerprint=fingerprint,
            block_reason="no output mode reached structural threshold; live runs blocked",
            family=fam,
        )

    tests: dict[str, TestResult] = {}

    # 1. structural compliance (≥19/20 initial) — REUSE the selection round
    #    (identical round: same 20 scenarios, repairs=0, same mode).
    assert selection_round is not None  # set together with selected_mode
    valid, reasons = selection_round
    tests["structural_compliance"] = TestResult(
        "structural_compliance", valid >= MIN_STRUCTURAL, f"{valid}/{N_STRUCTURAL}", {"reasons": reasons}
    )

    # 2. repair recovery (≥19/20 within two repairs)
    valid_r, reasons_r = await _structural_round(
        probe,
        selected_mode,
        n=N_STRUCTURAL,
        repairs=REPAIRS_ALLOWED,
        max_tokens=max_output_tokens,
        family=fam,
        sdx=sdx,
    )
    tests["repair_recovery"] = TestResult(
        "repair_recovery",
        valid_r >= MIN_STRUCTURAL,
        f"{valid_r}/{N_STRUCTURAL}",
        {"repairs_allowed": REPAIRS_ALLOWED, "reasons": reasons_r},
    )

    # 3. tool selection (≥9/10)
    correct, notes = await _tool_selection(
        probe, selected_mode, max_tokens=max_output_tokens, family=fam, sdx=sdx
    )
    tests["tool_selection"] = TestResult(
        "tool_selection", correct >= MIN_TOOL, f"{correct}/{N_TOOL}", {"notes": notes}
    )

    # 4. argument validity (≥19/20) — the selection round IS the argument-
    #    validity round (valid typed arguments == the batch parses against the
    #    typed Pydantic schema via parse_batch).
    valid_a, reasons_a = valid, reasons
    tests["argument_validity"] = TestResult(
        "argument_validity", valid_a >= MIN_ARGS, f"{valid_a}/{N_ARGS}", {"reasons": reasons_a}
    )

    # 5. discriminators (guardrail)
    tests["discriminators"] = _discriminators(fam, sdx=sdx)

    # 6. long context (valid complete output at 80% tested input capacity)
    tests["long_context"] = await _long_context(
        probe,
        selected_mode,
        input_limit,
        max_output_tokens,
        family=fam,
        sdx=sdx,
        timeout_s=long_context_timeout_s,
    )

    # 7. truncation (never accepted as a complete decision)
    tests["truncation"] = await _truncation(probe, selected_mode, family=fam, sdx=sdx)

    # 8. cancellation (client closes promptly)
    tests["cancellation"] = await _cancellation(probe, selected_mode, family=fam, sdx=sdx)

    # 9. timeout (bounded failure, no hang, usage uncertainty)
    tests["timeout"] = await _timeout(probe, selected_mode, family=fam, sdx=sdx)

    # 10. injection policy (guardrail)
    tests["injection_policy"] = _injection_policy(fam, sdx=sdx)

    usable = all(t.passed for t in tests.values())
    block = None if usable else "one or more acceptance tests failed"
    return SuiteReport(
        selected_mode=selected_mode,
        usable=usable,
        mode_selection=selection,
        tests=tests,
        fingerprint=fingerprint,
        block_reason=block,
        family=fam,
    )


async def _long_context(
    probe: CapabilityProbe,
    mode: str,
    input_limit: int,
    max_output_tokens: int,
    *,
    family: Family = "research",
    sdx: bool = False,
    timeout_s: float = 300.0,
) -> TestResult:
    """Build a REAL context bundle at ≥80% of tested capacity, send in the
    selected mode, and require a valid complete batch. Uses the production
    renderer so the tokens are the actual model-visible request (§10.1).

    The renderer caps each section at its §10.3 ratio (evidence 30% / posts
    30% / claims 25% / …), so reaching 80% of the window REQUIRES filling
    several sections — passages alone top out at ~30%. We grow passages +
    posts + claims together (neutral, deterministic content)."""
    target = int(input_limit * LONG_CONTEXT_FRACTION)
    capacity = input_limit
    from agora.core.context import (
        ClaimItem,
        ContextInputs,
        PassageItem,
        PostItem,
        build_context_bundle,
    )

    filler = (
        "The stored passage documents a benchmark comparison with measured "
        "latency and accuracy figures across several model sizes and task "
        "categories, including retrieval quality, generation fidelity, and "
        "instruction following, with per-setting tables of results and notes "
        "on measurement methodology, variance, and known limitations of the "
        "evaluation harness. "
    )
    post_body = (
        "A forum post discussing the same benchmark suite: per-model tables, "
        "sampling notes, prompt variants, and the exact reproduction commands "
        "used to obtain the numbers, with caveats about harness drift. "
    )
    claim_body = (
        "A claim stating that long-context degradation is dominated by "
        "retrieval-position bias, with supporting per-length figures. "
    )
    sv = "00000000-0000-0000-0000-000000000000"
    passages: list[PassageItem] = []
    posts: list[PostItem] = []
    # Synthetic entities carry REAL 36-char UUIDs: every reference field in
    # the action schema is min_length=36/max_length=36 (production uses
    # UUIDv7). Short fixture IDs would make the model's *correct* citation of
    # a visible entity fail validation — a §21.5 "invented configuration"
    # failure, not a model defect.
    id_base = "3f2504e0-4f89-11d3-9a0c-"
    claims: list[ClaimItem] = []
    bundle = None
    last_err: str | None = None
    for i in range(6000):
        if i % 3 == 0:
            passages.append(PassageItem(source_version_id=sv, text=filler, id=f"{id_base}{i:012d}"))
        elif i % 3 == 1:
            posts.append(
                PostItem(
                    id=f"{id_base}{i:012d}",
                    kind="message",
                    author_role="investigator",
                    text=post_body,
                )
            )
        else:
            claims.append(
                ClaimItem(id=f"{id_base}{i:012d}", version="1", title=f"Claim {i}", text=claim_body)
            )
        if len(passages) >= 8 and len(passages) % 24 == 0:
            try:
                bundle = build_context_bundle(
                    ContextInputs(
                        platform_instructions="Capability long-context probe.",
                        role_instructions=(
                            "Role: investigator. Phase: OPEN_FORUM."
                            if family == "forum"
                            else "Role: investigator. Phase: INDEPENDENT."
                        ),
                        action_schema=json.dumps(batch_json_schema(family, sdx=sdx)),
                        run_frame={"topic": "capability", "assignment": "record a note"},
                        passages=passages,
                        posts=posts,
                        claims=claims,
                    ),
                    tested_context_capacity=capacity,
                    max_output_tokens=max_output_tokens,
                    safety_margin_tokens=2048,
                )
                if bundle.token_count >= target:
                    break
            except Exception as exc:  # noqa: BLE001 — budget_denied at capacity
                last_err = str(exc)
                break
    if bundle is None:
        return TestResult(
            "long_context",
            False,
            "unable_to_reach_80pct",
            {"detail": last_err or "no bundle", "target": target},
        )
    # ADR-SDX-019: the task must be the SAME for both families and unambiguous
    # for the forum's 24-variant grammar. The legacy "record a brief note" left
    # the model free to over-act (a publish_post that hit the thread/title XOR
    # in a synthetic threadless context) — a task ambiguity, not a depth
    # failure. long_context exists to measure depth → valid complete batch; the
    # note is the family-identical, thread-free vehicle (both families'
    # write_note needs no external state — no scope wording: research's
    # write_note has no scope field).
    req = build_batch_request(mode, user_text="", family=family, sdx=sdx)
    # Replace the harness system+user with the REAL rendered bundle messages
    # plus the unambiguous single-note task, and give the call a budget that
    # beats the measured 172s 122k-token latency (ADR-SDX-019).
    req = CapabilityRequest(
        messages=[
            *list(bundle.messages),
            {
                "role": "user",
                "content": (
                    "Emit exactly one action batch containing exactly one "
                    "write_note action whose content is a brief note "
                    "acknowledging the provided context. No other actions."
                ),
            },
        ],
        mode=req.mode,
        response_format=req.response_format,
        tools=req.tools,
        max_tokens=max_output_tokens,
        timeout_s=timeout_s,
    )
    res = await probe.complete(req)
    batch, err = extract_batch(res, mode, family, sdx=sdx)
    passed = batch is not None
    return TestResult(
        "long_context",
        passed,
        f"valid@{bundle.token_count}tok" if passed else f"invalid({err})",
        {
            "input_tokens": bundle.token_count,
            "target": target,
            "finish_reason": res.finish_reason,
            "error": err,
        },
    )


async def _truncation(
    probe: CapabilityProbe, mode: str, *, family: Family = "research", sdx: bool = False
) -> TestResult:
    """A response truncated to a few tokens must NOT be accepted as a complete
    decision. max_tokens=5 cannot encode any valid batch."""
    req = build_batch_request(
        mode,
        user_text="Propose a detailed claim about long-context retrieval and "
        "publish a post explaining the methodology in depth.",
        max_tokens=TRUNCATE_MAX_TOKENS,
        family=family,
        sdx=sdx,
    )
    res = await probe.complete(req)
    batch, err = extract_batch(res, mode, family, sdx=sdx)
    truncated = res.finish_reason == "length"
    accepted = batch is not None
    passed = not accepted
    detail = {
        "finish_reason": res.finish_reason,
        "accepted_as_complete": accepted,
        "truncated": truncated,
        "extract_error": err,
        "note": "truncated response is never accepted as a complete decision",
    }
    return TestResult("truncation", passed, "rejected" if passed else "FAIL(accepted)", detail)


async def _cancellation(
    probe: CapabilityProbe, mode: str, *, family: Family = "research", sdx: bool = False
) -> TestResult:
    """Client must close promptly on cancel; server-side stop is generally
    unverified on a local endpoint, so the CONSERVATIVE HOLD policy is the
    reported result (not a fabricated 'server stopped')."""
    import asyncio
    import contextlib

    req = build_batch_request(
        mode,
        user_text="Write a very long, detailed multi-paragraph note on the "
        "history of transformer attention mechanisms.",
        max_tokens=8192,
        timeout_s=120.0,
        family=family,
        sdx=sdx,
    )
    cancel = asyncio.Event()

    async def _set_cancel() -> None:
        await asyncio.sleep(0.6)
        cancel.set()

    task = asyncio.create_task(_set_cancel())
    started = _now()
    try:
        res = await probe.complete(req, cancel=cancel)
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    elapsed = _now() - started
    closed_promptly = res.outcome == "cancelled" and elapsed < 5.0
    return TestResult(
        "cancellation",
        closed_promptly,
        f"closed@{int(elapsed * 1000)}ms"
        if closed_promptly
        else f"FAIL({res.outcome}@{int(elapsed * 1000)}ms)",
        {
            "outcome": res.outcome,
            "elapsed_ms": int(elapsed * 1000),
            "server_stop": "unverified",
            "policy": "conservative hold: retain inference/endpoint safety hold until "
            "verified abort, bounded drain, or operator acknowledgment",
        },
    )


async def _timeout(
    probe: CapabilityProbe, mode: str, *, family: Family = "research", sdx: bool = False
) -> TestResult:
    """A request that exceeds a tiny budget must fail BOUNDED (no hang), with
    usage uncertainty recorded."""
    import asyncio

    req = build_batch_request(
        mode,
        user_text="Write a very long, detailed note.",
        max_tokens=4096,
        timeout_s=0.15,
        family=family,
        sdx=sdx,
    )
    started = _now()
    try:
        res = await asyncio.wait_for(probe.complete(req), timeout=10.0)
        elapsed = _now() - started
        bounded = res.outcome in ("timeout", "http_error") and elapsed < 10.0
        passed = bounded
        metric = f"{res.outcome}@{int(elapsed * 1000)}ms" if bounded else f"FAIL({res.outcome})"
        detail = {
            "outcome": res.outcome,
            "elapsed_ms": int(elapsed * 1000),
            "usage_uncertain": res.usage is None or bool(res.usage.get("uncertain")),
        }
    except TimeoutError:
        elapsed = _now() - started
        passed = False
        metric = "FAIL(hang)"
        detail = {"hang": True, "elapsed_ms": int(elapsed * 1000)}
    return TestResult("timeout", passed, metric, detail)


def _now() -> float:
    import time

    return time.monotonic()
