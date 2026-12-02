"""SDX S3 unit tests: the pure dynamics core.

Covers the deterministic formulas (``agora.core.dynamics``, spec §7.2 —
"pure function of its inputs, no I/O, no model calls") and the pure edge
derivation (``agora.services.dynamics_edges.derive_edges``, spec §7.1).
No DB, no model.

Acceptance tests: T-SDX-21 (``hub`` — HHI > 0.25 on a concentrated thread
distribution), T-SDX-42 (``deterministic_digest`` — the same inputs yield the
same ``inputs_digest`` across processes/invocations), plus the edge-weight
rules of §7.1 that every alert/intervention downstream depends on.
"""

from __future__ import annotations

import uuid

from agora.core import dynamics as d
from agora.services.dynamics_edges import EdgeInput, _is_agent_id, derive_edges

# --- _is_agent_id (operator pseudo-author guard, 2026-12-02 r7) -------------


def test_is_agent_id_operator_pseudo_author_is_not_agent():
    """The T4.3 operator-note pseudo-author is a bare String, NOT an agent
    UUID. It must be rejected — binding it into the SdxInteractionEdge
    src/dst_agent_id UUID columns is what crash-looped the worker in r7."""
    assert _is_agent_id("operator") is False


def test_is_agent_id_accepts_real_agent_uuids():
    # Canonical hyphenated + undashed hex (the test fixtures use uuid4().hex).
    assert _is_agent_id("01a23620-481c-7fbd-8208-e8d0bdcdeaa9") is True
    assert _is_agent_id(uuid.uuid4().hex) is True


def test_is_agent_id_rejects_malformed_and_absent():
    assert _is_agent_id("") is False
    assert _is_agent_id("not-a-uuid") is False
    assert _is_agent_id("12345") is False  # too short / non-hex
    assert _is_agent_id(None) is False
    assert _is_agent_id(12345) is False  # non-str input is not an agent id


# --- HHI (hub detection, §7.2; T-SDX-21) ------------------------------------


def test_hhi_concentration_hub_scenario():
    # T-SDX-21: a `hub` room — one thread with 7 of 8 activations (share .875)
    # yields HHI = .875^2 + .125^2 = 0.78125 > 0.25.
    shares = [7 / 8, 1 / 8]
    assert d.hhi(shares) > 0.25
    assert d.hhi(shares) == 0.78125


def test_hhi_uniform_is_low():
    # 4 threads × 3 activations: HHI = 4 * (0.25)^2 = 0.25 — the boundary.
    assert d.hhi([0.25, 0.25, 0.25, 0.25]) == 0.25
    # 8 equal threads: 8 * (1/8)^2 = 0.125 < 0.25.
    assert d.hhi([1 / 8] * 8) < 0.25


def test_hhi_empty_is_zero():
    assert d.hhi([]) == 0.0


def test_attention_hhi_by_thread_counts():
    # Raw activation counts per thread — the formula normalizes internally.
    assert d.attention_hhi_by_thread({"t1": 7, "t2": 1}) == 0.78125
    assert d.attention_hhi_by_thread({}) == 0.0


# --- Gini (activity concentration, §7.2) -------------------------------------


def test_gini_uniform_is_zero():
    assert d.gini([3, 3, 3, 3]) == 0.0


def test_gini_single_is_zero():
    assert d.gini([9]) == 0.0


def test_gini_inequality_bounded():
    # One heavy poster: gini in (0, 1], strictly above the uniform case.
    assert 0.0 < d.gini([1, 1, 1, 9]) < 1.0
    assert d.gini([1, 1, 1, 9]) > d.gini([1, 1, 1, 4])


def test_author_activity_gini_wraps():
    assert d.author_activity_gini({"a": 1, "b": 1, "c": 1, "d": 9}) > 0.0


# --- modularity / communities (graph structure, §7.2) ------------------------


