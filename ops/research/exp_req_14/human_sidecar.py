"""EXP REQ 14 C2 human-metrics sidecar (protocol: exp-req-14-c2-human-metrics-protocol-2026-12-24).

A sidecar is a separate JSON file next to a run record carrying the
two human inputs `score_arm` already reads:

    {
      "integration_debt": 3,              # int 0..15 (15 Y/N answers)
      "integration_answers": {            # optional, for audit
        "F1": [false, true, false], ...},  # 3 answers per feature
      "human_repair_minutes": 12.5        # float 0..60 (60 = cap)
    }

`merge_sidecar` returns a NEW record dict with the fields merged;
the raw driver record on disk is never edited. Missing fields stay
absent so `score_arm` keeps returning `None` -> inconclusive by
design.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

FEATURES = ("F1", "F2", "F3", "F4", "F5")
MAX_DEBT = 15
MAX_REPAIR_MINUTES = 60.0


class SidecarError(ValueError):
    """A human-metrics sidecar violates the protocol."""


def validate_sidecar(data: dict) -> dict:
    if not isinstance(data, dict):
        raise SidecarError("sidecar must be a JSON object")
    unknown = set(data) - {"integration_debt", "integration_answers", "human_repair_minutes"}
    if unknown:
        raise SidecarError(f"unknown sidecar keys {sorted(unknown)}")
    out = {}
    if "integration_debt" in data:
        debt = data["integration_debt"]
        if isinstance(debt, bool) or not isinstance(debt, int) or not 0 <= debt <= MAX_DEBT:
            raise SidecarError("integration_debt must be an int in 0..15")
        out["integration_debt"] = debt
    if "integration_answers" in data:
        answers = data["integration_answers"]
        if not isinstance(answers, dict) or set(answers) != set(FEATURES):
            raise SidecarError("integration_answers must cover exactly F1..F5")
        for feature, flags in answers.items():
            if not isinstance(flags, list) or len(flags) != 3 or not all(
                isinstance(f, bool) for f in flags
            ):
                raise SidecarError(f"integration_answers[{feature}] must be 3 booleans")
        if "integration_debt" in out and out["integration_debt"] != sum(
            sum(flags) for flags in answers.values()
        ):
            raise SidecarError("integration_debt disagrees with integration_answers")
        out["integration_answers"] = answers
    if "human_repair_minutes" in data:
        minutes = data["human_repair_minutes"]
        if isinstance(minutes, bool) or not isinstance(minutes, (int, float)):
            raise SidecarError("human_repair_minutes must be a number")
        if not 0.0 <= float(minutes) <= MAX_REPAIR_MINUTES:
            raise SidecarError("human_repair_minutes must be in 0..60 (60 = cap)")
        out["human_repair_minutes"] = float(minutes)
    return out


def load_sidecar(path: str | Path) -> dict:
    return validate_sidecar(json.loads(Path(path).read_text(encoding="utf-8")))


def merge_sidecar(record: dict, sidecar: dict) -> dict:
    """Return a copy of `record` with validated sidecar fields merged."""
    merged = copy.deepcopy(record)
    merged.update(validate_sidecar(sidecar))
    return merged


def template() -> dict:
    """Blank sidecar template for a reviewer (answers all False => debt 0)."""
    return {
        "integration_debt": 0,
        "integration_answers": {f: [False, False, False] for f in FEATURES},
        "human_repair_minutes": 0.0,
    }
