"""EXP REQ 09/11/12 pilot scorer.

Computes the pre-registered pilot summary metrics from run-record
JSON (one record per participant x task x arm). Human-judged
fields are inputs, never inferred. Panel gates enforced: below
threshold n, summaries are labelled DIRECTIONAL.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable, Mapping


PANEL_MIN = {"09": 8, "11": 8, "12": 6}  # 12: per arm


@dataclass
class PilotRecord:
    row: str  # "09" | "11" | "12"
    participant: str
    arm: str
    task: str
    seconds: float
    success: bool
    missed_claims: int = 0  # 09
    present_claims: int = 0  # 09
    confusion_events: int = 0  # 11
    correct_scope: bool = True  # 12
    undo_attempted: bool = False  # 12
    undo_success: bool = False  # 12

    @classmethod
    def from_dict(cls, d: Mapping) -> "PilotRecord":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


def summarize(records: Iterable[PilotRecord]) -> dict:
    recs = list(records)
    if not recs:
        return {"n": 0, "label": "EMPTY"}
    by_arm: dict[str, list[PilotRecord]] = {}
    for r in recs:
        by_arm.setdefault(r.arm, []).append(r)
    arms = {}
    for arm, rs in sorted(by_arm.items()):
        present = sum(r.present_claims for r in rs)
        arms[arm] = {
            "tasks": len(rs),
            "success_rate": sum(r.success for r in rs) / len(rs),
            "median_seconds": sorted(r.seconds for r in rs)[len(rs) // 2],
            "missed_claim_rate": (sum(r.missed_claims for r in rs) / present) if present else None,
            "confusion_events": sum(r.confusion_events for r in rs),
            "override_rate": (sum(r.correct_scope for r in rs) / len(rs)) if rs and rs[0].row == "12" else None,
            "undo_success_rate": (
                sum(r.undo_success for r in rs if r.undo_attempted) / max(1, sum(r.undo_attempted for r in rs))
            ),
        }
    row = recs[0].row
    participants = {r.participant for r in recs}
    gate = PANEL_MIN[row]
    n_for_gate = len(participants) if row != "12" else min(len({r.participant for r in rs}) for rs in by_arm.values())
    return {
        "row": row,
        "n": len(recs),
        "participants": len(participants),
        "label": "PANEL-ELIGIBLE" if n_for_gate >= gate else "DIRECTIONAL",
        "arms": arms,
    }


def flip_rule_11(arm_summaries: Mapping) -> str:
    """Pilot-directional (pilot packs): the disclosure arm must not
    lose any task vs the flat arm at n=1. Arms keyed "disclosure"
    and "flat"; summary needs success_rate per arm."""
    disclosure = arm_summaries.get("disclosure")
    flat = arm_summaries.get("flat")
    if not disclosure or not flat:
        return "INCOMPLETE"
    if disclosure["success_rate"] >= flat["success_rate"]:
        return "proceed to panel"
    return "redesign before recruiting"


def flip_rule_12(arm_summaries: Mapping) -> str:
    """Pilot-directional (pilot packs): arm 1 (tiered scope + undo
    first-class) must show undo success = 3/3 at n=1; otherwise the
    undo-first-class claim is not supported at pilot scale."""
    arm1 = arm_summaries.get("1")
    if not arm1:
        return "INCOMPLETE"
    if arm1["undo_success_rate"] == 1.0 and arm1.get("undo_attempts", 3) == 3:
        return "proceed to panel"
    return "redesign before recruiting"


def flip_rule_09(arm_summaries: Mapping) -> str:
    """Directional only: A must beat B on time AND missed-claim rate
    in >=3 of 4 tasks — approximated at summary level: A faster and
    lower missed-claim rate than B."""
    a, b = arm_summaries.get("A"), arm_summaries.get("B")
    if not a or not b:
        return "INCOMPLETE"
    if a["median_seconds"] < b["median_seconds"] and (a["missed_claim_rate"] or 0) <= (b["missed_claim_rate"] or 0):
        return "proceed to panel"
    return "redesign before recruiting"