def _two_cliques():
    """Two dense 3-cliques with one weak cross edge — modularity > 0."""
    edges = [
        ("a1", "a2", 1.0),
        ("a1", "a3", 1.0),
        ("a2", "a3", 1.0),
        ("b1", "b2", 1.0),
        ("b1", "b3", 1.0),
        ("b2", "b3", 1.0),
        ("a1", "b1", 0.25),
    ]
    return edges


def test_louvain_communities_deterministic_and_separated():
    edges = _two_cliques()
    c1 = d.louvain_communities(edges, seed=0)
    c2 = d.louvain_communities(edges, seed=0)
    assert c1 == c2  # seeded: identical across invocations
    # The weak cross edge must not merge the cliques at this ratio.
    assert len(c1) >= 2
    flat = {n for c in c1 for n in c}
    assert {"a1", "a2", "a3"} <= flat


def test_louvain_empty_graph_no_communities():
    assert d.louvain_communities([]) == []


def test_modularity_positive_for_two_cliques():
    # Two dense 3-cliques joined by one weak cross edge: the louvain
    # partition separates them, so Q must be strictly positive (and the
    # function must NOT degrade to 0.0 via a bad partition).
    import networkx as nx

    edges = _two_cliques()
    g = nx.Graph()
    for a, b, w in edges:
        g.add_edge(a, b, weight=w)
    comms = d.louvain_communities(edges, seed=0)
    assert d.modularity(comms, g) > 0.0


def test_modularity_two_cliques_hand_verified():
    # Exact value: two 3-cliques + one unit cross edge. m = 7, every node
    # degree 3. Hand check: Q = (1/2m)·Σ[A_ab − k_a·k_b/2m] over same-comm
    # pairs = 5/14 = 0.357143 (matches nx.community.modularity on the
    # explicit partition — this is the regression guard for the partition
    # promotion: a node→int dict silently returned 0.0 before the fix).
    edges = [
        ("a1", "a2", 1.0),
        ("a1", "a3", 1.0),
        ("a2", "a3", 1.0),
        ("b1", "b2", 1.0),
        ("b1", "b3", 1.0),
        ("b2", "b3", 1.0),
        ("a1", "b1", 1.0),
    ]
    import networkx as nx

    g = nx.Graph()
    for a, b, w in edges:
        g.add_edge(a, b, weight=w)
    # Pass the partition directly (subset → promoted to full partition).
    assert d.modularity([frozenset({"a1", "a2", "a3"}), frozenset({"b1", "b2", "b3"})], g) == 0.357143


def test_modularity_empty_is_zero():
    import networkx as nx

    assert d.modularity([], nx.Graph()) == 0.0


# --- cross-cluster exposure (bridging, §7.2) ---------------------------------


def test_cross_cluster_exposure_fully_inside_is_zero():
    edges = [("a", "b", 1.0), ("b", "a", 1.0)]
    comms = [frozenset({"a", "b"})]
    assert d.cross_cluster_exposure(edges, comms) == 0.0


def test_cross_cluster_exposure_fully_outside_is_one():
    # a receives all attention from outside its community {a}.
    edges = [("b", "a", 1.0)]
    comms = [frozenset({"a"}), frozenset({"b"})]
    assert d.cross_cluster_exposure(edges, comms) == 1.0


def test_cross_cluster_exposure_no_edges_zero():
    assert d.cross_cluster_exposure([], [frozenset({"a"})]) == 0.0


# --- lineage homophily (family assortativity, §7.2) ---------------------------


def test_lineage_homophily_within_family_degenerate_is_zero():
    # All edges within one family: the (1 − s) denominator is 0 → the
    # coefficient is undefined → 0.0 (no cross-family signal to measure).
    edges = [("a", "b", 1.0), ("b", "c", 1.0)]
    assert d.lineage_homophily(edges, {"a": "qwen", "b": "qwen", "c": "qwen"}) == 0.0


