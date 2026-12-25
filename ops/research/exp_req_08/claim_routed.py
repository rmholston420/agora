"""Claim-routed verification (B7) — fixture implementation of the
design in docs/research/claim-routed-verification-design-2026-12-25.md.

Deterministic conflict detection first (same fingerprint, different
polarity; or shared source with conflicting verdicts). Only
conflicts with ordinal priority >= threshold route to verification
(an injected `verify_fn`: claim -> supported | refuted | inconclusive).
Bounded revision: one evidence-linked revision per verified conflict;
a revision without a new evidence link is recorded as a concession.
Unverified conflicts are returned `unresolved`, never resolved by vote.

No model calls: `verify_fn` is injected. The S/V probe gate
(V - S > 0) is a fire-time precondition recorded on the result, not
checked here — this module is the pure routing logic.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Ordinal priority 1-5, explicitly NOT a calibrated probability.
PRIORITY_BY_SEVERITY = {"polarity": 5, "shared_source": 3}


@dataclass(frozen=True)
class Claim:
    fingerprint: str
    text: str
    polarity: str  # "supports" | "refutes"
    source_id: str
    verdict: str | None = None  # "supported" | "refuted" | "inconclusive"


@dataclass
class Conflict:
    fingerprint: str
    claims: tuple[Claim, ...]
    kind: str  # "polarity" | "shared_source"
    priority: int


@dataclass
class RouteResult:
    verified: list[dict] = field(default_factory=list)
    unresolved: list[Conflict] = field(default_factory=list)
    revisions: list[dict] = field(default_factory=list)
    concessions: list[dict] = field(default_factory=list)
    verification_calls: int = 0


def detect_conflicts(claims: list[Claim]) -> list[Conflict]:
    """Deterministic pass only. Same fingerprint + differing polarity,
    or same source + differing verdicts."""
    conflicts: list[Conflict] = []
    by_fingerprint: dict[str, list[Claim]] = {}
    by_source: dict[str, list[Claim]] = {}
    for c in claims:
        by_fingerprint.setdefault(c.fingerprint, []).append(c)
        by_source.setdefault(c.source_id, []).append(c)
    for fp, group in by_fingerprint.items():
        if len({c.polarity for c in group}) > 1:
            conflicts.append(Conflict(fp, tuple(group), "polarity",
                                      PRIORITY_BY_SEVERITY["polarity"]))
    for src, group in by_source.items():
        verdicts = {c.verdict for c in group if c.verdict}
        if len(verdicts) > 1:
            # Skip if already captured as a polarity conflict.
            if not any(conf.kind == "polarity" and conf.claims and conf.claims[0].source_id == src
                       for conf in conflicts):
                conflicts.append(Conflict(group[0].fingerprint, tuple(group),
                                          "shared_source",
                                          PRIORITY_BY_SEVERITY["shared_source"]))
    return sorted(conflicts, key=lambda c: (-c.priority, c.fingerprint))


def route(claims: list[Claim], verify_fn, *, threshold: int = 3,
          revise_fn=None) -> RouteResult:
    """Verify only conflicts at/above `threshold`; everything below
    stays unresolved and costs zero verification calls."""
    result = RouteResult()
    for conflict in detect_conflicts(claims):
        if conflict.priority < threshold:
            result.unresolved.append(conflict)
            continue
        outcome = verify_fn(conflict)
        result.verification_calls += 1
        result.verified.append({"fingerprint": conflict.fingerprint,
                                "kind": conflict.kind, "priority": conflict.priority,
                                "outcome": outcome})
        if outcome in ("supported", "refuted") and revise_fn is not None:
            revision = revise_fn(conflict, outcome)
            if revision.get("evidence_link"):
                result.revisions.append(revision)
            else:
                result.concessions.append(revision)
        elif outcome == "inconclusive":
            result.unresolved.append(conflict)
    return result
