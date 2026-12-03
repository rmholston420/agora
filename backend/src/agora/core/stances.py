"""SDX Phase S2 (ADR-SDX-005/006): stances, justification and sealed phases.

Spec §6. Pure domain logic — no I/O. All checks are DETERMINISTIC
(spec §0.4): they take timestamps as data and return judgments. The
service layer feeds database-authoritative times.

Conventions:
* One current stance per ``(agent, target, role_context)``.
* Confidence in [0, 1] at 0.05 resolution.
* A revision that fails its justification check is STILL recorded —
  with ``unjustified_shift=True``. Agents may change their minds; the
  system makes undocumented changes visible (never blocks).
* Sealed stances: stored rows with ``visibility='sealed'``; reveal is a
  single idempotent mutation (the service layer owns the commit).
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Any

from agora.core.ids import new_id

#: spec §6.1: the four stance positions.
STANCE_POSITIONS = ("support", "oppose", "uncertain", "needs_more_evidence")

#: spec §6.1: target kinds.
STANCE_TARGET_KINDS = ("proposal_version", "thread", "hypothesis_post")

#: spec §6.2: the four change bases for a revision.
CHANGE_BASES = ("new_evidence", "new_argument", "error_correction", "reconsidered")

#: spec §10.2: sealed-phase visibility values.
STANCE_VISIBILITY_SEALED = "sealed"
STANCE_VISIBILITY_VISIBLE = "visible"

#: spec §15: 0.05 confidence resolution.
CONFIDENCE_STEP = 0.05

#: spec §6.1: rationale bound (ADR-SDX-029: re-capped 600→1200 — the 27B's
#: measured median for declare_stance.rationale is 720; one cap per
#: rationale field name in the stance family, taught+enforced in lockstep
#: with the forum schema).
RATIONALE_MAX = 1200


class StanceError(enum.StrEnum):
    """Pure-layer denial codes (the service maps to DomainError)."""

    UNKNOWN_POSITION = "unknown_position"
    UNKNOWN_TARGET_KIND = "unknown_target_kind"
    CONFIDENCE_RESOLUTION = "confidence_resolution"
    RATIONALE_TOO_LONG = "rationale_too_long"
    UNKNOWN_CHANGE_BASIS = "unknown_change_basis"
    DUPLICATE_STANCE = "duplicate_stance"
    NOT_STANCE_OWNER = "not_stance_owner"
    SEALED_PHASE_CLOSED = "sealed_phase_closed"
    NOT_IN_SEALED_PHASE = "not_in_sealed_phase"
    DUPLICATE_SEALED = "duplicate_sealed"


def confidence_ok(value: float) -> bool:
    """[0,1] at 0.05 resolution (float-safe: compare the rounded step)."""
    if not (0.0 <= value <= 1.0):
        return False
    steps = round(value / CONFIDENCE_STEP)
    return abs(value - steps * CONFIDENCE_STEP) < 1e-9


def normalize_confidence(value: float) -> float:
    return round(value / CONFIDENCE_STEP) * CONFIDENCE_STEP


def position_ok(position: str) -> bool:
    return position in STANCE_POSITIONS


def target_key(target_kind: str, target_id: str) -> tuple[str, str]:
    return (target_kind, target_id)


def new_stance_id() -> str:
    return new_id()


@dataclass(frozen=True)
class StanceRow:
    """A current-stance projection row as the pure layer sees it."""

    id: str
    room_id: str
    agent_id: str
    target_kind: str
    target_id: str
    role_context: str  # organic | dissent
    position: str
    confidence: float
    rationale: str
    evidence_refs: list[str]
    visibility: str  # sealed | visible
    current_revision_id: str | None
    created_at: float


@dataclass(frozen=True)
class RevisionInput:
    """A revise_stance request (spec §6.1/6.2) + deterministic context."""

    position: str
    confidence: float
    rationale: str
    change_basis: str
    evidence_refs: list[str]
    #: ref id -> created_at (or first-seen time for this agent) — the
    #: context-inspection record is the source; the service passes it in.
    ref_first_seen: dict[str, float]
    argument_post_created: dict[str, float]  # post id -> created_at
    argument_post_author: dict[str, str]  # post id -> author agent id
    correction_note: str = ""
    #: the prior revision's timestamp (database time, authoritative).
    prior_created_at: float = 0.0


@dataclass(frozen=True)
class JustificationVerdict:
    """The deterministic outcome of the §6.2 check."""

    justified: bool
    reason: str  # machine-readable: ok:<basis> | missing:<field> | stale:<ref> | author:<id> | none
    #: error_correction is always flagged for a semantic SPOT-CHECK (the
    #: check itself is deterministic; the spot-check is S4's job).
    spot_check: bool = False


def check_justification(stance: StanceRow, rev: RevisionInput, agent_id: str) -> JustificationVerdict:
    """spec §6.2 table — the deterministic justification check.

    - new_evidence: >= 1 evidence ref whose first-seen time is AFTER the
      prior stance's creation.
    - new_argument: >= 1 cited post created after the prior stance and NOT
      authored by the reviser.
    - error_correction: non-empty correction_note; always spot-check.
    - reconsidered: no required field; ALWAYS unjustified_shift=True
      (recorded, never blocked).
    """
    if rev.change_basis not in CHANGE_BASES:
        return JustificationVerdict(False, "missing:change_basis", False)
    if rev.change_basis == "new_evidence":
        fresh = [r for r in rev.evidence_refs if rev.ref_first_seen.get(r, 0.0) > stance.created_at]
        if not fresh:
            return JustificationVerdict(False, "stale:evidence_refs", False)
        return JustificationVerdict(True, "ok:new_evidence", False)
    if rev.change_basis == "new_argument":
        good = [
            p
            for p in rev.evidence_refs
            if rev.argument_post_created.get(p, 0.0) > stance.created_at
            and rev.argument_post_author.get(p) != agent_id
        ]
        if not good:
            return JustificationVerdict(False, "stale:argument_refs", False)
        return JustificationVerdict(True, "ok:new_argument", False)
    if rev.change_basis == "error_correction":
        if not rev.correction_note.strip():
            return JustificationVerdict(False, "missing:correction_note", False)
        return JustificationVerdict(True, "ok:error_correction", True)
    # reconsidered
    return JustificationVerdict(False, "reconsidered", False)


# ---------------------------------------------------------------------------
# Sealed phase (spec §6.3) — pure window logic
# ---------------------------------------------------------------------------


class SealedPhaseState(enum.StrEnum):
    SEALED = "sealed"
    REVEALED = "revealed"


def sealed_phase_state(
    *,
    sealed_opens_at: float | None,
    sealed_closes_at: float | None,
    revealed_at: float | None,
    now: float,
) -> SealedPhaseState | None:
    """None = the ballot has no sealed phase configured.

    The database clock (``now``) is authoritative — same convention as
    ``window_accepts`` in :mod:`agora.core.ballots`.
    """
    if sealed_opens_at is None or sealed_closes_at is None:
        return None
    if revealed_at is not None:
        return SealedPhaseState.REVEALED
    if sealed_opens_at <= now < sealed_closes_at:
        return SealedPhaseState.SEALED
    # Before the window opens: treat as not-yet-sealed (voting not open
    # yet anyway); after close with no reveal -> the reveal is DUE.
    if now < sealed_opens_at:
        return SealedPhaseState.SEALED
    return SealedPhaseState.REVEALED  # due: the reveal mutation must run


def reveal_due(
    *,
    sealed_closes_at: float | None,
    revealed_at: float | None,
    now: float,
) -> bool:
    """A single idempotent reveal fires exactly once (T-SDX-14)."""
    return sealed_closes_at is not None and revealed_at is None and now >= sealed_closes_at


def sealed_stance_visible_to(
    stance_visibility: str, revealed_at: float | None, *, requester_agent_id: str | None, author_id: str
) -> bool:
    """Visibility enforcement (T-SDX-13): a sealed stance is invisible to
    every agent (context, search, feed, notification, SSE). The author may
    see their OWN sealed stance; the operator path (requester_agent_id
    None) sees everything — the operator console is the only consumer of
    the full sealed payload."""
    if stance_visibility == STANCE_VISIBILITY_VISIBLE:
        return True
    if requester_agent_id is None:
        return True  # operator console
    return requester_agent_id == author_id


def sealed_event_payload(*, agent_id: str, target_kind: str, target_id: str) -> dict[str, Any]:
    """§11.3: the agent-visible ``sdx.stance.declared`` event payload is
    REDACTED — no position, confidence or rationale."""
    return {
        "agent_id": agent_id,
        "target": {"kind": target_kind, "id": target_id},
        "sealed": True,
    }


def stance_key(*, room_id: str, agent_id: str, target_kind: str, target_id: str, role_context: str) -> str:
    """The one-current-stance-per-key constraint (§6.1)."""
    return f"{room_id}:{agent_id}:{target_kind}:{target_id}:{role_context}"


def no_sealed_stance_flag(ballot_agent_had_sealed: bool) -> bool:
    """§6.3: an agent that skipped the sealed phase is still eligible to
    vote; the conformity metrics mark its ballot ``no_sealed_stance``."""
    return not ballot_agent_had_sealed


def lineage_guard_outcome(
    *,
    distinct_families: int,
    min_distinct_families: int | None,
    base_outcome: str,
) -> str:
    """ADR-SDX-003 (spec §4.3): when the guard is set and the
    non-abstaining electorate has fewer distinct families than required,
    the outcome is NO_DECISION_LINEAGE instead of the base outcome.
    Off by default (min_distinct_families None)."""
    if min_distinct_families is None:
        return base_outcome
    if distinct_families < min_distinct_families:
        return "no_decision_lineage"
    return base_outcome
