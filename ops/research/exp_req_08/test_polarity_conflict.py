"""Polarity-conflict corpus scaffold tests (unfired)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_08 import polarity_conflict as pc  # noqa: E402
from exp_req_08.gold_materialize import load_passages  # noqa: E402


def test_frozen_corpus_has_zero_same_paper_conflicts():
    # 437 singleton papers + 20 derivative near-dupes (same
    # polarity); the builder's 15 contradiction pairs are
    # cross-paper. Same-paper polarity conflicts: none.
    assert pc.same_paper_conflicts(load_passages()) == []


def test_derivative_dupe_is_not_a_conflict():
    dupe = [
        {"id": "a", "paper_id": "W1", "year": 2024,
         "abstract": "Debate improves accuracy on reasoning tasks."},
        {"id": "b", "paper_id": "W1", "year": 2024,
         "abstract": "Debate improves accuracy on reasoning tasks."},
    ]
    assert pc.same_paper_conflicts(dupe) == []


def test_same_paper_pos_neg_is_unverified_candidate():
    pair = [
        {"id": "a", "paper_id": "W1", "year": 2024,
         "abstract": "Voting improves decision quality."},
        {"id": "b", "paper_id": "W1", "year": 2024,
         "abstract": "Voting does not improve decision quality."},
    ]
    out = pc.same_paper_conflicts(pair)
    assert len(out) == 1
    assert out[0]["verified"] is False
    assert out[0]["polarity"] == {"pos": "a", "neg": "b"}


def test_is_verified_requires_two_independent_labelers():
    one = {"labels": [{"labeler": "human-1", "polarity": "pos"}]}
    agree = {"labels": [
        {"labeler": "human-1", "polarity": "pos"},
        {"labeler": "human-2", "polarity": "pos"},
    ]}
    disagree = {"labels": [
        {"labeler": "human-1", "polarity": "pos"},
        {"labeler": "human-2", "polarity": "neg"},
    ]}
    assert not pc.is_verified(one)
    assert pc.is_verified(agree)
    assert not pc.is_verified(disagree)
    assert pc.is_verified({**disagree, "adjudicated": True})


def test_build_writes_manifest_with_shortfall(tmp_path):
    manifest = pc.build(load_passages(), out_dir=tmp_path)
    assert manifest["n_passages_scanned"] == 477
    assert manifest["n_candidate_conflict_pairs"] == 0
    assert manifest["n_verified_conflict_papers"] == 0
    assert manifest["status"].startswith("UNVERIFIED")
    assert (tmp_path / "candidates.jsonl").read_text() == ""
    on_disk = json.loads((tmp_path / "manifest.json").read_text())
    assert on_disk == manifest
