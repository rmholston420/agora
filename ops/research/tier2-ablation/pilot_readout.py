"""a-1 pilot readout — computes R1-R5 of the FROZEN decision matrix and
emits the mechanical part of the PROMOTE/ABORT verdict.

The frozen matrix lives in docs/research/tier2-existence-pilot-decision-matrix.md
(do NOT re-derive criteria here; this tool only measures). R5 is a HUMAN step —
this tool flags the cells the operator must eyeball (all-arms-wrong tasks),
it never auto-decides a rubric flaw.

Usage:
  python3 ops/research/tier2-ablation/pilot_readout.py [--input results-pilot.jsonl]
  python3 ops/research/tier2-ablation/pilot_readout.py --json
"""
import argparse
import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tier2_abc as rn
import score_tier2_ablation as sc

MANIFEST = HERE.parent / "tier2-existence-manifest.json"
MAX_TOKENS = rn.MAX_TOKENS


def expected_records(task_ids, k, seeds):
    """(task,seed) -> expected record count: A=1, B=k+1 (k draws + aggregate),
    C=k+1 (k draws + critique). Seed keys are STR to match records."""
    exp = {}
    for tid in task_ids:
        for seed in range(seeds):
            exp[("A", tid, str(seed))] = 1
            exp[("B", tid, str(seed))] = k + 1
            exp[("C", tid, str(seed))] = k + 1
    return exp


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", default=str(HERE / "results-pilot.jsonl"))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--k", type=int, default=5, help="pilot k (for completeness check)")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--tasks", nargs="*", default=None,
                    help="scope to these task ids (default: all manifest tasks)")
    args = ap.parse_args()

    key = json.loads(sc.KEY.read_text())
    rubrics = key["tasks"]
    manifest = json.loads(MANIFEST.read_text())
    if args.tasks:
        task_ids = [t for t in args.tasks if t in set(rubrics)]
    else:
        task_ids = [t["id"] for t in manifest["tasks"] if t["id"] in set(rubrics)]

    with open(args.input) as f:
        raw = [json.loads(l) for l in f if l.strip()]
    # dedup on the resumption key (arm,task,seed,gen); first occurrence wins
    # (a retried/double-written completion must not double-count)
    seen, recs = set(), []
    for r in raw:
        k = (r["arm"], r["task_id"], str(r["seed"]), str(r.get("gen")))
        if k in seen:
            continue
        seen.add(k)
        recs.append(r)
    grp = {}
    for r in recs:
        grp.setdefault((r["arm"], r["task_id"], str(r["seed"])), []).append(r)

    exp = expected_records(task_ids, args.k, args.seeds)
    missing = {f"{a}/{t}/s{s}": n for (a, t, s), n in exp.items()
               if len(grp.get((a, t, s), [])) < n}
    complete = not missing
    n_llm = [r for r in recs if r.get("gen") not in ("__aggregate__", None)
             or r["arm"] == "A" or r.get("gen") == "__critique__"]
    # LLM completions = every record except B aggregates (completion_tokens=0 stub)
    n_llm = [r for r in recs if r["gen"] != "__aggregate__"]

    # ---- R1 effective tok/s (LLM completions only; aggregates excluded) ----
    toks = [r["completion"].get("completion_tokens", 0) for r in n_llm]
    walls = [r["completion"].get("wall_s", 0) for r in n_llm]
    eff = sum(toks) / sum(walls) if sum(walls) else 0.0
    per_call = [round(t / w, 1) for t, w in zip(toks, walls) if w > 0]

    # ---- R2 directional correctness (the scorer, on the pilot file) ----
    per_arm, per_cell = {}, {}
    for arm in ("A", "B", "C"):
        correct = total = 0
        for tid in task_ids:
            for seed in range(args.seeds):
                cell = grp.get((arm, tid, str(seed)))
                if not cell:
                    continue
                ans = sc.final_answer_for(cell, arm)
                verdict = sc.score_answer(ans, rubrics[tid])
                correct += int(verdict["correct"])
                total += 1
                per_cell[f"{arm}/{tid}/s{seed}"] = {
                    "correct": verdict["correct"], "verdict": verdict["verdict"],
                    "answer": (ans or "")[:120]}
        per_arm[arm] = {"correct": correct, "total": total,
                        "rate": round(correct / total, 3) if total else None}

    # ---- R3 DECISION-line extraction rate (LLM completions) ----
    no_dec = [f"{r['arm']}/{r['task_id']}/s{r['seed']}/{r.get('gen')}"
              for r in n_llm if not re.search(r"(?im)^\s*DECISION:", r.get("full", ""))]
    r3_rate = 1 - len(no_dec) / len(n_llm) if n_llm else 1.0

    # ---- R4 server-health signals in the data ----
    at_cap = [f"{r['arm']}/{r['task_id']}/s{r['seed']}/{r.get('gen')}"
              for r in n_llm if r["completion"].get("completion_tokens", 0) >= MAX_TOKENS]
    empty = [f"{r['arm']}/{r['task_id']}/s{r['seed']}/{r.get('gen')}"
             for r in n_llm if not (r.get("full") or "").strip()]
    length_finish = sum(1 for r in n_llm
                        if r["completion"].get("finish") == "length")

    # ---- R5 rubric-sanity flags (HUMAN step — all-arms-wrong cells) ----
    # per task: all three arms wrong on the same (task,seed)
    r5_flags = [f"{tid}/s{seed}" for tid in task_ids for seed in range(args.seeds)
                if all(per_cell.get(f"{a}/{tid}/s{seed}", {}).get("correct") is False
                       for a in ("A", "B", "C"))]

    # ---- frozen matrix verdict ----
    reasons_abort, reasons_hold = [], []
    if eff < 10:
        reasons_abort.append(f"A1: R1={eff:.1f} tok/s < 10 (full run > ~7d)")
    elif eff >= 20:
        pass  # P1 satisfied (no hold reason)
    else:
        reasons_hold.append(f"P1: R1={eff:.1f} tok/s in 10-20 band — operator call")
    if r3_rate < 0.90:
        reasons_abort.append(f"A2: R3={r3_rate:.0%} < 90% DECISION extraction {no_dec[:5]}")
    if at_cap or empty or length_finish:
        reasons_hold.append(f"P3/A4-watch: at_cap={len(at_cap)} empty={len(empty)} "
                            f"finish=length x{length_finish} — review :8090 health + log")
    if r5_flags:
        reasons_hold.append(f"R5: all-arms-wrong cells {r5_flags} — operator eyeball "
                            f"(rubric-flaw check is a HUMAN step)")
    if missing:
        reasons_hold.append(f"INCOMPLETE: {len(missing)} (arm,task,seed) short of expected "
                            f"(pilot still running?): {dict(list(missing.items())[:5])}")

    if reasons_abort:
        verdict = "ABORT"
    elif reasons_hold:
        verdict = "HOLD (operator input needed)"
    else:
        verdict = "PROMOTE (all PROMOTE conditions met; re-check D preconditions at D fire)"

    out = {
        "complete": complete,
        "verdict": verdict,
        "abort_reasons": reasons_abort,
        "hold_reasons": reasons_hold,
        "R1_tok_s": {"effective": round(eff, 2), "per_call_med": statistics.median(per_call) if per_call else None,
                     "n": len(n_llm), "total_completion_tokens": sum(toks)},
        "R2_directional_correctness": per_arm,
        "R3_extraction": {"rate": round(r3_rate, 3), "missing": no_dec},
        "R4_server": {"at_cap": at_cap, "empty": empty, "finish_length": length_finish},
        "R5_human_flags": r5_flags,
        "cells": per_cell,
    }
    if args.json:
        print(json.dumps(out, indent=2))
        return 0
    print(f"pilot readout  ({'COMPLETE' if complete else 'IN-FLIGHT'}; "
          f"{sum(len(v) for v in grp.values())} records)")
    print(f"R1 effective tok/s: {eff:.2f}  (median/call {out['R1_tok_s']['per_call_med']}, "
          f"n={len(n_llm)}, {sum(toks):,} completion tok)")
    print("R2 directional: " + "  ".join(
        f"{a}={per_arm[a]['rate'] if per_arm[a]['rate'] is not None else '-'}"
        f"({per_arm[a]['correct']}/{per_arm[a]['total']})" for a in ("A", "B", "C")))
    print(f"R3 DECISION extraction: {r3_rate:.0%}  {('missing: ' + str(no_dec[:6])) if no_dec else ''}")
    print(f"R4: at_cap={len(at_cap)} empty={len(empty)} finish_length={length_finish}")
    print(f"R5 all-arms-wrong cells (operator eyeball): {r5_flags or 'none'}")
    if missing:
        print(f"INCOMPLETE: {len(missing)} cells short — e.g. {list(missing.items())[:5]}")
    print(f"\nVERDICT (frozen matrix): {verdict}")
    for r in reasons_abort:
        print(f"  ABORT: {r}")
    for r in reasons_hold:
        print(f"  HOLD:  {r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
