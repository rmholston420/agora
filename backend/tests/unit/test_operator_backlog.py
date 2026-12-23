"""Unit tests for the pure backlog roll-up."""

from __future__ import annotations

from agora.services.operator_backlog import summarize_backlog


def _empty() -> dict:
    return summarize_backlog(
        activations_queued=0,
        activations_running=0,
        wake_pending=0,
        wake_claimed=0,
        nonterminal_runs=0,
        nonterminal_run_ids=[],
        global_social_today=None,
    )


def test_empty_backlog_is_ready() -> None:
    report = _empty()
    assert report["ready_for_burn"] is True
    assert report["activations"] == {"queued": 0, "running": 0}
    assert report["global_social_today"] is None


def test_each_dimension_blocks_readiness() -> None:
    cases = [
        {"activations_queued": 1},
        {"activations_running": 1},
        {"wake_pending": 1},
        {"wake_claimed": 1},
        {"nonterminal_runs": 1, "nonterminal_run_ids": ["r1"]},
    ]
    base = dict(
        activations_queued=0,
        activations_running=0,
        wake_pending=0,
        wake_claimed=0,
        nonterminal_runs=0,
        nonterminal_run_ids=[],
        global_social_today=None,
    )
    for override in cases:
        assert summarize_backlog(**{**base, **override})["ready_for_burn"] is False, override


def test_budget_spend_reported_but_not_gating() -> None:
    report = summarize_backlog(
        activations_queued=0,
        activations_running=0,
        wake_pending=0,
        wake_claimed=0,
        nonterminal_runs=0,
        nonterminal_run_ids=[],
        global_social_today={
            "window_start": "2026-12-23T00:00:00+00:00",
            "ceilings": {"tokens": 200_000},
            "spent": {"tokens": 199_999},
            "reserved": {},
        },
    )
    assert report["ready_for_burn"] is True
    assert report["global_social_today"]["spent"]["tokens"] == 199_999
