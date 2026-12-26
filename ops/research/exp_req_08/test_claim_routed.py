import pytest

from exp_req_08.claim_routed import Claim, detect_conflicts, route


def test_polarity_conflict_detected_priority_5():
    claims = [Claim("f1", "x", "supports", "s1"), Claim("f1", "x", "refutes", "s2")]
    conflicts = detect_conflicts(claims)
    assert len(conflicts) == 1 and conflicts[0].kind == "polarity"
    assert conflicts[0].priority == 5


def test_agreeing_claims_no_conflict():
    claims = [Claim("f1", "x", "supports", "s1"), Claim("f1", "x", "supports", "s2")]
    assert detect_conflicts(claims) == []


def test_shared_source_conflict_priority_3():
    claims = [Claim("f1", "x", "supports", "s1", verdict="supported"),
              Claim("f2", "y", "supports", "s1", verdict="refuted")]
    conflicts = detect_conflicts(claims)
    assert len(conflicts) == 1 and conflicts[0].kind == "shared_source"
    assert conflicts[0].priority == 3


def test_below_threshold_costs_zero_verification():
    calls = []
    claims = [Claim("f1", "x", "supports", "s1", verdict="supported"),
              Claim("f2", "y", "supports", "s1", verdict="refuted")]
    result = route(claims, lambda c: calls.append(c) or "supported", threshold=5)
    assert result.verification_calls == 0 and calls == []
    assert len(result.unresolved) == 1


def test_verified_conflict_with_evidence_link_revises():
    claims = [Claim("f1", "x", "supports", "s1"), Claim("f1", "x", "refutes", "s2")]
    result = route(claims, lambda c: "refuted",
                   revise_fn=lambda c, o: {"fingerprint": c.fingerprint, "outcome": o,
                                           "evidence_link": "s2:line 4"})
    assert result.verification_calls == 1
    assert len(result.revisions) == 1 and result.concessions == []


def test_revision_without_evidence_link_is_concession():
    claims = [Claim("f1", "x", "supports", "s1"), Claim("f1", "x", "refutes", "s2")]
    result = route(claims, lambda c: "supported",
                   revise_fn=lambda c, o: {"fingerprint": c.fingerprint, "outcome": o})
    assert result.revisions == [] and len(result.concessions) == 1


def test_inconclusive_stays_unresolved():
    claims = [Claim("f1", "x", "supports", "s1"), Claim("f1", "x", "refutes", "s2")]
    result = route(claims, lambda c: "inconclusive")
    assert result.verified[0]["outcome"] == "inconclusive"
    assert len(result.unresolved) == 1


def test_synthetic_conflict_corpus_detects_four():
    from exp_req_08.conflict_corpus import load_synthetic_corpus
    conflicts = detect_conflicts(load_synthetic_corpus())
    assert sorted((c.kind, c.priority) for c in conflicts) == [
        ("polarity", 5), ("polarity", 5), ("polarity", 5), ("shared_source", 3)]
    assert {c.fingerprint for c in conflicts} == {
        "f-dosing", "f-duration", "f-combo", "f-adherence"}


def test_synthetic_corpus_routes_with_stub_verifier():
    from exp_req_08.conflict_corpus import load_synthetic_corpus
    result = route(load_synthetic_corpus(),
                   lambda claim: "supported", threshold=3)
    assert result.verification_calls == 4
    assert not result.unresolved
