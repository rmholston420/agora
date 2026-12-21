"""T3.1 acceptance (spec §8, §14.3/§14.4, §12): Section 8 action schemas and
pure role/phase policy.

T-ACT-1: an invalid batch has no research effects (structural failure ->
  no per-action decisions; a later semantic rejection does not roll back
  earlier accepted actions).
T-ACT-2: exhaustive role/phase/action matrix rejects forbidden effects
  (every role x phase x action family is enumerated against the §14.4 table,
  including system-only phases and the operator role).
Plus: JSON round-trip / property tests for the discriminated union and
  batch constraints (structural layer).
"""

from __future__ import annotations

import uuid

import pytest
from pydantic import TypeAdapter, ValidationError

from agora.core import actions as A
from agora.core.policy import (
    ALL_TOOLS,
    LIBRARY_ONLY,
    BatchVerdict,
    Denial,
    Phase,
    Role,
    authorized_tools,
    check_action,
    decide_batch,
    format_batch_error,
)

CLAIM_ID = uuid.uuid4().hex[:28] + "abcd1234"  # exactly 36 chars (field min=max=36)

_ACTION_ADAPTER = TypeAdapter(A.Action)
_BATCH_ADAPTER = TypeAdapter(A.ActionBatch)


def _action(
    kind: str,
    **kw: object,
) -> A.Action:
    """Build a valid instance of each action type (shared fixture data)."""
    if kind == "submit_frame":
        return A.SubmitFrame(scope="scope")
    if kind == "publish_post":
        return A.PublishPost(
            new_thread_title="t",
            kind="finding",
            body="b",
            citations=[{"passage_id": "a" * 36, "relation": "supports"}],
        )
    if kind == "propose_claim":
        return A.ProposeClaim(statement="s" * 10, confidence="medium")
    if kind == "challenge_claim":
        return A.ChallengeClaim(
            claim_id=CLAIM_ID,
            claim_version="1",
            objection_type="logic",
            rationale="r" * 10,
        )
    if kind == "revise_claim":
        return A.ReviseClaim(
            claim_id=CLAIM_ID,
            expected_version="1",
            statement="s" * 10,
            confidence="high",
            rationale="r" * 10,
        )
    if kind == "withdraw_claim":
        return A.WithdrawClaim(claim_id=CLAIM_ID, expected_version="1", rationale="r")
    if kind == "assess":
        return A.Assess(
            target_type="claim",
            target_id=CLAIM_ID,
            target_version="1",
            verdict="supported",
            rationale="r" * 10,
        )
    if kind == "request_objection_resolution":
        return A.RequestObjectionResolution(
            objection_id=CLAIM_ID, proposed_disposition="accepted", rationale="r" * 10
        )
    if kind == "tool_request":
        return A.ToolRequest(tool=str(kw.get("tool", "web_search")))
    if kind == "write_note":
        return A.WriteNote(content="n")
    if kind == "submit_synthesis":
        return A.SubmitSynthesis(synthesis=A.SynthesisRef(question="q" * 10))
    if kind == "yield":
        return A.Yield(reason="done")
    raise AssertionError(kind)  # pragma: no cover


FAMILIES = [
    "submit_frame",
    "publish_post",
    "propose_claim",
    "revise_claim",
    "withdraw_claim",
    "challenge_claim",
    "assess",
    "request_objection_resolution",
    "submit_synthesis",
]
TOOL_NAMES = sorted(ALL_TOOLS)
ALL_PHASES = list(Phase)
ALL_ROLES = list(Role)


# --- JSON round-trip / property tests -----------------------------------------


@pytest.mark.parametrize("family", FAMILIES + ["tool_request", "write_note", "yield"])
def test_action_json_round_trip(family: str) -> None:
    act = _action(family)
    wire = act.model_dump_json()
    back = _ACTION_ADAPTER.validate_json(wire)
    assert back == act
    assert back.type == family


@pytest.mark.parametrize("family", FAMILIES + ["tool_request", "write_note", "yield"])
def test_batch_json_round_trip(family: str) -> None:
    batch = A.ActionBatch(summary="s", actions=[_action(family)])
    back = _BATCH_ADAPTER.validate_json(batch.model_dump_json())
    assert back == batch
    assert back.schema_version == 1


def test_batch_round_trip_multi_action() -> None:
    batch = A.ActionBatch(
        summary="s",
        actions=[_action("write_note"), _action("yield")],
    )
    back = _BATCH_ADAPTER.validate_json(batch.model_dump_json())
    assert back == batch


