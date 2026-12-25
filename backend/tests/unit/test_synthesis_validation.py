"""T6.4 — §18.2 structured-synthesis validation unit tests (pure, no DB).

Covers: reference integrity (missing / cross-room / wrong-run), stale-version
rejection, T-SYN-1 (contested cannot be supported), material-objection
representation, ungrounded supported finding, and the §18.1 structural bounds.
The validator is verdict-only — it never mutates the synthesis, so these tests
assert on the reason tuple, not on the input.
"""

from __future__ import annotations

from agora.core.actions import SynthesisFinding, SynthesisRef
from agora.core.synthesis import ClaimFact, validate_synthesis

ROOM = "r-0001"
RUN = "run-0001"


def _claim(
    claim_id: str = "c-1",
    *,
    room_id: str = ROOM,
    run_id: str | None = RUN,
    current_version: str = "v1",
    status: str = "supported",
    objections: tuple[str, ...] = (),
) -> ClaimFact:
    return ClaimFact(
        claim_id=claim_id,
        room_id=room_id,
        run_id=run_id,
        current_version=current_version,
        status=status,
        material_objection_ids=frozenset(objections),
    )


def _claims(*facts: ClaimFact) -> dict[str, ClaimFact]:
    """Map claim_id -> ClaimFact (default: one supported c-1)."""
    if not facts:
        facts = (_claim("c-1"),)
    return {f.claim_id: f for f in facts}


def _ref(**kw) -> SynthesisRef:
    base: dict = {"question": "Is the double-wall design safe under the accepted frame?"}
    base.update(kw)
    return SynthesisRef(**base)


def _finding(
    claim_id: str = "c-1", version: str | None = "v1", objections: tuple[str, ...] = ()
) -> SynthesisFinding:
    refs: list[dict[str, str]] = [{"claim_id": claim_id}]
    if version is not None:
        refs[0]["claim_version"] = version
    return SynthesisFinding(
        statement="The double-wall design reduces failure risk under test.",
        claim_refs=refs,
        objection_ids=list(objections),
    )


# --- INT-EV-06: ADR-0093 appraisal gate ------------------------------------


def test_appraised_unsupported_blocks_supported_finding() -> None:
    v = validate_synthesis(
        _ref(supported_findings=[_finding()]),
        room_id=ROOM,
        run_id=RUN,
        claims=_claims(),
        appraisal_verdicts={"c-1": "unsupported"},
    )
    assert not v.ok
    assert "appraised_unsupported" in v.reasons


def test_appraised_qualified_passes() -> None:
    v = validate_synthesis(
        _ref(supported_findings=[_finding()]),
        room_id=ROOM,
        run_id=RUN,
        claims=_claims(),
        appraisal_verdicts={"c-1": "qualified"},
    )
    assert v.ok, v.reasons


def test_no_appraisal_verdicts_preserves_prior_behavior() -> None:
    v = validate_synthesis(_ref(supported_findings=[_finding()]), room_id=ROOM, run_id=RUN, claims=_claims())
    assert v.ok, v.reasons


# --- happy path ---------------------------------------------------------------


def test_valid_supported_finding_passes() -> None:
    v = validate_synthesis(_ref(supported_findings=[_finding()]), room_id=ROOM, run_id=RUN, claims=_claims())
    assert v.ok, v.reasons
    assert v.reasons == ()


def test_versionless_ref_resolves_to_current_and_passes() -> None:
    v = validate_synthesis(
        _ref(supported_findings=[_finding(version=None)]), room_id=ROOM, run_id=RUN, claims=_claims()
    )
    assert v.ok, v.reasons


def test_contested_finding_with_contested_claim_passes() -> None:
    # A contested-or-unresolved finding may reference a contested claim —
    # reference integrity only, T-SYN-1 does not apply to that section.
    claims = _claims(_claim("c-1", status="contested"))
    v = validate_synthesis(
        _ref(contested_or_unresolved=[_finding()]), room_id=ROOM, run_id=RUN, claims=claims
    )
    assert v.ok, v.reasons


# --- T-SYN-1: contested cannot be supported -----------------------------------


def test_contested_claim_cannot_back_supported_finding() -> None:
    claims = _claims(_claim("c-1", status="contested"))
    v = validate_synthesis(_ref(supported_findings=[_finding()]), room_id=ROOM, run_id=RUN, claims=claims)
    assert not v.ok
    assert "contested_in_supported" in v.reasons


