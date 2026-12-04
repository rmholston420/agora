#!/usr/bin/env python3
"""§23.4 round analysis: does discussion buy accuracy?

Pure, stdlib-only, NO LLM / NO :8090 / NO DB — it reads the harness's
`benchmark-rN.csv` (one row per run, §23.3 export) and produces the
per-arm + cross-arm analysis Markdown that v2 was written by hand.

Honesty rules (spec §23.2/§23.3, ADR-0057 lessons):
- None / empty cell = "not observed" — NEVER fabricated, never coerced to 0.
- A ledger `supported` label is not objective truth — stated, not smoothed.
- With 3 repeats per arm, an arm mean is reported WITH its min–max spread, and
  a cross-arm delta is only called "separable" when the per-repeat RANGES do
  not overlap; overlapping ranges are reported as "within run-to-run
  variability" (no win claimed).
- Non-clean outcomes (failed/interrupted/wall-exhausted) are listed, never omitted.

Usage:
  python3 analyze_round.py --round-csv out/v6/benchmark-r6.csv \
      [--baseline-csv out/v2/benchmark-v2.csv] \
      [--out out/v6/benchmark-r6-analysis.md]
  python3 analyze_round.py --selftest
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any

ARM_ORDER = ("solo", "panel_no_discussion", "panel", "full")

#: (column, label, higher_is_better: True accuracy / False cost / None neutral)
ACCURACY = (
    ("findings_supported_with_refs", "supported findings w/ refs (depth + grounding)", True),
    ("quote_verified_rate", "quote verified rate (exact+normalized)", True),
    ("finding_unsupported_rate", "unsupported synthesis-finding rate", False),
    ("assess_supported_rate", "auditor support rate (ledger label, NOT truth)", True),
    ("disagreement_preservation_rate", "material-disagreement preservation", True),
    ("findings_total", "total synthesis findings", True),
)
COST = (
    ("tokens_per_supported_finding", "tokens per supported finding", False),
    ("tokens_total", "tokens total (in+out)", False),
    ("wall_s", "wall seconds", False),
)
ROBUSTNESS = (
    ("invalid_output_rate", "invalid-output rate", False),
    ("tool_failure_rate", "tool failure rate", False),
    ("model_calls_total", "model calls (physical)", None),
    ("repairs", "repairs", None),
)
#: §SDX forum quality (ADR-SDX-033) — populated only for forum_session runs
#: (research rows show "not observed"). The forum analogue of the accuracy
#: section: does the discussion produce DIVERSE, DISAGREEING, well-ATTENDED
#: debate rather than sycophantic consensus? Higher-is-better encodes the
#: spec's direction (diversity/disagreement/cross-exposure are good;
#: concentration/inequality HHI+Gini are bad — lower is better).
FORUM_QUALITY = (
    ("forum_stance_position_diversity", "stance position diversity (positions/stances)", True),
    ("forum_disagreement_rate", "disagreement rate (oppose/stances)", True),
    ("forum_interaction_density", "interaction density (edges/posts)", True),
    ("forum_cross_cluster_exposure", "cross-cluster exposure", True),
    ("forum_attention_hhi", "attention HHI (concentration — lower is better)", False),
    ("forum_author_activity_gini", "author-activity Gini (inequality — lower is better)", False),
    ("forum_modularity", "modularity (community structure)", None),
    ("forum_burst_score", "burst score", None),
    ("forum_post_count", "posts (total)", None),
    ("forum_stance_count", "stances (declared)", None),
    ("forum_interaction_edges", "interaction edges", None),
)
SECTIONS = (
    ("accuracy", ACCURACY),
    ("cost", COST),
    ("robustness", ROBUSTNESS),
    ("forum_quality", FORUM_QUALITY),
)


def load_rows(path: str) -> list[dict[str, Any]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def group_by_arm(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    g: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        g.setdefault(r.get("arm") or "unknown", []).append(r)
    for arm_rows in g.values():
        arm_rows.sort(key=lambda r: int(r["repeat_index"] or 0))
    return g


def _num(v: Any) -> float | None:
    if v is None or v == "" or v == "n/a" or v == "None":
        return None
    try:
        x = float(v)
        return x
    except ValueError:
        return None


def mean_spread(rows: list[dict[str, Any]], col: str) -> tuple[float | None, str]:
    """(mean, display) with honest 'not observed' for missing values."""
    vals = [x for x in (_num(r.get(col)) for r in rows) if x is not None]
    if not vals:
        return None, "not observed"
    mean = sum(vals) / len(vals)
    if len(vals) < 2:
        return mean, f"{mean:.3f} (n=1)"
    return mean, f"{mean:.3f} ({min(vals):.3f}–{max(vals):.3f})"


def ranges_overlap(a: list[dict[str, Any]], b: list[dict[str, Any]], col: str) -> bool:
    va = [x for x in (_num(r.get(col)) for r in a) if x is not None]
    vb = [x for x in (_num(r.get(col)) for r in b) if x is not None]
    if not va or not vb:
        return True  # cannot separate on missing data -> do not claim
    return min(va) <= max(vb) and min(vb) <= max(va)


def _fmt_rate(v: float | None) -> str:
    return "not observed" if v is None else f"{v:.3f}"


def _nonclean(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bad_stops = {"budget_exhausted", "wall_exhausted", "research_exhaustion", "error", "failed"}
    return [r for r in rows if r.get("state") != "completed" or r.get("stop_reason") in bad_stops]


def arm_table(group: dict[str, list[dict[str, Any]]]) -> list[str]:
    lines: list[str] = []
    for name, metrics in SECTIONS:
        lines.append(f"### {name}\n")
        lines.append("| metric | " + " | ".join(a for a in ARM_ORDER if a in group) + " |")
        lines.append("|" + "---|" * (1 + sum(1 for a in ARM_ORDER if a in group)))
        for col, label, _hb in metrics:
            cells = []
            for arm in ARM_ORDER:
                if arm not in group:
                    continue
                _m, disp = mean_spread(group[arm], col)
                cells.append(disp)
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        lines.append("")
    return lines


def delta_section(group: dict[str, list[dict[str, Any]]]) -> list[str]:
    """The §23.4 answer: discussion (panel/full) vs solo, honesty-gated."""
    lines: list[str] = ["## Does discussion buy accuracy? (§23.4)", ""]
    if "solo" not in group:
        lines.append("_no solo arm in this round; cross-arm delta not computable._")
        return lines
    # The discussed arms are whichever non-solo arms are present (research:
    # panel_no_discussion/full; forum: panel/full) — data-driven so both
    # round shapes work off the same code.
    # The delta compares every shape-relevant column (accuracy/cost for
    # research rounds; forum_quality for forum rounds). A row where BOTH arms
    # are unobserved is suppressed — a forum round's research-accuracy columns
    # (and a research round's forum columns) are structurally empty, and a
    # wall of "not observed both" would drown the metrics that ARE observed.
    # COST is always kept (tokens/wall are observed for every round shape).
    delta_cols = ACCURACY + COST + FORUM_QUALITY
    for other in (a for a in ARM_ORDER if a != "solo" and a in group):
        lines.append(f"### {other} vs solo")
        lines.append("")
        lines.append("| metric | solo | " + other + " | read |")
        lines.append("|---|---|---|---|")
        for col, label, hb in delta_cols:
            ma, da = mean_spread(group["solo"], col)
            mb, db = mean_spread(group[other], col)
            if ma is None and mb is None:
                # A cost metric observed for at least one arm is still worth
                # showing (the other side may have failed); but a metric that
                # is unobserved on BOTH arms is structural noise — suppress it.
                if col in dict((c, c) for c, _l, _h in COST):
                    read = "not observed (one side)" if (ma is None) != (mb is None) else "not observed both"
                else:
                    continue
            elif ma is None or mb is None:
                read = "not observed (one side)"
            elif hb is None:
                read = "neutral"
            else:
                better = (mb > ma) if hb else (mb < ma)
                worse = (mb < ma) if hb else (mb > ma)
                if better:
                    word = "higher" if hb else "lower"
                    read = f"discussed arm {word}" + (
                        ""
                        if not _overlap_note(group, col, ma, mb)
                        else " — **within run-to-run variability**"
                    )
                elif worse:
                    word = "lower" if hb else "higher"
                    read = f"discussed arm {word} (worse)" + (
                        ""
                        if not _overlap_note(group, col, ma, mb)
                        else " — **within run-to-run variability**"
                    )
                else:
                    read = "flat"
            lines.append(f"| {label} | {da} | {db} | {read} |")
        lines.append("")
        lines.append(
            "_'within run-to-run variability' = the 3-repeat min–max ranges of the two arms "
            "overlap, so the delta is not separable at this repeat count (no win claimed)._"
        )
        lines.append("")
    return lines


def _overlap_note(group: dict[str, list[dict[str, Any]]], col: str, ma: float, mb: float) -> bool:
    arms = [a for a in ARM_ORDER if a in group]
    return any(ranges_overlap(group[a], group[b], col) for i, a in enumerate(arms) for b in arms[i + 1 :])


def baseline_section(base: list[dict[str, Any]], cur: list[dict[str, Any]]) -> list[str]:
    lines: list[str] = ["## vs baseline round", ""]
    bg = group_by_arm(base)
    cg = group_by_arm(cur)
    lines.append("| metric | arm | baseline | this round | read |")
    lines.append("|---|---|---|---|---|")
    for arm in ARM_ORDER:
        if arm not in bg or arm not in cg:
            continue
        for col, label, hb in ACCURACY[:3] + COST[:2]:
            ma, da = mean_spread(bg[arm], col)
            mb, db = mean_spread(cg[arm], col)
            if ma is None and mb is None:
                read = "not observed both"
            elif ma is None or mb is None:
                read = "not observed (one side)"
            else:
                read = (
                    "up"
                    if (hb and mb > ma) or (not hb and mb < ma)
                    else ("down" if ((hb and mb < ma) or (not hb and mb > ma)) else "flat")
                )
            lines.append(f"| {label} | {arm} | {da} | {db} | {read} |")
    lines.append("")
    lines.append(
        "_Baseline comparison is directional only: different search provider "
        "(SearXNG era vs Tavily) and code revision change retrieval quality, "
        "not just the arms._"
    )
    lines.append("")
    return lines


def integrity_section(rows: list[dict[str, Any]]) -> list[str]:
    bad = _nonclean(rows)
    lines: list[str] = ["## Run integrity (§23.3: unsuccessful runs never omitted)", ""]
    for r in rows:
        mark = "CLEAN" if r not in bad else "NON-CLEAN"
        invalid_rate = _fmt_rate(_num(r.get("invalid_output_rate")))
        lines.append(
            f"- `{(r.get('run_id') or '?')[:13]}` {r.get('arm')}/rep{int(r.get('repeat_index') or 0)}: "
            f"state={r.get('state')} stop={r.get('stop_reason') or '-'} invalid_rate={invalid_rate} [{mark}]"
        )
    lines.append("")
    if bad:
        lines.append(
            f"**{len(bad)} of {len(rows)} runs are non-clean** — interpret their metrics accordingly."
        )
    else:
        lines.append("All runs clean.")
    lines.append("")
    return lines


def render(
    round_csv: str,
    *,
    title: str,
    baseline_csv: str | None = None,
    code_rev: str = "",
) -> str:
    rows = load_rows(round_csv)
    group = group_by_arm(rows)
    lines: list[str] = [
        f"# {title}",
        "",
        f"- **Runs:** {len(rows)} (unsuccessful runs included)",
        f"- **Code revision:** {code_rev or 'see CSV'}",
        f"- **Source:** `{round_csv}`",
        "",
        (
            "> A ledger `supported` label is **not** objective truth (§23.2). "
            "Seeding does **not** prove deterministic live inference (§23.3)."
        ),
        "",
        "## Per-arm metrics (mean + min–max spread over repeats)",
        "",
    ]
    lines += arm_table(group)
    lines += delta_section(group)
    if baseline_csv:
        lines += baseline_section(load_rows(baseline_csv), rows)
    lines += integrity_section(rows)
    lines.append(
        "## Caveats\n\n"
        "- 3 repeats per arm is a small sample: overlapping spreads are NOT evidence of no "
        "effect, only of insufficient separation at this repeat count.\n"
        "- `assess_supported_rate` is the auditor's ledger label, not ground truth (§23.2).\n"
        "- Token/wall comparisons assume identical ceilings (§23.1) and serial launch on the "
        "single :8090 slot (no cross-arm queueing).\n"
    )
    return "\n".join(lines)


# --- selftest (hard-stop gate before trusting the analyzer) ----------------------


def _selftest() -> int:
    import tempfile
    from pathlib import Path

    ok = True

    def check(name: str, cond: bool) -> None:
        nonlocal ok
        ok = ok and cond
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}")

    # --- pure numeric: mean_spread ---
    solo = [
        {"arm": "solo", "repeat_index": "0", "findings_supported_with_refs": "2"},
        {"arm": "solo", "repeat_index": "1", "findings_supported_with_refs": "2"},
        {"arm": "solo", "repeat_index": "2", "findings_supported_with_refs": "1"},
    ]
    m, disp = mean_spread(solo, "findings_supported_with_refs")
    check("mean_spread mean = 1.6667", m is not None and abs(m - (2 + 2 + 1) / 3) < 1e-9)
    check("mean_spread shows min-max spread", "1" in disp and "2" in disp and "–" in disp)

    # n=1 -> no spread, marked n=1
    m1, d1 = mean_spread(solo[:1], "findings_supported_with_refs")
    check("mean_spread n=1 marked", m1 == 2.0 and "n=1" in d1)

    # all-None -> not observed, never 0
    none_rows = [{"findings_supported_with_refs": ""}]
    mn, dn = mean_spread(none_rows, "findings_supported_with_refs")
    check("mean_spread all-empty -> None + 'not observed'", mn is None and dn == "not observed")

    # --- group_by_arm ordering + grouping ---
    rows = [
        {"arm": "full", "repeat_index": "1"},
        {"arm": "solo", "repeat_index": "2"},
        {"arm": "solo", "repeat_index": "0"},
        {"arm": "panel_no_discussion", "repeat_index": "0"},
    ]
    g = group_by_arm(rows)
    check("group_by_arm groups", set(g) == {"solo", "panel_no_discussion", "full"})
    check(
        "group_by_arm sorts repeats ascending",
        [int(r["repeat_index"]) for r in g["solo"]] == [0, 2],
    )

    # --- ranges_overlap (the honesty gate for cross-arm claims) ---
    a = [{"c": "10"}, {"c": "12"}, {"c": "14"}]
    b = [{"c": "13"}, {"c": "15"}, {"c": "17"}]
    check("ranges_overlap True on overlap", ranges_overlap(a, b, "c") is True)
    check(
        "ranges_overlap False on separation",
        ranges_overlap(a, [{"c": "20"}, {"c": "22"}], "c") is False,
    )
    check(
        "ranges_overlap True when a side has no data (no claim)",
        ranges_overlap(a, [{"c": ""}], "c") is True,
    )

    # --- _nonclean detection ---
    clean = [{"state": "completed", "stop_reason": ""}]
    wall = [{"state": "completed", "stop_reason": "wall_exhausted"}]
    interrupt = [{"state": "interrupted", "stop_reason": "wall_exhausted"}]
    check("_nonclean: clean not flagged", _nonclean(clean) == [])
    check("_nonclean: wall-exhausted flagged", len(_nonclean(wall)) == 1)
    check("_nonclean: interrupted flagged", len(_nonclean(interrupt)) == 1)

    # --- render(): end-to-end honesty on a synthetic round ---
    cols = [
        "run_id",
        "arm",
        "repeat_index",
        "state",
        "stop_reason",
        "findings_supported_with_refs",
        "quote_verified_rate",
        "tokens_total",
        "wall_s",
        "tokens_per_supported_finding",
        "invalid_output_rate",
        "tool_failure_rate",
        "model_calls_total",
        "repairs",
        "finding_unsupported_rate",
        "assess_supported_rate",
        "disagreement_preservation_rate",
        "findings_total",
    ]

    def mk(arm, rep, sup, qv, tok, wall, tpf, state="completed", stop=""):
        return {
            "run_id": f"{arm}-rep{rep}",
            "arm": arm,
            "repeat_index": str(rep),
            "state": state,
            "stop_reason": stop,
            "findings_supported_with_refs": sup,
            "quote_verified_rate": qv,
            "tokens_total": tok,
            "wall_s": wall,
            "tokens_per_supported_finding": tpf,
            "invalid_output_rate": "0.1",
            "tool_failure_rate": "0.0",
            "model_calls_total": "50",
            "repairs": "2",
            "finding_unsupported_rate": "0.0",
            "assess_supported_rate": "0.8",
            "disagreement_preservation_rate": "0.3",
            "findings_total": "4",
        }

    data = [
        mk("solo", 0, "2", "0.70", "1000000", "1700", "500000"),
        mk("solo", 1, "2", "0.75", "1010000", "1710", "505000"),
        mk("solo", 2, "1", "0.68", "990000", "1690", "990000"),
        mk("panel_no_discussion", 0, "3", "0.80", "1100000", "1900", "366666"),
        mk("panel_no_discussion", 1, "3", "0.82", "1110000", "1910", "370000"),
        mk("panel_no_discussion", 2, "2", "0.79", "1090000", "1890", "545000"),
        mk("full", 0, "4", "0.85", "1600000", "2150", "400000"),
        mk("full", 1, "3", "0.83", "1610000", "2160", "536666"),
        mk("full", 2, "5", "0.88", "1590000", "2140", "318000", state="interrupted", stop="wall_exhausted"),
    ]
    # blank a column render() actually prints (cost section) -> must show 'not observed'
    for d in data:
        d["tokens_per_supported_finding"] = ""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "r.csv"
        with p.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(data)
        out = render(str(p), title="selftest", code_rev="selftest")

    check("render: 9 runs counted", "9 (unsuccessful runs included)" in out)
    check("render: non-clean flagged", "NON-CLEAN" in out)
    check("render: integrity count 1/9", "1 of 9 runs are non-clean" in out)
    check("render: variability note present", "within run-to-run variability" in out)
    check("render: all-empty column -> not observed (never fabricated 0)", "not observed" in out)
    check("render: real zero rate still shown", "0.000" in out)
    check("render: §23.2 honesty banner present", "not** objective truth" in out)

    print("selftest " + ("OK" if ok else "FAILED"))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="§23.4 round analysis (pure, no LLM/slot)")
    ap.add_argument("--round-csv", help="harness output CSV (one row per run)")
    ap.add_argument("--baseline-csv", default=None, help="optional prior-round CSV for delta")
    ap.add_argument(
        "--out", default=None, help="output Markdown path (default: <round-csv dir>/<name>-analysis.md)"
    )
    ap.add_argument("--title", default=None, help="report title (default derived)")
    ap.add_argument("--code-rev", default="")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest()
    if not args.round_csv:
        ap.error("--round-csv required (or --selftest)")
    out = args.out or str(
        Path(args.round_csv).with_suffix("").parent / (Path(args.round_csv).stem + "-analysis.md")
    )
    title = args.title or f"§23.4 round analysis — {Path(args.round_csv).stem}"
    md = render(args.round_csv, title=title, baseline_csv=args.baseline_csv, code_rev=args.code_rev)
    Path(out).write_text(md, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