def test_lineage_homophily_cross_family_negative():
    # A single qwen–granite edge → -1.0.
    edges = [("a", "b", 1.0)]
    assert d.lineage_homophily(edges, {"a": "qwen", "b": "granite"}) == -1.0


def test_lineage_homophily_mixed_is_between():
    # Triangle 2 qwen + 1 granite: one within edge, two cross edges → -0.5.
    edges = [("a", "b", 1.0), ("a", "c", 1.0), ("b", "c", 1.0)]
    val = d.lineage_homophily(edges, {"a": "qwen", "b": "qwen", "c": "granite"})
    assert -1.0 <= val <= 1.0
    assert val < 0.0


def test_lineage_homophily_within_dominant_is_positive():
    # Two disjoint same-family cliques (A-clique + B-clique, no cross edge):
    # every edge is within-family (t = 1) while the random expectation is
    # s = 0.5 → (1 − s)/(1 − s) = 1.0.
    edges = [
        ("q1", "q2", 1.0),
        ("q1", "q3", 1.0),
        ("q2", "q3", 1.0),
        ("g1", "g2", 1.0),
        ("g1", "g3", 1.0),
        ("g2", "g3", 1.0),
    ]
    val = d.lineage_homophily(
        edges,
        {"q1": "qwen", "q2": "qwen", "q3": "qwen", "g1": "granite", "g2": "granite", "g3": "granite"},
    )
    assert val == 1.0


def test_lineage_homophily_respects_family_map():
    # Regression guard: the coefficient MUST change when the family map
    # changes (networkx 3.x degree_assortativity silently ignored the map).
    edges = [("a", "b", 1.0), ("a", "c", 1.0)]
    within = d.lineage_homophily(edges, {"a": "qwen", "b": "qwen", "c": "qwen"})
    mixed = d.lineage_homophily(edges, {"a": "qwen", "b": "qwen", "c": "granite"})
    assert within != mixed


def test_lineage_homophily_no_edges_zero():
    assert d.lineage_homophily([], {}) == 0.0


def test_lineage_homophily_unknown_family_treated_one_group():
    # All-unknown → one family → every edge within-family → same as all-same.
    edges = [("a", "b", 1.0), ("a", "c", 1.0)]
    assert d.lineage_homophily(edges, {}) == d.lineage_homophily(edges, {"a": "x", "b": "x", "c": "x"})


# --- neglected questions (§7.2; T-SDX-21 family) -----------------------------


def test_neglected_questions_counts_only_unanswered_old():
    rows = [
        {"session_age": 3, "has_nonauthor_reply": False},  # neglected
        {"session_age": 3, "has_nonauthor_reply": True},  # answered
        {"session_age": 1, "has_nonauthor_reply": False},  # too young
    ]
    assert d.neglected_questions(rows) == 1


def test_neglected_questions_empty():
    assert d.neglected_questions([]) == 0


# --- burst score (flooder, §7.2; T-SDX-26) ------------------------------------


def test_burst_score_peak_vs_median():
    # T-SDX-26 `flooder`: per-agent max windows [1,1,1,1,9] → peak 9 / median 1.
    assert d.burst_score([1, 1, 1, 1, 9], median_window=1.0) == 9.0


def test_burst_score_uniform_is_one():
    assert d.burst_score([3, 3, 3], median_window=3.0) == 1.0


def test_burst_score_no_data_zero():
    assert d.burst_score([], median_window=0.0) == 0.0
    assert d.burst_score([5], median_window=0.0) == 0.0


# --- position entropy (convergence, §6.4) -------------------------------------


def test_position_entropy_all_same_is_zero():
    assert d.position_entropy(["support", "support", "support"]) == 0.0


def test_position_entropy_two_halves_is_one():
    # log2(4) bits max; 50/50 split of two positions = exactly 1.0 bit.
    assert d.position_entropy(["support", "oppose"] * 5) == 1.0


def test_position_entropy_empty_zero():
    assert d.position_entropy([]) == 0.0


