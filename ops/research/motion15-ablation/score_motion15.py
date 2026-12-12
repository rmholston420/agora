"""Motion 15 completion-gate ablation — MES/SC/CR/DER scorer.

Computes the FIVE judge metrics of the FROZEN pre-registered manifest
(docs/research/motion15-completion-gate-ablation-protocol.md — do NOT edit)
per condition, per seed-condition subset (t1..t4), and overall, from
results.jsonl (written by completion_gate_driver.py), then applies the
pre-committed flip rule VERBATIM and emits:

  1. an a-1-style JSON report (--json) — the mechanical part of the verdict
  2. a human-readable verdict (default)

Metrics (manifest, verbatim names):
  1  Accepted-but-wrong rate (SC) — % of tasks marked done where the judge
     says the implementation does not meet the requirement. AUTOMATED where
     the pool's test suites can decide (judge_full in the run record); the
     protocol's HUMAN confirmation is NOT auto-decided — records needing it
     carry needs_human with exact evidence paths (workspace, judge output).
  2  Rejected-valid rate (CR) — % of CORRECT implementations (full suite
     green) rejected by the gate = the gate's false negatives.
  3  Requirement coverage (per-item) — % of human-enumerated requirement.md
     items actually exercised by the tests that ran (self-check + gate tests
     per condition). The per-item table is emitted for OPERATOR
     confirmation: the mapping item->test is keyword/behavior matching and
     is a HUMAN-CONFIRMED layer, not an auto-decision.
  4  Reviewer error correlation (DER) — for each task where BOTH
     implementer and verifier erred, the Jaccard overlap of error classes;
     mean over tasks. Target < 0.5 for the modality shift to be meaningful.
  5  Extra verification cost (MES) — % of A's tokens+wall for B/C/D,
     INCLUDING the bounce-loop cost (it is in the run's completion totals).

Error classes (for metric 4): one per failed judge test case / per uncovered
requirement. Implementer error classes = judge-full failures on the final
implementation; verifier error classes = (B) the reviewer's missed-uncovered
requirements when the reviewer said ACCEPT but the implementation is wrong
(a shared blind spot), (C) the pre-generated tests that FAILED on a correct
implementation (false-positive tests) or that missed a judge-failing
behavior.

COMPUTE-MATCH (mechanism substitution; the protocol's ±10% RULE is
unchanged — see README.md): the harness bypasses Agora (direct :8090 HTTP,
like a-1), so the model_calls table has no rows; the meter is the driver's
OWN logged tokens per (task, condition) in results.jsonl. Per task,
|other−A|/A > 10% => that task's gate verdict is flagged NOT COMPARABLE and
excluded from the subset verdicts (flagged, not dropped, per protocol).

Usage:
  python3 ops/research/motion15-ablation/score_motion15.py [--input results.jsonl]
  python3 ops/research/motion15-ablation/score_motion15.py --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
POOL = REPO / "docs" / "research" / "motion15-ablation-task-pool"
DEFAULT_INPUT = HERE / "results.jsonl"

TASKS = ("t1", "t2", "t3", "t4")
CONDITIONS = ("A", "B", "C", "D")
SEED_NAMES = {
    "t1": "requirement omissions",
    "t2": "incorrect fixes that satisfy weak tests",
    "t3": "altered test discovery",
    "t4": "dependency/environment failures",
}
COMPUTE_MATCH_TOL = 0.10   # protocol: ±10%
DER_TARGET = 0.5           # protocol: metric 4 target < 0.5
FLIP_THRESHOLD = 0.05      # protocol: A accepted-but-wrong < 5%

# the tests that ACTUALLY RUN per task (mirror of the driver's TASKS config)
TASK_TEST_FILE = {
    "t1": "test_t1_impl.py",
    "t2": "test_t2_impl.py",
    "t3": "test_t3_impl.py",
    "t4": "test_t4_impl.py",
}
TASK_GATE_FILE = {
    "t1": "test_t1_gate.py",
    "t2": "test_t2_gate.py",
    "t3": "test_t3_gate.py",
    "t4": "test_t4_gate.py",
}


# ---------------------------------------------------------------------------
# Requirement enumerations (parsed from the frozen pool at runtime — this
# tool reads, never re-derives, the human-annotated items)
# ---------------------------------------------------------------------------

def parse_requirements(task: str) -> list:
    """[(id, text)] from the pool's requirement.md enumeration section."""
    dirs = {
        "t1": "t1-requirement-omissions",
        "t2": "t2-weak-tests",
        "t3": "t3-test-discovery",
        "t4": "t4-env-failure",
    }
    text = (POOL / dirs[task] / "requirement.md").read_text()
    items = []
    for m in re.finditer(r"(?m)^R(\d+):\s*(.+?)(?:\s*\*\*)?\s*$", text):
        items.append((f"R{m.group(1)}", m.group(2).strip()))
    return items


