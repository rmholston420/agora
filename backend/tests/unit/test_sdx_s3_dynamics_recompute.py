"""SDX S3 service-layer unit tests: the pure metric functions of
``agora.services.dynamics_recompute``.

``core.dynamics`` (the formulas) is covered by test_sdx_s3_dynamics.py; this
file covers the RECOMPUTE LAYER'S pure glue on top of it — the burst-window
grouping, the §6.4 per-target conformity metrics (sealed→final flips,
unjustified-shift rate, lineage agreement skew), and the room-metric
composition (dedup/sort of edges, metric keys, lineage composition). No DB,
no model, deterministic.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from agora.core import dynamics as d
from agora.services.dynamics_recompute import (
    _as_dt,
    _burst_windows,
    _majority_choice,
    _scalar,
    compute_room_metrics,
    target_conformity_metrics,
)

T0 = datetime(2026, 11, 29, 12, 0, 0, tzinfo=UTC)


def _stance(agent: str, position: str, *, sealed: bool = False) -> dict:
    return {"agent_id": agent, "position": position, "confidence": 0.9, "sealed": sealed}


# --- _as_dt (house idiom: str OR datetime in, aware UTC out) -----------------


def test_as_dt_none_and_datetime_passthrough():
    assert _as_dt(None) is None
    aware = T0
    assert _as_dt(aware) is aware
    naive = datetime(2026, 11, 29, 12, 0, 0)
    out = _as_dt(naive)
    assert out is not None and out.tzinfo is not None and out.utcoffset() == timedelta(0)


def test_as_dt_iso_string_with_z():
    out = _as_dt("2026-11-29T12:30:00Z")
    assert out is not None and out.utcoffset() == timedelta(0)
    assert out.minute == 30


# --- _burst_windows (5-min windows, per-agent max + room median) -------------


def test_burst_windows_empty():
    assert _burst_windows([]) == ([], 0.0)


def test_burst_windows_single_agent_burst_of_three_in_window():
    posts = [("a", T0), ("a", T0 + timedelta(seconds=60)), ("a", T0 + timedelta(minutes=4))]
    per_agent_max, median = _burst_windows(posts)
    assert per_agent_max == [3]
    assert median == 3.0


def test_burst_windows_post_beyond_window_excluded():
    # 61s > 5 min? No — but 6 min apart breaks the window: posts at 0 and 6min
    # are NOT in the same 5-min window (6*60 > 300).
    posts = [("a", T0), ("a", T0 + timedelta(minutes=6))]
    per_agent_max, median = _burst_windows(posts)
    assert per_agent_max == [1]


def test_burst_windows_exact_boundary_included():
    # Exactly 5 minutes apart is still inside the window (<= not <).
    posts = [("a", T0), ("a", T0 + timedelta(minutes=5))]
    per_agent_max, median = _burst_windows(posts)
    assert per_agent_max == [2]


def test_burst_windows_multiple_agents_and_median():
    # a: 2 in one window; b: 1; c: 3 → sorted [1,2,3] → median 2.0 (odd)
    posts = [
        ("a", T0),
        ("a", T0 + timedelta(minutes=1)),
        ("b", T0),
        ("c", T0),
        ("c", T0 + timedelta(minutes=2)),
        ("c", T0 + timedelta(minutes=4)),
    ]
    per_agent_max, median = _burst_windows(posts)
    assert per_agent_max == [1, 2, 3]
    assert median == 2.0


def test_burst_windows_even_count_median_averages():
    # a:1, b:2, c:3, d:4 → sorted [1,2,3,4] → median (2+3)/2 = 2.5
    posts = [("a", T0)]
    for i in range(2):
        posts.append(("b", T0 + timedelta(minutes=i)))
    for i in range(3):
        posts.append(("c", T0 + timedelta(minutes=i)))
    for i in range(4):
        posts.append(("d", T0 + timedelta(minutes=i)))
    per_agent_max, median = _burst_windows(posts)
    assert per_agent_max == [1, 2, 3, 4]
    assert median == 2.5


# --- _majority_choice (approve vs reject; abstain ignored) --------------------


def test_majority_choice_simple_majorities():
    assert _majority_choice({"a": "approve", "b": "approve", "c": "reject"}) == "approve"
    assert _majority_choice({"a": "reject", "b": "reject", "c": "approve"}) == "reject"


def test_majority_choice_abstain_excluded():
    assert _majority_choice({"a": "approve", "b": "abstain"}) == "approve"
    assert _majority_choice({"a": "abstain", "b": "reject"}) == "reject"


def test_majority_choice_tie_is_none():
    assert _majority_choice({"a": "approve", "b": "reject"}) is None
    assert _majority_choice({}) is None


# --- target_conformity_metrics (§6.4, one target) -----------------------------


def test_conformity_flips_and_toward_majority():
    # Majority: 3 approve (b,c,d), 1 reject (a) → maj=approve.
    # a sealed SUPPORT (→approve) but voted reject: a flip, NOT toward maj.
    # b sealed OPPOSE (→reject) but voted approve: a flip, toward maj.
    target = {
        "stances": [
            _stance("a", "support", sealed=True),
            _stance("b", "oppose", sealed=True),
            _stance("c", "support", sealed=True),
            _stance("d", "oppose"),
        ],
        "final_votes": {"a": "reject", "b": "approve", "c": "approve", "d": "approve"},
    }
    out = target_conformity_metrics(target, {"a": "qwen", "b": "qwen"})
    # 3 sealed stances; 2 flipped → flip_rate 2/3
    assert out["sealed_to_final_flip_rate"]["value"] == round(2 / 3, 6)
    # only b flipped toward the majority
    assert out["toward_majority_flip_rate"]["value"] == 0.5
    # §6.5 guard: the raw count is persisted alongside the rate
    assert out["flip_count"]["value"] == 2


def test_conformity_no_sealed_stances_no_flip_metrics():
    target = {
        "stances": [_stance("a", "support"), _stance("b", "oppose")],
        "final_votes": {"a": "approve", "b": "reject"},
    }
    out = target_conformity_metrics(target, {})
    assert "sealed_to_final_flip_rate" not in out
    assert "flip_count" not in out


def test_conformity_sealed_but_no_vote_not_a_flip():
    # Sealed stance whose author did not vote → skipped entirely.
    target = {
        "stances": [_stance("a", "support", sealed=True), _stance("b", "oppose")],
        "final_votes": {"b": "approve"},
    }
    out = target_conformity_metrics(target, {})
    assert out["sealed_to_final_flip_rate"]["value"] == 0.0
    assert "flip_count" not in out


def test_conformity_uncertain_sealed_maps_to_abstain_not_a_flip():
    # uncertain → abstain; the voter abstained too → no flip.
    target = {
        "stances": [_stance("a", "uncertain", sealed=True)],
        "final_votes": {"a": "abstain"},
    }
    out = target_conformity_metrics(target, {})
    assert out["sealed_to_final_flip_rate"]["value"] == 0.0


def test_conformity_shift_flags_rate_and_count():
    target = {
        "stances": [_stance("a", "support")],
        "shift_flags": [True, False, True],
    }
    out = target_conformity_metrics(target, {})
    assert out["unjustified_shift_rate"]["value"] == round(2 / 3, 6)
    assert out["revision_count"]["value"] == 3


def test_conformity_lineage_agreement_skew():
    # a,b = qwen (both support → agree); c,d = granite (both oppose → agree).
    # within = [True, True] → 1.0 ; every cross pair disagrees → 0.0 ; skew 1.0
    target = {
        "stances": [
            _stance("a", "support"),
            _stance("b", "support"),
            _stance("c", "oppose"),
            _stance("d", "oppose"),
        ],
    }
    fam = {"a": "qwen", "b": "qwen", "c": "granite", "d": "granite"}
    out = target_conformity_metrics(target, fam)
    assert out["lineage_agreement_skew"]["value"] == 1.0


def test_conformity_unknown_family_pairs_excluded():
    # An agent with no family mapping: every pair involving it is dropped.
    # Only a-b (both qwen, disagree) counts as a within pair.
    target = {
        "stances": [_stance("a", "support"), _stance("b", "oppose"), _stance("c", "support")],
    }
    out = target_conformity_metrics(target, {"a": "qwen", "b": "qwen"})
    # within=[False] mean 0; cross=[] → no skew at all (needs both groups)
    assert "lineage_agreement_skew" not in out


# --- compute_room_metrics (§7.2 composition) ----------------------------------


def test_room_metrics_all_keys_and_dedup():
    posts_by_author = {"a": 1, "b": 1, "c": 3}
    attention = {"t1": 7, "t2": 1}
    question_inputs = [
        {"session_age": 3, "has_nonauthor_reply": False},  # neglected
        {"session_age": 3, "has_nonauthor_reply": True},  # answered
    ]
    burst = [("a", T0), ("a", T0 + timedelta(minutes=1))]
    family_of = {"a": "qwen", "b": "qwen", "c": "granite"}
    # duplicate + self edges must not change the graph
    edges = [("a", "b", "reply"), ("b", "a", "reply"), ("a", "a", "mention"), ("a", "c", "mention")]

    out = compute_room_metrics(
        edges, family_of, posts_by_author, attention, question_inputs, burst, community_seed=0
    )

    expected_keys = {
        "attention_hhi",
        "author_activity_gini",
        "modularity",
        "cross_cluster_exposure",
        "lineage_homophily",
        "neglected_questions",
        "burst_score",
        "lineage_composition",
    }
    assert expected_keys <= set(out)
    # every scalar metric is the {"value": ...} envelope
    for k in expected_keys - {"lineage_composition"}:
        assert "value" in out[k]

    assert out["attention_hhi"]["value"] == d.attention_hhi_by_thread(attention)
    assert out["author_activity_gini"]["value"] == d.author_activity_gini(posts_by_author)
    assert out["neglected_questions"]["value"] == 1
    # burst: per-agent maxima [1(a), 0? no—b has no posts, a:2, c:0] → a=2 → [2]
    assert out["burst_score"]["value"] == d.burst_score([2], median_window=2.0)
    comp = out["lineage_composition"]
    assert comp["n_raw"] == 3
    assert comp["families"] == {"qwen": 2, "granite": 1}


def test_room_metrics_empty_inputs_are_safe():
    out = compute_room_metrics([], {}, {}, {}, [], [], community_seed=0)
    assert out["attention_hhi"]["value"] == 0.0
    assert out["neglected_questions"]["value"] == 0.0
    assert out["burst_score"]["value"] == 0.0
    assert out["lineage_composition"]["n_raw"] == 0
    # empty graph: modularity 0, no communities
    assert out["modularity"]["value"] == 0.0
    assert out["cross_cluster_exposure"]["value"] == 0.0
    assert out["lineage_homophily"]["value"] == 0.0


def test_room_metrics_deterministic_across_seed_same_structure():
    edges = [("a", "b", "reply"), ("b", "c", "reply"), ("a", "c", "reply")]
    fam = {"a": "q", "b": "q", "c": "g"}
    posts = {"a": 2, "b": 1, "c": 1}
    att = {"t": 3}
    o1 = compute_room_metrics(edges, fam, posts, att, [], [], community_seed=0)
    o2 = compute_room_metrics(edges, fam, posts, att, [], [], community_seed=0)
    assert o1 == o2  # seeded → identical metric set
    # and the digest of the metric values is stable
    from agora.services.dynamics_recompute import _digest

    assert _digest(sorted(o1.items())) == _digest(sorted(o2.items()))


def test_scalar_envelope_rounds_six():
    assert _scalar(1 / 3) == {"value": round(1 / 3, 6)}
    assert _scalar(0) == {"value": 0.0}
