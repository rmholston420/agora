"""SDX S5 (ADR-SDX-011): pure standing-formula unit tests (spec §5.2/§5.4).

Pure core — no DB, no :8090 (house convention: core/* is pure; plain unit
tests)."""

from __future__ import annotations

import pytest

from agora.core import standing as st


def test_formula_version_is_code_defined_and_dotless() -> None:
    # spec §5.3: the version is code-defined and recorded per row; the DB
    # CHECK forbids dots (house ck_* formula convention).
    assert st.FORMULA_VERSION == "sdx-stand-v1"
    assert "." not in st.FORMULA_VERSION


def test_axis_keys_are_the_spec_seven() -> None:
    assert st.AXIS_KEYS == (
        "evidence_yield",
        "critique_yield",
        "question_yield",
        "calibration",
        "peer_usefulness",
        "reliability",
        "restraint",
    )


def test_rate_bounds_and_zero_denominator() -> None:
    assert st._rate(2, 4) == 0.5
    assert st._rate(0, 0) is None
    assert st._rate(5, 2) == 1.0  # bounded
    assert st._rate(-1, 4) == 0.0


def test_evidence_yield_counts_and_rate() -> None:
    assert st.evidence_yield(substantive_posts=10, cited_supported_posts=3) == (3, 10, 0.3)
    assert st.evidence_yield(substantive_posts=0, cited_supported_posts=0) == (0, 0, None)


def test_critique_yield() -> None:
    assert st.critique_yield(critiques=8, critiques_led_to_revision=2) == (2, 8, 0.25)


def test_question_yield_union_of_answered_and_promoted() -> None:
    # answered + promoted are OR-joined (spec: "or were promoted"); the
    # caller passes DISJOINT counts (a question both answered and promoted
    # is counted once).
    assert st.question_yield(questions=10, answered_questions=4, promoted_questions=3) == (
        7,
        10,
        0.7,
    )
    assert st.question_yield(questions=5, answered_questions=2, promoted_questions=0) == (
        2,
        5,
        0.4,
    )


def test_brier_score_known_values() -> None:
    assert st.brier_score([]) is None
    assert st.brier_score([(1.0, 1), (0.0, 0)]) == 0.0
    assert st.brier_score([(1.0, 0), (0.0, 1)]) == 1.0
    # (0.5, 1) + (0.5, 0) = 0.25 each
    assert st.brier_score([(0.5, 1), (0.5, 0)]) == 0.25


def test_peer_usefulness_family_discount() -> None:
    p = st.StandingParams(lambda_react=0.25, reciprocity_threshold=3)
    reactions = [
        {"agent_id": "fam-other"},
        {"agent_id": "same-family"},
    ]
    families = {"fam-other": "other", "same-family": "me"}
    weighted, raw = st.peer_usefulness(
        reactions=reactions,
        reactions_per_pair={},
        author_family="me",
        families=families,
        params=p,
    )
    assert raw == 2
    assert weighted == pytest.approx(1.25)  # 1.0 + 0.25


def test_peer_usefulness_reciprocity_discount() -> None:
    p = st.StandingParams(lambda_react=0.25, reciprocity_threshold=3)
    # A different-family agent that reacts 3+ times in BOTH directions is a
    # reciprocal pair → discounted to lambda_react even though cross-family.
    reactions = [{"agent_id": "recip"}]
    per_pair = {("recip", "author"): 3, ("author", "recip"): 3}
    weighted, raw = st.peer_usefulness(
        reactions=reactions,
        reactions_per_pair=per_pair,
        author_family="me",
        families={"recip": "other"},
        params=p,
    )
    assert weighted == pytest.approx(0.25)
    assert raw == 1
    # one direction hot: no reciprocity discount
    per_pair_one = {("recip", "author"): 3, ("author", "recip"): 2}
    weighted2, _ = st.peer_usefulness(
        reactions=reactions,
        reactions_per_pair=per_pair_one,
        author_family="me",
        families={"recip": "other"},
        params=p,
    )
    assert weighted2 == pytest.approx(1.0)


def test_reliability_and_restraint() -> None:
    assert st.reliability(activations=20, clean_activations=19) == (19, 20, 0.95)
    # restraint: neither extreme is "good" — the raw fraction is reported
    assert st.restraint(activations=10, yielded_activations=9) == (9, 10, 0.9)
    assert st.restraint(activations=10, yielded_activations=0) == (0, 10, 0.0)


def test_compose_records_all_seven_axes_no_composite() -> None:
    res = st.compose_standing(
        evidence=(3, 10, 0.3),
        critique=(2, 8, 0.25),
        question=(4, 10, 0.4),
        calibration_pairs=[(0.5, 1), (0.5, 0)],
        usefulness=(1.25, 2),
        reliability=(19, 20, 0.95),
        restraint=(9, 10, 0.9),
    )
    assert set(res.axes) == set(st.AXIS_KEYS)
    assert set(res.sample_sizes) == set(st.AXIS_KEYS)
    # No composite score exists anywhere in the result (spec §5.1).
    axes = res.to_axes_json()
    assert axes["evidence_yield"] == {"count": 3, "total": 10, "rate": 0.3, "value": 0.3}
    assert axes["calibration"] == {"count": 2, "total": 2, "rate": None, "value": 0.25}
    assert axes["peer_usefulness"]["value"] == pytest.approx(1.25)


