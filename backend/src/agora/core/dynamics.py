"""SDX §7.2 / ADR-SDX-007: pure, deterministic dynamics metric formulas.

Every function here is a pure function of its inputs (no I/O, no model
calls — spec §7.2). ``dynamics_recompute`` feeds them event-log-derived
structures; the results are stored as immutable ``sdx_dynamics_metrics``
snapshots with an ``inputs_digest`` so a rerun is idempotent (spec §18).

The graph metrics (modularity, cross-cluster exposure, lineage homophily)
use ``networkx``. Louvain community detection is seeded (``seed``) so the
result is deterministic given the same graph — the seed rides the
intervention policy so an A/B comparison is reproducible.

The metric keys below are the canonical set the spec names; each returns a
plain ``dict`` (JSON-serialisable) that becomes the snapshot ``value``.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any

import networkx as nx

#: Formula version recorded on every snapshot row (spec §7.2: changing a
#: formula means a new version, not an edit).
FORMULA_VERSION = "sdx-dyn-v1"

# --- spec §7.2 default alert thresholds (small-community starting values) ---
DEFAULT_ATTENTION_HHI_THRESHOLD = 0.35
DEFAULT_AUTHOR_ACTIVITY_GINI_THRESHOLD = 0.6
DEFAULT_MODULARITY_THRESHOLD = 0.45
DEFAULT_CROSS_CLUSTER_EXPOSURE_FLOOR = 0.2
DEFAULT_LINEAGE_HOMOPHILY_THRESHOLD = 0.3
DEFAULT_NEGLECTED_QUESTIONS_THRESHOLD = 3
DEFAULT_BURST_SCORE_THRESHOLD = 5.0

# --- spec §7.1 edge weights + decay ---
EDGE_WEIGHTS: dict[str, float] = {
    "reply": 1.0,
    "mention": 0.5,
    "reaction": 0.25,
    "stance_agree": 0.5,
    "citation": 0.75,
}
DEFAULT_EDGE_HALF_LIFE_DAYS = 14.0


def _round(x: float, nd: int = 6) -> float:
    return round(float(x), nd)


def hhi(shares: list[float]) -> float:
    """Herfindahl–Hirschman index of a list of non-negative shares.

    Shares are normalised internally, so the caller may pass raw counts
    (e.g. activations per thread) and the index is scale-free. An empty or
    all-zero input is 0.0 (no concentration signal)."""
    total = sum(shares)
    if total <= 0:
        return 0.0
    fracs = [s / total for s in shares if s > 0]
    return _round(sum(f * f for f in fracs))


def gini(values: list[float]) -> float:
    """Gini coefficient of a list of non-negative values (0 = equal, →1 = one
    agent holds everything). Empty / all-zero input is 0.0. Uses the standard
    mean-difference formulation; deterministic for a fixed multiset."""
    vals = [max(0.0, float(v)) for v in values]
    n = len(vals)
    if n == 0 or sum(vals) == 0:
        return 0.0
    vals = sorted(vals)
    cum = 0.0
    weighted_sum = 0.0
    for i, v in enumerate(vals, start=1):
        cum += v
        weighted_sum += i * v
    total = sum(vals)
    # standard formula: G = (2 * Σ i·x_i) / (n · Σ x_i) − (n + 1) / n
    g = (2.0 * weighted_sum) / (n * total) - (n + 1.0) / n
    return _round(max(0.0, min(1.0, g)))


def modularity(communities: list[frozenset[str]], graph: nx.Graph) -> float:
    """Louvain modularity of the undirected weighted graph under a
    community assignment. Returns 0.0 for an empty graph (no structure).

    ``communities`` may be a *subset* of the graph's nodes (e.g. filtered to
    size >= 2, dropping singletons) — uncovered nodes are promoted to their
    own singleton communities so the input is always a valid partition of the
    whole graph, which ``nx.community.modularity`` requires (it takes a list
    of node sets in networkx >= 3.4, NOT a node→int dict).
    """
    if graph.number_of_edges() == 0:
        return 0.0
    partition: list[set[str]] = []
    seen: set[str] = set()
    for comm in communities:
        nodes = {n for n in comm if n in graph and n not in seen}
        if nodes:
            seen |= nodes
            partition.append(nodes)
    # Uncovered nodes (dropped singletons) each become their own community so
    # the partition covers every node in the graph.
    for n in sorted(graph.nodes()):
        if n not in seen:
            seen.add(n)
            partition.append({n})
    if not partition:
        return 0.0
    try:
        return _round(nx.community.modularity(graph, partition, weight="weight"))
    except Exception:  # noqa: BLE001 - degenerate graphs degrade to 0.0
        return 0.0


def louvain_communities(
    edges: list[tuple[str, str, float]], *, seed: int = 0, min_size: int = 1
) -> list[frozenset[str]]:
    """Deterministic Louvain community detection (seeded) over a weighted
    undirected edge list. Returns only communities of at least ``min_size``
    nodes, sorted for stable comparison."""
    g = nx.Graph()
    for a, b, w in edges:
        if a != b and w > 0:
            g.add_edge(a, b, weight=float(w))
    if g.number_of_edges() == 0:
        return []
    try:
        comms = nx.community.louvain_communities(g, weight="weight", seed=seed)
    except Exception:  # noqa: BLE001 - degenerate graphs degrade to one community
        return [frozenset(g.nodes())] if min_size == 1 else []
    out = [frozenset(c) for c in comms if len(c) >= min_size]
    return sorted(out, key=lambda c: (len(c), sorted(c)[0]))


def cross_cluster_exposure(
    edges: list[tuple[str, str, float]],
    communities: list[frozenset[str]],
) -> float:
    """Spec §7.2: fraction of the attention (in-edge weight) each agent
    received that came from OUTSIDE its own community, averaged over agents
    that received at least one in-edge. Agents with no in-edges contribute
    nothing (they have no exposure to dilute). No edges → 0.0."""
    if not edges or not communities:
        return 0.0
    comm_of: dict[str, int] = {}
    for i, c in enumerate(communities):
        for n in c:
            comm_of[n] = i
    in_w: dict[str, float] = defaultdict(float)
    in_cross: dict[str, float] = defaultdict(float)
    for a, b, w in edges:
        # undirected: b receives weight w from a
        in_w[b] += w
        if a in comm_of and b in comm_of and comm_of[a] != comm_of[b]:
            in_cross[b] += w
    fracs = [
        (in_cross[n] / in_w[n])
        for n in in_w
        if in_w[n] > 0
    ]
    if not fracs:
        return 0.0
    return _round(sum(fracs) / len(fracs))


def lineage_homophily(
    edges: list[tuple[str, str, float]], family_of: dict[str, str]
) -> float:
    """Spec §7.2: assortativity of the interaction graph by family. Positive
    → agents interact more within their own family (homophily); negative →
    more across families. Unknown families are grouped under ``"?"``.
    Deterministic for a fixed graph + family map. No edges → 0.0."""
    if not edges:
        return 0.0
    g = nx.Graph()
    for a, b, w in edges:
        if a != b and w > 0:
            g.add_edge(a, b, weight=float(w))
    if g.number_of_edges() == 0:
        return 0.0
    attr = {n: family_of.get(n, "?") for n in g.nodes()}
    for n, fam in attr.items():
        g.nodes[n]["sdx_family"] = fam
    try:
        # Attribute assortativity (networkx 3.4+): does the attribute
        # (family) assort along edges? 1 = every edge is within-family,
        # -1 = every edge is cross-family. NOTE: networkx 3.x's
        # ``degree_assortativity_coefficient`` takes degree-type strings,
        # NOT an attribute dict — it silently ignored the family map.
        coeff = nx.attribute_assortativity_coefficient(g, "sdx_family")
    except Exception:  # noqa: BLE001 - degenerate graphs degrade to 0.0
        return 0.0
    if coeff is None or math.isnan(coeff):
        # No within-family OR no cross-family edges: the coefficient is
        # undefined (0/0) — treat as "no cross-family signal to measure".
        return 0.0
    return _round(coeff)


def neglected_questions(
    question_posts: list[dict[str, Any]], *, neglect_sessions: int = 2
) -> int:
    """Spec §7.2: count of ``intent=question`` posts older than
    ``neglect_age`` (default 2 sessions) with NO non-author substantive reply.

    ``question_posts`` rows: ``{id, created_at, author, has_nonauthor_reply:
    bool, session_age: int}``. A reply authored by the question author does
    not count. Returns the count of neglected questions."""
    return sum(
        1
        for q in question_posts
        if int(q.get("session_age", 0)) >= neglect_sessions
        and not q.get("has_nonauthor_reply", False)
    )


def burst_score(posts_per_window: list[int], *, median_window: float) -> float:
    """Spec §7.2: highest per-agent posts-per-5-minute window divided by the
    room median. ``posts_per_window`` = per-agent max window counts;
    ``median_window`` = the room median of those. Returns 0.0 when there is
    nothing to divide."""
    if not posts_per_window or median_window <= 0:
        return 0.0
    peak = max(posts_per_window)
    return _round(peak / float(median_window))


def attention_hhi_by_thread(activations_by_thread: dict[str, int]) -> float:
    """Spec §7.2: HHI of activations across the room's active threads.
    Feed raw activation counts per thread; scale-free."""
    return hhi(list(activations_by_thread.values()))


def author_activity_gini(posts_per_author: dict[str, int]) -> float:
    """Spec §7.2: Gini of posts per agent."""
    return gini(list(posts_per_author.values()))


def position_entropy(positions: list[str]) -> float:
    """Shannon entropy (log2) of a multiset of positions — used by
    ``convergence_velocity`` (spec §6.4): a drop in entropy across sessions
    means positions are converging. Deterministic; empty → 0.0."""
    if not positions:
        return 0.0
    total = len(positions)
    counts = Counter(positions)
    ent = 0.0
    for c in counts.values():
        p = c / total
        if p > 0:
            ent -= p * math.log2(p)
    return _round(ent)


def lineage_composition(lineages: list[str]) -> dict[str, Any]:
    """Spec §4.2/§9.1: n_raw / n_family / n_effective + family size map for a
    set of agents (one lineage family each). Reuses the S1
    ``independence_for_lineages`` formula (λ=0.25)."""
    from agora.social.lineage import independence_for_lineages

    res = independence_for_lineages([{"family": f} for f in lineages])
    return {
        "n_raw": res.n_raw,
        "n_family": res.n_family,
        "n_effective": _round(res.n_effective),
        "families": dict(res.family_sizes),
    }