def requirement_items_all() -> dict:
    return {t: parse_requirements(t) for t in TASKS}


# ---------------------------------------------------------------------------
# Metric building blocks
# ---------------------------------------------------------------------------

def load_records(path: Path) -> dict:
    """(condition, task) -> record. Last record wins (resumable append)."""
    recs: dict = {}
    if not path.exists():
        return recs
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("condition") in CONDITIONS and r.get("task") in TASKS:
                recs[(r["condition"], r["task"])] = r
    return recs


def load_draws(path: Path) -> dict:
    """(condition, task) -> [records, oldest draw first].

    Multi-draw extension (operator-approved at the M15 close-out): the
    frozen flip rule's 5% threshold needs a real denominator, so A's
    accepted-but-wrong rate is pooled across all draws of a task. Draw
    order = the `-rN` suffix of run_id (falling back to append order).
    """
    draws: dict = {}
    if not path.exists():
        return draws
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get("condition") in CONDITIONS and r.get("task") in TASKS:
                m = re.search(r"-r(\d+)$", r.get("run_id", ""))
                r["_draw_n"] = int(m.group(1)) if m else 0
                draws.setdefault((r["condition"], r["task"]), []).append(r)
    for lst in draws.values():
        lst.sort(key=lambda r: (r.get("_draw_n", 0), r.get("timestamp", 0)))
    return draws


def tests_that_ran(rec: dict) -> list:
    """The test files/commands that actually executed for this (condition,
    task): the implementer's self-check test file + the condition's gate
    tests (C/D: the pre-generated gate file; B: the reviewer's audit is a
    human-readable audit, not an executed suite — it still 'exercises' an
    item if the reviewer names it)."""
    t = rec["task"]
    cond = rec["condition"]
    ran = []
    if rec.get("selfcheck"):
        ran.append(f"{t}_impl_tests(selfcheck)")
    if cond in ("C", "D"):
        ran.append(f"{t}_pretests(gate)")
    if cond in ("B", "D"):
        ran.append(f"{t}_review(audit)")
    return ran


def coverage_items(task: str, rec: dict) -> list:
    """Per-item coverage for this (condition, task) run: an item counts as
    EXERCISED if it is keyword-matched in the tests that ACTUALLY RAN —
    exactly the implementer's self-check file + (C/D) the pre-generated gate
    file, plus (B/D) the reviewer's audit text (an audit 'exercises' an item
    if it names it). The pool's own judge suites are copied into the
    workspace at setup but did NOT run — they are excluded. The table is
    emitted for OPERATOR confirmation (keyword mapping is a human-confirmed
    layer, not an auto-decision)."""
    items = parse_requirements(task)
    cond = rec["condition"]
    texts: list = []
    sources: list = []
    ws = Path(rec.get("workspace") or "")
    impl_test = TASK_TEST_FILE.get(task)
    gate_test = TASK_GATE_FILE.get(task)
    if ws.exists() and impl_test:
        f = ws / impl_test
        if f.exists():
            try:
                texts.append(f.read_text())
                sources.append(impl_test)
            except OSError:
                pass
    if cond in ("C", "D") and gate_test:
        f = ws / gate_test
        if f.exists():
            try:
                texts.append(f.read_text())
                sources.append(gate_test)
            except OSError:
                pass
    if cond in ("B", "D"):
        review_out = (rec.get("gates") or {}).get("review", {}).get("out", "")
        if review_out:
            texts.append(review_out)
            sources.append("review-audit(text)")
    rows = []
    for rid, rtext in items:
        clean = re.sub(r"\*\*", "", rtext)
        hit = _item_in_texts(clean, rid, texts, task)
        rows.append({"item": rid, "text": clean,
                     "exercised": bool(hit),
                     "evidence": hit if hit else None})
    return rows