def test_unknown_action_type_rejected() -> None:
    with pytest.raises(ValidationError):
        _ACTION_ADAPTER.validate_python({"type": "teleport", "where": "moon"})


def test_unknown_field_rejected_on_action() -> None:
    # §8.1: no actor identity fields; unknown fields rejected.
    with pytest.raises(ValidationError):
        _ACTION_ADAPTER.validate_python({"type": "write_note", "content": "n", "actor_id": "agent-1"})


def test_unknown_field_rejected_on_batch() -> None:
    with pytest.raises(ValidationError):
        _BATCH_ADAPTER.validate_python({"summary": "s", "actions": [{"type": "yield"}], "extra": 1})


def test_batch_structural_constraints() -> None:
    # tool_request must be last
    with pytest.raises(ValidationError):
        A.ActionBatch(actions=[_action("tool_request"), _action("yield")])
    # yield + tool cannot coexist
    with pytest.raises(ValidationError):
        A.ActionBatch(actions=[_action("yield"), _action("tool_request")])
    # two tool requests
    with pytest.raises(ValidationError):
        A.ActionBatch(actions=[_action("write_note"), _action("tool_request"), _action("tool_request")])
    # synthesis must be sole
    with pytest.raises(ValidationError):
        A.ActionBatch(actions=[_action("write_note"), _action("submit_synthesis")])
    # empty batch
    with pytest.raises(ValidationError):
        A.ActionBatch(actions=[])
    # five actions
    with pytest.raises(ValidationError):
        A.ActionBatch(actions=[_action("write_note")] * 5)


# --- T-ACT-1: invalid batch has no research effects ----------------------------


def test_t_act_1_invalid_batch_no_effects() -> None:
    # Structural failure: 5 actions violates the 1-4 bound -> NO decisions at
    # all (the controller has nothing to evaluate, hence no effects).
    bad = {
        "summary": "s",
        "actions": [{"type": "write_note", "content": "n"}] * 5,
    }
    verdict: BatchVerdict = decide_batch(Role.investigator, Phase.INDEPENDENT, bad)
    assert verdict.structural is False
    assert verdict.decisions == ()
    assert verdict.accepted_count == 0


@pytest.mark.parametrize(
    "bad",
    [
        {"summary": "s", "actions": []},  # empty
        {"summary": "s", "actions": [{"type": "nope"}]},  # unknown type
        {
            "summary": "s",
            "actions": [{"type": "yield", "reason": "x"}, {"type": "tool_request", "tool": "t"}],
        },  # yield+tool
        {"summary": "s" * 601, "actions": [{"type": "yield"}]},  # summary > 600
        {"summary": "s", "actions": [{"type": "propose_claim", "statement": "short", "confidence": "x"}]},
    ],
)
def test_t_act_1_structural_variants(bad: dict[str, object]) -> None:
    v = decide_batch(Role.investigator, Phase.INDEPENDENT, bad)
    assert v.structural is False
    assert v.decisions == ()
    assert v.reason == "structural_rejection"


def test_t_act_1_later_rejection_does_not_rollback_earlier() -> None:
    # §8.3: a semantic rejection of a later action does not roll back
    # previously accepted actions. Investigator in INDEPENDENT: propose_claim
    # allowed, challenge_claim not (phase_forbidden).
    v = decide_batch(
        Role.investigator,
        Phase.INDEPENDENT,
        {
            "summary": "s",
            "actions": [
                {"type": "propose_claim", "statement": "s" * 10, "confidence": "medium"},
                {
                    "type": "challenge_claim",
                    "claim_id": CLAIM_ID,
                    "claim_version": "1",
                    "objection_type": "logic",
                    "rationale": "r" * 10,
                },
            ],
        },
    )
    assert v.structural is True
    assert len(v.decisions) == 2
    assert v.decisions[0].allowed is True
    assert v.decisions[1].allowed is False
    assert v.decisions[1].reason is Denial.phase_forbidden
    assert v.accepted_count == 1  # the first action stands


def test_denial_messages_never_leak_ids() -> None:
    # §8.4: unauthorized IDs MUST NOT leak hidden record contents through
    # error messages. The policy is pure — a rejected action's ID must not
    # appear anywhere in the denial.
    for role in ALL_ROLES:
        for phase in ALL_PHASES:
            d = check_action(role, phase, _action("challenge_claim"))
            if not d.allowed:
                assert CLAIM_ID not in d.message
                assert "claim" not in d.message or "claim" not in CLAIM_ID
            assert "<" not in d.message