def test_proposed_claim_cannot_back_supported_finding() -> None:
    claims = _claims(_claim("c-1", status="proposed"))
    v = validate_synthesis(_ref(supported_findings=[_finding()]), room_id=ROOM, run_id=RUN, claims=claims)
    assert not v.ok
    assert "contested_in_supported" in v.reasons


def test_mixed_refs_one_supported_enough() -> None:
    # One contested + one supported claim: T-SYN-1 is satisfied by the
    # supported ref (a supported finding needs at least one supported basis).
    claims = _claims(_claim("c-1", status="contested"), _claim("c-2", status="supported"))
    f = SynthesisFinding(
        statement="The double-wall design reduces failure risk under test.",
        claim_refs=[{"claim_id": "c-1"}, {"claim_id": "c-2"}],
    )
    v = validate_synthesis(_ref(supported_findings=[f]), room_id=ROOM, run_id=RUN, claims=claims)
    assert v.ok, v.reasons


# --- reference integrity ------------------------------------------------------


def test_missing_claim_ref_rejected() -> None:
    v = validate_synthesis(
        _ref(supported_findings=[_finding(claim_id="c-999")]), room_id=ROOM, run_id=RUN, claims=_claims()
    )
    assert not v.ok
    assert "reference_not_found" in v.reasons


def test_cross_room_claim_rejected() -> None:
    claims = _claims(_claim("c-1", room_id="r-OTHER"))
    v = validate_synthesis(_ref(supported_findings=[_finding()]), room_id=ROOM, run_id=RUN, claims=claims)
    assert not v.ok
    assert "reference_out_of_run" in v.reasons


def test_wrong_run_claim_rejected() -> None:
    claims = _claims(_claim("c-1", run_id="run-OTHER"))
    v = validate_synthesis(_ref(supported_findings=[_finding()]), room_id=ROOM, run_id=RUN, claims=claims)
    assert not v.ok
    assert "reference_out_of_run" in v.reasons


def test_stale_version_rejected() -> None:
    claims = _claims(_claim("c-1", current_version="v2"))
    v = validate_synthesis(
        _ref(supported_findings=[_finding(version="v1")]), room_id=ROOM, run_id=RUN, claims=claims
    )
    assert not v.ok
    assert "stale_claim_version" in v.reasons


def test_correct_current_version_passes() -> None:
    claims = _claims(_claim("c-1", current_version="v2"))
    v = validate_synthesis(
        _ref(supported_findings=[_finding(version="v2")]), room_id=ROOM, run_id=RUN, claims=claims
    )
    assert v.ok, v.reasons


def test_unresolvable_ref_malformed_rejected() -> None:
    f = SynthesisFinding(
        statement="The double-wall design reduces failure risk under test.",
        claim_refs=[{"no_id": "x"}],  # no claim_id -> unresolvable
    )
    v = validate_synthesis(_ref(supported_findings=[f]), room_id=ROOM, run_id=RUN, claims=_claims())
    assert not v.ok
    assert "unresolvable_claim_ref" in v.reasons


def test_ungrounded_supported_finding_rejected() -> None:
    # A supported finding with NO claim refs is a false "supported" claim.
    f = SynthesisFinding(
        statement="The double-wall design reduces failure risk under test.",
        claim_refs=[],
    )
    v = validate_synthesis(_ref(supported_findings=[f]), room_id=ROOM, run_id=RUN, claims=_claims())
    assert not v.ok
    assert "unsupported_finding" in v.reasons


# --- material objection representation ----------------------------------------


def test_supported_finding_must_represent_material_objection() -> None:
    obj = "o-" + "x" * 34
    claims = _claims(_claim("c-1", status="supported", objections=(obj,)))
    ref = _ref(supported_findings=[_finding()])
    v = validate_synthesis(ref, room_id=ROOM, run_id=RUN, claims=claims)
    assert not v.ok
    assert "unrepresented_objection" in v.reasons


def test_supported_finding_represents_objection_passes() -> None:
    obj = "o-" + "x" * 34
    claims = _claims(_claim("c-1", status="supported", objections=(obj,)))
    ref = _ref(supported_findings=[_finding(objections=(obj,))])
    v = validate_synthesis(ref, room_id=ROOM, run_id=RUN, claims=claims)
    assert v.ok, v.reasons


