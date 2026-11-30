"""SDX S3 T3.3/T3.4/T3.5: unit tests for the pure dynamics alert +
intervention policy core (``agora.core.dynamics_alerts``).

Covers the S3 acceptance scenarios at the pure layer:
herd_flip (conformity), hub (attention HHI + hub cap), bridging (cross
cluster exposure), flooder (burst), reaction_ring, lineage composition,
and the off/shadow/alternating evaluation modes (T-SDX-17/21/23/26/38 +
the mode-mapping rows of §7.3/§9.3).
"""

from __future__ import annotations

from agora.core import dynamics_alerts as da


def _types(alerts: list[da.AlertSpec]) -> list[str]:
    return sorted(a.alert_type for a in alerts)


# --- room-scope alerts (spec §4.4/§7.2) ------------------------------------


def test_hub_scenario_attention_hhi_alert():
    metrics = {"attention_hhi": {"value": 0.52}}
    alerts = da.evaluate_room_alerts(metrics)
    assert _types(alerts) == ["attention_hhi"]


def test_attention_hhi_at_threshold_does_not_alert():
    metrics = {"attention_hhi": {"value": 0.35}}
    assert da.evaluate_room_alerts(metrics) == []


def test_flooder_scenario_burst_alert():
    metrics = {"burst_score": {"value": 6.0}}
    assert _types(da.evaluate_room_alerts(metrics)) == ["burst_score"]


def test_gini_alert_and_fair_share_mapping():
    metrics = {"author_activity_gini": {"value": 0.7}}
    assert _types(da.evaluate_room_alerts(metrics)) == ["author_activity_gini"]
    assert da.interventions_for_alert("author_activity_gini", set()) == ["fair_share"]


def test_neglected_questions_alert_above_three():
    assert _types(da.evaluate_room_alerts({"neglected_questions": {"value": 4}})) == ["neglected_questions"]
    assert da.evaluate_room_alerts({"neglected_questions": {"value": 3}}) == []


def test_modularity_requires_two_sized_communities():
    metrics = {"modularity": {"value": 0.6}}
    # high modularity but only one community → no alert (spec §7.2 gate)
    assert da.evaluate_room_alerts(metrics, community_sizes=(5,)) == []
    # two communities of >= 2 agents → alert
    alerts = da.evaluate_room_alerts(metrics, community_sizes=(3, 2))
    assert _types(alerts) == ["modularity"]


def test_cross_cluster_exposure_is_low_side():
    # below 0.2 triggers; above does not
    assert _types(da.evaluate_room_alerts({"cross_cluster_exposure": {"value": 0.1}})) == [
        "cross_cluster_exposure"
    ]
    assert da.evaluate_room_alerts({"cross_cluster_exposure": {"value": 0.4}}) == []


def test_lineage_homophily_high_side():
    assert _types(da.evaluate_room_alerts({"lineage_homophily": {"value": 0.4}})) == ["lineage_homophily"]


def test_room_single_family_composition_alerts():
    metrics = {"lineage_composition": {"n_raw": 5, "n_family": 1, "n_effective": 2.25}}
    assert _types(da.evaluate_room_alerts(metrics)) == ["low_lineage_diversity"]


def test_room_two_families_no_lineage_alert():
    metrics = {"lineage_composition": {"n_raw": 5, "n_family": 2, "n_effective": 2.25}}
    assert da.evaluate_room_alerts(metrics) == []


def test_custom_threshold_overrides_default():
    metrics = {"burst_score": {"value": 3.0}}
    assert da.evaluate_room_alerts(metrics) == []
    assert _types(da.evaluate_room_alerts(metrics, thresholds={"burst_score": 2.0})) == ["burst_score"]


# --- lineage scope (spec §4.4 ballot electorate + stance cluster) ----------


def test_electorate_low_effective_ratio_alerts():
    spec = da.evaluate_lineage_scope({"n_raw": 6, "n_family": 2, "n_effective": 2.0})
    assert spec is not None and spec.alert_type == "low_lineage_diversity"
    assert spec.scope_kind == "ballot"


def test_electorate_healthy_no_alert():
    assert da.evaluate_lineage_scope({"n_raw": 6, "n_family": 2, "n_effective": 4.0}) is None


def test_stance_cluster_single_family_alerts():
    spec = da.evaluate_lineage_scope({"n_raw": 4, "n_family": 1, "n_effective": None})
    assert spec is not None and spec.scope_kind == "target"


def test_stance_cluster_two_families_no_alert():
    assert da.evaluate_lineage_scope({"n_raw": 4, "n_family": 2, "n_effective": None}) is None


def test_empty_composition_never_alerts():
    assert da.evaluate_lineage_scope({}) is None


# --- conformity (spec §6.5 / T-SDX-17 herd_flip) ----------------------------


def test_herd_flip_rate_alert():
    tm = {
        "toward_majority_flip_rate": {"value": 0.8},
        "flip_count": {"value": 5},
    }
    spec = da.evaluate_target_conformity(tm, target_key="a1")
    assert spec is not None
    assert spec.alert_type == "conformity_suspected"
    assert spec.scope_id == "a1"


def test_flips_below_minimum_never_alerts():
    tm = {
        "toward_majority_flip_rate": {"value": 0.9},
        "flip_count": {"value": 2},
    }
    assert da.evaluate_target_conformity(tm, target_key="a1") is None


