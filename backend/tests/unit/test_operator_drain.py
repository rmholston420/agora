"""Unit tests for the pure drain planner."""

from __future__ import annotations

from agora.services.operator_drain import DrainOptions, plan_drain


def _plan(**overrides) -> dict:
    kwargs = dict(
        running_activations=0,
        queued_activations=3,
        wake_pending=2,
        wake_claimed=1,
        today_scope_exists=True,
        opts=DrainOptions(dry_run=False),
    )
    kwargs.update(overrides)
    return plan_drain(**kwargs)


def test_clean_plan_applies_all_enabled_actions() -> None:
    plan = _plan()
    assert plan["refusals"] == []
    assert plan["actions"]["fail_queued_activations"]["count"] == 3
    assert plan["actions"]["consume_open_wakes"]["count"] == 3
    assert plan["actions"]["reset_today_budgets"]["enabled"] is False
    assert plan["applied"] is False  # plan only; drain() flips it


def test_running_activation_refuses() -> None:
    assert _plan(running_activations=1)["refusals"]


def test_oversized_count_refuses() -> None:
    assert _plan(opts=DrainOptions(dry_run=False, max_rows=2))["refusals"]


def test_disabled_action_not_counted_against_max_rows() -> None:
    plan = _plan(
        wake_pending=0,
        wake_claimed=0,
        opts=DrainOptions(dry_run=False, fail_queued_activations=False, max_rows=2),
    )
    assert plan["refusals"] == []


def test_budget_reset_only_when_scope_exists() -> None:
    assert (
        _plan(today_scope_exists=False, opts=DrainOptions(dry_run=False, reset_today_budgets=True))[
            "actions"
        ]["reset_today_budgets"]["count"]
        == 0
    )