# --- T-ACT-2: exhaustive role/phase/action matrix ------------------------------

# §14.4 verbatim ("Moderator" = chair; "Claim owner" = investigator — the only
# claim owners, ownership verified at commit time; "Assigned investigator/
# reviewer" = the investigator/critic/auditor role set).
MATRIX: dict[str, dict[Phase, set[Role]]] = {
    "submit_frame": {Phase.FRAMING: {Role.chair}},
    "publish_post": {
        Phase.FRAMING: {Role.chair},
        Phase.INDEPENDENT: {Role.investigator},
        Phase.CROSS_EXAM: {Role.investigator, Role.critic, Role.auditor},
        Phase.FOLLOWUP: {Role.investigator, Role.critic, Role.auditor},
        # ADR-0039: open forum — free discussion, every member role may post.
        Phase.OPEN_FORUM: {Role.investigator, Role.critic, Role.auditor, Role.chair, Role.synthesizer},
    },
    "propose_claim": {Phase.INDEPENDENT: {Role.investigator}, Phase.FOLLOWUP: {Role.investigator}},
    "revise_claim": {
        Phase.INDEPENDENT: {Role.investigator},
        Phase.CROSS_EXAM: {Role.investigator},
        Phase.FOLLOWUP: {Role.investigator},
    },
    "withdraw_claim": {
        Phase.INDEPENDENT: {Role.investigator},
        Phase.CROSS_EXAM: {Role.investigator},
        Phase.FOLLOWUP: {Role.investigator},
    },
    "challenge_claim": {
        Phase.CROSS_EXAM: {Role.investigator, Role.critic, Role.auditor},
        Phase.FOLLOWUP: {Role.critic, Role.auditor},
    },
    "assess": {Phase.CROSS_EXAM: {Role.auditor}, Phase.FOLLOWUP: {Role.auditor}},
    "request_objection_resolution": {
        Phase.CROSS_EXAM: {Role.investigator},
        Phase.FOLLOWUP: {Role.investigator},
    },
    "submit_synthesis": {Phase.SYNTHESIS: {Role.synthesizer}},
}

TOOLS_MATRIX: dict[Phase, dict[Role, set[str]]] = {
    Phase.FRAMING: {Role.chair: set(LIBRARY_ONLY)},
    Phase.INDEPENDENT: {Role.investigator: set(ALL_TOOLS)},
    Phase.CROSS_EXAM: {
        Role.investigator: set(ALL_TOOLS),
        Role.critic: set(ALL_TOOLS),
        Role.auditor: set(ALL_TOOLS),
    },
    Phase.FOLLOWUP: {
        Role.investigator: set(ALL_TOOLS),
        Role.critic: set(ALL_TOOLS),
        Role.auditor: set(ALL_TOOLS),
    },
    Phase.SYNTHESIS: {Role.synthesizer: set(LIBRARY_ONLY)},
    # ADR-0039: open forum — open participation, every member role gets the
    # research tools (a forum is discussion backed by evidence).
    Phase.OPEN_FORUM: {
        Role.investigator: set(ALL_TOOLS),
        Role.critic: set(ALL_TOOLS),
        Role.auditor: set(ALL_TOOLS),
        Role.chair: set(ALL_TOOLS),
        Role.synthesizer: set(ALL_TOOLS),
    },
    Phase.PUBLISH: {},
    Phase.DONE: {},
    Phase.AWAITING_OPERATOR: {},
}

AGENT_PHASES = {
    Phase.FRAMING,
    Phase.INDEPENDENT,
    Phase.CROSS_EXAM,
    Phase.FOLLOWUP,
    Phase.SYNTHESIS,
    Phase.OPEN_FORUM,
}
NON_OPERATOR_ROLES = [r for r in ALL_ROLES if r is not Role.operator]


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("role", ALL_ROLES)
@pytest.mark.parametrize("phase", ALL_PHASES)
def test_t_act_2_family_matrix(family: str, role: Role, phase: Phase) -> None:
    expected = MATRIX.get(family, {}).get(phase, set())
    allowed = expected if role in expected else set()
    d = check_action(role, phase, _action(family))
    assert d.allowed == (role in allowed) or (not allowed and d.allowed is False), (
        f"{family} {role} {phase}: allowed={d.allowed} expected={role in allowed}"
    )
    if not d.allowed:
        # operator always explains itself as operator_not_agent
        if role is Role.operator:
            assert d.reason is Denial.operator_not_agent
        elif phase in (Phase.PUBLISH, Phase.DONE, Phase.AWAITING_OPERATOR):
            assert d.reason is Denial.system_phase
        elif family not in MATRIX or phase not in MATRIX.get(family, {}):
            assert d.reason is Denial.phase_forbidden
        else:
            assert d.reason is Denial.role_forbidden


