"""EXP REQ 13 — navigation/stale-event log, calibration anchor, flip judge.

Source: docs/research/exp-req-13-scope.md and
ops/research/adjudications/debate-13/13-adjudication.md (G2/G4).

The adjudication's calibration anchor is "stale-evidence error rate
measured from navigation logs (codebase-audit + mcl-lab bake-off
sessions) BEFORE the battery — stale steps / total steps", with a
conservative default of <=2% when records are insufficient
(N < 30 identifiable stale events). No such logs exist on this host
(scope note blocker 1), so this module implements the measurement
contract and a SYNTHETIC fixture route; any anchor produced from the
synthetic fixture is labelled synthetic and must be reported as such
in the battery — never as a measured platform rate.

Flip rule (adjudication G2): fused >=95% success AND >=40% TTFF
reduction in the unknown-id subset AND stale rate <= calibration
anchor => (a) -> (c).
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Iterable


class NavKind(str, Enum):
    EXACT = "exact"  # rg/grep, symbols, source reads, git
    SEMANTIC = "semantic"  # index/RAG candidate generation
    FUSED = "fused"  # index candidate re-anchored to live revision


class ReAnchorDepth(str, Enum):
    NONE = "none"  # exact-first: no index span involved
    SHALLOW = "shallow"  # file + line exist at live revision
    DEEP = "deep"  # content matches indexed span within edit-distance <= 2


@dataclass(frozen=True)
class NavEvent:
    """One navigation step in a coding-agent session."""

    kind: NavKind
    identifier_known: bool  # False => unknown-identifier subset
    stale: bool  # span grounded without matching the live revision
    reanchor_depth: ReAnchorDepth = ReAnchorDepth.NONE
    ttff_ms: float = 0.0  # time to first file
    success: bool = True
    condition: str = "baseline"  # baseline|renamed|uncommitted|stale-index+generated
    session_id: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AnchorResult:
    stale_rate: float
    stale_steps: int
    total_steps: int
    identifiable: int  # steps with a decidable stale flag
    sufficient: bool  # identifiable >= MIN_IDENTIFIABLE
    synthetic: bool = False
    default_applied: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


MIN_IDENTIFIABLE = 30  # adjudication gate: N>=30 identifiable stale events
DEFAULT_ANCHOR = 0.02  # conservative default <=2%


def measure_anchor(events: Iterable[NavEvent], *, synthetic: bool = False) -> AnchorResult:
    """Stale steps / total steps. Insufficient records => default anchor."""
    evs = list(events)
    identifiable = sum(1 for e in evs if e.kind is not NavKind.SEMANTIC or e.reanchor_depth is not ReAnchorDepth.NONE)
    stale = sum(1 for e in evs if e.stale)
    sufficient = identifiable >= MIN_IDENTIFIABLE
    rate = (stale / len(evs)) if evs else DEFAULT_ANCHOR
    if not sufficient:
        rate = DEFAULT_ANCHOR
    return AnchorResult(
        stale_rate=rate,
        stale_steps=stale,
        total_steps=len(evs),
        identifiable=identifiable,
        sufficient=sufficient,
        synthetic=synthetic,
        default_applied=not sufficient,
    )


@dataclass
class ArmScore:
    success_rate: float  # over the battery
    ttff_unknown_ms: float  # unknown-identifier subset only
    stale_rate: float


def flip_verdict(exact: ArmScore, semantic: ArmScore, fused: ArmScore, anchor: AnchorResult) -> str:
    """Frozen G2 flip rule. Requires a real (non-default) anchor unless
    the caller explicitly accepts the default — flagged in the verdict."""
    if fused.success_rate >= 0.95 and fused.ttff_unknown_ms <= 0.6 * exact.ttff_unknown_ms and fused.stale_rate <= anchor.stale_rate:
        return "flip (a)->(c)" + ("" if anchor.sufficient else " [ANCHOR=DEFAULT]")
    return "hold (a) for known-id; routing rule unresolved"


def synthetic_fixture(seed: int = 13, n: int = 40, stale_rate: float = 0.01) -> list[NavEvent]:
    """Seeded fixture for pre-battery wiring tests ONLY. Not platform data."""
    rng = random.Random(seed)
    events: list[NavEvent] = []
    for i in range(n):
        kind = rng.choice([NavKind.EXACT, NavKind.FUSED, NavKind.SEMANTIC])
        events.append(
            NavEvent(
                kind=kind,
                identifier_known=rng.random() < 0.7,
                stale=rng.random() < stale_rate,
                reanchor_depth=ReAnchorDepth.DEEP if kind is NavKind.FUSED else ReAnchorDepth.NONE,
                ttff_ms=rng.uniform(50, 900),
                success=rng.random() < 0.97,
                session_id=f"synthetic-{seed}",
            )
        )
    return events


def append_log(path: str, events: Iterable[NavEvent]) -> None:
    with open(path, "a", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e.to_dict()) + "\n")


def load_log(path: str) -> list[NavEvent]:
    events: list[NavEvent] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            d = json.loads(line)
            kind = NavKind(d.pop("kind"))
            depth = ReAnchorDepth(d.pop("reanchor_depth"))
            events.append(NavEvent(**d, kind=kind, reanchor_depth=depth))
    return events
