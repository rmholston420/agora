"""SOC-5 (ADR-0061 §8) unit gate: the demand-driven attention / scheduler
pure helpers (SOC 7.1–7.3).

Pure — no DB, no clock beyond the ``now`` argument the caller passes. Covers:
  * §7.1 attention priority ordering + wake-priority mapping;
  * §7.1 attention group key (coalesce by thread/proposal/room + reason);
  * §7.3 causal circuit breakers (depth / thread-window / fan-out);
  * §7.2 cheap pre-inference eligibility gate (the full §7.2 step 1 + 4 check
    order, NO model anywhere);
  * §7.2 exploration due (interval + at-most-one-overdue, deterministic);
  * the frozen-session policy reader (``session_policy``).

The DB-bound tick + the ``commit_failure`` live caller are covered in
``tests/integration/test_forum_soc5.py`` (dev DB, no :8090).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from agora.core import social as soc
from agora.core.social import (
    ATTENTION_PRIORITY_ORDER,
    attention_eligible,
    attention_group_key,
    attention_priority,
    causal_breaker_block,
    exploration_due,
)
from agora.runtime.social_scheduler import (
    _WAKE_PRIORITY_BASE,
    attention_wake_priority,
    session_policy,
)

NOW = datetime(2026, 11, 26, 12, 0, 0, tzinfo=UTC)


# --- §7.1 priority ordering -------------------------------------------------


def test_priority_order_is_spec_sequence() -> None:
    # "operator assignment, direct question/reply/mention, ballot deadline
    # review, subscribed relevant updates, topical discovery, exploration."
    assert ATTENTION_PRIORITY_ORDER[0] == "operator_assignment"
    assert ATTENTION_PRIORITY_ORDER[-1] == "exploration"
    assert ATTENTION_PRIORITY_ORDER.index("direct_mention") < ATTENTION_PRIORITY_ORDER.index(
        "ballot_deadline_review"
    )
    assert ATTENTION_PRIORITY_ORDER.index("subscribed_update") < ATTENTION_PRIORITY_ORDER.index(
        "topical_discovery"
    )


def test_attention_priority_lowest_index_is_most_urgent() -> None:
    assert attention_priority("operator_assignment") == 0
    assert attention_priority("exploration") == len(ATTENTION_PRIORITY_ORDER) - 1
    # Unknown reasons sort AFTER exploration (the lowest-priority bucket).
    assert attention_priority("not_a_reason") == len(ATTENTION_PRIORITY_ORDER)


def test_wake_priority_inverts_attention_priority() -> None:
    # The T3.6 scheduler orders wakes by priority.desc(): the MORE URGENT
    # reason (lower attention index) gets the HIGHER wake priority.
    assert attention_wake_priority("operator_assignment") > attention_wake_priority("exploration")
    assert attention_wake_priority("operator_assignment") == _WAKE_PRIORITY_BASE
    # Unknown reasons (lowest urgency) get the LOWEST wake priority.
    assert attention_wake_priority("not_a_reason") == _WAKE_PRIORITY_BASE - len(ATTENTION_PRIORITY_ORDER)


# --- §7.1 coalesce group key ------------------------------------------------


def test_group_key_thread_scope() -> None:
    assert attention_group_key(thread_id="t1", proposal_id=None, reason="direct_reply") == (
        "thread:t1:direct_reply"
    )


def test_group_key_proposal_scope() -> None:
    assert attention_group_key(thread_id=None, proposal_id="p1", reason="ballot_deadline_review") == (
        "proposal:p1:ballot_deadline_review"
    )


def test_group_key_room_scope_when_no_thread_or_proposal() -> None:
    assert attention_group_key(thread_id=None, proposal_id=None, reason="exploration") == "room:exploration"


def test_group_key_coalesces_same_scope_reason_but_not_cross_reason() -> None:
    # Same (thread, reason) coalesces; a different reason is a different group.
    a = attention_group_key(thread_id="t1", proposal_id=None, reason="direct_reply")
    b = attention_group_key(thread_id="t1", proposal_id=None, reason="direct_reply")
    c = attention_group_key(thread_id="t1", proposal_id=None, reason="subscribed_update")
    assert a == b
    assert a != c


# --- §7.3 causal circuit breakers -------------------------------------------


def test_causal_breaker_allows_within_limits() -> None:
    assert causal_breaker_block(depth=3, thread_activations_in_window=2, fanout=1) is None


def test_causal_breaker_depth_exceeds() -> None:
    # depth > max (the spec max is 6): depth 7 trips.
    assert causal_breaker_block(depth=7, thread_activations_in_window=0, fanout=1) == "causal_depth_exceeded"
    # depth == max (6) is still allowed ("depth <= 6").
    assert causal_breaker_block(depth=6, thread_activations_in_window=0, fanout=1) is None


def test_causal_breaker_thread_window_exceeds() -> None:
    # "> N activations per thread per rolling 15-minute window" (N=6): 7 trips.
    assert causal_breaker_block(depth=1, thread_activations_in_window=7, fanout=1) == "thread_window_exceeded"
    assert causal_breaker_block(depth=1, thread_activations_in_window=6, fanout=1) is None


def test_causal_breaker_fanout_exceeds() -> None:
    assert causal_breaker_block(depth=1, thread_activations_in_window=0, fanout=5) == "fanout_exceeded"


def test_causal_breaker_respects_policy_lowered_caps() -> None:
    # A frozen policy may LOWER a cap (never raise it above the spec max).
    assert causal_breaker_block(depth=2, thread_activations_in_window=0, fanout=1, depth_max=1) == (
        "causal_depth_exceeded"
    )
    assert causal_breaker_block(depth=1, thread_activations_in_window=2, fanout=1, thread_window_cap=1) == (
        "thread_window_exceeded"
    )


# --- §7.2 cheap eligibility gate --------------------------------------------


def _eligible_overrides(**kw: object) -> dict[str, object]:
    base: dict[str, object] = {
        "feature_enabled": True,
        "archived": False,
        "renewal_hold": False,
        "scheduling_hold": False,
        "thermal_hold": False,
        "room_running": True,
        "agent_isolated": False,
        "in_cooldown": False,
        "daily_activation_cap_reached": False,
        "causal_block": None,
        "independent_run_exclusion": False,
        "session_capacity_available": True,
    }
    base.update(kw)
    return base


def test_attention_eligible_allows_when_clear() -> None:
    eligible, reason = attention_eligible(**_eligible_overrides())
    assert eligible is True
    assert reason is None


def test_attention_eligible_check_order_step1_before_step4() -> None:
    # §7.2 step 1 (feature/holds/room) is checked BEFORE step 4 (cooldown/cap/
    # causal/isolation/capacity). When several trip, the EARLIEST wins.
    _, reason = attention_eligible(**_eligible_overrides(feature_enabled=False, archived=True))
    assert reason == "feature_disabled"
    _, reason = attention_eligible(**_eligible_overrides(archived=True, renewal_hold=True))
    assert reason == "room_archived"
    _, reason = attention_eligible(**_eligible_overrides(renewal_hold=True, scheduling_hold=True))
    assert reason == "renewal_hold"
    _, reason = attention_eligible(**_eligible_overrides(scheduling_hold=True, thermal_hold=True))
    assert reason == "system_hold"
    # step 4 order: cooldown -> daily cap -> causal -> independent-run -> capacity.
    _, reason = attention_eligible(**_eligible_overrides(in_cooldown=True, daily_activation_cap_reached=True))
    assert reason == "agent_cooldown"
    _, reason = attention_eligible(
        **_eligible_overrides(daily_activation_cap_reached=True, causal_block="causal_depth_exceeded")
    )
    assert reason == "daily_activation_cap"
    _, reason = attention_eligible(**_eligible_overrides(causal_block="fanout_exceeded"))
    assert reason == "fanout_exceeded"
    _, reason = attention_eligible(
        **_eligible_overrides(independent_run_exclusion=True, session_capacity_available=False)
    )
    assert reason == "independent_run_exclusion"
    _, reason = attention_eligible(**_eligible_overrides(session_capacity_available=False))
    assert reason == "no_session_capacity"


def test_attention_eligible_agent_isolation_is_step1_class() -> None:
    # §7.1: "Agents disabled or under isolation hold are ineligible."
    _, reason = attention_eligible(**_eligible_overrides(agent_isolated=True))
    assert reason == "agent_isolated"


# --- §7.2 exploration due ---------------------------------------------------


def test_exploration_due_when_never_explored() -> None:
    assert exploration_due(last_exploration_at=None, interval_s=3600, now=NOW) is True


def test_exploration_due_when_interval_elapsed() -> None:
    last = NOW - timedelta(seconds=3601)
    assert exploration_due(last_exploration_at=last, interval_s=3600, now=NOW) is True


def test_exploration_not_due_before_interval() -> None:
    last = NOW - timedelta(seconds=10)
    assert exploration_due(last_exploration_at=last, interval_s=3600, now=NOW) is False


def test_exploration_at_most_one_overdue_per_agent() -> None:
    # "After downtime schedule at most one overdue exploration opportunity per
    # agent; no backlog of missed heartbeat calls."
    assert exploration_due(last_exploration_at=None, interval_s=3600, now=NOW, overdue_count=1) is False
    # overdue_limit can be raised (a policy knob), but the default is 1.
    assert (
        exploration_due(last_exploration_at=None, interval_s=3600, now=NOW, overdue_count=1, overdue_limit=2)
        is True
    )


def test_exploration_disabled_when_interval_nonpositive() -> None:
    assert exploration_due(last_exploration_at=None, interval_s=0, now=NOW) is False
    assert exploration_due(last_exploration_at=None, interval_s=-5, now=NOW) is False


# --- frozen-session policy reader -------------------------------------------


def test_session_policy_reads_frozen_snapshot() -> None:
    from agora.db.models import Run

    run = Run(
        room_id="r",
        state=None,  # type: ignore[arg-type]
        phase="FORUM",
        kind="forum_session",
        forum_policy_snapshot={"policy": {"social_agent_cooldown_seconds": 42, "x": 1}},
    )
    policy = session_policy(run)
    assert policy["social_agent_cooldown_seconds"] == 42
    # The reader returns a COPY (mutating it does not touch the snapshot).
    policy["social_agent_cooldown_seconds"] = 999
    assert run.forum_policy_snapshot["policy"]["social_agent_cooldown_seconds"] == 42


def test_session_policy_defaults_when_no_snapshot() -> None:
    from agora.db.models import Run

    run = Run(room_id="r", state=None, phase="FORUM", kind="forum_session")  # type: ignore[arg-type]
    policy = session_policy(run)
    assert policy == soc.default_policy()