@pytest.mark.parametrize("tool", TOOL_NAMES)
@pytest.mark.parametrize("role", ALL_ROLES)
@pytest.mark.parametrize("phase", ALL_PHASES)
def test_t_act_2_tool_matrix(tool: str, role: Role, phase: Phase) -> None:
    expected = TOOLS_MATRIX.get(phase, {}).get(role, set())
    d = check_action(role, phase, _action("tool_request", tool=tool))
    assert d.allowed == (tool in expected), f"tool {tool} {role} {phase}: {d}"
    if (
        not d.allowed
        and role is not Role.operator
        and phase
        not in (
            Phase.PUBLISH,
            Phase.DONE,
            Phase.AWAITING_OPERATOR,
        )
    ):
        assert d.reason in (Denial.tool_not_authorized, Denial.role_forbidden), d


@pytest.mark.parametrize("kind", ["write_note", "yield"])
@pytest.mark.parametrize("role", ALL_ROLES)
@pytest.mark.parametrize("phase", ALL_PHASES)
def test_t_act_2_note_yield_matrix(kind: str, role: Role, phase: Phase) -> None:
    d = check_action(role, phase, _action(kind))
    if role is Role.operator:
        assert not d.allowed and d.reason is Denial.operator_not_agent
    elif phase not in AGENT_PHASES:
        assert not d.allowed and d.reason is Denial.system_phase
    else:
        assert d.allowed, f"{kind} {role} {phase}: {d}"


def test_t_act_2_authorized_tools_matrix_exact() -> None:
    for phase, per_role in TOOLS_MATRIX.items():
        for role in ALL_ROLES:
            assert authorized_tools(role, phase) == frozenset(per_role.get(role, set())), (role, phase)


def test_system_phases_reject_everything() -> None:
    """§14.1/§14.5: PUBLISH is system-controlled; DONE/AWAITING_OPERATOR are
    terminal — no agent action of ANY kind is valid."""
    for phase in (Phase.PUBLISH, Phase.DONE, Phase.AWAITING_OPERATOR):
        for role in NON_OPERATOR_ROLES:
            for family in FAMILIES + ["write_note", "yield"]:
                assert not check_action(role, phase, _action(family)).allowed
            for tool in TOOL_NAMES:
                assert not check_action(role, phase, _action("tool_request", tool=tool)).allowed


def test_operator_never_acts_through_schema() -> None:
    """§14.4: operator commands are separately authenticated."""
    for phase in ALL_PHASES:
        for family in FAMILIES + ["write_note", "yield"]:
            d = check_action(Role.operator, phase, _action(family))
            assert not d.allowed and d.reason is Denial.operator_not_agent


def test_consequential_action_default_deny_matrix() -> None:
    """P9.7 / ADR-0042 acceptance 1: ``consequential_action`` is excluded from
    EVERY phase and EVERY role by default (default-deny, SEC-7/SEC-8). In an
    agent phase the stable reason is ``consequential_not_authorized`` (the
    operator's exact-call approval — not the matrix — is the only authority);
    in a system phase the earlier ``system_phase`` rule (or the operator rule)
    fires first, which is also a denial."""
    act = A.ConsequentialAction(action_handle="@file_ticket", args={"subject": "hi"})
    for role in ALL_ROLES:
        for phase in ALL_PHASES:
            d = check_action(role, phase, act)
            assert not d.allowed, (role, phase)
            if role is Role.operator:
                assert d.reason is Denial.operator_not_agent, (role, phase)
            elif phase in (Phase.PUBLISH, Phase.DONE, Phase.AWAITING_OPERATOR):
                assert d.reason is Denial.system_phase, (role, phase)
            else:
                assert d.reason is Denial.consequential_not_authorized, (role, phase)


# --- T8.2 live-run defect: format_batch_error (repair feedback) -----------------


def test_format_batch_error_invalid_json() -> None:
    # The exact run-2 failure class: submit_synthesis emitted truncated JSON
    # (finish_reason=stop but "expected , or ]"). The diagnosis must carry the
    # JSON decoder's offset + context so the repair can fix the real char.
    broken = '{"summary": "ok", "actions": [{"type": "submit_synthesis", "title": "X"'
    msg = format_batch_error(broken)
    assert msg is not None
    assert "NOT valid JSON" in msg
    assert "Expecting" in msg or "," in msg  # decoder's specific complaint
    assert broken[:40] in msg  # the broken head is shown back to the model


