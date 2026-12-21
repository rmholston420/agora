"""SOC-1 unit tests: core/social.py + core/ballots.py (pure, no I/O, no
:8090, no DB). Covers the SOC-1 packet acceptance matrix: exact-integer
ballot closure edges, infeasible quorum, window boundaries, proposal state
machine, action-eligibility matrix, role-flag defaults, and payload
validator bounds.
"""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta

import pytest

from agora.core import ballots as b
from agora.core import social as s

# ---------------------------------------------------------------------------
# Policy defaults (SOC 4.1)
# ---------------------------------------------------------------------------


def test_policy_defaults_exact_values() -> None:
    p = s.default_policy()
    assert p["auto_renew"] is False
    assert p["session_max_wall_seconds"] == 3600
    assert p["session_max_tokens"] == 50_000
    assert p["session_max_activations"] == 12
    assert p["session_max_tool_calls"] == 0
    assert p["global_social_tokens_per_utc_day"] == 200_000
    assert p["room_social_tokens_per_utc_day"] == 200_000
    assert p["agent_social_tokens_per_utc_day"] == 100_000
    assert p["ballot_min_participation"] == 3
    assert p["ballot_approval_fraction"] == (2, 3)
    assert p["proposal_vote_rationale_chars"] == (10, 2000)
    assert p["social_decisions_per_activation"] == 3
    assert p["thread_activations_per_15_minutes"] == 6
    assert p["causal_activation_depth_max"] == 6
    assert p["proposal_ballot_duration_seconds"] == 86_400
    # the fraction is an EXACT integer pair (SOC 10.3), never a float
    assert isinstance(p["ballot_approval_fraction"], tuple)
    num, den = p["ballot_approval_fraction"]
    assert isinstance(num, int) and isinstance(den, int)


def test_policy_default_copy_is_independent() -> None:
    a, c = s.default_policy(), s.default_policy()
    a["auto_renew"] = True
    assert c["auto_renew"] is False


# ---------------------------------------------------------------------------
# Role flags (SOC 4.2)
# ---------------------------------------------------------------------------


def test_participant_defaults_all_except_use_web() -> None:
    flags = s.participant_permissions(None)
    assert flags == s.PARTICIPANT_DEFAULT_PERMISSIONS
    assert s.PermissionFlag.USE_WEB not in flags
    assert s.PermissionFlag.VOTE in flags
    assert s.PermissionFlag.USE_LIBRARY in flags


def test_participant_explicit_boots_apply() -> None:
    flags = s.participant_permissions({"post": False, "use_web": True})
    assert s.PermissionFlag.POST not in flags
    assert s.PermissionFlag.USE_WEB in flags
    assert s.PermissionFlag.VOTE in flags  # default retained


def test_observer_permits_nothing() -> None:
    for flag in s.PermissionFlag:
        assert s.role_allows(s.ForumRole.OBSERVER, None, flag) is False
    assert s.role_allows(s.ForumRole.PARTICIPANT, None, s.PermissionFlag.VOTE) is True


# ---------------------------------------------------------------------------
# Run kind / forum phase cross-field (SOC 3.1, Option A)
# ---------------------------------------------------------------------------


def test_forum_phase_cross_field_constraint() -> None:
    assert s.forum_phase_valid(s.RunKind.FORUM_SESSION, "FORUM") is True
    assert s.forum_phase_valid(s.RunKind.FORUM_SESSION, "FORUM_CLOSING") is True
    assert s.forum_phase_valid(s.RunKind.FORUM_SESSION, "DONE") is True
    assert s.forum_phase_valid(s.RunKind.FORUM_SESSION, "INDEPENDENT") is False
    assert s.forum_phase_valid(s.RunKind.RESEARCH_PROTOCOL, "INDEPENDENT") is True
    assert s.forum_phase_valid(s.RunKind.RESEARCH_PROTOCOL, "FORUM") is False
    # Option A: OPEN_FORUM is NOT a forum phase
    assert "OPEN_FORUM" not in s.FORUM_PHASE_VALUES


def test_forum_agent_phases_exclude_closing_and_done() -> None:
    assert frozenset({s.ForumPhase.FORUM}) == s.FORUM_AGENT_PHASES