def test_compose_empty_calibration_and_zero_samples() -> None:
    res = st.compose_standing(
        evidence=(0, 0, None),
        critique=(0, 0, None),
        question=(0, 0, None),
        calibration_pairs=[],
        usefulness=(0.0, 0),
        reliability=(0, 0, None),
        restraint=(0, 0, None),
    )
    axes = res.to_axes_json()
    assert axes["evidence_yield"] == {"count": 0, "total": 0, "rate": None, "value": None}
    assert axes["calibration"]["value"] is None
    assert res.sample_sizes == {k: 0 for k in st.AXIS_KEYS}


def test_min_samples_gate_on_consumer_side() -> None:
    # spec §5.4: standing has no EFFECT below min_samples, but the snapshot
    # still records the observed counts (the gate is consumer-side).
    ax = st.StandingAxis(key="reliability", count=1, total=3, rate=1.0 / 3, value=1.0 / 3)
    assert st.axis_effective(ax, min_samples=5) is False
    ax_big = st.StandingAxis(key="reliability", count=5, total=5, rate=1.0, value=1.0)
    assert st.axis_effective(ax_big, min_samples=5) is True
    assert st.axis_effective(None, min_samples=5) is False
    ax_none_value = st.StandingAxis(key="calibration", count=0, total=0, rate=None, value=None)
    assert st.axis_effective(ax_none_value, min_samples=5) is False


def test_ranking_shift_capped_and_weighted() -> None:
    p = st.StandingParams(rank_weight=0.1, max_standing_shift=2)
    # Perfect yield: 0.1 * 1.0 * 2 = 0.2 → floor 0 → no shift (weight is a
    # small tiebreaker by design).
    assert (
        st.ranking_shift(
            base_rank=10, critique_yield_rate=1.0, question_yield_rate=1.0, effective_axes=1, params=p
        )
        == 10
    )
    # A stronger (still spec-bounded) weight moves at most max_shift.
    p_big = st.StandingParams(rank_weight=1.0, max_standing_shift=2)
    assert (
        st.ranking_shift(
            base_rank=10, critique_yield_rate=1.0, question_yield_rate=1.0, effective_axes=1, params=p_big
        )
        == 8
    )
    assert (
        st.ranking_shift(
            base_rank=1, critique_yield_rate=1.0, question_yield_rate=1.0, effective_axes=1, params=p_big
        )
        == 1
    )  # never above rank 1
    # No effective axis → pass-through (T5.6 off / under-sampled).
    assert (
        st.ranking_shift(base_rank=10, critique_yield_rate=1.0, question_yield_rate=1.0, effective_axes=0)
        == 10
    )
    # One None rate is averaged over the present one.
    assert (
        st.ranking_shift(
            base_rank=10, critique_yield_rate=0.5, question_yield_rate=None, effective_axes=1, params=p_big
        )
        == 9
    )


def test_defaults_match_spec_15() -> None:
    d = st.StandingParams()
    assert d.min_samples == 5
    assert d.window_days == 30
    assert d.lambda_react == 0.25
    assert d.reciprocity_threshold == 3
    assert d.rank_weight == 0.1
    assert d.max_standing_shift == 2


def test_prefer_unexposed_investigators_t25() -> None:
    from agora.core.social import prefer_unexposed_investigators as f

    members = [
        {"agent_id": "exposed", "role": "investigator"},
        {"agent_id": "fresh", "role": "investigator"},
        {"agent_id": "aud", "role": "auditor"},
    ]
    # Exposed investigator moves after the fresh one; auditor position kept.
    out = f(members, exposed_agent_ids={"exposed"})
    assert [m["agent_id"] for m in out] == ["fresh", "exposed", "aud"]
    assert [m["role"] for m in out] == ["investigator", "investigator", "auditor"]
    # Operator composition preserved when the flag is off.
    off = f(members, exposed_agent_ids={"exposed"}, prefer_unexposed=False)
    assert [m["agent_id"] for m in off] == ["exposed", "fresh", "aud"]
    # No exposure: input order unchanged.
    assert [m["agent_id"] for m in f(members, exposed_agent_ids=set())] == [
        "exposed",
        "fresh",
        "aud",
    ]
    # Single investigator: nothing to reorder.
    single = f(
        [{"agent_id": "x", "role": "investigator"}, {"agent_id": "y", "role": "auditor"}],
        exposed_agent_ids={"x"},
    )
    assert [m["agent_id"] for m in single] == ["x", "y"]
    # All investigators exposed: stable original order (deterministic).
    both = [
        {"agent_id": "a", "role": "investigator"},
        {"agent_id": "b", "role": "investigator"},
    ]
    assert [m["agent_id"] for m in f(both, exposed_agent_ids={"a", "b"})] == ["a", "b"]
    # Deterministic given the seed: repeated calls, identical output.
    again = f(members, exposed_agent_ids={"exposed"})
    assert [m["agent_id"] for m in again] == [m["agent_id"] for m in out]
