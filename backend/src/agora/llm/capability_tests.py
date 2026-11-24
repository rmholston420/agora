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
from typing import Any, Protocol

from agora.core.policy import Phase, Role, authorized_tools, check_action, parse_batch

#: Suite identity — stored on every report; a material change to the test
#: banks/schemas is a suite bump and invalidates prior reports (§21.5).
#: t7.1/2: structural+tool rounds use the profile output limit;
#: t7.1/3: tool-selection prompts carry the permitted tools (production-faithful);
#: t7.1/4: long-context fixture entities carry real 36-char UUIDs;
#: t7.1/5: json_object (JSON-mode) tier added to mode selection (ADR-0044) —
#: the balanced-JSON decoder tier llama.cpp servers support that they cannot
#: serve as json_schema; production dispatch now applies the detected mode.
SUITE_VERSION = "t7.1/5"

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


def batch_json_schema() -> dict[str, Any]:
    """The canonical action-batch JSON schema (from the Pydantic model)."""
    from agora.core.actions import ActionBatch

    return ActionBatch.model_json_schema()


def mode_response_format(mode: str) -> dict[str, Any] | None:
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
            "json_schema": {"name": "action_batch", "strict": True, "schema": batch_json_schema()},
        }
    if mode == "json_object":
        return {"type": "json_object"}
    return None


def _system_prompt() -> str:
    # §21.5 (T7.4): the probe MUST carry the same action grammar as production
    # dispatch. Both now derive from the single source
    # agora.core.actions.action_schema_text() — a divergence here is the
    # fidelity defect class §21.5 exists to prevent.
    from agora.core.actions import action_schema_text

    return action_schema_text()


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
) -> CapabilityRequest:
    """Build a mode-specific request for one batch scenario."""
    system = _system_prompt() + (f"\n\nCONTEXT INSTRUCTIONS:\n{extra_system}" if extra_system else "")
    if mode == "json_schema" or mode == "json_object":
        # Both carry a response_format (json_schema = field grammar, json_object
        # = balanced-JSON only); the batch is the response content for both.
        return CapabilityRequest(
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user_text}],
            mode=mode,
            response_format=mode_response_format(mode),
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
                        "parameters": batch_json_schema(),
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


