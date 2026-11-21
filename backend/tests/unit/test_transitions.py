"""T3.7 unit tests — the pure research-phase transition table (spec §14.1,
§14.3, §14.6) and the deterministic gap report (§18.1).

These are DB-free unit tests: :mod:`agora.protocol.transitions` is a pure
module (no DB, no clock), so the full transition surface + the snapshot
classifier + the gap-report renderer are exercised without Postgres. The
transactional coordinator (fence + generation bump + assignments) is
covered by ``tests/integration/test_protocol_t37.py``.

Mandatory pure assertions:
  T-PHASE-TABLE  every (phase, reason) in the §14.1 table resolves to the
                 spec successor; the happy-path chain FRAMING -> ... ->
                 DONE resolves; the FOLLOWUP -> CROSS_EXAM loop is
                 justified-only; terminal phases have no outgoing
                 transition; graceful-stop/research-exhaustion reach
                 SYNTHESIS from EVERY active research phase (and never
                 from SYNTHESIS); every disallowed (phase, reason) pair
                 raises TransitionError (exhaustive enumeration).
  T-CLASSIFY     §14.6: cap dominates; qualifying evidence / claim version /
                 changed assessment justify a repeat only when rounds
                 remain; comments/agreement/duplication alone do NOT
                 justify (phase_complete); no rounds remaining exhausts.
  T-GAP          §18.1: support is structural — a finding is "supported"
                 only with a claim AND evidence; a material objection
                 carries a finding to "Contested or unresolved"; a finding
                 with NEITHER claim nor evidence is an evidence gap, NEVER
                 a supported finding (the "do not falsely claim supported
                 evidence" rule). All six sections are always present.
  T-ENTRY        §14.3/§14.4 entry-actor sets: the reviewer set (investigator
                 + critic + auditor) enters both CROSS_EXAM and FOLLOWUP;
                 PUBLISH/terminal phases wake no agent; framing actors are
                 the chair (debate) / operator (research -> empty set).
"""

from __future__ import annotations

import pytest

from agora.db.models import ProtocolRole
from agora.protocol.transitions import (
    ALL_PHASES,
    AWAITING_OPERATOR,
    CROSS_EXAM,
    DONE,
    FOLLOWUP,
    FRAMING,
    GAP_REPORT_SECTIONS,
    INDEPENDENT,
    PUBLISH,
    RESEARCH_PHASES,
    SYNTHESIS,
    TRANSITIONS,
    FindingRef,
    GapReportInput,
    RoundSnapshot,
    TransitionError,
    TransitionReason,
    allowed_reasons,
    build_gap_report,
    classify_round,
    entry_wake_roles,
    framing_roles,
    next_phase,
)

REASONS = list(TransitionReason)


# --- T-PHASE-TABLE: exhaustive transition coverage --------------------------------


def test_happy_path_chain_resolves() -> None:
    """§14.1: the forward research chain resolves FRAMING -> DONE."""
    chain = [
        (FRAMING, TransitionReason.frame_accepted, INDEPENDENT),
        (INDEPENDENT, TransitionReason.phase_complete, PUBLISH),
        (PUBLISH, TransitionReason.phase_complete, CROSS_EXAM),
        (CROSS_EXAM, TransitionReason.phase_complete, FOLLOWUP),
        (FOLLOWUP, TransitionReason.phase_complete, SYNTHESIS),
        (SYNTHESIS, TransitionReason.synthesis_complete, DONE),
    ]
    for phase, reason, target in chain:
        assert next_phase(phase, reason) == target
    # The fallback terminal.
    assert next_phase(SYNTHESIS, TransitionReason.synthesis_fallback) == AWAITING_OPERATOR


def test_followup_loop_is_justified_only() -> None:
    """§14.1/§14.6: FOLLOWUP -> CROSS_EXAM is ONLY on justified_followup; the
    other FOLLOWUP exits go to SYNTHESIS (no un-justified repeat)."""
    assert next_phase(FOLLOWUP, TransitionReason.justified_followup) == CROSS_EXAM
    for reason in (
        TransitionReason.phase_complete,
        TransitionReason.cap_reached,
        TransitionReason.rounds_exhausted,
    ):
        assert next_phase(FOLLOWUP, reason) == SYNTHESIS


def test_graceful_stop_reaches_synthesis_from_every_research_phase() -> None:
    """§14.1: any active research phase -> SYNTHESIS on graceful stop or
    research exhaustion; SYNTHESIS itself cannot graceful-stop to itself."""
    for phase in RESEARCH_PHASES:
        assert next_phase(phase, TransitionReason.graceful_stop) == SYNTHESIS
        assert next_phase(phase, TransitionReason.research_exhaustion) == SYNTHESIS
    with pytest.raises(TransitionError):
        next_phase(SYNTHESIS, TransitionReason.graceful_stop)
    with pytest.raises(TransitionError):
        next_phase(SYNTHESIS, TransitionReason.research_exhaustion)


def test_terminal_phases_have_no_outgoing_transition() -> None:
    """§14.1: DONE and AWAITING_OPERATOR are terminal (no allowed reasons)."""
    for terminal in (DONE, AWAITING_OPERATOR):
        assert allowed_reasons(terminal) == []
        for reason in REASONS:
            with pytest.raises(TransitionError):
                next_phase(terminal, reason)


def test_every_allowed_pair_resolves_and_disallowed_raises() -> None:
    """Exhaustive: enumerate (phase, reason) over ALL_PHASES x reasons. Every
    table entry resolves to its recorded successor; every NON-entry pair
    raises TransitionError. This pins the table against silent drift."""
    for phase in ALL_PHASES:
        for reason in REASONS:
            target = TRANSITIONS.get((phase, reason))
            if target is not None:
                assert next_phase(phase, reason) == target
            else:
                with pytest.raises(TransitionError):
                    next_phase(phase, reason)


