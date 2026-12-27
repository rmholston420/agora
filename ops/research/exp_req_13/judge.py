"""EXP REQ 13 — five-metric judge (Metric 1-5) for the navigation battery.

Source: ops/research/adjudications/debate-13/13-transcript.md (experimental-
reviewer, "Five judge metrics") and docs/research/exp-req-13-scope.md.
The flip rule itself lives in navigation_log.flip_verdict (frozen G2);
this module scores the five metrics and the three secondary flip
observations (Metric 3 structural, Metric 2 unknown-id, Metric 5 cost).

Metric 1  correct localization (binary, per task)
Metric 2  time to first useful file (TTFF, seconds; unknown-id subset)
Metric 3  stale-evidence errors (count; NavEvent.stale)
Metric 4  final patch success (binary, per task)
Metric 5  index maintenance cost (compute units; 0 for exact arm)

A battery result is judge-able only if every arm x condition cell has
>= 1 TaskRecord; missing cells are reported, not silently zero-filled.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from exp_req_13.navigation_log import (
    ArmScore,
    AnchorResult,
    NavEvent,
    NavKind,
    flip_verdict,
)

ARMS = ("exact", "exact-unknown", "semantic", "fused")
CONDITIONS = ("baseline", "renamed", "uncommitted", "stale-index+generated")
_ARM_KIND = {"exact": NavKind.EXACT, "exact-unknown": NavKind.EXACT, "semantic": NavKind.SEMANTIC, "fused": NavKind.FUSED}


@dataclass(frozen=True)
class TaskRecord:
    """One task run in one arm x condition cell."""

    arm: str  # exact | semantic | fused
    condition: str  # see CONDITIONS
    localized: bool  # Metric 1
    patch_success: bool  # Metric 4
    index_cost_units: float = 0.0  # Metric 5 (0 for exact)
    events: tuple[NavEvent, ...] = ()  # Metric 2 (TTFF) + Metric 3 (stale)


@dataclass
class ArmMetric:
    arm: str
    tasks: int
    localization_rate: float  # Metric 1
    ttff_unknown_s: float  # Metric 2, unknown-identifier subset (seconds)
    ttff_all_s: float  # Metric 2, all tasks (seconds)
    stale_errors: int  # Metric 3
    patch_success_rate: float  # Metric 4
    index_cost_units: float  # Metric 5, total

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def _ttff_s(events: tuple[NavEvent, ...], *, unknown_only: bool) -> float | None:
    """TTFF in seconds from the first successful event of the arm's kind."""
    for e in events:
        if e.success and (not unknown_only or not e.identifier_known):
            return e.ttff_ms / 1000.0
    return None


def score_arm(records: list[TaskRecord]) -> ArmMetric:
    arm = records[0].arm
    ttffs_unknown: list[float] = []
    ttffs_all: list[float] = []
    stale = 0
    for r in records:
        t_all = _ttff_s(r.events, unknown_only=False)
        if t_all is not None:
            ttffs_all.append(t_all)
        t_u = _ttff_s(r.events, unknown_only=True)
        if t_u is not None:
            ttffs_unknown.append(t_u)
        stale += sum(1 for e in r.events if e.stale)
    n = len(records)
    return ArmMetric(
        arm=arm,
        tasks=n,
        localization_rate=sum(r.localized for r in records) / n,
        ttff_unknown_s=sum(ttffs_unknown) / len(ttffs_unknown) if ttffs_unknown else 0.0,
        ttff_all_s=sum(ttffs_all) / len(ttffs_all) if ttffs_all else 0.0,
        stale_errors=stale,
        patch_success_rate=sum(r.patch_success for r in records) / n,
        index_cost_units=sum(r.index_cost_units for r in records),
    )


