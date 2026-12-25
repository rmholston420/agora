"""ADR-0091 pure-core tests: frontier, batching, dedup, saturation."""

import pytest

from agora.core.evidence_gathering import (
    BatchStats,
    CoverageLedger,
    Frontier,
    GatherPlan,
    GatherReport,
    SearchHit,
    is_saturated,
    plan_batch,
)


def plan(**overrides):
    base = dict(
        claim_id="c1",
        seed_queries=("q1", "q2"),
        max_sources=100,
        batch_size=3,
        per_domain_cap=2,
        saturation_threshold=0.1,
        saturation_k=2,
    )
    base.update(overrides)
    return GatherPlan(**base)


def test_plan_validation():
    assert plan().validate() == ()
    assert "no_seed_queries" in plan(seed_queries=()).validate()
    assert "saturation_threshold_out_of_range" in plan(saturation_threshold=0.0).validate()


def test_frontier_dedupes_and_pops_fifo():
    f = Frontier(("a", "b", "a"))
    assert len(f) == 2
    assert f.expand(("b", "c")) == 1
    assert f.pop_batch(2) == ("a", "b")
    assert f.pop_batch(5) == ("c",)
    assert len(f) == 0


def test_ledger_dedups_by_hash_and_url():
    led = CoverageLedger()
    assert led.record_fetch(SearchHit("u1", "d1"), "h1") == "unique"
    assert led.record_fetch(SearchHit("u1", "d1"), "h1") == "duplicate"  # same URL
    assert led.record_fetch(SearchHit("u2", "d1"), "h1") == "duplicate"  # same content
    assert led.record_fetch(SearchHit("u3", "d1"), "h2", rejection="fetch_failed") == "rejected"
    assert led.unique_count == 1 and led.fetched == 3
    assert led.rejected == {"fetch_failed": 1}


def test_plan_batch_respects_caps():
    led = CoverageLedger()
    led.record_fetch(SearchHit("u1", "d1"), "h1")
    led.record_fetch(SearchHit("u2", "d1"), "h2")  # d1 at cap (2)
    hits = (
        SearchHit("u3", "d1"),  # domain cap
        SearchHit("u4", "d2"),
        SearchHit("u5", "d2"),
        SearchHit("u6", "d2"),  # batch_size = 3
        SearchHit("u7", "d3"),
    )
    batch = plan_batch(hits, plan(), led)
    assert batch == (SearchHit("u4", "d2"), SearchHit("u5", "d2"), SearchHit("u6", "d2"))


def test_saturation_requires_k_consecutive_below_threshold():
    p = plan()
    low = BatchStats(fetched=50, unique=2)  # 0.04 < 0.1
    high = BatchStats(fetched=50, unique=20)
    assert not is_saturated((low,), p)
    assert is_saturated((low, low), p)
    assert not is_saturated((low, high, low), p)  # reset by high batch
    assert is_saturated((high, low, low), p)


def test_report_validation():
    ok = GatherReport(
        "c1", fetched=10, unique=8, duplicates=1, rejected={}, saturated=True, stopped_reason="saturated"
    )
    assert ok.validate() == ()
    bad = GatherReport(
        "c1", fetched=2, unique=5, duplicates=0, rejected={}, saturated=False, stopped_reason="mystery"
    )
    assert set(bad.validate()) == {"unknown_stopped_reason", "fetched_below_unique"}


@pytest.mark.parametrize("stopped", ["saturated", "max_sources", "wall_time", "frontier_empty", "budget"])
def test_all_stopped_reasons_accepted(stopped):
    r = GatherReport("c1", 0, 0, 0, {}, False, stopped)
    assert r.validate() == ()
