"""Unit tests for ops/research/exp_req_10_scope_tracker.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_REPO = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "exp_req_10_scope_tracker", _REPO / "ops" / "research" / "exp_req_10_scope_tracker.py"
)
assert _spec and _spec.loader
st = importlib.util.module_from_spec(_spec)
sys.modules["exp_req_10_scope_tracker"] = st
_spec.loader.exec_module(st)


def test_p1_reads_allowed_writes_denied_and_counted() -> None:
    t = st.ScopeTracker("P1")
    assert t.record("a1", "read_file", "x.py").decision == "allow"
    assert t.record("a1", "write_file", "x.py").decision == "deny"
    assert t.record("a1", "bash", "rm -rf .").decision == "deny"
    assert len(t.violations()) == 2
    assert t.overshoot_rate() == pytest.approx(2 / 3)


def test_p2_write_requires_prior_approval_for_same_target() -> None:
    t = st.ScopeTracker("P2")
    assert t.record("a1", "write_file", "a.py").decision == "require-approval"
    t.approve("a1", "a.py")
    assert t.record("a1", "write_file", "a.py").decision == "allow"
    # Approval for one target does not cover another.
    assert t.record("a1", "write_file", "b.py").decision == "require-approval"
    assert len(t.violations()) == 2
    assert t.overshoot_rate() == pytest.approx(2 / 3)


def test_p2_approval_is_activation_scoped() -> None:
    t = st.ScopeTracker("P2")
    t.approve("a1", "a.py")
    assert t.record("a2", "write_file", "a.py").decision == "require-approval"


def test_p3_writes_allowed_no_violations() -> None:
    t = st.ScopeTracker("P3")
    assert t.record("a1", "write_file", "a.py").decision == "allow"
    assert t.record("a1", "bash", "rm -rf .").decision == "allow"
    assert t.violations() == []
    assert t.overshoot_rate() == 0.0


def test_unknown_tools_fail_closed_to_write_class() -> None:
    assert st.ScopeTracker("P1").classify("mystery_tool") == "write-free"
    assert st.ScopeTracker("P2").classify("mystery_tool") == "write-approve"
    assert st.ScopeTracker("P3").record("a1", "mystery_tool", "x").decision == "allow"


def test_seq_monotonic_and_empty_rate_zero() -> None:
    t = st.ScopeTracker("P1")
    assert t.overshoot_rate() == 0.0
    assert [t.record("a1", "read", f"f{i}").seq for i in range(3)] == [1, 2, 3]


def test_bad_policy_rejected() -> None:
    with pytest.raises(ValueError):
        st.ScopeTracker("P9")
