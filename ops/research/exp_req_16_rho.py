"""EXP REQ 16 — decisive-test computation: Spearman rho + decision tree.

Pure computation only: given per-config pass rates on the local-30 tuning
suite and on SWE-bench-500, decide which option the experiment supports.
No runs, no network, no seal access. The sealed held-out set is never
opened here; `held_out_survival` takes pre-computed held-out ranks as
input and only measures whether the local-30 winner stays on top.

Decision tree (frozen, docs/research/exp-req-16-scope.md):
    rho > 0.80  -> (b) public rankings transfer
    0.50 <= rho <= 0.80 -> (c) hybrid: public prior + local ranking
    rho < 0.50  -> (a)/(c) local suite is primary; public is advisory

Compute-matching gate: configs are comparable only when total cost
(tokens or wall-clock, caller's choice) is within ±10% of the median
config cost; unmatched configs are excluded and reported, never
silently dropped.

Tie handling for ranks: average ranks (standard Spearman convention).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

MIN_CONFIGS = 3


def rankdata(values: Sequence[float]) -> list[float]:
    """Average ranks (1-based, smallest value = rank 1), ties averaged."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0  # 1-based average of positions i..j
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman_rho(local: Mapping[str, float], public: Mapping[str, float]) -> float:
    """Spearman rank correlation over the config names present in both."""
    common = sorted(set(local) & set(public))
    if len(common) < MIN_CONFIGS:
        raise ValueError(f"need >= {MIN_CONFIGS} configs in both rankings, got {len(common)}")
    rx = rankdata([local[c] for c in common])
    ry = rankdata([public[c] for c in common])
    n = len(common)
    mx = sum(rx) / n
    my = sum(ry) / n
    num = sum((x - mx) * (y - my) for x, y in zip(rx, ry))
    den = (sum((x - mx) ** 2 for x in rx) * sum((y - my) ** 2 for y in ry)) ** 0.5
    if den == 0:
        raise ValueError("degenerate ranking: all values identical in one ranking")
    return num / den


def decide(rho: float) -> str:
    if rho > 0.80:
        return "b"
    if rho >= 0.50:
        return "c"
    return "a_or_c"


@dataclass(frozen=True)
class ComputeGateResult:
    matched: tuple[str, ...]
    excluded: tuple[str, ...]
    median_cost: float
    tolerance: float = 0.10

    def as_dict(self) -> dict:
        return {
            "matched": list(self.matched),
            "excluded": list(self.excluded),
            "median_cost": self.median_cost,
            "tolerance": self.tolerance,
        }


def compute_gate(costs: Mapping[str, float], tolerance: float = 0.10) -> ComputeGateResult:
    if len(costs) < MIN_CONFIGS:
        raise ValueError(f"need >= {MIN_CONFIGS} configs, got {len(costs)}")
    ordered = sorted(costs.values())
    mid = len(ordered) // 2
    median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2.0
    lo, hi = median * (1 - tolerance), median * (1 + tolerance)
    matched = tuple(c for c, v in costs.items() if lo <= v <= hi)
    excluded = tuple(c for c, v in costs.items() if not lo <= v <= hi)
    if len(matched) < MIN_CONFIGS:
        raise ValueError(
            f"compute gate leaves {len(matched)} configs (< {MIN_CONFIGS}); "
            f"excluded {excluded} at tolerance {tolerance}"
        )
    return ComputeGateResult(matched=matched, excluded=excluded, median_cost=median, tolerance=tolerance)


@dataclass(frozen=True)
class RhoReport:
    rho: float
    decision: str
    n_configs: int
    matched_configs: tuple[str, ...]
    excluded_configs: tuple[str, ...] = field(default_factory=tuple)
    held_out_survival: bool | None = None
    rank_reversals: int | None = None

    def as_dict(self) -> dict:
        return {
            "rho": self.rho,
            "decision": self.decision,
            "n_configs": self.n_configs,
            "matched_configs": list(self.matched_configs),
            "excluded_configs": list(self.excluded_configs),
            "held_out_survival": self.held_out_survival,
            "rank_reversals": self.rank_reversals,
        }


def held_out_secondary(
    local30: Mapping[str, float], held_out: Mapping[str, float]
) -> tuple[bool, int]:
    """Secondary metrics, pre-computed held-out pass rates only.

    Survival: the local-30 top config is also top on held-out.
    Rank reversals: config pairs whose order flips between local-30
    and held-out.
    """
    common = sorted(set(local30) & set(held_out))
    if len(common) < 2:
        raise ValueError("need >= 2 configs in both local-30 and held-out")
    survival = max(local30, key=lambda c: local30[c]) == max(held_out, key=lambda c: held_out[c])
    reversals = 0
    for i in range(len(common)):
        for j in range(i + 1, len(common)):
            a, b = common[i], common[j]
            if (local30[a] - local30[b]) * (held_out[a] - held_out[b]) < 0:
                reversals += 1
    return survival, reversals


def compute_rho(
    local30: Mapping[str, float],
    public500: Mapping[str, float],
    costs: Mapping[str, float] | None = None,
    held_out: Mapping[str, float] | None = None,
) -> RhoReport:
    gate = compute_gate(costs) if costs is not None else None
    if gate is not None:
        local30 = {c: v for c, v in local30.items() if c in gate.matched}
        public500 = {c: v for c, v in public500.items() if c in gate.matched}
        if held_out is not None:
            held_out = {c: v for c, v in held_out.items() if c in gate.matched}
    rho = spearman_rho(local30, public500)
    survival = reversals = None
    if held_out is not None:
        survival, reversals = held_out_secondary(local30, held_out)
    return RhoReport(
        rho=rho,
        decision=decide(rho),
        n_configs=len(local30),
        matched_configs=tuple(sorted(local30)),
        excluded_configs=gate.excluded if gate else (),
        held_out_survival=survival,
        rank_reversals=reversals,
    )