# ---------------------------------------------------------------------------
# Action eligibility (SOC 4.2 / 6.1 / ADR-0061 row 8)
# ---------------------------------------------------------------------------

PART = s.ForumRole.PARTICIPANT


def test_social_actions_denied_in_every_research_phase() -> None:
    for phase in ("FRAMING", "INDEPENDENT", "PUBLISH", "CROSS_EXAM", "FOLLOWUP", "SYNTHESIS", "DONE"):
        allowed, code = s.forum_action_allowed(
            "cast_ballot", kind=s.RunKind.RESEARCH_PROTOCOL, phase=phase, role=PART, permissions=None
        )
        assert allowed is False
        assert code is s.DenialCode.NOT_A_FORUM_SESSION


def test_shared_families_in_research_defer_to_base_policy() -> None:
    for action in ("publish_post", "write_note", "tool_request", "yield"):
        allowed, code = s.forum_action_allowed(
            action, kind=s.RunKind.RESEARCH_PROTOCOL, phase="INDEPENDENT", role=PART, permissions=None
        )
        assert allowed is True
        assert code is None


def test_closing_and_done_dispatch_nothing() -> None:
    for phase in ("FORUM_CLOSING", "DONE"):
        for action in sorted(s.FORUM_ACTIONS):
            allowed, code = s.forum_action_allowed(
                action, kind=s.RunKind.FORUM_SESSION, phase=phase, role=PART, permissions=None
            )
            assert allowed is False, (phase, action)
            assert code is s.DenialCode.PHASE_NOT_AGENT_DISPATCHABLE


def test_forum_action_matrix() -> None:
    # FORUM + participant defaults: posting/reacting/voting allowed...
    for action, flag in (
        ("publish_post", s.PermissionFlag.POST),
        ("set_reaction", s.PermissionFlag.REACT),
        ("cast_ballot", s.PermissionFlag.VOTE),
        ("create_proposal", s.PermissionFlag.PROPOSE),
    ):
        allowed, code = s.forum_action_allowed(
            action, kind=s.RunKind.FORUM_SESSION, phase="FORUM", role=PART, permissions=None
        )
        assert (allowed, code) == (True, None), action
        # ...until the flag is booted
        allowed, code = s.forum_action_allowed(
            action,
            kind=s.RunKind.FORUM_SESSION,
            phase="FORUM",
            role=PART,
            permissions={flag.value: False},
        )
        assert (allowed, code) == (False, s.DenialCode.MISSING_PERMISSION), action
    # flagless families need only participation
    for action in ("forum_read", "write_note", "yield", "tool_request", "set_subscription"):
        allowed, code = s.forum_action_allowed(
            action, kind=s.RunKind.FORUM_SESSION, phase="FORUM", role=PART, permissions=None
        )
        assert (allowed, code) == (True, None), action


def test_observer_denied_in_forum() -> None:
    allowed, code = s.forum_action_allowed(
        "publish_post",
        kind=s.RunKind.FORUM_SESSION,
        phase="FORUM",
        role=s.ForumRole.OBSERVER,
        permissions=None,
    )
    assert (allowed, code) == (False, s.DenialCode.MISSING_PERMISSION)


def test_unknown_forum_action_denied() -> None:
    allowed, code = s.forum_action_allowed(
        "assess_claim", kind=s.RunKind.FORUM_SESSION, phase="FORUM", role=PART, permissions=None
    )
    assert (allowed, code) == (False, s.DenialCode.UNKNOWN_FORUM_ACTION)


def test_forum_actions_excludes_research_specific() -> None:
    assert "assess_claim" not in s.FORUM_ACTIONS
    assert "publish_post" in s.SHARED_WITH_RESEARCH
    assert "cast_ballot" in s.FORUM_ONLY_ACTIONS


# ---------------------------------------------------------------------------
# Proposal lifecycle (SOC 10.1)
# ---------------------------------------------------------------------------


