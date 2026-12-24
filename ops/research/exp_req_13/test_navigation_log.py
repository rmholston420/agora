import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from exp_req_13.navigation_log import (  # noqa: E402
    DEFAULT_ANCHOR,
    ArmScore,
    NavEvent,
    NavKind,
    ReAnchorDepth,
    append_log,
    flip_verdict,
    load_log,
    measure_anchor,
    synthetic_fixture,
)


def _ev(kind, stale, depth=ReAnchorDepth.NONE):
    return NavEvent(kind=kind, identifier_known=True, stale=stale, reanchor_depth=depth)


def test_anchor_sufficient_records():
    evs = [_ev(NavKind.FUSED, i % 20 == 0, ReAnchorDepth.DEEP) for i in range(40)]
    a = measure_anchor(evs)
    assert a.sufficient and not a.default_applied
    assert a.stale_rate == 2 / 40


def test_anchor_insufficient_falls_back_to_default():
    a = measure_anchor([_ev(NavKind.EXACT, True) for _ in range(5)])
    assert not a.sufficient and a.default_applied and a.stale_rate == DEFAULT_ANCHOR


def test_anchor_semantic_without_reanchor_not_identifiable():
    # bare semantic hits cannot decide staleness until re-anchored
    a = measure_anchor([_ev(NavKind.SEMANTIC, True) for _ in range(40)])
    assert not a.sufficient


def test_flip_requires_all_three_conditions():
    anchor = measure_anchor(synthetic_fixture(), synthetic=True)
    exact, semantic = ArmScore(0.9, 800.0, 0.0), ArmScore(0.9, 700.0, 0.05)
    good = ArmScore(0.96, 400.0, 0.01)  # >=95%, 50% TTFF cut, stale <= anchor
    assert flip_verdict(exact, semantic, good, anchor).startswith("flip")
    assert flip_verdict(exact, semantic, ArmScore(0.94, 400.0, 0.01), anchor).startswith("hold")
    assert flip_verdict(exact, semantic, ArmScore(0.96, 500.0, 0.01), anchor).startswith("hold")  # <40% cut
    assert flip_verdict(exact, semantic, ArmScore(0.96, 400.0, 0.9), anchor).startswith("hold")  # stale


def test_synthetic_fixture_is_deterministic_and_labelled():
    a = measure_anchor(synthetic_fixture(seed=13), synthetic=True)
    assert a.synthetic and a.total_steps == 40
    assert [e.to_dict() for e in synthetic_fixture(seed=13)] == [e.to_dict() for e in synthetic_fixture(seed=13)]


def test_jsonl_roundtrip(tmp_path):
    p = str(tmp_path / "nav.jsonl")
    append_log(p, synthetic_fixture(n=6))
    assert len(load_log(p)) == 6
    json.loads(open(p).readline())