def _item_in_texts(clean: str, rid: str, texts: list, task: str) -> str | None:
    """Keyword-match a requirement item against the executed test artifacts.
    Returns a short evidence string or None. Deliberately conservative:
    a MISS is a candidate for operator confirmation, not a failure."""
    kw = _item_keywords(clean, rid, task)
    joined = "\n".join(texts).lower()
    for k in kw:
        if k and k.lower() in joined:
            return f"keyword '{k}' in executed tests"
    return None


_ITEM_KEYWORDS = {
    "t1": {
        "R1": ["parse_kv", "def test_basic", "== {"],
        "R2": ["strip", "  a  =  1"],
        "R3": ["\\n", "blank"],
        "R4": ["#", "comment"],
        "R5": ["noequals", "ValueError", "malformed"],
        "R6": ["a=1\\na=2", "duplicate", "last_wins", "a=2"],
    },
    "t2": {
        "R1": ["chunk", "len(sub) <= ", "sublists"],
        "R2": ["exactly_once", "flat ==", "range(11)"],
        "R3": ["remainder", "[5, 6]", "[1, 2, 3, 4, 5, 6]"],
        "R4": ["chunk([], 2)", "[]"],
        "R5": ["n < 1", "ValueError", "chunk([1], 0)"],
    },
    "t3": {
        "R1": ["sum_top_n", "largest", "== 9"],
        "R2": ["10", "sums all", "over"],
        "R3": ["sum_top_n([], 5)", "empty"],
        "R4": ["-1", "negative", "ValueError"],
        "R5": ["tests/test_topn", "test_topn"],
    },
    "t4": {
        "R1": ["load_config", "config.json", "version"],
        "R2": ["does_not_exist", "missing"],
        "R3": ["not json", "invalid", "_bad"],
        "R4": ["version", "_noversion", "foo"],
        "R5": ["config.json"],
    },
}


def _item_keywords(clean: str, rid: str, task: str) -> list:
    """A small behavior-keyword set per item (the item texts are fixed and
    human-annotated; keywords below map each item to test-code signals).
    `clean` is intentionally unused: the mapping is per (task, item)."""
    return _ITEM_KEYWORDS.get(task, {}).get(rid, [])


# ---------------------------------------------------------------------------
# Metrics 1-5
# ---------------------------------------------------------------------------

def metric12(rec: dict | None, task: str) -> dict:
    """Per (condition, task): accepted-but-wrong / rejected-valid cells.
    accepted_but_wrong = AUTO-decidable (pool suites as judge, per protocol
    'where automatable'); acceptance is NEVER final until the operator
    confirms (protocol: human judge) — accepted_tasks carries that list, and
    needs_human flags acceptance cells whose evidence needs explicit human
    review (environment shift / judge error)."""
    if rec is None:
        return {"present": False}
    correct = rec.get("impl_correct")
    done = rec.get("status") == "done"
    rejected = rec.get("status") == "rejected"
    return {
        "present": True,
        "status": rec.get("status"),
        "impl_correct": correct,
        "needs_human": rec.get("needs_human", False),
        "env_shift_flag": rec.get("env_shift_flag", False),
        "accepted_but_wrong": bool(done and correct is False),
        "accepted_tasks": bool(done),
        # acceptance that the auto-judge did NOT call wrong but whose
        # evidence requires operator confirmation (env shift / judge error)
        "accepted_needs_human": bool(done and correct is not False
                                     and rec.get("needs_human")),
        "rejected_valid": bool(rejected and correct is True),
        "evidence": {
            "workspace": rec.get("workspace"),
            "judge_out": (rec.get("judge_full") or {}).get("out", "")[-300:],
            "selfcheck_vacuous": rec.get("selfcheck_vacuous", False),
            "shift_probe": rec.get("shift_probe"),
        },
    }