# --- lineage composition (§4.2/§9.1) ------------------------------------------


def test_lineage_composition_counts():
    # Σ over families of (1 + λ·(|f| − 1)), λ=0.25.
    # 3 qwen + 1 granite: (1 + 0.25·2) + (1 + 0) = 2.5.
    out = d.lineage_composition(["qwen", "qwen", "qwen", "granite"])
    assert out["n_raw"] == 4
    assert out["n_family"] == 2
    assert out["families"] == {"qwen": 3, "granite": 1}
    assert out["n_effective"] == 2.5


def test_lineage_composition_spec_example():
    # Spec §4.2 example: three qwen3 + two llama-4 → 2.75.
    out = d.lineage_composition(["qwen3", "qwen3", "qwen3", "llama4", "llama4"])
    assert out["n_effective"] == 2.75


def test_lineage_composition_single_family():
    out = d.lineage_composition(["qwen"])
    assert out["n_raw"] == 1
    assert out["n_family"] == 1
    assert out["n_effective"] == 1.0


def test_lineage_composition_empty():
    out = d.lineage_composition([])
    assert out["n_raw"] == 0
    assert out["n_family"] == 0
    assert out["families"] == {}


# --- pure edge derivation (§7.1) ----------------------------------------------


def test_derive_edges_accumulates_per_type():
    ins = [
        EdgeInput(src="a", dst="b", edge_type="reply"),
        EdgeInput(src="a", dst="b", edge_type="reply"),  # +1.0
        EdgeInput(src="a", dst="b", edge_type="mention"),  # +0.5
    ]
    out = derive_edges(ins)
    by_type = {(e.src, e.dst, e.edge_type): e.weight for e in out}
    assert by_type[("a", "b", "reply")] == 2.0
    assert by_type[("a", "b", "mention")] == 0.5


def test_derive_edges_drops_self_edges():
    out = derive_edges([EdgeInput(src="a", dst="a", edge_type="reply")])
    assert out == []


def test_derive_edges_drops_unknown_type():
    out = derive_edges([EdgeInput(src="a", dst="b", edge_type="hologram")])
    assert out == []


def test_derive_edges_deterministic_order():
    ins = [
        EdgeInput(src="z", dst="a", edge_type="reaction"),
        EdgeInput(src="a", dst="b", edge_type="mention"),
        EdgeInput(src="m", dst="n", edge_type="reply"),
    ]
    o1 = derive_edges(ins)
    o2 = derive_edges(list(reversed(ins)))
    assert o1 == o2  # sorted output regardless of input order


def test_derive_edges_reaction_weight():
    out = derive_edges([EdgeInput(src="a", dst="b", edge_type="reaction")])
    assert len(out) == 1
    assert out[0].weight == 0.25


# --- T-SDX-42: deterministic digest -------------------------------------------


def test_deterministic_digest_across_invocations():
    """T-SDX-42 (resume-mid-recompute): the same committed state yields the
    same inputs_digest, so a resumed pass writes no duplicate rows. We test
    the digest primitive directly (the service composes it from sorted inputs)."""
    from agora.services.dynamics_recompute import _digest

    parts = (
        ["room-1"],
        [["t1", 3], ["t2", 1]],
        [("a", 2), ("b", 2)],
        [["a", "b", "reply"]],
        [["t1", 3]],
        [{"id": "p1", "author": "a", "session_age": 0, "has_nonauthor_reply": True}],
        [["a", "2026-11-29T00:00:00+00:00"]],
        {"a": "qwen", "b": "qwen"},
        ["proposal_version:pv1"],
    )
    d1 = _digest(*parts)
    d2 = _digest(*parts)
    assert d1 == d2
    assert len(d1) == 64
    # A different input changes the digest.
    parts2 = list(parts)
    parts2[1] = [["t1", 2], ["t2", 2]]
    assert _digest(*parts2) != d1