def test_unknown_phase_and_reason_raise() -> None:
    with pytest.raises(TransitionError):
        next_phase("NOT_A_PHASE", TransitionReason.phase_complete)
    with pytest.raises(TransitionError):
        next_phase(FRAMING, "not-a-reason")


# --- T-CLASSIFY: §14.6 follow-up round justification -----------------------------


def test_classify_cap_dominates() -> None:
    """§14.6/§14.3: a cap hit exits regardless of any qualifying signal."""
    snap = RoundSnapshot(cap_reached=True, qualifying_evidence_added=True, rounds_remaining=True)
    assert classify_round(snap) is TransitionReason.cap_reached


def test_classify_justifies_on_qualifying_signal_when_rounds_remain() -> None:
    for flag in ("qualifying_evidence_added", "new_claim_version", "materially_changed_assessment"):
        snap = RoundSnapshot(rounds_remaining=True, **{flag: True})
        assert classify_round(snap) is TransitionReason.justified_followup


def test_classify_agreement_and_comments_do_not_justify() -> None:
    """§14.6: comments, duplicated evidence, and agreement alone set NONE of
    the three qualifying flags -> phase_complete (no repeat)."""
    snap = RoundSnapshot(rounds_remaining=True)  # all three flags False
    assert classify_round(snap) is TransitionReason.phase_complete


def test_classify_no_rounds_remaining_exhausts() -> None:
    """§14.6: max rounds used -> rounds_exhausted even with a signal present."""
    snap = RoundSnapshot(rounds_remaining=False, qualifying_evidence_added=True)
    assert classify_round(snap) is TransitionReason.rounds_exhausted


# --- T-GAP: §18.1 structural support (no false "supported") ----------------------


def test_gap_report_all_six_sections_always_present() -> None:
    rep = build_gap_report(GapReportInput(question="q?"))
    assert tuple(rep.keys()) == GAP_REPORT_SECTIONS
    assert rep["Question"] == ["q?"]


def test_gap_report_supported_requires_claim_and_evidence() -> None:
    """A finding is "supported" ONLY with a claim AND evidence."""
    supported = FindingRef(text="S", claim_id="c1", claim_version="1", has_evidence=True)
    rep = build_gap_report(GapReportInput(question="q?", findings=[supported]))
    assert any("S" in line for line in rep["Supported findings"])
    # A claim WITHOUT evidence is NOT supported -> evidence gap.
    no_evidence = FindingRef(text="N", claim_id="c2", claim_version="1", has_evidence=False)
    rep2 = build_gap_report(GapReportInput(question="q?", findings=[no_evidence]))
    assert rep2["Supported findings"] == []
    assert any("N" in line for line in rep2["Evidence gaps"])


def test_gap_report_no_claim_or_evidence_is_a_gap_never_supported() -> None:
    """The core rule: a finding with NEITHER claim nor evidence is an evidence
    gap, never a supported finding."""
    bare = FindingRef(text="bare finding")
    rep = build_gap_report(GapReportInput(question="q?", findings=[bare]))
    assert rep["Supported findings"] == []
    assert any("bare finding" in line for line in rep["Evidence gaps"])


def test_gap_report_material_objection_carries_to_contested() -> None:
    """§18.1: a material objection moves a finding to "Contested or
    unresolved" even if it would otherwise be supported."""
    contested = FindingRef(
        text="C", claim_id="c1", claim_version="1", has_evidence=True, has_material_objection=True
    )
    rep = build_gap_report(GapReportInput(question="q?", findings=[contested]))
    assert rep["Supported findings"] == []
    assert any("C" in line for line in rep["Contested or unresolved"])


def test_gap_report_missing_reviews_land_in_gaps() -> None:
    rep = build_gap_report(GapReportInput(question="q?", missing_reviews=["auditor review unfulfilled"]))
    assert "auditor review unfulfilled" in rep["Evidence gaps"]


def test_gap_report_usage_uncertainty_note() -> None:
    rep = build_gap_report(GapReportInput(question="q?", usage_uncertain=True))
    assert any("uncertain" in line for line in rep["Method notes"])


# --- T-ENTRY: §14.3/§14.4 entry-actor sets ----------------------------------------


def test_entry_roles_cross_exam_and_followup_share_reviewer_set() -> None:
    """§14.4: CROSS_EXAM and FOLLOWUP both act through the reviewer set
    (investigator + critic + auditor)."""
    reviewer = frozenset({ProtocolRole.investigator, ProtocolRole.critic, ProtocolRole.auditor})
    assert entry_wake_roles(CROSS_EXAM) == reviewer
    assert entry_wake_roles(FOLLOWUP) == reviewer


def test_entry_roles_system_and_terminal_phases_wake_no_agent() -> None:
    assert entry_wake_roles(PUBLISH) == frozenset()
    assert entry_wake_roles(DONE) == frozenset()
    assert entry_wake_roles(AWAITING_OPERATOR) == frozenset()
    assert entry_wake_roles(FRAMING) == frozenset()  # resolved live via framing_roles
    assert entry_wake_roles(INDEPENDENT) == frozenset({ProtocolRole.investigator})
    assert entry_wake_roles(SYNTHESIS) == frozenset({ProtocolRole.synthesizer})


def test_framing_roles_debate_chair_research_operator() -> None:
    """§14.2: the debate frame is authored by the chair (an agent role); the
    research frame is the operator's (no agent role -> empty set)."""
    assert framing_roles("debate") == frozenset({ProtocolRole.chair})
    assert framing_roles("research") == frozenset()


def test_unknown_phase_entry_roles_raise() -> None:
    with pytest.raises(TransitionError):
        entry_wake_roles("BOGUS")