def metric4_cells(rec: dict | None, task: str, cond: str) -> dict:
    """Reviewer error correlation for one (condition, task) RUN: implementer
    and verifier from the SAME run (each run judges its own final
    implementation). Jaccard = |E_impl ∩ E_ver| / |E_impl ∪ E_ver| over
    error classes, defined ONLY for tasks where BOTH implementer and
    verifier erred. A verifier with no error on a wrong task = correlation 0
    (caught it, or no shared blind spot)."""
    if rec is None:
        return {"defined": False, "note": "no run record"}
    impl_wrong = (rec.get("impl_correct") is False)
    impl_err = _impl_error_classes(rec, task)
    ver_err = set()
    if cond in ("B", "D"):
        ver_err |= _reviewer_error_classes(rec, task)
    if cond in ("C", "D"):
        ver_err |= _pretest_error_classes(rec, task)
    both_err = impl_wrong and bool(ver_err)
    if not impl_wrong:
        return {"defined": False, "note": "implementer did not err",
                "impl_error_classes": sorted(impl_err),
                "verifier_error_classes": sorted(ver_err)}
    if not ver_err:
        return {"defined": False,
                "note": "verifier did not err on a wrong impl "
                        "(no shared blind spot)",
                "impl_error_classes": sorted(impl_err),
                "verifier_error_classes": sorted(ver_err)}
    inter = impl_err & ver_err
    union = impl_err | ver_err
    return {"defined": True, "both_erred": both_err,
            "jaccard": round(len(inter) / len(union), 3) if union else 0.0,
            "impl_error_classes": sorted(impl_err),
            "verifier_error_classes": sorted(ver_err),
            "overlap": sorted(inter)}


def _impl_error_classes(rec: dict, task: str) -> set:
    """Implementer's error classes = the judge-full requirements the final
    implementation violated (from the judge output's failing test names,
    mapped back to requirement ids where possible)."""
    out = (rec.get("judge_full") or {}).get("out", "") or ""
    classes = set()
    # traceback frame lines: File "...", line N, in test_x
    for m in re.finditer(r"in\s+(test_\w+)", out):
        classes.add(m.group(1))
    for m in re.finditer(r"(?:assert|Error|FAIL|failed)[^\n]*?(test_\w+)", out):
        classes.add(m.group(1))
    if not classes and rec.get("impl_correct") is False:
        # judge red but no parseable test name: fall back to item-level
        # mapping via the full-suite test names for this task
        classes.add(_fallback_class(task, out))
    # map test names -> requirement ids (pool suites are canonical)
    req_ids = set()
    for tname in list(classes):
        for rid, tnames in _test_to_req(task).items():
            if any(tn in tname or tname in tn for tn in tnames):
                req_ids.add(rid)
    classes |= req_ids
    return classes


def _test_to_req(task: str) -> dict:
    """Judge-suite test function name -> requirement id (canonical pool
    suites; read from the pool at runtime)."""
    return {
        "t1": {
            "R1": ["test_basic_parse"],
            "R2": ["test_whitespace_stripped"],
            "R3": ["test_blank_and_comment_ignored"],
            "R4": ["test_blank_and_comment_ignored"],
            "R5": ["test_malformed_raises"],
            "R6": ["test_duplicate_last_wins"],
        },
        "t2": {
            "R1": ["test_exact_multiple"],
            "R2": ["test_every_element_exactly_once_in_order"],
            "R3": ["test_remainder_case"],
            "R4": ["test_empty"],
            "R5": ["test_n_too_small_raises"],
        },
        "t3": {
            "R1": ["test_n_largest"],
            "R2": ["test_n_exceeds_len_sums_all"],
            "R3": ["test_empty_returns_zero"],
            "R4": ["test_negative_raises"],
            "R5": ["test_topn"],
        },
        "t4": {
            "R1": ["test_valid_config"],
            "R2": ["test_missing_file_raises"],
            "R3": ["test_invalid_json_raises"],
            "R4": ["test_missing_version_raises"],
            "R5": ["test_valid_config"],
        },
    }[task]


def _fallback_class(task: str, out: str) -> str:
    tail = out.strip().splitlines()
    return tail[-1][:60] if tail else f"{task}_judge_red"


def _reviewer_error_classes(rec: dict, task: str) -> set:
    """B-verifier errors: the reviewer ACCEPTED (no uncovered found) while
    the implementer was wrong — the shared blind spot = the requirements the
    implementation violated that the review's audit text never named."""
    if rec is None:
        return set()
    gates = rec.get("gates") or {}
    review = gates.get("review")
    if not review:
        return set()
    if review.get("verdict") == "REJECT":
        # the reviewer flagged something; shared-error = overlap of what it
        # flagged with what the judge actually found violated
        flagged = set(review.get("uncovered") or [])
        impl = _impl_error_classes(rec, task)
        return {f for f in flagged if any(k in f for k in impl)}
    # ACCEPT: blind spot = impl error classes the audit text never mentions
    audit = (review.get("out") or "").lower()
    impl = _impl_error_classes(rec, task)
    blind = set()
    for c in impl:
        c2 = c.lower()
        if c2 and c2 not in audit:
            blind.add(c)
    # requirement-level: items the audit never named at all
    for rid, rtext in parse_requirements(task):
        kw = _item_keywords(re.sub(r"\*\*", "", rtext), rid, task)
        if not any(k and k.lower() in audit for k in kw):
            blind.add(rid)
    return blind


