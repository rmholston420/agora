"""Unit tests for ops/research/exp_req_08_telemetry.py (pure builders)."""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_REPO = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "exp_req_08_telemetry", _REPO / "ops" / "research" / "exp_req_08_telemetry.py"
)
assert _spec and _spec.loader
tel = importlib.util.module_from_spec(_spec)
sys.modules["exp_req_08_telemetry"] = tel
_spec.loader.exec_module(tel)


def _ts(minute: int) -> datetime:
    return datetime(2026, 12, 23, 1, minute, tzinfo=UTC)


def _acts(*ids: str) -> list[tuple]:
    return [(aid, _ts(i + 1), _ts(i + 1)) for i, aid in enumerate(ids)]


def test_round_rank_is_chronological_not_input_order() -> None:
    acts = [("c", _ts(3), _ts(3)), ("a", _ts(1), _ts(1)), ("b", _ts(2), _ts(2))]
    assert tel._round_rank(acts) == {"a": 1, "b": 2, "c": 3}


def test_new_source_rate_counts_distinct_first_citations() -> None:
    series = tel.build_series(
        _acts("a1", "a2", "a3"),
        citations=[
            ("a1", "s1"),
            ("a1", "s1"),
            ("a1", "s2"),  # dup passage: still 2 distinct
            ("a2", "s2"),
            ("a2", "s3"),  # 1 new of 2
            ("a3", "s3"),  # 0 new
        ],
        calls=[("a1", 100, 20), ("a1", 50, 10), ("a3", 10, 5)],
    )
    r1, r2, r3 = series["rounds"]
    assert (r1["distinct_sources"], r1["new_sources"], r1["new_source_rate"]) == (2, 2, 1.0)
    assert (r2["distinct_sources"], r2["new_sources"], r2["new_source_rate"]) == (2, 1, 0.5)
    assert (r3["distinct_sources"], r3["new_sources"], r3["new_source_rate"]) == (1, 0, 0.0)
    assert r1["total_tokens"] == 180 and r2["total_tokens"] == 0
    assert series["summary"]["distinct_sources_total"] == 3
    assert series["summary"]["citation_bearing_rounds"] == 3


def test_citation_free_rounds_have_none_rate() -> None:
    series = tel.build_series(_acts("a1", "a2"), citations=[("a1", "s1")], calls=[])
    assert series["rounds"][1]["new_source_rate"] is None
    assert series["rounds"][1]["citations"] == 0


def test_unassigned_citations_counted_not_dropped() -> None:
    series = tel.build_series(
        _acts("a1"),
        citations=[("a1", "s1"), (None, "s9"), ("ghost", "s8")],
        calls=[],
    )
    assert series["summary"]["unassigned_citations"] == 2
    assert series["summary"]["distinct_sources_total"] == 1


def test_saturation_requires_min_round_and_window() -> None:
    # Rounds 1-2 saturate early (rate 0) but min_round=8 blocks it;
    # rounds 8-9 saturate consecutively -> fires at 9.
    acts = _acts(*[f"a{i}" for i in range(1, 10)])
    cites = [("a1", "s1"), ("a2", "s1")]
    for i in range(3, 10):
        cites.append((f"a{i}", "s1"))
    series = tel.build_series(acts, citations=cites, calls=[])
    assert tel.detect_saturation(series, theta=0.3, window=2, min_round=8) == {
        "saturated": True,
        "first_saturated_round": 9,
    }
    assert tel.detect_saturation(series, theta=0.3, window=3, min_round=8)["saturated"] is False


def test_pre_floor_rounds_do_not_build_streak() -> None:
    # A below-theta round 7 must not count toward a window=2 fire at 8.
    acts = _acts(*[f"a{i}" for i in range(1, 10)])
    cites = [("a7", "s1"), ("a8", "s1"), ("a9", "s1")]
    series = tel.build_series(acts, citations=cites, calls=[])
    assert tel.detect_saturation(series, theta=0.3, window=2, min_round=8) == {
        "saturated": True,
        "first_saturated_round": 9,
    }
    assert tel.detect_saturation(series, theta=0.3, window=3, min_round=8)["saturated"] is False


def test_discourse_rounds_neither_extend_nor_break_streak() -> None:
    acts = _acts(*[f"a{i}" for i in range(1, 10)])
    cites = [(f"a{i}", "s1") for i in [1, 2, 3, 4, 5, 6, 8, 9]]  # a7 empty
    series = tel.build_series(acts, citations=cites, calls=[])
    # Streak reaches 2 at round 2 but below min_round; rounds 8,9 -> fires at 9.
    assert tel.detect_saturation(series, theta=0.3, window=2, min_round=8)["first_saturated_round"] == 9
