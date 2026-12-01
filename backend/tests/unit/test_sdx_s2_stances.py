"""SDX S2 unit tests: stances, sealed-phase commit–reveal, the deterministic
justification check and the lineage quorum guard.

Covers the pure-logic core (``agora.core.stances``) + the forum action-schema
flag-gating (``agora.core.forum_actions``, spec §10.3). No DB, no model.

Acceptance tests: T-SDX-01 (flag off), T-SDX-09/10 (lineage guard),
T-SDX-13 (sealed visibility), T-SDX-14 (reveal idempotency), T-SDX-15/16
(§6.2 justification check).
"""

from __future__ import annotations

from agora.core import stances as cs
from agora.core.forum_actions import (
    FORUM_ACTION_TYPES,
    SDX_FORUM_ACTION_TYPES,
    forum_action_schema_text,
    parse_forum_batch,
)

_UUID = "3f2504e0-4f89-11d3-9a0c-000000000001"
_T = 1_000.0  # prior stance creation time


def _stance(**kw) -> cs.StanceRow:
    base = dict(
        id=_UUID,
        room_id="room-1",
        agent_id="agent-1",
        target_kind="proposal_version",
        target_id=_UUID,
        role_context="organic",
        position="oppose",
        confidence=0.6,
        rationale="prior",
        evidence_refs=[],
        visibility=cs.STANCE_VISIBILITY_VISIBLE,
        current_revision_id=None,
        created_at=_T,
    )
    base.update(kw)
    return cs.StanceRow(**base)


def _rev(**kw) -> cs.RevisionInput:
    base = dict(
        position="support",
        confidence=0.7,
        rationale="changed",
        change_basis="reconsidered",
        evidence_refs=[],
        ref_first_seen={},
        argument_post_created={},
        argument_post_author={},
        correction_note="",
        prior_created_at=_T,
    )
    base.update(kw)
    return cs.RevisionInput(**base)


# --- T-SDX-01: feature flag off = no SDX actions in the schema ---------------


def test_schema_text_off_has_no_sdx_actions():
    text = forum_action_schema_text(sdx=False)
    for t in SDX_FORUM_ACTION_TYPES:
        assert t not in text, f"SDX action {t!r} leaked into the flag-off grammar"
    for t in FORUM_ACTION_TYPES:
        assert t in text, f"SRC-1.0 action {t!r} missing from the flag-off grammar"


def test_schema_text_on_includes_sdx_actions():
    text = forum_action_schema_text(sdx=True)
    for t in SDX_FORUM_ACTION_TYPES:
        assert t in text, f"SDX action {t!r} missing from the flag-on grammar"


def test_parse_forum_batch_off_rejects_declare_stance():
    payload = {
        "schema_version": 2,
        "summary": "",
        "actions": [
            {
                "type": "declare_stance",
                "target_kind": "proposal_version",
                "target_id": _UUID,
                "position": "support",
                "confidence": 0.5,
                "rationale": "because",
            }
        ],
    }
    batch, err = parse_forum_batch(payload, sdx=False)
    assert batch is None
    assert err


def test_parse_forum_batch_on_accepts_declare_stance():
    payload = {
        "schema_version": 3,
        "summary": "",
        "actions": [
            {
                "type": "declare_stance",
                "target_kind": "proposal_version",
                "target_id": _UUID,
                "position": "support",
                "confidence": 0.5,
                "rationale": "because",
            }
        ],
    }
    batch, err = parse_forum_batch(payload, sdx=True)
    assert batch is not None, err
    assert batch.actions[0].type == "declare_stance"


# --- T-SDX-13: sealed stance visibility ---------------------------------------


def test_visible_stance_seen_by_everyone():
    v = cs.sealed_stance_visible_to(
        cs.STANCE_VISIBILITY_VISIBLE,
        None,
        requester_agent_id="other",
        author_id="author",
    )
    assert v is True


def test_sealed_invisible_to_other_agent():
    v = cs.sealed_stance_visible_to(
        cs.STANCE_VISIBILITY_SEALED,
        None,
        requester_agent_id="other",
        author_id="author",
    )
    assert v is False


def test_sealed_visible_to_author_only():
    v = cs.sealed_stance_visible_to(
        cs.STANCE_VISIBILITY_SEALED,
        None,
        requester_agent_id="author",
        author_id="author",
    )
    assert v is True


def test_sealed_visible_to_operator_console():
    # requester_agent_id None = the operator console: the only consumer of the
    # full sealed payload.
    v = cs.sealed_stance_visible_to(
        cs.STANCE_VISIBILITY_SEALED,
        None,
        requester_agent_id=None,
        author_id="author",
    )
    assert v is True


def test_sealed_event_payload_is_redacted():
    p = cs.sealed_event_payload(agent_id="a", target_kind="proposal_version", target_id=_UUID)
    assert p == {"agent_id": "a", "target": {"kind": "proposal_version", "id": _UUID}, "sealed": True}
    # No position / confidence / rationale leaks to the agent-visible event.
    assert "position" not in p and "confidence" not in p and "rationale" not in p


# --- T-SDX-14: reveal fires exactly once (idempotent) -------------------------


def test_reveal_due_before_close_is_false():
    assert cs.reveal_due(sealed_closes_at=_T + 100.0, revealed_at=None, now=_T) is False


def test_reveal_due_at_close_is_true():
    assert cs.reveal_due(sealed_closes_at=_T, revealed_at=None, now=_T) is True


def test_reveal_not_due_once_revealed():
    assert cs.reveal_due(sealed_closes_at=_T, revealed_at=_T, now=_T + 500.0) is False


