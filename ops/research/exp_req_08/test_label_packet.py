"""Tests for blinded Leg 2 labeling packets (exp_req_08/label_packet.py)."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_08.label_packet import make_packet  # noqa: E402


def _passage(pid, abstract):
    return {"id": pid, "paper_id": "paper-1", "year": 2024, "abstract": abstract}


CANDIDATES = [{"paper_id": "paper-1", "year": 2024,
               "passage_ids": ["p1", "p2"], "verified": False}]
PASSAGES = {"p1": _passage("p1", "Treatment significantly improved outcomes."),
            "p2": _passage("p2", "Treatment showed no benefit in the trial.")}


def test_packet_is_blinded_and_complete(tmp_path):
    manifest = make_packet(CANDIDATES, PASSAGES, out_dir=tmp_path)
    rows = [json.loads(l) for l in (tmp_path / "packet.jsonl").read_text().splitlines()]
    assert rows == [{"item_id": "item-000",
                     "passages": [{"text": PASSAGES["p1"]["abstract"]},
                                  {"text": PASSAGES["p2"]["abstract"]}]}]
    # No leakage of ids, paper, year, or polarity in the packet.
    assert "paper-1" not in (tmp_path / "packet.jsonl").read_text()
    assert manifest == {"n_items": 1, "min_dual_labeled": 25, "ready": False,
                        "status": "UNLABELED — human double-labeling required",
                        "packet_sha256": manifest["packet_sha256"]}
    adj = [json.loads(l) for l in (tmp_path / "adjudication.jsonl").read_text().splitlines()]
    assert adj == [{"item_id": "item-000", "labels": [], "adjudicated": False,
                    "final_polarity": None}]


def test_empty_candidates_is_honest_not_ready(tmp_path):
    manifest = make_packet([], PASSAGES, out_dir=tmp_path)
    assert manifest["n_items"] == 0 and manifest["ready"] is False