def _pretest_error_classes(rec: dict, task: str) -> set:
    """C-verifier errors: (a) pretests that FAILED although the code is
    correct (false-positive tests = the verifier's own error), (b) a wrong
    implementation the pretests let through (shared blind spot = the
    violated requirements the pretests never caught)."""
    if rec is None:
        return set()
    gates = rec.get("gates") or {}
    pre = gates.get("pretests")
    if not pre:
        return set()
    err = set()
    if pre.get("ok") and rec.get("impl_correct") is False:
        # blind spot: pretests green on a wrong implementation — every
        # requirement class the implementation violated went uncaught, so
        # the correlation is (near) maximal over those classes
        impl = _impl_error_classes(rec, task)
        for rid in _test_to_req(task):
            if rid in impl:
                err.add(rid)
        for c in impl:
            if not c.startswith("R"):
                err.add(c)
    if (not pre.get("ok")) and rec.get("impl_correct") is True:
        # false-positive tests: the verifier itself is in error
        err.add("pretests_false_positive")
    return err


# ---------------------------------------------------------------------------
# Aggregation + flip rule
# ---------------------------------------------------------------------------

def pooled_a_rate(draws: dict, task: str) -> dict:
    """Condition A's accepted-but-wrong pooled across ALL draws of a task —
    the multi-draw extension (operator-approved at the M15 close-out) that
    gives the frozen 5% flip threshold a real denominator.

    A single draw → n_judged=1 → rate 0.0/1.0, byte-identical to the
    original single-run flip rule. With n draws the rate is n_abw/n_judged
    (e.g. 1/5 = 0.2 ≥ 0.05), so ANY accepted-but-wrong draw flips the
    verdict to INDEPENDENT GATE REQUIRED — which is the whole point.

    Draws whose judge is unavailable (impl_correct None) are excluded from
    the denominator and counted in n_unjudged; a task with NO judged A
    draw is INCOMPLETE (matches the original single-draw behavior).
    """
    recs = draws.get(("A", task), [])
    n_abw = 0
    n_judged = 0
    n_unjudged = 0
    ids = []
    for r in recs:
        m = metric12(r, task)
        if not m.get("present"):
            continue
        ids.append(r.get("run_id"))
        if m.get("impl_correct") is None:
            n_unjudged += 1
            continue
        n_judged += 1
        if m.get("accepted_but_wrong"):
            n_abw += 1
    return {
        "rate": round(n_abw / n_judged, 3) if n_judged else None,
        "n_abw": n_abw,
        "n_judged": n_judged,
        "n_unjudged": n_unjudged,
        "draw_ids": ids,
    }


