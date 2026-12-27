"""EXP REQ 08 Leg 2 human-verification packet (batch-12 #4)."""

from __future__ import annotations

from exp_req_08.leg2_packet import build


def test_packet_has_10_blinded_candidates():
    packet = build()
    assert packet["n_candidates"] == 10
    for item in packet["items"]:
        assert len(item["passages"]) == 2
        assert item["verdict"] == "" and item["rationale"] == ""  # human fills
        # Blinded: passages in passage-id order, not POS-then-NEG.
        ids = [p["passage_id"] for p in item["passages"]]
        assert ids == sorted(ids)
        # At least one POS marker and one NEG marker across the pair.
        assert any(p["pos_markers"] for p in item["passages"])
        assert any(p["neg_markers"] for p in item["passages"])
