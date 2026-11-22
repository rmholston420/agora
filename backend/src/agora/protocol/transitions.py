"""T3.7 — Pure research-phase transition table (spec §14.1, §14.3, §14.5).

This module is DB-free and side-effect-free: it encodes the research
state machine as a pure function so the full transition surface is unit-
testable and the runtime coordinator (``services/protocol.py``) applies
it through one idempotent ``MutationService`` effect.

§14.1 state machine::

    FRAMING -> INDEPENDENT -> PUBLISH -> CROSS_EXAM -> FOLLOWUP
                                               ^              |
                                               +--------------+  if justified
                                                      |
                                                      v
                                                  SYNTHESIS -> DONE
                                                      |
                                                      +-> AWAITING_OPERATOR

    Any active research phase --graceful stop / research exhaustion--> SYNTHESIS

Pause/step/thermal hold are execution controls (room status), NOT research
phases — ``room.status`` and ``run.phase`` are kept separate (§14.1).

"Pure transition snapshots" (§14.5): a transition *evaluates a snapshot*
of the current phase (which assignments completed, whether the cap was
reached, whether a follow-up round is justified) to pick the reason; this
module provides ``next_phase(phase, reason)`` and the snapshot classifier
``classify_round(...)``. The effect (fence + generation bump + assignments)
is applied by the coordinator, not here.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field

from agora.db.models import ProtocolRole

#: §14.1 research phases. Note: ``Room.status`` (idle/running/paused/
#: stepping/completed/failed) is the execution-control axis and is
#: deliberately NOT part of this enum.
ResearchPhase = str

FRAMING = "FRAMING"
INDEPENDENT = "INDEPENDENT"
PUBLISH = "PUBLISH"
CROSS_EXAM = "CROSS_EXAM"
FOLLOWUP = "FOLLOWUP"
SYNTHESIS = "SYNTHESIS"
DONE = "DONE"
AWAITING_OPERATOR = "AWAITING_OPERATOR"

#: Non-terminal, pre-synthesis phases — any of these can graceful-stop to
#: SYNTHESIS (§14.1 "Any active research phase").
RESEARCH_PHASES = frozenset({FRAMING, INDEPENDENT, PUBLISH, CROSS_EXAM, FOLLOWUP})
#: Phases with no valid outgoing transition.
TERMINAL_PHASES = frozenset({DONE, AWAITING_OPERATOR})
#: Every phase name (for exhaustive coverage in tests).
ALL_PHASES = RESEARCH_PHASES | frozenset({SYNTHESIS, DONE, AWAITING_OPERATOR})


class TransitionReason(enum.StrEnum):
    """Why a phase exits (§14.1/§14.3/§14.5)."""

    #: FRAMING: the structured frame was accepted.
    frame_accepted = "frame_accepted"
    #: A phase's exit condition was met (its entry work completed).
    phase_complete = "phase_complete"
    #: The phase's activation cap was reached (§14.3); incomplete work is
    #: recorded in the gap report.
    cap_reached = "cap_reached"
    #: FOLLOWUP -> CROSS_EXAM: the round added qualifying evidence / a claim
    #: version / a materially changed assessment (§14.6) and rounds remain.
    justified_followup = "justified_followup"
    #: FOLLOWUP: the maximum cross-examination rounds were used (§14.6).
    rounds_exhausted = "rounds_exhausted"
    #: §15.4 graceful stop — fence research, enter synthesis, preserve partial.
    graceful_stop = "graceful_stop"
    #: Research exhausted (deadlines/budget) — enter synthesis.
    research_exhaustion = "research_exhaustion"
    #: SYNTHESIS -> DONE: a valid synthesis was persisted.
    synthesis_complete = "synthesis_complete"
    #: SYNTHESIS -> AWAITING_OPERATOR: fallback (failure / hard exhaustion /
    #: incomplete that does not meet the completion policy, §18.3).
    synthesis_fallback = "synthesis_fallback"


class TransitionError(ValueError):
    """An invalid (phase, reason) transition per the §14.1 table."""


def _build_transitions() -> dict[tuple[ResearchPhase, TransitionReason], ResearchPhase]:
    table: dict[tuple[ResearchPhase, TransitionReason], ResearchPhase] = {
        (FRAMING, TransitionReason.frame_accepted): INDEPENDENT,
        (INDEPENDENT, TransitionReason.phase_complete): PUBLISH,
        (INDEPENDENT, TransitionReason.cap_reached): PUBLISH,
        (PUBLISH, TransitionReason.phase_complete): CROSS_EXAM,
        (PUBLISH, TransitionReason.cap_reached): CROSS_EXAM,
        (CROSS_EXAM, TransitionReason.phase_complete): FOLLOWUP,
        (CROSS_EXAM, TransitionReason.cap_reached): FOLLOWUP,
        (FOLLOWUP, TransitionReason.justified_followup): CROSS_EXAM,
        (FOLLOWUP, TransitionReason.phase_complete): SYNTHESIS,
        (FOLLOWUP, TransitionReason.cap_reached): SYNTHESIS,
        (FOLLOWUP, TransitionReason.rounds_exhausted): SYNTHESIS,
        (SYNTHESIS, TransitionReason.synthesis_complete): DONE,
        (SYNTHESIS, TransitionReason.synthesis_fallback): AWAITING_OPERATOR,
    }
    # Any active research phase (FRAMING..FOLLOWUP) can graceful-stop or hit
    # research exhaustion -> SYNTHESIS. SYNTHESIS cannot graceful-stop to
    # itself (§15.4: do not create duplicate synthesis assignments).
    for phase in RESEARCH_PHASES:
        table[(phase, TransitionReason.graceful_stop)] = SYNTHESIS
        table[(phase, TransitionReason.research_exhaustion)] = SYNTHESIS
    return table


#: The full §14.1 transition table: (phase, reason) -> next phase. This is
#: the authoritative pure surface — tests enumerate every entry.
TRANSITIONS: dict[tuple[ResearchPhase, TransitionReason], ResearchPhase] = _build_transitions()


def next_phase(phase: ResearchPhase, reason: TransitionReason) -> ResearchPhase:
    """Pure: the §14.1 successor of ``phase`` on ``reason``.

    Raises ``TransitionError`` for an unknown phase or a (phase, reason)
    combination the state machine does not allow (e.g. a terminal phase,
    or graceful-stop out of SYNTHESIS).
    """
    if phase not in ALL_PHASES:
        raise TransitionError(f"unknown research phase: {phase!r}")
    try:
        reason = TransitionReason(reason)
    except ValueError:
        raise TransitionError(f"unknown transition reason: {reason!r}") from None
    target = TRANSITIONS.get((phase, reason))
    if target is None:
        allowed = sorted(r.value for (p, r) in TRANSITIONS if p == phase)
        raise TransitionError(f"no transition from {phase} on {reason.value}; allowed: {allowed}")
    return target


def allowed_reasons(phase: ResearchPhase) -> list[TransitionReason]:
    """Pure: every reason that leaves ``phase`` (empty for terminal)."""
    if phase not in ALL_PHASES:
        raise TransitionError(f"unknown research phase: {phase!r}")
    return [r for (p, r) in TRANSITIONS if p == phase]


# --- Phase entry assignments (§14.3 entry column + §14.4 permissions) -------


@dataclass(frozen=True)
class Member:
    agent_id: str
    role: ProtocolRole


def entry_wake_roles(phase: ResearchPhase) -> frozenset[ProtocolRole]:
    """Pure: the roles woken when ``phase`` is entered (§14.3 entry column).

    PUBLISH and the terminal phases are system phases (no agent wake) —
    publication is system-controlled (§14.5) and terminal phases persist
    closure. FRAMING entry actors are the operator (research) or the chair
    (debate) — resolved live via :func:`framing_roles`.
    """
    # Entry actor set follows the §14.4 permission matrix (the authoritative
    # per-phase "who acts" surface): CROSS_EXAM and FOLLOWUP both act through
    # investigators (resolution requests), critic (challenges), and auditor
    # (assess/dispose objection) — so both wake the same reviewer set.
    # (Tie-breaker vs the terser §14.3 entry text, recorded in ADR-0010.)
    table: dict[ResearchPhase, frozenset[ProtocolRole]] = {
        FRAMING: frozenset(),
        INDEPENDENT: frozenset({ProtocolRole.investigator}),
        PUBLISH: frozenset(),
        CROSS_EXAM: frozenset({ProtocolRole.investigator, ProtocolRole.critic, ProtocolRole.auditor}),
        FOLLOWUP: frozenset({ProtocolRole.investigator, ProtocolRole.critic, ProtocolRole.auditor}),
        SYNTHESIS: frozenset({ProtocolRole.synthesizer}),
        DONE: frozenset(),
        AWAITING_OPERATOR: frozenset(),
    }
    if phase not in table:
        raise TransitionError(f"unknown research phase: {phase!r}")
    return table[phase]


def framing_roles(mode: str) -> frozenset[ProtocolRole]:
    """§14.3/§14.2: FRAMING entry actor is the chair (debate) — the operator
    frames research runs (not an agent role, so the set is empty)."""
    if mode == "debate":
        return frozenset({ProtocolRole.chair})
    return frozenset()


# --- §14.6 follow-up round justification (pure snapshot classifier) ---------


@dataclass(frozen=True)
class RoundSnapshot:
    """A step-produced snapshot of a cross-examination round (§14.5)."""

    round_number: int = 1
    qualifying_evidence_added: bool = False
    new_claim_version: bool = False
    materially_changed_assessment: bool = False
    rounds_remaining: bool = True
    #: Cap reached for this phase (§14.3).
    cap_reached: bool = False


def classify_round(snap: RoundSnapshot) -> TransitionReason:
    """§14.6: repeat the round ONLY when it added qualifying evidence, a
    claim version, or a materially changed assessment — AND rounds remain.
    Cap always dominates. Comments/duplicated evidence/agreement alone do
    NOT justify (they set none of the three flags)."""
    if snap.cap_reached:
        return TransitionReason.cap_reached
    if snap.rounds_remaining and (
        snap.qualifying_evidence_added or snap.new_claim_version or snap.materially_changed_assessment
    ):
        return TransitionReason.justified_followup
    if not snap.rounds_remaining:
        return TransitionReason.rounds_exhausted
    return TransitionReason.phase_complete


#: §14.6 default maximum cross-examination rounds.
MAX_CROSS_EXAM_ROUNDS = 2


# --- Gap report (pure; spec §18.1) ------------------------------------------

#: The exact top-level sections the server renders (§18.1), in order.
GAP_REPORT_SECTIONS = (
    "Question",
    "Supported findings",
    "Contested or unresolved",
    "Open questions",
    "Evidence gaps",
    "Method notes",
)


@dataclass
class FindingRef:
    """A synthesis finding candidate with its support basis."""

    text: str
    claim_id: str | None = None
    claim_version: str | None = None
    has_evidence: bool = False
    has_material_objection: bool = False


@dataclass
class GapReportInput:
    """Authoritative inputs to a deterministic gap report (§18.1/§18.2)."""

    question: str
    findings: list[FindingRef] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    #: Completed phases in order (method notes, §18.1).
    phases_completed: list[str] = field(default_factory=list)
    #: Missing reviews (e.g. a reviewer who never produced a review).
    missing_reviews: list[str] = field(default_factory=list)
    stop_reason: str | None = None
    #: partial vs complete (method notes / completion status).
    partial: bool = True
    #: Resource usage uncertainty (§9.5 interrupted/uncertain usage).
    usage_uncertain: bool = False


def build_gap_report(inp: GapReportInput) -> dict[str, list[str]]:
    """Pure: render the six §18.1 sections deterministically.

    Support is structural, not asserted: a finding is "supported" only when
    it references a claim AND has evidence; a finding with a material
    objection is carried in "Contested or unresolved" (§18.1/§18.2). A
    finding with NEITHER claim nor evidence is an **evidence gap**, never a
    supported finding — this is the "do not falsely claim supported
    evidence" rule the T3.7 fake run must satisfy.
    """
    supported: list[str] = []
    contested: list[str] = []
    gaps: list[str] = list(inp.missing_reviews)
    for f in inp.findings:
        if f.has_material_objection:
            contested.append(f.text)
        elif f.claim_id is not None and f.has_evidence:
            ref = f" (claim {f.claim_id}/{f.claim_version})" if f.claim_version else ""
            supported.append(f"{f.text}{ref}")
        elif f.claim_id is not None and not f.has_evidence:
            gaps.append(f"finding without evidence: {f.text}")
        else:
            gaps.append(f"finding with no claim or evidence: {f.text}")

    notes = [f"phases completed: {', '.join(inp.phases_completed) or 'none'}"]
    if inp.stop_reason:
        notes.append(f"stop reason: {inp.stop_reason}")
    notes.append(f"status: {'partial' if inp.partial else 'complete'}")
    if inp.usage_uncertain:
        notes.append("resource usage: uncertain (interrupted requests)")

    return {
        "Question": [inp.question],
        "Supported findings": supported,
        "Contested or unresolved": contested,
        "Open questions": list(inp.open_questions),
        "Evidence gaps": gaps,
        "Method notes": notes,
    }