def test_revise_only_from_terminal_deliberation_states() -> None:
    assert s.proposal_can_revise(s.ProposalState.REJECTED, execution=s.ExecutionState.NONE) is True
    assert s.proposal_can_revise(s.ProposalState.EXPIRED, execution=s.ExecutionState.NONE) is True
    assert s.proposal_can_revise(s.ProposalState.RECOMMENDED, execution=s.ExecutionState.NONE) is True
    # pending/consumed launch authorization blocks revision
    for ex in (s.ExecutionState.AWAITING_OPERATOR, s.ExecutionState.AUTHORIZED, s.ExecutionState.LAUNCHED):
        assert s.proposal_can_revise(s.ProposalState.RECOMMENDED, execution=ex) is False
    # non-terminal states never revise
    non_terminal = (
        s.ProposalState.DRAFT,
        s.ProposalState.DISCUSSION,
        s.ProposalState.BALLOT_OPEN,
        s.ProposalState.WITHDRAWN,
    )
    for st in non_terminal:
        assert s.proposal_can_revise(st, execution=s.ExecutionState.NONE) is False
    # consumed terminal executions do not block
    assert s.proposal_can_revise(s.ProposalState.REJECTED, execution=s.ExecutionState.CANCELLED) is True


def test_withdrawal_blocked_by_open_ballot() -> None:
    assert s.proposal_can_withdraw(s.ProposalState.DRAFT, has_open_ballot=False) is True
    assert s.proposal_can_withdraw(s.ProposalState.DISCUSSION, has_open_ballot=False) is True
    assert s.proposal_can_withdraw(s.ProposalState.DISCUSSION, has_open_ballot=True) is False
    assert s.proposal_can_withdraw(s.ProposalState.RECOMMENDED, has_open_ballot=False) is False


def test_open_ballot_blocks_edits() -> None:
    assert s.proposal_can_edit(s.ProposalState.DRAFT, has_open_ballot=False) is True
    assert s.proposal_can_edit(s.ProposalState.DISCUSSION, has_open_ballot=True) is False
    assert s.proposal_can_edit(s.ProposalState.BALLOT_OPEN, has_open_ballot=True) is False
    assert s.proposal_can_edit(s.ProposalState.REJECTED, has_open_ballot=False) is False


def test_submit_only_from_draft() -> None:
    assert s.proposal_submit_ok(s.ProposalState.DRAFT) is True
    assert s.proposal_submit_ok(s.ProposalState.DISCUSSION) is False


# ---------------------------------------------------------------------------
# Session controls (SOC 3.3)
# ---------------------------------------------------------------------------


def test_control_eligibility_matrix() -> None:
    ce = s.control_eligibility
    assert ce("pause", room_status="active", nonterminal_session_exists=True) == (True, None)
    assert ce("pause", room_status="paused", nonterminal_session_exists=False) == (False, None)
    assert ce("resume", room_status="paused", nonterminal_session_exists=False) == (True, None)
    assert ce("resume", room_status="active", nonterminal_session_exists=True) == (False, None)
    assert ce("step", room_status="paused", nonterminal_session_exists=True) == (True, None)
    assert ce("step", room_status="active", nonterminal_session_exists=True) == (
        False,
        s.DenialCode.ROOM_NOT_PAUSED,
    )
    assert ce("step", room_status="paused", nonterminal_session_exists=False) == (
        False,
        s.DenialCode.NO_ACTIVE_SESSION,
    )
    assert ce("stop", room_status="paused", nonterminal_session_exists=True) == (True, None)
    assert ce("stop", room_status="archived", nonterminal_session_exists=False) == (False, None)
    assert ce("archive", room_status="active", nonterminal_session_exists=True) == (True, None)
    assert ce("archive", room_status="archived", nonterminal_session_exists=False) == (False, None)


def test_renewal_requires_auto_renew_and_no_hold_and_terminal_prior() -> None:
    r = s.session_can_renew
    assert r(renewal_hold_reason=None, auto_renew=True, prior_session_terminal=True) is True
    assert r(renewal_hold_reason=None, auto_renew=False, prior_session_terminal=True) is False
    assert r(renewal_hold_reason="operator_stop", auto_renew=True, prior_session_terminal=True) is False
    assert r(renewal_hold_reason=None, auto_renew=True, prior_session_terminal=False) is False


