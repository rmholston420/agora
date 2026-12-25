"""ADR-0093 dependency / circularity core (pure, no I/O).

Dependency edges are directed: source depends_on target. A source is
*independent* only when no verified path connects it to the claim or
evidence under appraisal — unknown dependency is never independence.
Cycle detection uses iterative DFS over the typed node graph.
"""

from __future__ import annotations

from dataclasses import dataclass

EDGE_TYPES: frozenset[str] = frozenset(
    {
        "depends_on_sample",
        "depends_on_calibration",
        "depends_on_claim",
        "reanalysis_of",
        "derives_from",
    }
)

NODE_TYPES: frozenset[str] = frozenset(
    {"source", "source_version", "passage", "claim", "claim_version", "evidence_link"}
)


@dataclass(frozen=True)
class Edge:
    edge_type: str
    source_type: str
    source_id: str
    target_type: str
    target_id: str
    verified: bool = False


def validate_edge(edge: Edge) -> None:
    if edge.edge_type not in EDGE_TYPES:
        raise ValueError(f"unknown edge_type: {edge.edge_type!r}")
    if edge.source_type not in NODE_TYPES or edge.target_type not in NODE_TYPES:
        raise ValueError(f"unknown node type: {edge.source_type!r} -> {edge.target_type!r}")
    if not edge.source_id or not edge.target_id:
        raise ValueError("edge endpoints must be non-empty ids")


def find_cycles(edges: list[Edge]) -> list[list[str]]:
    """Return each directed cycle found, as a list of node keys."""
    adjacency: dict[str, list[str]] = {}
    for edge in edges:
        src = f"{edge.source_type}:{edge.source_id}"
        dst = f"{edge.target_type}:{edge.target_id}"
        adjacency.setdefault(src, []).append(dst)
        adjacency.setdefault(dst, [])

    cycles: list[list[str]] = []
    seen_cycles: set[tuple[str, ...]] = set()
    state: dict[str, int] = {}  # 0 unvisited, 1 on stack, 2 done
    stack: list[str] = []

    def visit(node: str) -> None:
        state[node] = 1
        stack.append(node)
        for nxt in adjacency.get(node, []):
            if state.get(nxt, 0) == 0:
                visit(nxt)
            elif state.get(nxt) == 1:
                cycle = stack[stack.index(nxt) :]
                key = tuple(sorted(cycle))
                if key not in seen_cycles:
                    seen_cycles.add(key)
                    cycles.append(cycle)
        stack.pop()
        state[node] = 2

    for node in list(adjacency):
        if state.get(node, 0) == 0:
            visit(node)
    return cycles


def reachable_from(edges: list[Edge], start_type: str, start_id: str) -> set[str]:
    """All node keys reachable by following verified dependency edges."""
    start = f"{start_type}:{start_id}"
    adjacency: dict[str, list[str]] = {}
    for edge in edges:
        if not edge.verified:
            continue
        src = f"{edge.source_type}:{edge.source_id}"
        dst = f"{edge.target_type}:{edge.target_id}"
        adjacency.setdefault(src, []).append(dst)
    seen: set[str] = set()
    frontier = [start]
    while frontier:
        node = frontier.pop()
        for nxt in adjacency.get(node, []):
            if nxt not in seen:
                seen.add(nxt)
                frontier.append(nxt)
    return seen


def is_independent(edges: list[Edge], *, node_type: str, node_id: str, against: set[str]) -> bool:
    """True only when no verified path from the node reaches `against`.

    `against` holds node keys (``type:id``) of the claim/evidence under
    appraisal. Unverified edges never confer independence either way —
    they are surfaced as unknown, not treated as absence.
    """
    reached = reachable_from(edges, node_type, node_id)
    return not (reached & against)


def stale_claim_versions(edges: list[Edge], changed_type: str, changed_id: str) -> list[str]:
    """Claim-version ids whose support transitively depends on a changed node.

    Follows edges in reverse (dependents of the changed node), over
    verified edges only. Returned ids are sorted for determinism.
    """
    changed = f"{changed_type}:{changed_id}"
    dependents: dict[str, list[str]] = {}
    for edge in edges:
        if not edge.verified:
            continue
        src = f"{edge.source_type}:{edge.source_id}"
        dst = f"{edge.target_type}:{edge.target_id}"
        dependents.setdefault(dst, []).append(src)
    seen: set[str] = set()
    frontier = [changed]
    while frontier:
        node = frontier.pop()
        for nxt in dependents.get(node, []):
            if nxt not in seen:
                seen.add(nxt)
                frontier.append(nxt)
    return sorted(node.split(":", 1)[1] for node in seen if node.startswith("claim_version:"))