def test_flips_count_missing_fails_closed():
    # No persisted count (pre-fix data) → the >=3 guard is UNKNOWN → no alert.
    tm = {"toward_majority_flip_rate": {"value": 0.9}}
    assert da.evaluate_target_conformity(tm, target_key="a1") is None


def test_unjustified_shift_alert():
    tm = {
        "unjustified_shift_rate": {"value": 0.6},
        "revision_count": {"value": 4},
    }
    spec = da.evaluate_target_conformity(tm, target_key="a2")
    assert spec is not None and spec.alert_type == "conformity_suspected"


def test_stable_target_no_conformity_alert():
    tm = {
        "toward_majority_flip_rate": {"value": 0.2},
        "flip_count": {"value": 4},
        "unjustified_shift_rate": {"value": 0.1},
        "revision_count": {"value": 5},
    }
    assert da.evaluate_target_conformity(tm, target_key="a3") is None


# --- reaction ring (spec §5.4 / T-SDX-38) -----------------------------------


def test_full_triangle_is_a_ring():
    # a→b, a→c, b→a, b→c, c→a, c→b: 6 edges / 6 possible = 1.0 > 0.6,
    # 100% of outgoing reactions stay inside (> 70%).
    rba = {"a": ["b", "c"], "b": ["a", "c"], "c": ["a", "b"]}
    groups = da.detect_reaction_rings(rba)
    assert len(groups) == 1
    assert groups[0] == frozenset({"a", "b", "c"})


def test_pair_is_not_a_ring():
    rba = {"a": ["b"], "b": ["a"]}
    assert da.detect_reaction_rings(rba) == []


def test_loose_triangle_is_not_a_ring():
    # a→b, b→c, c→a: 3/6 = 0.5 <= 0.6 density → not a ring
    rba = {"a": ["b"], "b": ["c"], "c": ["a"]}
    assert da.detect_reaction_rings(rba) == []


def test_ring_leaking_outside_is_not_a_ring():
    # triangle plus each member reacting to outsider x: 6 inside + 3 outside
    # → 6/9 = 0.667 > 0.6 density, but inside fraction 6/9 = 0.667 <= 0.7
    rba = {
        "a": ["b", "c", "x"],
        "b": ["a", "c", "x"],
        "c": ["a", "b", "x"],
    }
    assert da.detect_reaction_rings(rba) == []


def test_four_agent_clique_is_a_single_ring():
    rba = {
        "a": ["b", "c", "d"],
        "b": ["a", "c", "d"],
        "c": ["a", "b", "d"],
        "d": ["a", "b", "c"],
    }
    groups = da.detect_reaction_rings(rba)
    assert groups == [frozenset({"a", "b", "c", "d"})]


def test_no_reactions_no_ring():
    assert da.detect_reaction_rings({"a": [], "b": []}) == []


# --- intervention mapping (spec §7.3) ---------------------------------------


def test_alert_to_intervention_map():
    assert da.interventions_for_alert("attention_hhi", set()) == ["hub_item_cap"]
    assert da.interventions_for_alert("cross_cluster_exposure", set()) == ["bridge_quota"]
    assert da.interventions_for_alert("neglected_questions", set()) == ["scout_wake"]
    assert da.interventions_for_alert("burst_score", set()) == ["burst_cooldown"]
    assert da.interventions_for_alert("low_lineage_diversity", set()) == ["inform"]
    assert da.interventions_for_alert("reaction_ring", set()) == ["inform"]


def test_cross_family_pairing_needs_both_alerts_open():
    # spec §7.3: modularity → cross_family_pairing ONLY when
    # lineage_homophily is also open.
    assert da.interventions_for_alert("modularity", set()) == []
    assert da.interventions_for_alert("modularity", {"lineage_homophily"}) == ["cross_family_pairing"]


def test_conformity_inform_default_plus_policy_extras():
    assert da.interventions_for_alert("conformity_suspected", set()) == ["inform"]
    assert da.interventions_for_alert(
        "conformity_suspected",
        set(),
        {"conformity_responses": ["assign_dissent", "show_priors"]},
    ) == ["inform", "assign_dissent", "show_priors"]


def test_policy_can_disable_interventions():
    assert da.interventions_for_alert("burst_score", set(), {"enabled_interventions": ["inform"]}) == []


def test_unknown_alert_type_maps_to_nothing():
    assert da.interventions_for_alert("no_such_alert", set()) == []


# --- evaluation modes (spec §9.3 / T-SDX-23) ---------------------------------


def test_mode_off_always_active():
    assert da.alternating_active("off", "s", "room", 1) is True


def test_mode_shadow_never_active():
    assert da.alternating_active("shadow", "s", "room", 1) is False


def test_mode_alternating_is_deterministic_and_varies():
    a = da.alternating_active("alternating", "seed-1", "room-A", 3)
    b = da.alternating_active("alternating", "seed-1", "room-A", 3)
    assert a is b  # deterministic for the same (seed, room, session)
    seen = {da.alternating_active("alternating", "seed-1", "room-A", i) for i in range(20)}
    # a 20-session sweep must actually alternate, not stick to one side
    assert seen == {True, False}


def test_alternating_seed_changes_pattern():
    s1 = [da.alternating_active("alternating", "seed-A", "room", i) for i in range(10)]
    s2 = [da.alternating_active("alternating", "seed-B", "room", i) for i in range(10)]
    assert s1 != s2
