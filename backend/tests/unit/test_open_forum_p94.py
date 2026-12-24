"""P9.4 / ADR-0039 unit acceptance: open-forum composition + permissions.

Pure (no DB):
  - `validate_composition` for the `open_forum` mode (3-6 members, any role
    mix, no mandatory roles) — same issue strings the frontend mirror pins.
  - the `OPEN_FORUM` §14.4 permission surface: generic posts allowed for all
    five member roles; structured debate surface denied; the research tools
    authorized for all member roles; operator and system phases denied.
  - the cadence bucket math (pure): bucket rollover + stability.
"""

from __future__ import annotations

import uuid

import pytest

from agora.core import actions as A
from agora.core.policy import ALL_TOOLS, Phase, Role, authorized_tools, check_action
from agora.db.models import ProtocolRole, RoomMode
from agora.runtime.open_forum import cadence_bucket
from agora.services.composition import MemberSpec, validate_composition

MEMBER_ROLES = [Role.investigator, Role.critic, Role.auditor, Role.chair, Role.synthesizer]
NON_MEMBER_ROLES = [Role.operator]


def _members(roles: list[str]) -> list[MemberSpec]:
    return [MemberSpec(agent_id=f"agent-{r}-{i}", role=ProtocolRole(r)) for i, r in enumerate(roles, start=1)]


# --- composition (ADR-0039 §1) ----------------------------------------------------


@pytest.mark.parametrize(
    "roles",
    [
        ["investigator", "investigator", "investigator"],
        ["investigator", "critic", "chair"],
        ["investigator", "critic", "auditor", "synthesizer"],
        ["investigator", "critic", "auditor", "synthesizer", "chair"],
        ["investigator", "critic", "auditor", "synthesizer", "chair", "investigator"],
    ],
)
def test_open_forum_valid_compositions(roles: list[str]) -> None:
    assert validate_composition(RoomMode("open_forum"), _members(roles)) == []


def test_open_forum_no_mandatory_roles() -> None:
    # No framing obligation, no required auditor/synthesizer: three
    # investigators is a valid forum (research would reject the same room).
    assert validate_composition(RoomMode("open_forum"), _members(["investigator"] * 3)) == []
    assert validate_composition(RoomMode("research"), _members(["investigator"] * 3))


def test_single_seat_open_forum_opt_in() -> None:
    # EXP REQ 02 single_agent arm: 1 member valid only with the flag.
    assert validate_composition(RoomMode.open_forum, _members(["investigator"])) != []
    assert validate_composition(RoomMode.open_forum, _members(["investigator"]), single_seat=True) == []
    # Flag never relaxes research/debate floors or the 3-6 ceiling.
    assert validate_composition(RoomMode.research, _members(["investigator"]), single_seat=True) != []
    assert validate_composition(RoomMode.debate, _members(["investigator"]), single_seat=True) != []
    assert validate_composition(RoomMode.open_forum, _members(["investigator"] * 7), single_seat=True) != []


def test_open_forum_rejects_2_members() -> None:
    issues = validate_composition(RoomMode("open_forum"), _members(["investigator", "critic"]))
    assert issues == ["open_forum requires 3-6 members (got 2)"]


def test_open_forum_rejects_7_members() -> None:
    issues = validate_composition(
        RoomMode("open_forum"),
        _members(["investigator", "critic", "auditor", "synthesizer", "chair", "investigator", "critic"]),
    )
    assert "open_forum requires 3-6 members (got 7)" in issues


def test_open_forum_still_rejects_duplicate_agents() -> None:
    specs = [MemberSpec(agent_id="dup", role=ProtocolRole.investigator)] * 3
    issues = validate_composition(RoomMode("open_forum"), specs)
    assert any("listed twice" in i for i in issues)


def test_other_modes_unaffected_by_open_forum() -> None:
    # research still requires its mandatory roles (the new mode did not
    # relax them).
    issues = validate_composition(RoomMode("research"), _members(["investigator", "critic", "chair"]))
    assert issues