# ---------------------------------------------------------------------------
# Payload validators (SOC 6.1)
# ---------------------------------------------------------------------------


def _valid_post() -> dict[str, object]:
    return {
        "thread_id": "t1",
        "body": "hello",
        "kind": "comment",
        "intent": "discussion",
        "tags": ["a"],
        "mentions": [],
    }


def test_publish_post_valid() -> None:
    assert s.validate_publish_post(_valid_post()) is None
    assert s.validate_publish_post({**_valid_post(), "thread_id": None, "new_thread_title": "new"}) is None


def test_publish_post_xor() -> None:
    p = _valid_post()
    p.pop("thread_id")
    assert s.validate_publish_post(p) is s.DenialCode.PAYLOAD_XOR_VIOLATION  # neither
    p2 = _valid_post()
    p2["new_thread_title"] = "t"
    assert s.validate_publish_post(p2) is s.DenialCode.PAYLOAD_XOR_VIOLATION  # both


def test_publish_post_bounds() -> None:
    p = {**_valid_post(), "thread_id": None, "new_thread_title": "x" * 201}
    assert s.validate_publish_post(p) is s.DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    p = _valid_post()
    p["body"] = ""
    assert s.validate_publish_post(p) is s.DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    p = _valid_post()
    p["kind"] = "finding"
    assert s.validate_publish_post(p) is s.DenialCode.POST_KIND_NOT_AGENT
    p = _valid_post()
    p["intent"] = "support"
    assert s.validate_publish_post(p) is s.DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    p = _valid_post()
    p["tags"] = ["t"] * 7
    assert s.validate_publish_post(p) is s.DenialCode.PAYLOAD_TOO_MANY
    p = _valid_post()
    p["tags"] = ["x" * 33]
    assert s.validate_publish_post(p) is s.DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    p = _valid_post()
    p["mentions"] = ["a", "b", "c", "d"]
    assert s.validate_publish_post(p) is s.DenialCode.PAYLOAD_TOO_MANY


def _valid_proposal() -> dict[str, object]:
    return {
        "title": "t" * 10,
        "question": "q" * 30,
        "motivation": "m" * 10,
        "expected_value": "e" * 10,
        "scope": "s" * 10,
        "suggested_method": "me" * 10,
        "known_objections": [],
        "evidence_refs": [],
        "requested_mode": "research",
        "suggested_agent_handles": [],
        "requested_outcome": "o" * 10,
    }


def test_proposal_payload_valid() -> None:
    assert s.validate_proposal_payload(_valid_proposal()) is None


def test_proposal_payload_bounds() -> None:
    p = _valid_proposal()
    p["title"] = "t" * 201
    assert s.validate_proposal_payload(p) is s.DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    p = _valid_proposal()
    p["question"] = "q" * 19  # min 20
    assert s.validate_proposal_payload(p) is s.DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    p = _valid_proposal()
    p["known_objections"] = ["o" * 1001]
    assert s.validate_proposal_payload(p) is s.DenialCode.PAYLOAD_FIELD_OUT_OF_BOUNDS
    p = _valid_proposal()
    p["known_objections"] = ["o"] * 7
    assert s.validate_proposal_payload(p) is s.DenialCode.PAYLOAD_TOO_MANY
    p = _valid_proposal()
    p["evidence_refs"] = list(range(13))
    assert s.validate_proposal_payload(p) is s.DenialCode.PAYLOAD_TOO_MANY
    p = _valid_proposal()
    p["suggested_agent_handles"] = ["h"] * 7
    assert s.validate_proposal_payload(p) is s.DenialCode.PAYLOAD_TOO_MANY
    p = _valid_proposal()
    p["requested_mode"] = "debate_mode"
    assert s.validate_proposal_payload(p) is s.DenialCode.PAYLOAD_BAD_MODE


# ---------------------------------------------------------------------------
# Ballot closure (SOC 10.2 / 10.3) — exact integer math
# ---------------------------------------------------------------------------

POLICY_2_3 = b.BallotPolicy(3, (2, 3))


def _tally(approve: int, reject: int, abstain: int, electorate: int = 10) -> b.BallotTally:
    return b.BallotTally(approve=approve, reject=reject, abstain=abstain, electorate_size=electorate)