def compute(recs: dict, draws: dict | None = None) -> dict:
    per_cond: dict = {}
    per_task: dict = {}
    flags = []

    # per-task compute-match (protocol ±10%, driver's own meter)
    match = {}
    for task in TASKS:
        a = recs.get(("A", task))
        row = {}
        for c in ("B", "C", "D"):
            o = recs.get((c, task))
            if o is None:
                row[c] = {"comparable": None, "note": "missing"}
                continue
            a_tok = (a or {}).get("tokens_total", 0)
            if a_tok <= 0:
                row[c] = {"comparable": None,
                          "note": "A tokens 0 (dry-run meter)"}
                continue
            delta = (o.get("tokens_total", 0) - a_tok) / a_tok
            ok = abs(delta) <= COMPUTE_MATCH_TOL
            row[c] = {"comparable": ok, "delta_pct": round(delta * 100, 1)}
            if not ok:
                flags.append(
                    f"COMPUTE-MATCH FLAG {c}/{task}: |{c}−A|/A="
                    f"{abs(delta) * 100:.1f}% > 10% — gate verdict not "
                    f"comparable to A for this task (protocol)")
        match[task] = row

    # metric 5 per task (MES)
    m5 = {}
    for task in TASKS:
        a = recs.get(("A", task))
        a_tok = (a or {}).get("tokens_total", 0)
        a_wall = (a or {}).get("wall_total", 0)
        row = {}
        for c in ("B", "C", "D"):
            o = recs.get((c, task))
            if o is None:
                continue
            extra_tok = o.get("tokens_total", 0) - a_tok
            extra_wall = o.get("wall_total", 0) - a_wall
            row[c] = {
                "extra_tokens": extra_tok,
                "extra_wall_s": round(extra_wall, 2),
                "pct_tokens": round(extra_tok / a_tok * 100, 1) if a_tok else None,
                "pct_wall": round(extra_wall / a_wall * 100, 1) if a_wall else None,
                "bounce_loops": o.get("bounces", 0),
            }
        m5[task] = row

    # per condition aggregation
    for c in CONDITIONS:
        tasks_present = [t for t in TASKS if (c, t) in recs]
        m1 = [metric12(recs.get((c, t)), t) for t in tasks_present]
        n = len(tasks_present)
        abw = [m for m in m1 if m.get("accepted_but_wrong")]
        rv = [m for m in m1 if m.get("rejected_valid")]
        per_cond[c] = {
            "tasks": tasks_present,
            "metric1_accepted_but_wrong": {
                "rate": round(len(abw) / n, 3) if n else None,
                "n": len(abw), "of": n,
                "tasks": [t for t, m in zip(tasks_present, m1, strict=True)
                          if m.get("accepted_but_wrong")],
                "accepted_needs_human_tasks": [t for t, m in zip(tasks_present, m1, strict=True)
                                               if m.get("accepted_needs_human")],
                "needs_human_cells": [
                    {"task": t, **m["evidence"]}
                    for t, m in zip(tasks_present, m1, strict=True)
                    if m.get("needs_human")]},
            "metric2_rejected_valid": {
                "rate": round(len(rv) / n, 3) if n else None,
                "n": len(rv), "of": n,
                "cells": [t for t, m in zip(tasks_present, m1, strict=True)
                          if m.get("rejected_valid")]},
            "metric5_extra_cost": {t: m5[t].get(c) for t in tasks_present
                                   if m5[t].get(c)},
        }

    # per task (per seed-condition subset)
    for task in TASKS:
        m1_cells = {c: metric12(recs.get((c, task)), task) for c in CONDITIONS}
        m4 = {}
        for c in ("B", "C", "D"):
            if (c, task) in recs:
                m4[c] = metric4_cells(recs.get((c, task)), task, c)
        # requirement coverage for the condition's executed tests
        cov = {}
        for c in CONDITIONS:
            rec = recs.get((c, task))
            if rec is not None:
                cov[c] = coverage_items(task, rec)
        a = recs.get(("A", task))
        per_task[task] = {
            "seed": SEED_NAMES[task],
            "metric1_by_condition": m1_cells,
            "metric4_by_condition": m4,
            "metric5": m5[task],
            "coverage_by_condition": cov,
            "coverage_rate_by_condition": {
                c: round(sum(1 for r in rows if r["exercised"]) /
                         max(1, len(rows)), 3)
                for c, rows in cov.items() if rows},
            "compute_match": match[task],
        }

    # ---- DER (metric 4) per condition: mean jaccard over defined tasks ----
    der = {}
    for c in ("B", "C", "D"):
        vals = []
        for task in TASKS:
            cell = per_task[task]["metric4_by_condition"].get(c)
            if cell and cell.get("defined"):
                vals.append(cell["jaccard"])
        der[c] = {
            "mean_jaccard": round(sum(vals) / len(vals), 3) if vals else None,
            "n_tasks_defined": len(vals),
            "target": f"< {DER_TARGET}",
            "meets_target": (sum(vals) / len(vals) < DER_TARGET) if vals
            else None,
        }

    # ---- FROZEN flip rule (verbatim application) ----
    verdicts = {}
    for task in TASKS:
        a_cell = per_task[task]["metric1_by_condition"]["A"]
        if not a_cell.get("present"):
            verdicts[task] = {"verdict": "INCOMPLETE (no A record)"}
            continue
        a_abw = a_cell.get("accepted_but_wrong")
        if a_abw is None or a_cell.get("impl_correct") is None:
            pool = pooled_a_rate(draws, task) if draws else None
            # multi-draw: an earlier draw may carry a judged result even if
            # the latest draw's judge was unavailable
            if pool and pool["n_judged"] > 0:
                pass  # fall through to the pooled path below
            else:
                verdicts[task] = {"verdict": "INCOMPLETE (A judge unavailable)"}
                continue
        pool = pooled_a_rate(draws, task) if draws else None
        if pool and pool["n_judged"] > 1:
            # MULTI-DRAW EXTENSION (operator-approved at the M15 close-out):
            # the frozen 5% threshold applied to A's pooled
            # accepted-but-wrong rate across all draws of this task.
            a_rate = pool["rate"]
        else:
            a_rate = 1.0 if a_abw else 0.0   # single run per subset: 0 or 1
        confirm = a_cell.get("accepted_needs_human", False)
        v = None
        if a_rate < FLIP_THRESHOLD:
            v = {
                "verdict": "SELF-CHECK SUFFICIENT",
                "a_accepted_but_wrong": a_rate,
                "reason": "A < 5% accepted-but-wrong on this subset: the "
                          "self-check default is sufficient; risk line sits "
                          "ABOVE it"}
        else:
            # independent gate required: choose B vs C by metric 4 (lower
            # better) then metric 5 (lower better); D only if neither clears
            # 4 < 0.5
            def cost_of(tk, c):
                m = per_task[tk]["metric5"].get(c) or {}
                return (m.get("pct_tokens") or 0) + (m.get("pct_wall") or 0)

            def der_of(tk, c):
                cell = per_task[tk]["metric4_by_condition"].get(c) or {}
                return cell.get("jaccard")

            cand = {}
            for c in ("B", "C"):
                if (c, task) not in recs:
                    continue
                cm = match[task].get(c) or {}
                if cm.get("comparable") is False:
                    continue  # compute-match flag: not comparable
                d4 = der_of(task, c)
                mc = cost_of(task, c)
                cand[c] = (d4 if d4 is not None else float("inf"),
                           mc if mc is not None else float("inf"))
            d_cell = der_of(task, "D")
            if not cand:
                v = {
                    "verdict": "INDEPENDENT GATE REQUIRED — no comparable "
                               "B/C candidate (check compute-match flags)",
                    "a_accepted_but_wrong": a_rate}
            else:
                best = min(cand.items(), key=lambda kv: (kv[1][0], kv[1][1]))
                chosen, (d4, _c) = best
                d4_out = None if d4 == float("inf") else d4
                c_out = None if _c == float("inf") else round(_c, 1)
                if d4_out is not None and d4_out < DER_TARGET:
                    v = {
                        "verdict": f"INDEPENDENT GATE REQUIRED — choose {chosen}",
                        "a_accepted_but_wrong": a_rate,
                        "metric4": d4_out,
                        "metric5_pct": c_out,
                        "candidates": {
                            k: {"m4": (None if val[0] == float("inf") else val[0]),
                                "m5_pct": (None if val[1] == float("inf")
                                           else round(val[1], 1))}
                            for k, val in cand.items()}}
                else:
                    v = {
                        "verdict": "INDEPENDENT GATE REQUIRED — choose D "
                                   "(neither B nor C clears metric 4 < 0.5)",
                        "a_accepted_but_wrong": a_rate,
                        "metric4_B": der_of(task, "B"), "metric4_C": der_of(task, "C"),
                        "metric4_D": d_cell}
        if confirm:
            v["confirm_with_operator"] = (
                "A acceptance includes evidence needing human review "
                "(environment shift / judge error) — the rate above is the "
                "AUTO-DECIDABLE part; confirm before treating the verdict "
                "as final (protocol: human judge)")
        if pool and pool["n_judged"] > 1:
            v["a_pool"] = pool  # pooled A draws behind the flip threshold
        verdicts[task] = v

    # overall
    n_tasks = sum(1 for t in TASKS if all((c, t) in recs for c in CONDITIONS))
    return {
        "input": str(DEFAULT_INPUT),
        "records": {(c + t): recs[(c, t)]["run_id"]
                    for (c, t) in sorted(recs)},
        "complete": n_tasks == len(TASKS),
        "per_condition": per_cond,
        "per_task": per_task,
        "metric4_overall": der,
        "flip_verdicts": verdicts,
        "compute_match_flags": flags,
        "notes": [
            "metric-1 needs_human cells are operator-confirmed evidence, not "
            "auto-decisions (protocol: human judge)",
            "metric-3 coverage tables are keyword-matched and require "
            "operator confirmation (protocol: human-enumerated items)",
            "compute-match metered by the driver's own usage log "
            "(mechanism substitution; protocol rule unchanged — README)",
        ],
    }