def test_format_batch_error_schema_rejection() -> None:
    # Valid JSON, but an action with a field the schema rejects -> the exact
    # field path must appear in the diagnosis.
    bad = '{"actions": [{"type": "write_note", "body": "short"}]}'
    msg = format_batch_error(bad)
    assert msg is not None
    assert "action-batch schema" in msg
    assert "write_note" in msg or "actions" in msg


def test_format_batch_error_valid_batch_returns_none() -> None:
    # A structurally valid batch has nothing to feed back.
    good = '{"actions": [{"type": "yield"}]}'
    assert format_batch_error(good) is None


# --- T8.4: assess verdict<->target_type rule is model-visible -----------------
#
# RERUN 2's invalid_output census: ~3x were the assess cross-field rule
# (verdict must match target_type) that lives ONLY as a Pydantic validator and
# is invisible in the JSON schema the model is shown. The fix has two halves:
# (a) the validator enforces the rule (already true — pinned here so it cannot
# regress), and (b) the rule text is in action_schema_text() so the model knows
# it UP FRONT instead of discovering it via rejection.


def _assess(target_type: str, verdict: str) -> dict:
    return {
        "type": "assess",
        "target_type": target_type,
        "target_id": CLAIM_ID,
        "verdict": verdict,
        "rationale": "A clear, specific rationale that is long enough to pass the minimum length constraint.",
    }


@pytest.mark.parametrize(
    ("target_type", "verdict"),
    [
        ("claim", "supported"),
        ("claim", "partially_supported"),
        ("claim", "not_supported"),
        ("evidence", "supported"),
        ("evidence", "not_supported"),
        ("objection", "upheld"),
        ("objection", "dismissed"),
    ],
)
def test_assess_valid_verdict_for_target_type(target_type: str, verdict: str) -> None:
    _ACTION_ADAPTER.validate_python(_assess(target_type, verdict))


@pytest.mark.parametrize(
    ("target_type", "verdict"),
    [
        ("claim", "upheld"),
        ("claim", "dismissed"),
        ("evidence", "upheld"),
        ("evidence", "dismissed"),
        ("objection", "supported"),
        ("objection", "partially_supported"),
        ("objection", "not_supported"),
    ],
)
def test_assess_invalid_verdict_for_target_type(target_type: str, verdict: str) -> None:
    with pytest.raises(ValidationError):
        _ACTION_ADAPTER.validate_python(_assess(target_type, verdict))


def test_action_schema_text_teaches_assess_verdict_rule() -> None:
    """(b) the model is TOLD the verdict<->target_type mapping up front."""
    text = A.action_schema_text()
    assert "assess" in text
    assert "target_type" in text
    # claim/evidence -> the support-scale verdicts
    assert "supported" in text
    assert "partially_supported" in text
    assert "not_supported" in text
    # objection -> upheld/dismissed
    assert "upheld" in text
    assert "dismissed" in text


def test_action_schema_text_teaches_citation_discipline() -> None:
    """Finding 3 (§23.3): the model is TOLD to cite evidence on every claim.

    The `citations`/`evidence` fields existed on the schema but were never
    prompted, so agents emitted un-cited claims and posts. The instruction
    lives in action_schema_text() — the single source — so probe and
    production dispatch both carry it in lockstep (§21.5).
    """
    text = A.action_schema_text()
    # the discipline is stated
    assert "Citation discipline" in text
    # both the claim and post fields are named
    assert "'propose_claim'" in text
    assert "'publish_post'" in text
    assert "'citations'" in text
    assert "passage_id" in text
    # the no-fabrication rule
    assert "Never invent a passage_id" in text


def test_capability_probe_carries_citation_text() -> None:
    """Lockstep: the §21.5 probe system prompt must contain the SAME
    citation text production dispatch sends (no probe/production drift).

    capability_tests._system_prompt() delegates to action_schema_text(), so
    both carry the citation instruction by construction — this pins that the
    delegation (and the text) survives refactors.
    """
    from agora.llm import capability_tests as CT

    probe = CT._system_prompt()
    assert "Citation discipline" in probe
    assert "Never invent a passage_id" in probe
    # probe and production must be byte-identical on the grammar source
    assert probe == A.action_schema_text()