# --- OPEN_FORUM permission surface (ADR-0039 §3) ----------------------------------


def _post() -> A.Action:
    return A.PublishPost(
        new_thread_title="t",
        kind="finding",
        body="b",
        citations=[{"passage_id": "a" * 36, "relation": "supports"}],
    )


@pytest.mark.parametrize("role", MEMBER_ROLES)
def test_open_forum_generic_post_allowed_for_member_roles(role: Role) -> None:
    d = check_action(role, Phase.OPEN_FORUM, _post())
    assert d.allowed, f"{role} should post in OPEN_FORUM: {d}"


@pytest.mark.parametrize("role", NON_MEMBER_ROLES)
def test_open_forum_post_denied_for_operator(role: Role) -> None:
    d = check_action(role, Phase.OPEN_FORUM, _post())
    assert not d.allowed


@pytest.mark.parametrize("role", MEMBER_ROLES)
@pytest.mark.parametrize(
    "kind",
    [
        "propose_claim",
        "revise_claim",
        "withdraw_claim",
        "challenge_claim",
        "assess",
        "submit_synthesis",
    ],
)
def test_open_forum_structured_debate_surface_denied(kind: str, role: Role) -> None:
    d = check_action(role, Phase.OPEN_FORUM, _build(kind))
    assert not d.allowed, f"{kind} must be denied in OPEN_FORUM for {role}: {d}"


def _build(kind: str) -> A.Action:
    cid = uuid.uuid4().hex[:28] + "abcd1234"  # exactly 36 chars (field min=max=36)
    if kind == "propose_claim":
        return A.ProposeClaim(statement="s" * 10, confidence="medium")
    if kind == "challenge_claim":
        return A.ChallengeClaim(claim_id=cid, claim_version="1", objection_type="logic", rationale="r" * 10)
    if kind == "revise_claim":
        return A.ReviseClaim(
            claim_id=cid, expected_version="1", statement="s" * 10, confidence="high", rationale="r" * 10
        )
    if kind == "withdraw_claim":
        return A.WithdrawClaim(claim_id=cid, expected_version="1", rationale="r")
    if kind == "assess":
        return A.Assess(
            target_type="claim", target_id=cid, target_version="1", verdict="supported", rationale="r" * 10
        )
    if kind == "submit_synthesis":
        return A.SubmitSynthesis(synthesis=A.SynthesisRef(question="q" * 10))
    raise AssertionError(kind)


@pytest.mark.parametrize("role", MEMBER_ROLES)
def test_open_forum_research_tools_authorized(role: Role) -> None:
    assert authorized_tools(role, Phase.OPEN_FORUM) == ALL_TOOLS


def test_open_forum_operator_no_tools() -> None:
    assert authorized_tools(Role.operator, Phase.OPEN_FORUM) == frozenset()


@pytest.mark.parametrize("role", MEMBER_ROLES)
def test_open_forum_tool_request_allowed_for_member_roles(role: Role) -> None:
    d = check_action(role, Phase.OPEN_FORUM, A.ToolRequest(tool="web_search"))
    assert d.allowed, f"{role} tool_request must be allowed in OPEN_FORUM: {d}"


# --- cadence bucket math (ADR-0039 §4, pure) ---------------------------------------


def test_cadence_bucket_rollover() -> None:
    assert cadence_bucket(0, 60) == 0
    assert cadence_bucket(59, 60) == 0
    assert cadence_bucket(60, 60) == 1
    assert cadence_bucket(119, 60) == 1
    assert cadence_bucket(120, 60) == 2
    assert cadence_bucket(3601, 3600) == 1


def test_cadence_bucket_stability_within_bucket() -> None:
    # Re-ticks inside the same bucket map to the same ref (idempotent).
    assert cadence_bucket(61, 60) == cadence_bucket(119, 60)
    assert cadence_bucket(120, 60) != cadence_bucket(119, 60)


# Keep the import list honest (ActionBatch is part of the decision API surface).
def test_action_batch_importable() -> None:
    from agora.core.policy import ActionBatch

    assert ActionBatch is not None