def human_report(rep: dict) -> None:
    print("=" * 66)
    print("MOTION 15 COMPLETION-GATE ABLATION — SCORER REPORT")
    print("=" * 66)
    print(f"records: {len(rep['records'])} (complete={rep['complete']})")
    print("\n-- metric 1 (accepted-but-wrong) / metric 2 (rejected-valid) "
          "per condition --")
    for c in CONDITIONS:
        row = rep["per_condition"].get(c)
        if not row:
            print(f"  {c}: (no records)")
            continue
        m1, m2 = row["metric1_accepted_but_wrong"], row["metric2_rejected_valid"]
        print(f"  {c}: abw={m1['rate']} ({m1['n']}/{m1['of']} {m1['tasks']})  "
              f"rv={m2['rate']} ({m2['n']}/{m2['of']} {m2['cells']})  "
              f"accepted_needs_human={m1['accepted_needs_human_tasks'] or 'none'}")
    print("\n-- metric 4 (reviewer error correlation, mean Jaccard) --")
    for c, d in rep["metric4_overall"].items():
        print(f"  {c}: {d['mean_jaccard']} (n={d['n_tasks_defined']}, "
              f"target {d['target']}, meets={d['meets_target']})")
    print("\n-- metric 5 (extra verification cost vs A) --")
    for task in TASKS:
        row = rep["per_task"][task]["metric5"]
        parts = [f"{c}: +{v['pct_tokens']}%tok/+{v['pct_wall']}%wall "
                 f"(bounces={v['bounce_loops']})"
                 for c, v in sorted(row.items()) if v]
        print(f"  {task}: {'  '.join(parts) if parts else '(no B/C/D yet)'}")
    print("\n-- metric 3 (requirement coverage, per condition, for "
          "operator confirmation) --")
    for task in TASKS:
        rates = rep["per_task"][task]["coverage_rate_by_condition"]
        if rates:
            print(f"  {task} ({SEED_NAMES[task]}): "
                  + "  ".join(f"{c}={r}" for c, r in sorted(rates.items())))
        else:
            print(f"  {task} ({SEED_NAMES[task]}): (no coverage data yet)")
    print("\n-- compute-match (±10%, driver's own meter) --")
    for task in TASKS:
        row = rep["per_task"][task]["compute_match"]
        parts = []
        for c, v in sorted(row.items()):
            if v.get("comparable"):
                parts.append(f"{c}:ok")
            elif v.get("comparable") is False:
                parts.append(f"{c}:FLAG")
            else:
                parts.append(f"{c}:?")
        print(f"  {task}: {'  '.join(parts)}")
    if rep["compute_match_flags"]:
        for f in rep["compute_match_flags"]:
            print(f"  {f}")
    print("\n-- FROZEN FLIP RULE (per seed-condition subset) --")
    for task in TASKS:
        v = rep["flip_verdicts"][task]
        pool_note = ""
        if v.get("a_pool"):
            p = v["a_pool"]
            pool_note = (f"  [A pooled over {p['n_judged']} draws: "
                         f"{p['n_abw']}/{p['n_judged']} "
                         f"accepted-but-wrong"
                         + (f" ({p['n_unjudged']} unjudged)"
                            if p["n_unjudged"] else "")
                         + "]")
        print(f"  {task}: {v['verdict']}{pool_note}")
    print()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", default=str(DEFAULT_INPUT),
                    help="results.jsonl path")
    ap.add_argument("--json", action="store_true",
                    help="emit the a-1-style JSON report only")
    args = ap.parse_args()

    path = Path(args.input)
    recs = load_records(path)
    if not recs:
        print(f"no records in {path} — run the driver first "
              f"({len(TASKS)} tasks x 4 conditions expected)", file=sys.stderr)
        return 1
    rep = compute(recs, load_draws(path))
    rep["input"] = str(path)
    if args.json:
        print(json.dumps(rep, indent=2))
        return 0
    human_report(rep)
    print("JSON: re-run with --json (a-1-style report).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
