import json

import pytest

from exp_req_08.claim_routed_fire import (
    claims_from_passages, gate_ok, run_claim_routed,
)

PASSAGES = [
    {"id": "p-0001", "title": "Study", "abstract": "The treatment improves outcomes.",
     "stratum": "answerable", "source_id": "s1"},
    {"id": "p-0002", "title": "Study", "abstract": "The treatment fails to help patients.",
     "stratum": "answerable", "source_id": "s2"},
    {"id": "p-0003", "title": "Study", "abstract": "The treatment improves outcomes and fails to help patients.",
     "stratum": "answerable", "source_id": "s3"},
]


def test_claims_from_passages_keeps_only_single_polarity():
    claims = claims_from_passages(PASSAGES)
    assert [c.fingerprint for c in claims] == ["p-0001", "p-0002"]
    assert claims[0].polarity == "supports" and claims[1].polarity == "refutes"


def test_fixture_fire_runs_deterministically():
    report = run_claim_routed(live=False)
    assert report["live"] is False and report["n_claims"] >= 2
    assert isinstance(report["verification_calls"], int)


def test_live_blocked_without_gate(tmp_path):
    with pytest.raises(SystemExit, match="replication result"):
        run_claim_routed(live=True, replication_result=str(tmp_path / "missing.json"))


def test_live_blocked_on_gate_false(tmp_path):
    bad = tmp_path / "rep.json"
    bad.write_text(json.dumps({"gate_pass": False}))
    with pytest.raises(SystemExit, match="replication result"):
        run_claim_routed(live=True, replication_result=str(bad))


def test_gate_ok_requires_true(tmp_path):
    good = tmp_path / "rep.json"
    good.write_text(json.dumps({"gate_pass": True}))
    assert gate_ok(good) is True
    assert gate_ok(tmp_path / "missing.json") is False
