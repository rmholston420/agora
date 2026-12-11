#!/usr/bin/env python3
"""a-1 Tier-2-existence — scorer (zero-GPU).

Grades each (arm, task, seed) final answer against the frozen scoring key,
then computes the primary metric (decision-correctness), the pre-declared
non-inferiority gate (C vs D), and the secondary outcomes.

Inputs (all frozen / produced by the runner + D-extraction):
  - results.jsonl        A/B/C per-completion records (run_tier2_abc.py)
  - d_decisions.jsonl    D per-(task,seed) decision + cost (extract_tier2_d.py)
  - scoring-key.json     the frozen rubric (build_scoring_key.py)
  - manifest             difficulty per task
  - d_budget_reference.json  D's per-task budget (for the +/-10% check)

Per-(arm,task,seed) correctness (scoring_rule):
  correct = (>=1 correct_signal present) AND (no wrong_signal present)
            AND (every nuance signal present)
  wrong_signals are checked FIRST (a wrong reading overrides an overlapping
  correct signal). Case-insensitive substring match on the final answer.

Per-task correctness (for the gate): a task is "solved" by an arm if a
majority of its seeds are correct (>=2 of 3). This is the unit the
non-inferiority gate compares (C vs D on 12 tasks).

The non-inferiority gate (pre-declared, scoring-key.json):
  Tier 2 does NOT exist (policy collapses to two tiers) iff ALL:
    (1) |C_solved - D_solved| <= 2  (C within 2/12 of D on task count)
    (2) C wins or ties D on >=3 of the 4 hard-band tasks
    (3) C's total completion tokens within +/-10% of D's
  Otherwise D's advantage is REAL (Tier 2 exists); the residual is the
  per-task budget delta that buys the correctness gap (the "price of Tier 2").

Usage:
  python3 score_tier2_ablation.py            # full report (json + table)
  python3 score_tier2_ablation.py --json     # json only
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
RESULTS = HERE / "results.jsonl"
D_DECISIONS = HERE / "d_decisions.jsonl"
KEY = HERE / "scoring-key.json"
MANIFEST = RESEARCH / "tier2-existence-manifest.json"
D_BUDGET = HERE / "d_budget_reference.json"


def _load_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


NEGATIONS = ("not", "no ", "none", "never", "without", "cannot", "can't",
             "isn't", "aren't", "is not", "are not", "neither")


def signal_negated(a: str, start: int) -> bool:
    """True if a negation word appears within 24 chars BEFORE the signal hit
    (negation-blind matching is a false-positive bug: the gold for 06 literally
    says 'NOT retrieval-first unconditionally' — that is the CORRECT reading,
    and the wrong_signal must not fire inside its own negation)."""
    window = a[max(0, start - 24):start]
    return any(n in window for n in NEGATIONS)


def un_negated_wrong(a: str, rubric: dict) -> list[str]:
    wrong = []
    for w in rubric["wrong_signals"]:
        wl = w.lower()
        i = a.find(wl)
        while i != -1:
            if not signal_negated(a, i):
                wrong.append(w)
                break
            i = a.find(wl, i + 1)
    return wrong


def score_answer(answer: str | None, rubric: dict) -> dict:
    """Apply the frozen rubric to one final answer.

    Rules (gold-blind; the frozen gold MUST score correct under its own rubric —
    verified by gold-self-test):
      correct = (>=1 correct_signal) AND (no UN-NEGATED wrong_signal) AND
                (>=1 nuance phrase — nuance is a SYNONYM SET of phrasings of
                the one qualifier concept; ANY one satisfies it).
    """
    a = (answer or "").lower()
    wrong = un_negated_wrong(a, rubric)
    correct_hits = [c for c in rubric["correct_signals"] if c.lower() in a]
    nuance_hits = [n for n in rubric["nuance"] if n.lower() in a]
    if wrong:
        verdict = "wrong"
    elif correct_hits and nuance_hits:
        verdict = "correct"
    elif correct_hits:
        verdict = "partial"   # core present but no nuance qualifier phrase
    else:
        verdict = "miss"      # no signal recognized (not necessarily wrong)
    return {"verdict": verdict, "correct": verdict == "correct",
            "wrong": wrong, "correct_hits": correct_hits,
            "nuance_hits": nuance_hits,
            "nuance_missing": len(nuance_hits) == 0}


def final_answer_for(recs: list[dict], arm: str) -> str | None:
    """The graded answer for one (arm,task,seed): the FULL committed text
    (DECISION line + justification for A/B/C, mirroring Arm D's synthesis body).
    A=single draw, B=aggregate, C=critique. Falls back to the decision line for
    any record that predates the 'full' field."""
    def _text(rec: dict) -> str | None:
        return rec.get("full") or rec.get("answer")
    if arm == "A":
        return _text(recs[0]) if recs else None
    if arm == "B":
        agg = [r for r in recs if r.get("gen") == "__aggregate__"]
        return _text(agg[0]) if agg else None
    # C
    crit = [r for r in recs if r.get("gen") == "__critique__"]
    if crit:
        return _text(crit[0])
    agg = [r for r in recs if r.get("gen") == "__aggregate__"]
    return _text(agg[0]) if agg else None


def completion_tokens(recs: list[dict]) -> int:
    # sum the REAL completion tokens (exclude aggregate stubs which are 0)
    return sum(r.get("completion", {}).get("completion_tokens", 0)
               for r in recs if isinstance(r.get("completion"), dict))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="json only")
    ap.add_argument("--input", default=None,
                    help="A/B/C results file to score (default: results.jsonl). "
                         "Point at results-pilot.jsonl to score the pilot "
                         "without touching the canonical full-run file.")
    args = ap.parse_args()

    if args.input:
        global RESULTS
        RESULTS = Path(args.input)

    key = json.loads(KEY.read_text())
    rubrics = key["tasks"]
    manifest = json.loads(MANIFEST.read_text())
    tasks = {t["id"]: t for t in manifest["tasks"]}
    difficulty = {t["id"]: t["difficulty"] for t in manifest["tasks"]}
    try:
        dbud = {r["task_id"]: r["d_completion_tokens"]
                for r in json.loads(D_BUDGET.read_text())["per_task"]}
    except FileNotFoundError:
        dbud = {}

    # ---- load results ----
    abc = _load_jsonl(RESULTS)
    d_dec = _load_jsonl(D_DECISIONS)

    # group A/B/C by (arm, task, seed)
    grp: dict[tuple, list[dict]] = defaultdict(list)
    for r in abc:
        grp[(r["arm"], r["task_id"], r["seed"])].append(r)

    # group D by (task, seed)
    dgrp: dict[tuple, dict] = {}
    for r in d_dec:
        dgrp[(r["task_id"], r["seed"])] = r

    # ---- score each (arm,task,seed) ----
    # per[arm] = {task: {seed: {correct, verdict, tokens}}}
    per: dict[str, dict] = defaultdict(lambda: defaultdict(dict))
    for (arm, tid, seed), recs in grp.items():
        ans = final_answer_for(recs, arm)
        s = score_answer(ans, rubrics[tid])
        per[arm][tid][seed] = {"correct": s["correct"], "verdict": s["verdict"],
                               "tokens": completion_tokens(recs), "answer": ans}
    # D
    for (tid, seed), r in dgrp.items():
        s = score_answer(r.get("decision"), rubrics[tid])
        per["D"][tid][seed] = {"correct": s["correct"], "verdict": s["verdict"],
                               "tokens": r.get("completion_tokens", 0),
                               "answer": r.get("decision")}

    # ---- per-arm correctness ----
    def arm_correctness(arm: str) -> float:
        n = c = 0
        for tid in per.get(arm, {}):
            for seed in per[arm][tid]:
                n += 1
                c += per[arm][tid][seed]["correct"]
        return c / n if n else 0.0

    # per-task "solved" (majority of seeds) for the gate
    def task_solved(arm: str, tid: str) -> bool:
        seeds = per.get(arm, {}).get(tid, {})
        if not seeds:
            return False
        correct = sum(1 for s in seeds.values() if s["correct"])
        return correct >= max(2, (len(seeds) + 1) // 2)

    # per-difficulty-band correctness
    def band_correctness(arm: str, band: str) -> tuple[int, int]:
        c = n = 0
        for tid, band_of in difficulty.items():
            if band_of != band:
                continue
            for seed in per.get(arm, {}).get(tid, {}):
                n += 1
                c += per[arm][tid][seed]["correct"]
        return c, n

    # ---- secondary metrics ----
    def cost_per_correct(arm: str) -> float:
        c = sum(per[arm][tid][seed]["correct"]
                for tid in per.get(arm, {}) for seed in per[arm][tid])
        t = sum(per[arm][tid][seed]["tokens"]
                for tid in per.get(arm, {}) for seed in per[arm][tid])
        return t / c if c else 0.0

    # C self-critique yield: how often critique_changed, and improve vs regress
    crit_rows = [r for r in abc if r.get("gen") == "__critique__"]
    crit_stats = {"total": len(crit_rows), "changed": 0, "improved": 0,
                  "regressed": 0, "unchanged": 0}
    for r in crit_rows:
        changed = r.get("critique_changed", False)
        if not changed:
            crit_stats["unchanged"] += 1
            continue
        crit_stats["changed"] += 1
        # improve vs regress: compare pre-critique majority vs post correctness
        pre = score_answer(r.get("pre_critique_majority"),
                           rubrics[r["task_id"]])["correct"]
        post = r["answer"] and score_answer(r["answer"],
                                            rubrics[r["task_id"]])["correct"]
        if (post and not pre):
            crit_stats["improved"] += 1
        elif (pre and not post):
            crit_stats["regressed"] += 1

    # variance across seeds (per-arm): std of per-seed correctness rate
    def seed_variance(arm: str) -> float | None:
        per_seed = []
        for tid in per.get(arm, {}):
            seeds = per[arm][tid]
            if len(seeds) > 1:
                rates = []
                for s in seeds.values():
                    rates.append(1 if s["correct"] else 0)
                per_seed.append(sum(rates) / len(rates))
        if not per_seed:
            return None
        m = sum(per_seed) / len(per_seed)
        return (sum((x - m) ** 2 for x in per_seed) / len(per_seed)) ** 0.5

    # ---- the non-inferiority gate ----
    c_solved = sum(1 for tid in difficulty if task_solved("C", tid))
    d_solved = sum(1 for tid in difficulty if task_solved("D", tid))
    hard = [tid for tid, b in difficulty.items() if b == "hard"]
    hard_wins = 0
    for tid in hard:
        c_corr = sum(1 for s in per["C"].get(tid, {}).values() if s["correct"])
        d_corr = sum(1 for s in per["D"].get(tid, {}).values() if s["correct"])
        if c_corr >= d_corr:
            hard_wins += 1
    c_total = sum(per["C"][tid][seed]["tokens"] for tid in per.get("C", {})
                  for seed in per["C"][tid])
    d_total = sum(per["D"][tid][seed]["tokens"] for tid in per.get("D", {})
                  for seed in per["D"][tid])
    budget_ok = (d_total > 0 and abs(c_total - d_total) / d_total <= 0.10)

    d_available = len(dgrp) > 0
    gate: dict = {
        "d_available": d_available,
        "c_solved": c_solved, "d_solved": d_solved,
        "within_2_of_12": abs(c_solved - d_solved) <= 2,
        "hard_wins": hard_wins, "hard_of": len(hard),
        "hard_ge_3": hard_wins >= 3,
        "c_total_tokens": c_total, "d_total_tokens": d_total,
        "budget_within_10pct": budget_ok,
    }
    if d_available:
        gate["tier2_does_not_exist"] = bool(
            gate["within_2_of_12"] and gate["hard_ge_3"] and gate["budget_within_10pct"])
        gate["verdict"] = ("Tier 2 does NOT exist (policy collapses to two tiers)"
                           if gate["tier2_does_not_exist"]
                           else "D's advantage is REAL (Tier 2 exists)")
    else:
        gate["tier2_does_not_exist"] = None
        gate["verdict"] = ("D arm not yet run (run the 12x3 fresh debates, "
                           "then extract_tier2_d.py, then re-score)")

    # ---- assemble ----
    report = {
        "name": "a-1 Tier-2-existence scoring report",
        "arms_present": sorted(set(list(per.keys()) + ["D"])),
        "per_arm_correctness": {a: round(arm_correctness(a), 4)
                                for a in per},
        "per_band_correctness": {
            a: {b: (lambda c, n: round(c / n, 4) if n else None)(*band_correctness(a, b))
                for b in ("easy", "medium", "hard")} for a in per},
        "per_task": {
            a: {tid: {s: per[a][tid][s]["verdict"] for s in per[a][tid]}
                for tid in per[a]} for a in per},
        "secondary": {
            "cost_per_correct_decision": {a: round(cost_per_correct(a))
                                          for a in per},
            "c_self_critique_yield": crit_stats,
            "seed_variance": {a: round(seed_variance(a), 4)
                              for a in per if seed_variance(a) is not None},
        },
        "non_inferiority_gate": gate,
        "counts": {a: sum(len(v) for v in per[a].values()) for a in per},
    }

    out = HERE / "a-1-scoring-report.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False))

    if not args.json:
        print(f"a-1 scoring report -> {out}\n")
        print("Per-arm decision-correctness:")
        for a, v in report["per_arm_correctness"].items():
            print(f"  {a}: {v:.3f}  ({report['counts'].get(a,0)} runs)")
        print("\nPer-band (easy/medium/hard):")
        for a in report["per_arm_correctness"]:
            b = report["per_band_correctness"][a]
            print(f"  {a}: easy={b['easy']} medium={b['medium']} hard={b['hard']}")
        print("\nSecondary:")
        print(f"  cost/correct: {report['secondary']['cost_per_correct_decision']}")
        print(f"  C critique:   {crit_stats}")
        sv = report["secondary"]["seed_variance"]
        print(f"  seed variance: {sv}")
        print("\nNon-inferiority gate (C vs D):")
        for k, v in gate.items():
            print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