def test_contested_finding_need_not_list_objection_ids() -> None:
    # The contested section does not require the finding to enumerate the
    # objection (the section itself represents the disagreement) — only the
    # supported section does.
    obj = "o-" + "x" * 34
    claims = _claims(_claim("c-1", status="contested", objections=(obj,)))
    ref = _ref(contested_or_unresolved=[_finding()])
    v = validate_synthesis(ref, room_id=ROOM, run_id=RUN, claims=claims)
    assert v.ok, v.reasons


# --- bounds (§18.1 unbounded-output guard) ------------------------------------


def test_too_many_findings_rejected() -> None:
    # 31 total findings (30 supported + 1 contested) exceeds the 30 bound.
    # SynthesisRef enforces max_length at CONSTRUCTION, so an over-bounds ref
    # can only reach the validator via a bypassed model — build one with
    # model_construct to exercise the §18.1 defense-in-depth re-check.
    findings = [
        SynthesisFinding(
            statement=f"Finding {i}: the design reduces risk under condition {i}.",
            claim_refs=[{"claim_id": "c-1"}],
        )
        for i in range(31)
    ]
    ref = SynthesisRef.model_construct(
        question="Is the double-wall design safe under the accepted frame?",
        supported_findings=findings[:30],
        contested_or_unresolved=findings[30:31],
        open_questions=[],
        evidence_gaps=[],
        method_notes=[],
    )
    v = validate_synthesis(ref, room_id=ROOM, run_id=RUN, claims=_claims())
    assert not v.ok
    assert "too_many_findings" in v.reasons


def test_too_many_open_questions_rejected() -> None:
    # 21 open questions exceeds the 20 bound (built via model_construct since
    # SynthesisRef enforces the bound at construction).
    ref = SynthesisRef.model_construct(
        question="Is the double-wall design safe under the accepted frame?",
        supported_findings=[],
        contested_or_unresolved=[],
        open_questions=[f"open question {i}?" for i in range(21)],
        evidence_gaps=[],
        method_notes=[],
    )
    v = validate_synthesis(ref, room_id=ROOM, run_id=RUN, claims=_claims())
    assert not v.ok
    assert "too_many_open_questions" in v.reasons


def test_verdict_is_verdict_only_not_mutating() -> None:
    ref = _ref(supported_findings=[_finding(claim_id="c-999")])
    before = [f.claim_refs for f in ref.supported_findings]
    v = validate_synthesis(ref, room_id=ROOM, run_id=RUN, claims=_claims())
    assert not v.ok
    # Verdict-only: the input SynthesisRef is untouched.
    assert [f.claim_refs for f in ref.supported_findings] == before
    detail = v.detail()
    assert detail is not None
    assert "reasons" in detail


# --- T8.5: repair feedback for a rejected synthesis ---------------------------


def test_repair_text_empty_is_none() -> None:
    from agora.core.synthesis import synthesis_repair_text

    assert synthesis_repair_text([]) is None


def test_repair_text_carries_each_code_with_fix() -> None:
    from agora.core.synthesis import SYNTHESIS_REPAIR_GUIDANCE, synthesis_repair_text

    reasons = ["contested_in_supported", "unresolvable_claim_ref"]
    text = synthesis_repair_text(reasons)
    assert text is not None
    assert "REJECTED" in text
    for code in reasons:
        assert code in text
        meaning, fix = SYNTHESIS_REPAIR_GUIDANCE[code]
        assert meaning in text
        assert fix in text


def test_repair_text_dedupes_preserves_order() -> None:
    from agora.core.synthesis import synthesis_repair_text

    text = synthesis_repair_text(["contested_in_supported", "contested_in_supported"])
    assert text is not None
    assert text.count("contested_in_supported") == 1


def test_repair_text_unknown_code_degrades_not_fails() -> None:
    from agora.core.synthesis import synthesis_repair_text

    text = synthesis_repair_text(["some_future_code"])
    assert text is not None
    assert "some_future_code" in text


def test_all_reason_codes_have_guidance() -> None:
    """Every code validate_synthesis can emit must have repair guidance (no
    silent degradation for a known code)."""
    from agora.core.synthesis import SYNTHESIS_REPAIR_GUIDANCE

    expected = {
        "too_many_findings",
        "too_many_open_questions",
        "too_many_evidence_gaps",
        "too_many_method_notes",
        "unresolvable_claim_ref",
        "reference_not_found",
        "reference_out_of_run",
        "stale_claim_version",
        "unsupported_finding",
        "contested_in_supported",
        "unrepresented_objection",
    }
    assert set(SYNTHESIS_REPAIR_GUIDANCE) == expected
