"""SDX S1 unit tests: lineage fingerprint + effective independence (§4) and
role catalog / assignment / rotation rules (§3).

Covers T-SDX-04, T-SDX-05, T-SDX-07, T-SDX-08 (pure-logic parts). No DB,
no model.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from agora.social.lineage import (
    compute_fingerprint,
    independence_for_lineages,
    sampling_class_for,
)
from agora.social.roles import (
    DUTY_INSTRUCTIONS_V1,
    ROLE_CATALOG_V1,
    active_roles_snapshot,
    check_assignment,
    instruction_hash,
    pick_dissenter,
    pick_steward,
)

# --- T-SDX-07: lineage fingerprint -------------------------------------------


def test_fingerprint_same_weights_different_name_same_weights_cluster():
    # Same weights_id → same weights cluster regardless of family label.
    a = {"family": "qwen3", "weights_id": "sha256:ab12"}
    b = {"family": "qwen3-renamed", "weights_id": "sha256:ab12"}
    res = independence_for_lineages([a, b])
    assert res.n_weights == 1  # one weights cluster


def test_fingerprint_changed_system_prompt_new_fingerprint():
    base = dict(
        family="qwen3",
        weights_id="sha256:ab12",
        quant="Q5_K_M",
        runtime="llama.cpp",
        system_prompt_hash="sha256:000",
        sampling_class="low",
    )
    fp1 = compute_fingerprint(**base)
    fp2 = compute_fingerprint(**{**base, "system_prompt_hash": "sha256:111"})
    assert fp1 != fp2
    assert fp1.startswith("sha256:")


def test_sampling_class_buckets():
    assert sampling_class_for(0.0) == "deterministic"
    assert sampling_class_for(0.1) == "low"
    assert sampling_class_for(0.5) == "medium"
    assert sampling_class_for(1.2) == "high"


# --- T-SDX-08: n_effective matches the formula -------------------------------


def test_n_effective_spec_example_3_plus_2_is_2_75():
    lineages = [
        {"family": "qwen3", "weights_id": "w1"},
        {"family": "qwen3", "weights_id": "w2"},
        {"family": "qwen3", "weights_id": "w3"},
        {"family": "llama-4", "weights_id": "w4"},
        {"family": "llama-4", "weights_id": "w5"},
    ]
    res = independence_for_lineages(lineages)
    assert res.n_raw == 5
    assert res.n_family == 2
    assert res.n_weights == 5
    assert res.n_effective == pytest.approx(2.75)


def test_n_effective_single_agent_is_one():
    res = independence_for_lineages([{"family": "qwen3", "weights_id": "w1"}])
    assert res.n_effective == pytest.approx(1.0)
    assert res.n_raw == 1


def test_n_effective_all_distinct_families():
    lineages = [{"family": f"f{i}", "weights_id": f"w{i}"} for i in range(4)]
    res = independence_for_lineages(lineages)
    assert res.n_effective == pytest.approx(4.0)


def test_clone_chorus_n_effective():
    # §9.4 clone_chorus: 4 agents, same family → n_effective ≈ 1.75.
    lineages = [{"family": "qwen3", "weights_id": "w1"}] * 4
    res = independence_for_lineages(lineages)
    assert res.n_effective == pytest.approx(1.0 + 0.25 * 3)


# --- T-SDX-04 / §3.1-3.3: role assignment rules ------------------------------


def _room(**kwargs):
    now = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
    rows = []
    for agent, spec in kwargs.items():
        role, ends_at = spec
        rows.append(
            {
                "agent_id": agent,
                "role_key": role,
                "starts_at": now - timedelta(days=1),
                "ends_at": ends_at,
                "_now": now,
            }
        )
    return active_roles_snapshot(rows)


def test_no_double_hold_same_role():
    room = _room(a1=("steward", None))
    check = check_assignment("steward", room, "a1")
    assert not check.ok
    assert check.reason == "already_assigned"


def test_no_steward_plus_dissenter():
    room = _room(a1=("steward", None))
    check = check_assignment("dissenter", room, "a1")
    assert not check.ok
    assert check.reason == "exclusive_conflict"
    assert check.conflict == "steward"


def test_exclusive_conflict_symmetric():
    room = _room(a1=("dissenter", None))
    assert check_assignment("steward", room, "a1").reason == "exclusive_conflict"
    assert check_assignment("scout", room, "a1").reason == "exclusive_conflict"


def test_member_plus_one_nonmember_allowed():
    room = _room(a1=("steward", None))
    assert check_assignment("member", room, "a1").ok


def test_max_holders_one_per_room():
    room = _room(a1=("steward", None))
    check = check_assignment("steward", room, "a2")
    assert not check.ok
    assert check.reason == "max_holders"


def test_newcomer_unlimited():
    room = _room(a1=("newcomer", None), a2=("newcomer", None))
    assert check_assignment("newcomer", room, "a3").ok


def test_unknown_role_rejected():
    assert check_assignment("emperor", _room(), "a1").reason == "unknown_role"


def test_future_assignment_not_active():
    # T-SDX-02 core: an assignment with starts_at in the future is not
    # counted as active at the current session boundary.
    now = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
    room = active_roles_snapshot(
        [
            {
                "agent_id": "a1",
                "role_key": "steward",
                "starts_at": now + timedelta(hours=2),
                "ends_at": None,
                "_now": now,
            }
        ]
    )
    assert "a1" not in room.by_agent
    # and the slot is free for another agent right now
    assert check_assignment("steward", room, "a2").ok


def test_ended_assignment_not_active():
    room = _room(a1=("steward", None))  # helper default None
    assert check_assignment("steward", room, "a2").reason == "max_holders"
    now = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
    room2 = active_roles_snapshot(
        [
            {
                "agent_id": "a1",
                "role_key": "steward",
                "starts_at": now - timedelta(days=1),
                "ends_at": now - timedelta(hours=1),
                "_now": now,
            }
        ]
    )
    assert check_assignment("steward", room2, "a2").ok


# --- T-SDX-05: dissenter rotation --------------------------------------------


def test_dissenter_least_represented_family():
    # Majority = 3 qwen3 + 1 llama-4. Candidates from both families.
    majority = ["qwen3", "qwen3", "qwen3", "llama-4"]
    candidates = [
        {"agent_id": "q1", "family": "qwen3"},
        {"agent_id": "l1", "family": "llama-4"},
    ]
    pick = pick_dissenter(majority, candidates)
    # llama-4 is less represented (1 vs 3) → l1 wins despite agent_id order.
    assert pick["agent_id"] == "l1"


def test_dissenter_tie_broken_by_least_recent_tenure():
    majority = ["qwen3", "llama-4"]  # 1-1 tie on family representation
    candidates = [
        {"agent_id": "q1", "family": "qwen3"},
        {"agent_id": "l1", "family": "llama-4"},
    ]
    pick = pick_dissenter(
        majority, candidates, last_dissented_at={"l1": "2026-11-01", "q1": "2026-10-01"}
    )
    # q1 dissented least recently → q1
    assert pick["agent_id"] == "q1"


def test_dissenter_deterministic_same_seed():
    majority = ["qwen3", "llama-4"]
    candidates = [
        {"agent_id": "q1", "family": "qwen3"},
        {"agent_id": "l1", "family": "llama-4"},
    ]
    a = pick_dissenter(majority, candidates)
    b = pick_dissenter(majority, candidates)
    assert a["agent_id"] == b["agent_id"]


def test_dissenter_no_candidates():
    assert pick_dissenter(["qwen3"], []) is None


def test_steward_different_family_when_available():
    candidates = [
        {"agent_id": "q1", "family": "qwen3"},
        {"agent_id": "l1", "family": "llama-4"},
    ]
    pick = pick_steward("qwen3", candidates)
    assert pick["agent_id"] == "l1"


def test_steward_falls_back_when_only_dominant_available():
    pick = pick_steward("qwen3", [{"agent_id": "q1", "family": "qwen3"}])
    assert pick["agent_id"] == "q1"


# --- §3.4: duty instructions carry a yield clause -----------------------------


def test_all_duty_instructions_have_yield_clause():
    for role, body in DUTY_INSTRUCTIONS_V1.items():
        assert "yield" in body.lower(), f"{role} duty lacks a yield clause"
        assert instruction_hash(body).startswith("sha256:")


def test_catalog_shape():
    assert set(ROLE_CATALOG_V1) == {
        "member",
        "steward",
        "dissenter",
        "scout",
        "summarizer",
        "newcomer",
    }
    assert ROLE_CATALOG_V1["steward"]["max_holders"] == 1
    assert ROLE_CATALOG_V1["member"]["max_holders"] == -1
    # Roles add only actions, never permissions:
    for spec in ROLE_CATALOG_V1.values():
        for act in spec["extra_actions"]:
            assert isinstance(act, str)
            assert "permission" not in act