def test_sealed_phase_state_transitions():
    opens, closes, now = 100.0, 200.0, 150.0
    assert (
        cs.sealed_phase_state(sealed_opens_at=opens, sealed_closes_at=closes, revealed_at=None, now=now)
        is cs.SealedPhaseState.SEALED
    )
    # after close, unrevealed -> REVEALED (due)
    assert (
        cs.sealed_phase_state(sealed_opens_at=opens, sealed_closes_at=closes, revealed_at=None, now=300.0)
        is cs.SealedPhaseState.REVEALED
    )
    # explicitly revealed -> REVEALED
    assert (
        cs.sealed_phase_state(sealed_opens_at=opens, sealed_closes_at=closes, revealed_at=250.0, now=300.0)
        is cs.SealedPhaseState.REVEALED
    )
    # no sealed phase configured -> None
    assert (
        cs.sealed_phase_state(sealed_opens_at=None, sealed_closes_at=None, revealed_at=None, now=now) is None
    )


def test_no_sealed_stance_flag():
    assert cs.no_sealed_stance_flag(False) is True  # skipped sealed -> flagged
    assert cs.no_sealed_stance_flag(True) is False  # had a sealed stance


# --- T-SDX-15: stale new_evidence -> unjustified (recorded, never blocked) ----


def test_new_evidence_stale_ref_is_unjustified():
    stance = _stance(created_at=_T)
    rev = _rev(
        change_basis="new_evidence",
        evidence_refs=[_UUID],
        ref_first_seen={_UUID: _T - 10.0},  # first seen BEFORE the prior stance
    )
    v = cs.check_justification(stance, rev, "agent-1")
    assert v.justified is False
    assert v.reason == "stale:evidence_refs"
    assert v.spot_check is False


# --- T-SDX-16: fresh new_evidence -> justified --------------------------------


def test_new_evidence_fresh_ref_is_justified():
    stance = _stance(created_at=_T)
    rev = _rev(
        change_basis="new_evidence",
        evidence_refs=[_UUID],
        ref_first_seen={_UUID: _T + 10.0},  # first seen AFTER the prior stance
    )
    v = cs.check_justification(stance, rev, "agent-1")
    assert v.justified is True
    assert v.reason == "ok:new_evidence"


# --- §6.2: new_argument --------------------------------------------------------


def test_new_argument_other_post_fresh_is_justified():
    stance = _stance(created_at=_T)
    post = "99999999-8888-7777-6666-555555555555"
    rev = _rev(
        change_basis="new_argument",
        evidence_refs=[post],
        argument_post_created={post: _T + 5.0},
        argument_post_author={post: "someone-else"},
    )
    v = cs.check_justification(stance, rev, "agent-1")
    assert v.justified is True
    assert v.reason == "ok:new_argument"


def test_new_argument_own_post_is_unjustified():
    stance = _stance(created_at=_T)
    post = "99999999-8888-7777-6666-555555555555"
    rev = _rev(
        change_basis="new_argument",
        evidence_refs=[post],
        argument_post_created={post: _T + 5.0},
        argument_post_author={post: "agent-1"},  # authored by the reviser
    )
    v = cs.check_justification(stance, rev, "agent-1")
    assert v.justified is False
    assert v.reason == "stale:argument_refs"


# --- §6.2: error_correction (always spot-checked) -----------------------------


def test_error_correction_with_note_is_justified_and_spot_checked():
    stance = _stance(created_at=_T)
    rev = _rev(change_basis="error_correction", correction_note="misread the table")
    v = cs.check_justification(stance, rev, "agent-1")
    assert v.justified is True
    assert v.reason == "ok:error_correction"
    assert v.spot_check is True


def test_error_correction_without_note_is_unjustified():
    stance = _stance(created_at=_T)
    rev = _rev(change_basis="error_correction", correction_note="   ")
    v = cs.check_justification(stance, rev, "agent-1")
    assert v.justified is False
    assert v.reason == "missing:correction_note"


# --- §6.2: reconsidered is ALWAYS an unjustified shift (never blocked) --------


def test_reconsidered_always_unjustified():
    stance = _stance(created_at=_T)
    rev = _rev(change_basis="reconsidered")
    v = cs.check_justification(stance, rev, "agent-1")
    assert v.justified is False
    assert v.reason == "reconsidered"
    assert v.spot_check is False


# --- T-SDX-09: lineage guard enabled -> NO_DECISION_LINEAGE --------------------


def test_lineage_guard_enabled_single_family_no_decision():
    out = cs.lineage_guard_outcome(
        distinct_families=1,
        min_distinct_families=2,
        base_outcome="recommended",
    )
    assert out == "no_decision_lineage"


def test_lineage_guard_enabled_sufficient_families_base_outcome():
    out = cs.lineage_guard_outcome(
        distinct_families=3,
        min_distinct_families=2,
        base_outcome="recommended",
    )
    assert out == "recommended"


# --- T-SDX-10: lineage guard disabled -> arithmetic unchanged ------------------


def test_lineage_guard_disabled_unchanged():
    # min_distinct_families None = off by default: the base outcome passes
    # through untouched even with a single family.
    out = cs.lineage_guard_outcome(
        distinct_families=1,
        min_distinct_families=None,
        base_outcome="rejected",
    )
    assert out == "rejected"


# --- validation helpers --------------------------------------------------------


def test_confidence_ok_and_normalize():
    assert cs.confidence_ok(0.65) is True
    assert cs.normalize_confidence(0.653) == 0.65  # 0.05 resolution
    assert cs.confidence_ok(0.653) is False  # off-grid


def test_position_ok():
    for p in cs.STANCE_POSITIONS:
        assert cs.position_ok(p) is True
    assert cs.position_ok("maybe") is False
