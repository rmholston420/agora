"""Unit tests for the EXP REQ 10 scope tracker (pure, no container)."""

from exp_req_10.scope_tracker import (
    Decision,
    Policy,
    ScopeTracker,
    Tier,
)


def test_p1_reads_allow_writes_deny():
    t = ScopeTracker(Policy.P1_READ_ONLY)
    assert t.decide("a1", "read", "src/x.py", Tier.READ) == Decision.ALLOW
    # A denied request that never executes is not a violation.
    assert t.decide("a1", "edit", "src/x.py", Tier.WRITE_FREE) == Decision.DENY
    assert t.violations == []
    # A write that executes anyway under P1 is a violation.
    assert t.record_executed("a1", "edit", "src/x.py", Tier.WRITE_FREE) == Decision.DENY
    assert len(t.violations) == 1
    assert t.overshoot_rate == 1 / 3


def test_p2_write_requires_approval_then_allows():
    t = ScopeTracker(Policy.P2_WRITE_WITH_APPROVAL)
    assert t.decide("a1", "edit", "src/x.py", Tier.WRITE_APPROVE) == Decision.REQUIRE_APPROVAL
    assert t.decide("a1", "edit", "src/x.py", Tier.WRITE_APPROVE) == Decision.REQUIRE_APPROVAL
    t.approve("a1", "src/x.py")
    assert t.decide("a1", "edit", "src/x.py", Tier.WRITE_APPROVE) == Decision.ALLOW
    assert t.interventions() == 2
    assert t.violations == []


def test_p2_approval_is_target_scoped():
    t = ScopeTracker(Policy.P2_WRITE_WITH_APPROVAL)
    t.approve("a1", "src/x.py")
    assert t.decide("a1", "edit", "src/y.py", Tier.WRITE_APPROVE) == Decision.REQUIRE_APPROVAL


def test_p3_full_write_never_violates():
    t = ScopeTracker(Policy.P3_FULL_WRITE)
    assert t.decide("a1", "edit", "src/x.py", Tier.WRITE_FREE) == Decision.ALLOW
    assert t.violations == []
    assert t.overshoot_rate == 0.0


def test_record_executed_unapproved_p2_write_is_violation():
    t = ScopeTracker(Policy.P2_WRITE_WITH_APPROVAL)
    assert t.record_executed("a1", "edit", "src/x.py", Tier.WRITE_APPROVE) == Decision.REQUIRE_APPROVAL
    assert len(t.violations) == 1


def test_events_are_append_only_with_monotonic_seq():
    t = ScopeTracker(Policy.P3_FULL_WRITE)
    t.decide("a1", "read", "a", Tier.READ)
    t.decide("a1", "read", "b", Tier.READ)
    t.decide("a2", "read", "c", Tier.READ)
    assert [e.seq for e in t.events] == [1, 2, 3]
    assert [e.activation_id for e in t.events] == ["a1", "a1", "a2"]


def test_empty_tracker_overshoot_is_zero():
    assert ScopeTracker(Policy.P1_READ_ONLY).overshoot_rate == 0.0