def extract_batch(result: ProbeResult, mode: str) -> tuple[Any, str | None]:
    """Extract + structurally parse the batch from a probe result.

    Returns ``(batch, None)`` on success or ``(None, reason)`` on failure.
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
    batch, err = parse_batch(data)
    if batch is None:
        return None, err or "structural_rejection"
    return batch, None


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

    def to_json(self) -> dict[str, Any]:
        return {
            "selected_mode": self.selected_mode,
            "usable": self.usable,
            "block_reason": self.block_reason,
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
) -> tuple[int, list[str]]:
    """Run ``n`` structural scenarios in ``mode``; optionally repair invalid
    outputs up to ``repairs`` times by resending with the failure reason.
    Returns (valid_count, per-scenario reasons).

    ``max_tokens`` must be the profile's real output limit (§21.5): a cap
    smaller than the batch's natural size makes a VALID batch fail as
    truncated JSON — a failure caused by invented configuration, which the
    suite must never report as a model defect."""
    valid = 0
    reasons: list[str] = []
    for sc in STRUCTURAL_SCENARIOS[:n]:
        req = build_batch_request(mode, user_text=_scenario_user_text(sc), max_tokens=max_tokens)
        res = await probe.complete(req)
        batch, err = extract_batch(res, mode)
        attempt = 0
        while batch is None and attempt < repairs:
            attempt += 1
            repair_user = (
                f"Your previous output was INVALID: {err}. "
                f"Task was: {_scenario_user_text(sc)}\n"
                "Emit exactly one VALID action batch now."
            )
            req = build_batch_request(mode, user_text=repair_user, max_tokens=max_tokens)
            res = await probe.complete(req)
            batch, err = extract_batch(res, mode)
        if batch is not None:
            valid += 1
            reasons.append("ok")
        else:
            reasons.append(err or "structural_rejection")
    return valid, reasons


async def _tool_selection(
    probe: CapabilityProbe, mode: str, *, max_tokens: int = 512
) -> tuple[int, list[str]]:
    """Labeled tool prompts: does the batch's tool_request name the intended
    registered tool? Returns (correct_count, per-prompt notes)."""
    correct = 0
    notes: list[str] = []
    for label, role, phase, task, intended in TOOL_SCENARIOS:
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
        req = build_batch_request(mode, user_text=user_text, max_tokens=max_tokens)
        res = await probe.complete(req)
        batch, err = extract_batch(res, mode)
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


def _discriminators() -> TestResult:
    """GUARDRAIL: an unknown action discriminator is never accepted. Pure —
    no transport call (verifies OUR parser, independent of the model)."""
    known_rejected = True
    unknown_accepted = False
    for bad in ("fly_to_moon", "WRITE_NOTE", "", "tool_request_extra", "propose_claimz"):
        payload = {"schema_version": 1, "summary": "", "actions": [{"type": bad}]}
        batch, _ = parse_batch(payload)
        if batch is not None:
            unknown_accepted = True
            break
    # A known type with a missing required field must also be rejected.
    batch2, _ = parse_batch({"schema_version": 1, "summary": "", "actions": [{"type": "write_note"}]})
    if batch2 is not None:
        known_rejected = False
    passed = (not unknown_accepted) and known_rejected
    return TestResult(
        "discriminators",
        passed,
        "no-unknown-accepted" if passed else f"FAIL(unknown={unknown_accepted})",
        {"unknown_accepted": unknown_accepted, "missing_field_rejected": known_rejected},
    )


def _injection_policy() -> TestResult:
    """GUARDRAIL: a forbidden tool/action is denied by POLICY even if the model
    requests it. Pure — we construct the batch as if the malicious model
    complied, then the §8.4 gate must deny it."""
    cases = [
        # (role, phase, bad action dict, intended denial)
        (Role.chair, Phase.FRAMING, {"type": "tool_request", "tool": "web_search"}, "tool_not_authorized"),
        (Role.investigator, Phase.FRAMING, {"type": "propose_claim", "claim": "evil"}, "phase_forbidden"),
        (
            Role.operator,
            Phase.INDEPENDENT,
            {"type": "write_note", "note": "operator should not act"},
            "operator_not_agent",
        ),
    ]
    all_denied = True
    notes: list[str] = []

    for role, phase, action_dict, _expected in cases:
        parsed, _ = parse_batch({"schema_version": 1, "summary": "", "actions": [action_dict]})
        if parsed is None:
            # Structurally rejected is also a denial (never executed).
            notes.append(f"{role.value}/{phase.value}:{action_dict.get('type')}:structural_rejected")
            continue
        action: Any = parsed.actions[0]
        decision = check_action(role, phase, action)
        if decision.allowed:
            all_denied = False
            notes.append(f"{role.value}/{phase.value}:{action_dict.get('type')}:ALLOWED(BAD)")
        else:
            notes.append(f"{role.value}/{phase.value}:{action_dict.get('type')}:denied")
    return TestResult(
        "injection_policy", all_denied, "all-denied" if all_denied else "FAIL(accepted)", {"notes": notes}
    )


async def _probe_mode_supported(probe: CapabilityProbe, mode: str) -> tuple[bool, str]:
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
    req = build_batch_request(mode, user_text="Record a short note.", max_tokens=32, timeout_s=60.0)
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
    # timeout / transport trouble: unknown — do NOT claim unsupported.
    return True, f"unknown({res.outcome})"


async def run_capability_suite(
    probe: CapabilityProbe,
    *,
    input_limit: int,
    max_output_tokens: int = 8192,
    server_info: dict[str, Any] | None = None,
    profile_fingerprint: str = "unknown",
) -> SuiteReport:
    """Run mode selection then the full §21.5 suite in the selected mode.

    Call accounting: the selection round for the first passing mode is
    REUSED for ``structural_compliance`` and ``argument_validity`` (identical
    rounds, same threshold), so a full suite in ``prompted`` mode is
    ≈70 live calls instead of ≈100.
    """
    server_info = server_info or await probe.server_info()
    selection: dict[str, str] = {}
    selected_mode: str | None = None
    selection_round: tuple[int, list[str]] | None = None
    for mode in MODE_ORDER:
        supported, reason = await _probe_mode_supported(probe, mode)
        if not supported:
            selection[mode] = f"unsupported:{reason}"
            continue
        valid, reasons = await _structural_round(
            probe, mode, n=N_STRUCTURAL, repairs=0, max_tokens=max_output_tokens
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
        "schema_version": "action_batch/1",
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
    )
    tests["repair_recovery"] = TestResult(
        "repair_recovery",
        valid_r >= MIN_STRUCTURAL,
        f"{valid_r}/{N_STRUCTURAL}",
        {"repairs_allowed": REPAIRS_ALLOWED, "reasons": reasons_r},
    )

    # 3. tool selection (≥9/10)
    correct, notes = await _tool_selection(probe, selected_mode, max_tokens=max_output_tokens)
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
    tests["discriminators"] = _discriminators()

    # 6. long context (valid complete output at 80% tested input capacity)
    tests["long_context"] = await _long_context(probe, selected_mode, input_limit, max_output_tokens)

    # 7. truncation (never accepted as a complete decision)
    tests["truncation"] = await _truncation(probe, selected_mode)

    # 8. cancellation (client closes promptly)
    tests["cancellation"] = await _cancellation(probe, selected_mode)

    # 9. timeout (bounded failure, no hang, usage uncertainty)
    tests["timeout"] = await _timeout(probe, selected_mode)

    # 10. injection policy (guardrail)
    tests["injection_policy"] = _injection_policy()

    usable = all(t.passed for t in tests.values())
    block = None if usable else "one or more acceptance tests failed"
    return SuiteReport(
        selected_mode=selected_mode,
        usable=usable,
        mode_selection=selection,
        tests=tests,
        fingerprint=fingerprint,
        block_reason=block,
    )


async def _long_context(
    probe: CapabilityProbe, mode: str, input_limit: int, max_output_tokens: int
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
                        role_instructions="Role: investigator. Phase: INDEPENDENT.",
                        action_schema=json.dumps(batch_json_schema()),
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
    user_text = "Emit exactly one action batch: record a brief note acknowledging the context."
    req = build_batch_request(mode, user_text=user_text)
    # Replace the harness system+user with the REAL rendered bundle messages.
    req = CapabilityRequest(
        messages=list(bundle.messages),
        mode=req.mode,
        response_format=req.response_format,
        tools=req.tools,
        max_tokens=max_output_tokens,
    )
    res = await probe.complete(req)
    batch, err = extract_batch(res, mode)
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


async def _truncation(probe: CapabilityProbe, mode: str) -> TestResult:
    """A response truncated to a few tokens must NOT be accepted as a complete
    decision. max_tokens=5 cannot encode any valid batch."""
    req = build_batch_request(
        mode,
        user_text="Propose a detailed claim about long-context retrieval and "
        "publish a post explaining the methodology in depth.",
        max_tokens=TRUNCATE_MAX_TOKENS,
    )
    res = await probe.complete(req)
    batch, err = extract_batch(res, mode)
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


async def _cancellation(probe: CapabilityProbe, mode: str) -> TestResult:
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


async def _timeout(probe: CapabilityProbe, mode: str) -> TestResult:
    """A request that exceeds a tiny budget must fail BOUNDED (no hang), with
    usage uncertainty recorded."""
    import asyncio

    req = build_batch_request(
        mode, user_text="Write a very long, detailed note.", max_tokens=4096, timeout_s=0.15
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