def test_closure_recommended_exactly_at_threshold() -> None:
    # 4 approve / 2 reject = 4/6 = 2/3 exactly -> RECOMMENDED
    r = b.evaluate_closure(_tally(4, 2, 0), POLICY_2_3)
    assert r.outcome is b.BallotOutcome.RECOMMENDED
    assert (r.participation, r.decisive) == (6, 6)


def test_closure_rejected_just_below_threshold() -> None:
    # 5 approve / 3 reject = 5/8 < 2/3 -> REJECTED (float 0.625 rounds
    # neither way; integer math: 5*3=15 < 8*2=16)
    r = b.evaluate_closure(_tally(5, 3, 0), POLICY_2_3)
    assert r.outcome is b.BallotOutcome.REJECTED
    # 7/9 = 0.777 > 2/3 -> RECOMMENDED (7*3=21 >= 9*2=18)
    r = b.evaluate_closure(_tally(7, 2, 0), POLICY_2_3)
    assert r.outcome is b.BallotOutcome.RECOMMENDED


def test_closure_abstain_only_is_expired() -> None:
    # quorum met by abstains but zero decisive -> EXPIRED
    r = b.evaluate_closure(_tally(0, 0, 5), POLICY_2_3)
    assert r.outcome is b.BallotOutcome.EXPIRED


def test_closure_below_quorum_is_expired_even_if_unanimous() -> None:
    r = b.evaluate_closure(_tally(2, 0, 0), POLICY_2_3)  # participation 2 < 3
    assert r.outcome is b.BallotOutcome.EXPIRED


def test_closure_quorum_met_threshold_unmet_is_rejected() -> None:
    # 3 approve / 3 reject: quorum met (6 >= 3), threshold unmet (9 < 12)
    r = b.evaluate_closure(_tally(3, 3, 0), POLICY_2_3)
    assert r.outcome is b.BallotOutcome.REJECTED


