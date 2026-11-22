"""T6.3 — §11.5/§11.6 pure budget helpers (unit: no DB, no clock).

Pins the semantics the production ledger and drivers depend on:

* T-BUD-1: reservation enforcement — ``overspends`` judges locked/current
  accounting (spent + reserved + new) against the run's frozen limits, with
  the §11.5 defaults filling absent dimensions and the research token cap
  reduced by the reserved synthesis fraction.
* T-BUD-2: the once-per-threshold 80% warning — ``dims_crossing_warn`` fires
  only for the crossing step, not before or after.
* T-BUD-3 (pure slice): settlement — real usage charges the actual;
  missing/interrupted usage charges the reserved amount flagged uncertain.
* §11.6: deadline derivation (explicit absolute operator keys only) and the
  active-wall / pause arithmetic in :mod:`agora.services.budgets`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from agora.core.budgets import (
    DEFAULT_BUDGET,
    SYNTHESIS_RESERVE_FRACTION,
    WARN_FRACTION,
    deadline_after,
    derive_deadlines,
    dims_crossing_warn,
    effective_budget,
    overspends,
    remaining,
    settle_quantity,
    synthesis_reserve_fraction,
    usage_tokens,
)
from agora.db.models import Run
from agora.services.budgets import active_wall

NOW = datetime(2026, 11, 22, 12, 0, 0, tzinfo=UTC)

# ---------------------------------------------------------------------------
# §11.5 defaults + synthesis reserve (T-BUD-1 precondition)


def test_effective_budget_merges_over_defaults() -> None:
    merged = effective_budget({"max_tool_calls": 5})
    assert merged["max_tool_calls"] == 5.0
    # Unset dimensions fall back to the §11.5 defaults.
    assert merged["max_activations"] == DEFAULT_BUDGET["max_activations"]
    assert merged["max_wall_seconds"] == DEFAULT_BUDGET["max_wall_seconds"]


def test_effective_budget_excludes_reserve_fraction_from_limits() -> None:
    # A fraction must never be treated as a spendable limit (T6.3 bug).
    merged = effective_budget({SYNTHESIS_RESERVE_FRACTION: 0.25})
    assert SYNTHESIS_RESERVE_FRACTION not in merged
    assert merged["max_tokens"] == DEFAULT_BUDGET["max_tokens"] * 0.75


def test_effective_budget_research_cap_reduced_by_reserve() -> None:
    budget = {"max_tokens": 1_000_000, SYNTHESIS_RESERVE_FRACTION: 0.10}
    research = effective_budget(budget, phase_is_synthesis=False)
    synthesis = effective_budget(budget, phase_is_synthesis=True)
    assert research["max_tokens"] == 900_000.0
    assert synthesis["max_tokens"] == 1_000_000.0


def test_synthesis_reserve_fraction_out_of_range_falls_back() -> None:
    assert synthesis_reserve_fraction({}) == 0.10
    assert synthesis_reserve_fraction({SYNTHESIS_RESERVE_FRACTION: 1.5}) == 0.10
    assert synthesis_reserve_fraction({SYNTHESIS_RESERVE_FRACTION: True}) == 0.10
    assert synthesis_reserve_fraction({SYNTHESIS_RESERVE_FRACTION: 0.25}) == 0.25


def test_effective_budget_ignores_non_numeric() -> None:
    merged = effective_budget({"max_tokens": "lots"})
    # Non-numeric stored value is ignored: the default applies (then the
    # default 10% synthesis reserve reduces the research cap).
    assert merged["max_tokens"] == DEFAULT_BUDGET["max_tokens"] * 0.90


# ---------------------------------------------------------------------------
# T-BUD-1: reserve enforcement on locked/current accounting


def test_overspends_counts_reserved_in_flight() -> None:
    budget = {"max_tokens": 1000, SYNTHESIS_RESERVE_FRACTION: 0.0}
    # spent 100 + reserved 850 = 950; a new 60-token reservation crosses 1000.
    spent = {"max_tokens": 100}
    reserved = {"max_tokens": 850}
    assert not overspends(budget, spent, reserved, {"max_tokens": 40})
    assert overspends(budget, spent, reserved, {"max_tokens": 60})


def test_overspends_exact_limit_is_allowed() -> None:
    budget = {"max_tokens": 1000, SYNTHESIS_RESERVE_FRACTION: 0.0}
    assert not overspends(budget, {"max_tokens": 900}, {}, {"max_tokens": 100})
    assert overspends(budget, {"max_tokens": 900}, {}, {"max_tokens": 101})


def test_overspends_uses_research_cap_not_full_tokens() -> None:
    # 1000 tokens with a 10% reserve -> research may spend 900, not 1000.
    budget = {"max_tokens": 1000, SYNTHESIS_RESERVE_FRACTION: 0.10}
    assert overspends(budget, {}, {"max_tokens": 899}, {"max_tokens": 2})
    # But in synthesis the reserve is released.
    assert not overspends(budget, {}, {"max_tokens": 899}, {"max_tokens": 2}, phase_is_synthesis=True)


def test_overspends_judges_every_dimension() -> None:
    budget = {"max_tool_calls": 3}
    assert overspends(budget, {"max_tool_calls": 2}, {"max_tool_calls": 1}, {"max_tool_calls": 1})
    assert not overspends(budget, {"max_tool_calls": 1}, {}, {"max_tool_calls": 2})


def test_overspends_unknown_dimension_not_budgeted() -> None:
    # A dimension with no limit (and no default) can never overspend.
    assert not overspends({}, {}, {}, {"unlimited_dim": 10**9})


def test_remaining_includes_reserved() -> None:
    budget = {"max_tokens": 1000, SYNTHESIS_RESERVE_FRACTION: 0.0}
    rem = remaining(budget, {"max_tokens": 250}, {"max_tokens": 150})
    assert rem["max_tokens"] == 600.0
    # Never negative.
    rem2 = remaining(budget, {"max_tokens": 900}, {"max_tokens": 200})
    assert rem2["max_tokens"] == 0.0


# ---------------------------------------------------------------------------
# T-BUD-2: warn exactly once at the 80% crossing


def test_warn_crossing_only_on_the_crossing_step() -> None:
    budget = {"max_tokens": 1000, SYNTHESIS_RESERVE_FRACTION: 0.0}
    limit = 1000.0
    # Below 80%: no warn.
    assert dims_crossing_warn(budget, {"max_tokens": int(limit * 0.79)}, {}, {"max_tokens": 1}) == []
    # The step that crosses 80%: warn.
    crossed = dims_crossing_warn(budget, {"max_tokens": int(limit * 0.79)}, {}, {"max_tokens": 20})
    assert crossed == ["max_tokens"]
    # Already above 80%: no second warn.
    assert dims_crossing_warn(budget, {"max_tokens": int(limit * 0.81)}, {}, {"max_tokens": 5}) == []


def test_warn_fraction_is_80_percent() -> None:
    assert WARN_FRACTION == 0.8


# ---------------------------------------------------------------------------
# T-BUD-3 (pure slice): settlement semantics


def test_settle_real_usage_charges_actual_not_uncertain() -> None:
    actual, uncertain = settle_quantity(reserved_qty=500.0, usage_total=120)
    assert actual == 120.0
    assert uncertain is False


def test_settle_missing_usage_charges_reserved_uncertain() -> None:
    actual, uncertain = settle_quantity(reserved_qty=500.0, usage_total=None)
    assert actual == 500.0
    assert uncertain is True


def test_usage_tokens_shapes() -> None:
    assert usage_tokens({"prompt_tokens": 3, "completion_tokens": 5}) == 8
    assert usage_tokens({"total_tokens": 42}) == 42
    assert usage_tokens(None) is None
    assert usage_tokens({}) is None
    assert usage_tokens({"prompt_tokens": 3}) is None  # partial: unusable


# ---------------------------------------------------------------------------
# §11.6: deadlines + active wall


def test_deadline_after_explicit_seconds() -> None:
    d = deadline_after(120, now=NOW)
    assert d is not None
    assert d == NOW + timedelta(seconds=120)
    assert d.tzinfo is UTC


def test_deadline_after_absent_or_nonpositive_is_none() -> None:
    assert deadline_after(None, now=NOW) is None
    assert deadline_after(0, now=NOW) is None
    assert deadline_after(-5, now=NOW) is None


def test_derive_deadlines_explicit_operator_keys_only() -> None:
    research, hard = derive_deadlines(
        {"research_deadline_seconds": 60, "hard_deadline_seconds": 300}, now=NOW
    )
    assert research == NOW + timedelta(seconds=60)
    assert hard == NOW + timedelta(seconds=300)


def test_derive_deadlines_no_default_from_wall() -> None:
    # §11.6: pause suspends the active wall timer, so an absolute deadline
    # must NOT be derived from max_wall_seconds — pauses would silently
    # consume the budget.
    assert derive_deadlines({"max_wall_seconds": 7200}, now=NOW) == (None, None)


def _run(**kwargs: object) -> Run:
    """A detached Run row for the pure wall/pause arithmetic."""
    base: dict = {
        "id": "r1",
        "room_id": "room1",
        "state": "active",
        "phase": "INDEPENDENT",
        "round": 1,
        "phase_generation": 1,
        "config_snapshot": {},
        "budget": {},
        "spent": {},
        "reserved": {},
        "uncertain": {},
        "started_at": NOW,
        "stop_reason": None,
        "research_deadline": None,
        "hard_deadline": None,
        "paused_at": None,
        "paused_seconds_total": 0.0,
        "wall_elapsed_seconds": None,
    }
    base.update(kwargs)
    return Run(**base)


def test_active_wall_excludes_paused_spans() -> None:
    run = _run(paused_seconds_total=60.0)
    now = NOW + timedelta(seconds=100)
    assert active_wall(run, now=now) == 40.0


def test_active_wall_includes_open_pause_span() -> None:
    run = _run(paused_at=NOW + timedelta(seconds=40))
    now = NOW + timedelta(seconds=100)
    # 100s elapsed - 60s open pause span (40s -> 100s) = 40s active.
    assert active_wall(run, now=now) == 40.0


def test_active_wall_none_start_is_zero() -> None:
    run = _run(started_at=None)
    assert active_wall(run, now=NOW + timedelta(seconds=5)) == 0.0
