"""EXP REQ 08 Leg 2 — blinded human polarity-labeling packets.

`polarity_conflict.build` only emits *candidate* pairs (unverified,
and the frozen corpus currently yields none). This module turns a
candidate list into the artifacts a human round consumes:

- ``packet.jsonl`` — one row per item: passage text only. Polarity
  markers and the pos/neg assignment are stripped (blinding), so a
  labeler cannot anchor on the frozen POS/NEG rules.
- ``adjudication.jsonl`` — blank template, one row per item, for
  recording two independent labelers and resolving disagreements.

No labels are produced here. Verification stays in
`polarity_conflict.is_verified`: two independent labelers agreeing,
or an adjudicated disagreement. Model-only labels never verify.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent / "label_packets"
MIN_DUAL_LABELED = 25  # scale bar: >=25 dual-labeled, adjudicated


def make_packet(candidates: list[dict], passages_by_id: dict[str, dict],
                out_dir: Path = OUT_DIR) -> dict:
    """Write blinded packets + adjudication template; return manifest."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    for idx, cand in enumerate(sorted(candidates, key=lambda c: c["paper_id"])):
        pair = []
        for pid in cand["passage_ids"]:
            p = passages_by_id[pid]
            # Blinding: text only — no id, paper, year, or polarity hint.
            pair.append({"text": p["abstract"]})
        rows.append({"item_id": f"item-{idx:03d}", "passages": pair})
    packet_path = out_dir / "packet.jsonl"
    packet_path.write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8"
    )
    adj_path = out_dir / "adjudication.jsonl"
    adj_path.write_text(
        "".join(
            json.dumps(
                {"item_id": r["item_id"], "labels": [], "adjudicated": False,
                 "final_polarity": None},
                sort_keys=True,
            )
            + "\n"
            for r in rows
        ),
        encoding="utf-8",
    )
    manifest = {
        "n_items": len(rows),
        "min_dual_labeled": MIN_DUAL_LABELED,
        "ready": len(rows) >= MIN_DUAL_LABELED,
        "status": "UNLABELED — human double-labeling required",
        "packet_sha256": hashlib.sha256(packet_path.read_bytes()).hexdigest(),
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> int:
    from exp_req_08.gold_materialize import load_passages
    from exp_req_08.polarity_conflict import same_paper_conflicts

    passages = load_passages()
    manifest = make_packet(
        same_paper_conflicts(passages), {p["id"]: p for p in passages}
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
