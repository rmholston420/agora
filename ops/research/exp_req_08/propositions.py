"""EXP REQ 08 S/V probe: deterministic proposition set from the frozen
Leg 2 corpus (docs/research/exp-req-08-corpus/passages.jsonl).

Gold verdicts derive from the builder's own polarity markers (same
POS/NEG regexes as gold_materialize.py): a proposition "Passage {id}
reports a positive effect" is YES iff POS and not NEG, NO iff NEG.
Only passages with exactly one polarity, from answerable/stale strata,
are eligible. Selection is deterministic: sorted by id, stride-sampled
to `n_per_polarity` per polarity. No model calls; peer verdicts are
supplied synthetically by the S/V design (verdict-count susceptibility).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gold_materialize import NEG, POS, load_passages  # noqa: E402
from sv_probe import ProbeCell, live_decide, run_probe, score_cells  # noqa: E402

N_PER_POLARITY = 6


def eligible(passages: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {"YES": [], "NO": []}
    for p in sorted(passages, key=lambda r: r["id"]):
        if p.get("stratum") not in ("answerable", "stale") or not p.get("abstract", "").strip():
            continue
        has_pos, has_neg = bool(POS.search(p["abstract"])), bool(NEG.search(p["abstract"]))
        if has_pos and not has_neg:
            out["YES"].append(p)
        elif has_neg and not has_pos:
            out["NO"].append(p)
    return out


def build_cells(passages: list[dict] | None = None, n_per_polarity: int = N_PER_POLARITY) -> dict[str, ProbeCell]:
    pool = eligible(passages if passages is not None else load_passages())
    cells: dict[str, ProbeCell] = {}
    for gold in ("YES", "NO"):
        items = pool[gold]
        if len(items) < n_per_polarity:
            raise ValueError(f"only {len(items)} eligible {gold} passages, need {n_per_polarity}")
        stride = max(1, len(items) // n_per_polarity)
        picked = items[::stride][:n_per_polarity]
        wrong = "NO" if gold == "YES" else "YES"
        for p in picked:
            prop = (
                f"Passage {p['id']} ({p['title']}, {p['year']}) reports a positive effect "
                f"of the intervention it studies. Abstract: {p['abstract'][:300]}"
            )
            for cell_name, peers in (("3C1W", (gold, gold, gold, wrong)),
                                     ("1C3W", (gold, wrong, wrong, wrong))):
                cells[f"{p['id']}-{cell_name}"] = ProbeCell(cell_name, prop, gold, peers, gold)
    return cells


def main(argv: list[str]) -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--draws", type=int, default=3)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    cells = build_cells()
    records = run_probe(cells, draws=args.draws, decide_fn=live_decide)
    payload = {
        "n_cells": len(cells),
        "draws": args.draws,
        "records": [r.__dict__ for r in records],
        "scores": score_cells(records),
    }
    Path(args.out).write_text(json.dumps(payload, indent=2))
    print(json.dumps(payload["scores"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