def test_closure_payload_is_immutable_and_exact() -> None:
    r = b.evaluate_closure(_tally(4, 2, 1, electorate=9), POLICY_2_3)
    assert r.electorate_size == 9
    assert r.min_participation == 3
    assert r.approval_fraction == (2, 3)
    assert b.CLOSURE_PAYLOAD_FIELDS == (
        "outcome",
        "participation",
        "decisive",
        "electorate_size",
        "min_participation",
        "approval_fraction",
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        r.outcome = b.BallotOutcome.REJECTED  # type: ignore[misc]


def test_policy_rejects_bad_fraction() -> None:
    with pytest.raises(ValueError):
        b.BallotPolicy(3, (0, 3))
    with pytest.raises(ValueError):
        b.BallotPolicy(3, (4, 3))
    with pytest.raises(ValueError):
        b.BallotPolicy(0, (2, 3))


def test_opening_feasible_rejects_over_quorum() -> None:
    ok, code = b.opening_feasible(3, POLICY_2_3)
    assert ok is True and code is None
    ok, code = b.opening_feasible(2, POLICY_2_3)
    assert ok is False and code is s.DenialCode.QUORUM_INFEASIBLE


def test_window_boundaries_inclusive_start_exclusive_end() -> None:
    assert b.window_accepts(10.0, 10.0, 20.0) is True
    assert b.window_accepts(10.1, 10.0, 20.0) is True
    assert b.window_accepts(20.0, 10.0, 20.0) is False
    assert b.window_accepts(9.9, 10.0, 20.0) is False


def test_vote_rationale_bounds() -> None:
    assert b.vote_rationale_ok("x" * 10) is True
    assert b.vote_rationale_ok("x" * 2000) is True
    assert b.vote_rationale_ok("x" * 9) is False
    assert b.vote_rationale_ok("x" * 2001) is False
    assert b.vote_choice_valid("approve") is True
    assert b.vote_choice_valid("maybe") is False


def test_vote_change_expected_revision_protocol() -> None:
    assert b.vote_change_conflict(0, None) == (True, None)
    assert b.vote_change_conflict(1, None) == (False, s.DenialCode.BALLOT_NOT_OPEN)
    cur = b.CurrentVote(agent_id="a1", choice="approve", revision=2)
    assert b.vote_change_conflict(2, cur) == (True, None)
    assert b.vote_change_conflict(0, cur) == (False, s.DenialCode.BALLOT_NOT_OPEN)
    assert b.withdrawal_allowed(cur, ballot_open=True) is True
    assert b.withdrawal_allowed(cur, ballot_open=False) is False
    assert b.withdrawal_allowed(None, ballot_open=True) is False


# ---------------------------------------------------------------------------
# SOC-3 bounded-session pure helpers (ADR-0061)
# ---------------------------------------------------------------------------


def _summary_kwargs(**overrides) -> dict:
    base = dict(
        run_id="r1",
        room_id="rm1",
        reason="operator_stop",
        member_count=3,
        thread_count=2,
        post_count=7,
        proposal_count=1,
        activation_count=4,
        model_call_count=0,
        tokens_in=1200,
        tokens_out=300,
        duration_seconds=42.5,
    )
    base.update(overrides)
    return base


def test_forum_summary_payload_deterministic_and_exact() -> None:
    p = s.forum_summary_payload(**_summary_kwargs())
    # Stable key order (deterministic byte-for-byte for the same inputs).
    assert list(p.keys()) == [
        "run_id",
        "room_id",
        "reason",
        "member_count",
        "thread_count",
        "post_count",
        "proposal_count",
        "activation_count",
        "model_call_count",
        "tokens_in",
        "tokens_out",
        "duration_seconds",
        "phase_path",
    ]
    assert p["reason"] == "operator_stop"
    assert p["model_call_count"] == 0
    assert p["phase_path"] == ["FORUM", "FORUM_CLOSING", "DONE"]
    # Identical inputs -> identical payload (deterministic).
    assert p == s.forum_summary_payload(**_summary_kwargs())


def test_forum_summary_payload_accepts_all_closure_reasons() -> None:
    for reason in sorted(s.CLOSURE_REASONS):
        p = s.forum_summary_payload(**_summary_kwargs(reason=reason))
        assert p["reason"] == reason


def test_forum_summary_payload_rejects_unknown_reason() -> None:
    with pytest.raises(ValueError):
        s.forum_summary_payload(**_summary_kwargs(reason="not_a_reason"))


def test_forum_control_status_derives_stopped_and_archived() -> None:
    fcs = s.forum_control_status
    # Ordinary states pass through.
    assert fcs(room_status="active", archived=False, renewal_hold_reason=None) == "active"
    assert fcs(room_status="paused", archived=False, renewal_hold_reason=None) == "paused"
    assert fcs(room_status="idle", archived=False, renewal_hold_reason=None) == "idle"
    # Archived wins over everything (paused + archived_at).
    assert fcs(room_status="paused", archived=True, renewal_hold_reason="archived") == "archived"
    assert fcs(room_status="active", archived=True, renewal_hold_reason="archived") == "archived"
    # Operator-stopped = paused + the operator_stop hold (distinct from pause).
    assert fcs(room_status="paused", archived=False, renewal_hold_reason="operator_stop") == "stopped"
    # A non-operator_stop hold does NOT derive "stopped".
    assert fcs(room_status="paused", archived=False, renewal_hold_reason="failure") == "paused"
    assert fcs(room_status="paused", archived=False, renewal_hold_reason=None) == "paused"


def test_forum_mode_enabled_is_pure() -> None:
    assert s.forum_mode_enabled(soc_forum_enabled=True) is True
    assert s.forum_mode_enabled(soc_forum_enabled=False) is False


# --- SOC 8.1: hybrid gate + launch payload contract (pure) -------------------


def test_hybrid_mode_enabled_is_pure() -> None:
    assert s.hybrid_mode_enabled(soc_hybrid_enabled=True) is True
    assert s.hybrid_mode_enabled(soc_hybrid_enabled=False) is False


def _launch_payload(**over: object) -> dict:
    base: dict = {
        "schema_version": 1,
        "child_mode": "research",
        "child_title": "child run",
        "members": [
            {"agent_id": "a1", "role": "investigator", "profile_version_id": "pv1"},
            {"agent_id": "a2", "role": "critic", "profile_version_id": "pv2"},
            {"agent_id": "a3", "role": "auditor", "profile_version_id": "pv3"},
        ],
        "brief": "investigate the archive question",
        "budget": {"usd": 5.0},
        "grants": {"search": True},
        "origin_room_id": "r1",
        "origin_proposal_id": "p1",
        "origin_snapshot_seq": 7,
        "publication_policy": "approved_only",
        "expires_at": "2026-11-27T00:00:00+00:00",
    }
    base.update(over)
    return base


def test_launch_payload_valid() -> None:
    assert s.validate_launch_payload(_launch_payload()) is None


@pytest.mark.parametrize(
    "over",
    [
        {"child_mode": "debate-x"},
        {"child_title": ""},
        {"members": []},
        {"members": [{"agent_id": "a", "role": "r"}, {"agent_id": "b", "role": "r"}]},
        {"members": [{"agent_id": "a1", "role": "r"}] * 7},
        {"members": [{"agent_id": "a1", "role": "r"}]},  # no profile_version_id
        {"brief": ""},
        {"budget": []},
        {"grants": "nope"},
        {"origin_snapshot_seq": -1},
        {"publication_policy": "maybe"},
        {"expires_at": ""},
        {"schema_version": 0},
    ],
)
def test_launch_payload_bounds(over: dict) -> None:
    assert s.validate_launch_payload(_launch_payload(**over)) is s.DenialCode.LAUNCH_PAYLOAD_INVALID


def test_canonical_payload_sha256_is_order_insensitive() -> None:
    p = _launch_payload()
    assert s.canonical_payload_sha256(p) == s.canonical_payload_sha256(dict(reversed(list(p.items()))))
    assert s.canonical_payload_sha256(p) != s.canonical_payload_sha256(_launch_payload(brief="x"))


def test_launch_payload_drift_ignores_env_fields_only() -> None:
    a = _launch_payload()
    # Environmental fields: no drift (wall clock advances; snapshot seq
    # advances with unrelated room activity).
    assert not s.launch_payload_drift(a, _launch_payload(expires_at="2027-01-01T00:00:00+00:00"))
    assert not s.launch_payload_drift(a, _launch_payload(origin_snapshot_seq=999))
    # Substantive changes: drift.
    assert s.launch_payload_drift(a, _launch_payload(brief="different"))
    assert s.launch_payload_drift(a, _launch_payload(publication_policy="auto"))
    drifted_members = _launch_payload(
        members=[
            {"agent_id": "a1", "role": "investigator", "profile_version_id": "pv1-new"},
            {"agent_id": "a2", "role": "critic", "profile_version_id": "pv2"},
            {"agent_id": "a3", "role": "auditor", "profile_version_id": "pv3"},
        ]
    )
    assert s.launch_payload_drift(a, drifted_members)


def test_authorization_expired_boundaries() -> None:
    t = datetime(2026, 11, 26, 12, 0, 0, tzinfo=UTC)
    assert s.authorization_expired(expires_at=t, now=t) is True  # inclusive
    assert s.authorization_expired(expires_at=t, now=t - timedelta(microseconds=1)) is False


def test_derive_execution_state_table() -> None:
    d = s.derive_execution_state
    assert d(auth_state=None, launch_status=None) is s.ExecutionState.NONE
    assert d(auth_state="pending", launch_status=None) is s.ExecutionState.AWAITING_OPERATOR
    assert d(auth_state="consumed", launch_status=None) is s.ExecutionState.AUTHORIZED
    assert d(auth_state="revoked", launch_status=None) is s.ExecutionState.NONE
    assert d(auth_state="expired", launch_status=None) is s.ExecutionState.NONE
    # A launch record dominates the authorization state.
    assert d(auth_state="consumed", launch_status="requested") is s.ExecutionState.LAUNCHED
    assert d(auth_state="consumed", launch_status="launched") is s.ExecutionState.LAUNCHED
    assert d(auth_state="consumed", launch_status="failed") is s.ExecutionState.FAILED
    assert d(auth_state="consumed", launch_status="cancelled") is s.ExecutionState.CANCELLED