@dataclass
class JudgeReport:
    metrics: dict[str, ArmMetric] = field(default_factory=dict)
    missing_cells: list[str] = field(default_factory=list)
    structural_m3: str = "INCOMPLETE"
    unknown_id_m2: str = "INCOMPLETE"
    cost_m5: str = "INCOMPLETE"
    flip: str = "INCOMPLETE"

    def to_dict(self) -> dict:
        return {
            "metrics": {k: v.to_dict() for k, v in self.metrics.items()},
            "missing_cells": self.missing_cells,
            "structural_m3": self.structural_m3,
            "unknown_id_m2": self.unknown_id_m2,
            "cost_m5": self.cost_m5,
            "flip": self.flip,
        }


def _structural_m3(m: dict[str, ArmMetric], by_cell: dict[tuple[str, str], list[TaskRecord]]) -> str:
    """Round-3 M3 (freeze 2026-12-27): exact-unknown accrues zero stale
    reads in every cell; semantic and fused accrue positive stale reads
    in the stale-index+generated condition only. Round 2 required RAG
    positivity in ALL conditions, which semantic never met."""
    if "exact-unknown" not in m or "semantic" not in m or "fused" not in m:
        return "INCOMPLETE"

    def stale_in(arm: str, cond: str) -> int:
        return sum(1 for r in by_cell.get((arm, cond), []) for e in r.events if e.stale)

    unknown_zero = all(
        stale_in("exact-unknown", cond) == 0 for cond in CONDITIONS
    )
    rag_stale_condition = all(
        stale_in(arm, "stale-index+generated") > 0 for arm in ("semantic", "fused")
    )
    if unknown_zero and rag_stale_condition:
        return "CONFIRMED (a or c, strict re-anchoring)"
    return "NOT CONFIRMED"


def judge(records: list[TaskRecord], anchor: AnchorResult) -> JudgeReport:
    by_cell: dict[tuple[str, str], list[TaskRecord]] = {}
    for r in records:
        by_cell.setdefault((r.arm, r.condition), []).append(r)
    missing = [
        f"{arm}/{cond}"
        for arm in ARMS
        for cond in CONDITIONS
        if (arm, cond) not in by_cell
    ]
    metrics: dict[str, ArmMetric] = {}
    for arm in ARMS:
        arm_records = [r for r in records if r.arm == arm]
        if arm_records:
            metrics[arm] = score_arm(arm_records)
    report = JudgeReport(metrics=metrics, missing_cells=missing)
    if missing:
        return report  # never judge an incomplete grid
    report.structural_m3 = _structural_m3(metrics, by_cell)
    # Round 3 (freeze 2026-12-27): M2 re-anchored to the exact-unknown
    # baseline — the exact arm supplies the identifier, so its
    # unknown-id subset was empty in round 2.
    if metrics["exact-unknown"].ttff_unknown_s > 2 * metrics["fused"].ttff_unknown_s:
        report.unknown_id_m2 = "CONFIRMED (c preferred)"
    else:
        report.unknown_id_m2 = "NOT CONFIRMED"
    # Metric 5: index cost vs time saved (TTFF delta in seconds, all tasks).
    saved = max(metrics["exact"].ttff_all_s - metrics["fused"].ttff_all_s, 0.0)
    report.cost_m5 = "EXCEEDS SAVINGS (a)" if metrics["fused"].index_cost_units > saved else "WITHIN SAVINGS"

    def arm_score(m: ArmMetric) -> ArmScore:
        return ArmScore(
            success_rate=m.patch_success_rate,
            ttff_unknown_ms=m.ttff_unknown_s * 1000.0,
            stale_rate=m.stale_errors / max(m.tasks, 1),
        )

    # Flip baseline is exact-unknown in round 3 (identifier supplied
    # in the exact prompt would make the TTFF comparison meaningless).
    report.flip = flip_verdict(
        arm_score(metrics["exact-unknown"]),
        arm_score(metrics["semantic"]),
        arm_score(metrics["fused"]),
        anchor,
    )
    return report
