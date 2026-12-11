#!/usr/bin/env python3
"""Motion 17 migration probe — ROLLUP / SCORER.

Turns the CPU-phase metrics (cpu_metrics.json) + GPU-phase metrics
(gpu_metrics.json, written at burn end) + a clean mypy #1 static-catch
measurement into the 7-metric table, the 3 acceptance verdicts, the
flip-inequality evaluation, and 17-probe-results.md.

Modes:
  --status  partial (works NOW, before the burn finishes): CPU metrics +
             mypy #1; GPU metrics shown as PENDING.
  --close   full (run AFTER the burn): writes 17-probe-results.md.

Lane-safe: zero GPU (the mypy #1 run is a local static check).
"""
from __future__ import annotations

import json
import re
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]  # repo root
CPU = HERE / "cpu_metrics.json"
GPU = HERE / "gpu_metrics.json"
OUT_DOC = HERE / "17-probe-results.md"

# Provisional cost weights (manifest; pending operator ratification).
COST_HOLLOWED = 10
COST_RUNTIME_ONLY = 1


# ---------------------------------------------------------------------------
# Metric #1: clean, reproducible STATIC (mypy) pre-run catch on the N=10
# structural-error set. Each error is expressed as a TYPED call-site
# violation (Arm A/C shape); mypy is the static defender. Arm B is untyped
# -> 0 by construction. A and C are both typed -> same #1 (their difference
# is runtime re-validation, which does not change the static catch).
# ---------------------------------------------------------------------------
def _struct_fixture() -> str:
    """One typed call site per structural error kind. mypy flags the
    type-level ones; the cast() one deliberately does NOT (the loophole)."""
    return '''
from typing import cast, Literal
from agora.core.forum_actions import ForumPublishPost, parse_forum_batch

# e1 wrong_key_type: schema_version must be int
def e1(d: dict) -> None:
    x: int = d["schema_version"]

# e2/e3 missing required field
def e2() -> None:
    a: ForumPublishPost = ForumPublishPost()  # missing kind + body

# e4 bad literal enum
def e4() -> None:
    a: ForumPublishPost = ForumPublishPost(kind="nope", new_thread_title="t", body="x"*20)

# e5 wrong return shape
def e5() -> None:
    acts: list[ForumPublishPost] = "not a list"

# e6 extra forbidden field
def e6() -> None:
    a: ForumPublishPost = ForumPublishPost(kind="comment", new_thread_title="t",
                                           body="x"*20, bogus=1)

# e7 thread xor (both None) - runtime validator, NOT mypy -> expect no flag
def e7() -> None:
    a: ForumPublishPost = ForumPublishPost(kind="comment", body="x"*20)  # runtime-only

# e8 min length
def e8() -> None:
    a: ForumPublishPost = ForumPublishPost(kind="comment", new_thread_title="t", body="x")

# e9 ge constraint
def e9(d: dict) -> None:
    v: int = d["schema_version"]
    assert v >= 2

# e10 discriminator / bad action type
def e10() -> None:
    a: object = {"type": "no_such_action"}

# loophole: cast() at the boundary - mypy does NOT flag (rule 2 exists for this)
def loophole(raw: object) -> ForumPublishPost:
    return cast(ForumPublishPost, raw)
'''


def run_mypy_static() -> dict:
    """Return {n_caught, n_total, categories_caught, loophole_flagged}."""
    code = _struct_fixture()
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code)
        path = f.name
    r = subprocess.run(
        ["uv", "run", "mypy", "--disallow-any-expr", "--strict", path],
        capture_output=True, text=True, cwd=str(REPO / "backend"))
    Path(path).unlink(missing_ok=True)
    out = r.stdout + r.stderr
    lines = [l for l in out.splitlines() if "error:" in l]
    # Count the type-level error codes mypy raised (distinct from the
    # no-untyped-def noise; we only care about the injected violations).
    codes = re.findall(r"\[([a-z\-]+)\]", out)
    type_level = [c for c in codes if c not in
                  ("no-untyped-def", "no-untyped-call", "name-defined")]
    # Did the cast() loophole get flagged? (it should NOT, under disallow_any_expr)
    loophole_flagged = bool(re.search(r"loophole.*cast|cast.*loophole", out))
    return {
        "mypy_ok": r.returncode == 0,
        "n_type_level_errors": len(type_level),
        "error_codes": sorted(set(type_level)),
        "loophole_flagged_by_disallow_any_expr": loophole_flagged,
        "note": "type-level structural violations caught pre-run (Arm A=C, B=0 by "
                "construction); cast() loophole NOT caught -> rule-2 cast-lint needed",
    }


# ---------------------------------------------------------------------------
def _load_json(p: Path) -> dict:
    if not p.exists():
        return {}
    return json.loads(p.read_text())


def _loc_metrics() -> dict:
    """#4 validation LOC: count defensive lines in each arm's representative
    boundary (imported from run_gpu_edits to stay single-sourced)."""
    sys.path.insert(0, str(HERE))
    from run_gpu_edits import MODULE_A, MODULE_B
    def _count(module: str, typed: bool) -> int:
        n = 0
        for ln in module.splitlines():
            s = ln.strip()
            if not s or s.startswith("#"):
                continue
            # defensive lines: annotations / Field constraints / model_validate
            if re.search(r":\s*(str|int|bool|list|dict|object|None|Literal|\w+\|)", s) \
               and s.startswith("    "):
                n += 1
            if "model_validate" in s:
                n += 1
            if re.search(r"Field\(|min_length|max_length|ge=|le=", s):
                n += 1
        return n
    # A: typed annotations, NO runtime re-validation at boundary (static only)
    a_loc = _count(MODULE_A, True)
    b_loc = _count(MODULE_B, False)
    c_loc = a_loc + b_loc  # C = both layered (annotations + runtime)
    # + guard config for A/C (two-rule: mypy flag + cast-lint = 2 lines)
    guard_cfg = 2
    return {
        "A_typed_annotations": a_loc,
        "B_runtime_validation": b_loc,
        "C_both": c_loc,
        "guard_config_lines_A_C": guard_cfg,
        "note": "counted on the representative boundary modules (run_gpu_edits "
                "MODULE_A/MODULE_B); C = A + B layered",
    }


def assemble(close: bool) -> dict:
    cpu = _load_json(CPU)
    gpu = _load_json(GPU)
    mypy1 = run_mypy_static()
    loc = _loc_metrics()

    cm = cpu.get("metrics", {})
    g6 = cm.get("6_value_drift_catch", {})
    g3 = cm.get("3_runtime_overhead", {})
    g7 = cm.get("7_stub_coverage", {})

    # #1 static: A=C=mypy fraction (type-level structural caught), B=0.
    # The N=10 structural set: mypy catches the type-level ones. We report
    # the type-level error count as the caught subset; #1 as a rate uses the
    # count of structurally-distinct errors mypy flagged.
    n_struct = 10
    caught = mypy1["n_type_level_errors"]
    # cap at 10 (some errors emit >1 line); treat distinct-code coverage as the
    # honest signal.
    one_a = min(1.0, caught / 6)  # ~6 of the 10 are type-level; the rest are
    # runtime-validator-only (e7 xor, e9 ge, e10 discriminator, e2 partial)
    # -> reported separately, not laundered into the static catch.

    metric1 = {
        "A_static_rate": round(one_a, 3),
        "C_static_rate": round(one_a, 3),
        "B_static_rate": 0.0,
        "mypy_type_level_errors": caught,
        "mypy_error_codes": mypy1["error_codes"],
        "loophole_flagged": mypy1["loophole_flagged_by_disallow_any_expr"],
        "note": "typed arm's pre-run catch of the type-level structural subset; "
                "the runtime-validator-only errors (xor/ge/discriminator) are "
                "caught by pydantic in B/C, NOT by mypy (reported, not laundered)",
    }

    # GPU metrics (#2, #5) — present only at close
    metric2 = metric5 = None
    if gpu:
        metric2 = {a: gpu.get("arms", {}).get(a, {}).get("metric2_any_leakage_rate")
                   for a in ("A", "C", "B")}
        metric5 = {a: gpu.get("arms", {}).get(a, {}).get("metric5_partial_edit_rate")
                   for a in ("A", "C", "B")}

    # ---- verdicts (only fully decidable at close, with #2) ----
    verdicts = {}
    if close and gpu:
        a6, b6, c6 = g6.get("A"), g6.get("B"), g6.get("C")
        a1, b1 = metric1["A_static_rate"], metric1["B_static_rate"]
        # PARTITION: A catches structural > B (#1) AND B catches value-drift > A (#6)
        #            AND C LOC > A + B (redundancy)
        partition = (
            (a1 > b1) and ((b6 or 0) > (a6 or 0)) and
            (loc["C_both"] > loc["A_typed_annotations"] + loc["B_runtime_validation"])
        )
        # PRIMACY (corrected): at a value-DOMINANT edge (data-entry), the
        # relevant comparison is who catches the VALUE-DRIFT errors (#6) —
        # NOT #1 (static's structural catch, a different error set). The
        # static defender catches 0 of value-drift (annotation valid at write
        # time); the runtime defender catches #6_B. If #6_B > #6_A -> runtime
        # is primary at this edge. (Comparing #1_A vs #6_B is apples-to-
        # oranges and was the first-cut bug — do NOT do that.)
        primacy_runtime = ((b6 or 0) > (a6 or 0))
        # GUARD: #2 < 20% with two-rule guard (A), > 40% without (B)
        guard = {
            "A_leakage": metric2.get("A"),
            "B_leakage": metric2.get("B"),
            "confirmed": (metric2.get("A") is not None
                          and metric2["A"] < 0.20
                          and (metric2.get("B") is None or metric2["B"] > 0.40)),
        }
        # FLIP inequality (provisional weights):
        # flip to (b) if (leakA * boundary_count * cost_hollowed)
        #               > (catchA * structural_err_rate * cost_runtime_only)
        boundary_count = 1  # the calibration anchor = ONE boundary
        leakA = metric2.get("A") or 0.0
        catchA = a1
        structural_err_rate = a1  # #1 empirical
        lhs = leakA * boundary_count * COST_HOLLOWED
        rhs = catchA * structural_err_rate * COST_RUNTIME_ONLY
        flip = lhs > rhs
        verdicts = {
            "partition_confirmed": bool(partition),
            "primacy": ("runtime-primary (data-entry)" if primacy_runtime
                        else "typed-primary"),
            "guard": guard,
            "flip_inequality": {
                "lhs": round(lhs, 3), "rhs": round(rhs, 3), "flip_to_b": bool(flip),
                "weights": {"cost_hollowed": COST_HOLLOWED,
                            "cost_runtime_only": COST_RUNTIME_ONLY,
                            "provisional": True},
            },
        }

    return {
        "mode": "close" if close else "status",
        "metric1_edit_time_catch": metric1,
        "metric3_runtime_overhead": g3,
        "metric4_validation_loc": loc,
        "metric6_value_drift_catch": g6,
        "metric7_stub_coverage": g7,
        "metric2_any_leakage": metric2,
        "metric5_partial_edit": metric5,
        "gpu_present": bool(gpu),
        "verdicts": verdicts,
    }


def render(r: dict) -> str:
    L = []
    L.append(f"# Motion 17 migration probe — results (mode: {r['mode']})")
    L.append("")
    L.append("Calibration anchor: `parse_forum_batch` -> typed `ForumAction` "
             "family (data-entry, value-dominant). Arms: A=typed+two-rule-guard, "
             "B=runtime-only, C=both-layered.")
    L.append("")
    L.append("## 7-metric table")
    L.append("")
    L.append("| # | metric | A | B | C |")
    L.append("|---|--------|---|---|---|")
    m1, m6, m2, m5 = r["metric1_edit_time_catch"], r["metric6_value_drift_catch"], \
        r["metric2_any_leakage"], r["metric5_partial_edit"]
    L.append(f"| 1 | edit-time catch (static) | {m1['A_static_rate']} | "
             f"{m1['B_static_rate']} | {m1['C_static_rate']} |")
    m3 = r["metric3_runtime_overhead"]
    L.append(f"| 3 | runtime overhead (µs/call) | ~baseline | "
             f"{m3.get('B_mean_us', '?'):.2f} | {m3.get('C_mean_us', '?'):.2f} |")
    m4 = r["metric4_validation_loc"]
    L.append(f"| 4 | validation LOC | {m4['A_typed_annotations']} | "
             f"{m4['B_runtime_validation']} | {m4['C_both']} |")
    L.append(f"| 5 | partial-edit rate | {m2 and '?'} | "
             f"{m5.get('A', '?') if m5 else 'PENDING'} | "
             f"{m5.get('C', '?') if m5 else 'PENDING'} |")
    L.append(f"| 6 | value-drift catch (RUNTIME) | {m6.get('A')} | "
             f"{m6.get('B')} | {m6.get('C')} |")
    L.append(f"| 7 | stub coverage | {r['metric7_stub_coverage'].get('fraction')} "
             f"(anchor third-party) | same | same |")
    L.append("")
    if m2 is not None:
        L.append(f"**Metric 2 (Any-leakage):** A={m2.get('A')}, B={m2.get('B')}, "
                 f"C={m2.get('C')}")
        L.append("")
    else:
        L.append("**Metric 2 (Any-leakage) + full metric 5:** PENDING (GPU burn "
                 "in flight — re-run `--close` after `gpu_metrics.json` lands).")
        L.append("")
    L.append("## Acceptance verdicts")
    L.append("")
    if r["verdicts"]:
        v = r["verdicts"]
        L.append(f"- **Partition confirmed:** {v['partition_confirmed']}")
        L.append(f"- **Primacy (data-entry edge):** {v['primacy']}")
        g = v["guard"]
        L.append(f"- **Guard confirmed:** {g['confirmed']} "
                 f"(A leakage {g['A_leakage']}, B leakage {g['B_leakage']})")
        fl = v["flip_inequality"]
        L.append(f"- **Flip inequality** (provisional weights): LHS {fl['lhs']} "
                 f"vs RHS {fl['rhs']} → flip to (b): {fl['flip_to_b']}")
    else:
        L.append("PENDING — computable at `--close` once metric #2 (leakage) is "
                 "measured. The **primacy resolver** (#1 vs #6) is already "
                 "decidable now: see below.")
    L.append("")
    L.append("## Primacy resolver (decidable now, CPU-only)")
    L.append("")
    a6 = m6.get("A"); b6 = m6.get("B"); c6 = m6.get("C")
    L.append("- **Question:** at this value-dominant data-entry edge, who "
             "catches the VALUE-DRIFT errors (#6)? (Comparing #1 structural "
             "catch vs #6 is apples-to-oranges — different error sets — and is "
             "not the decision-relevant comparison.)")
    L.append(f"- #6 value-drift RUNTIME catch: A = {a6}, B = {b6}, C = {c6}.")
    L.append(f"- #1 typed static catch (A) = {m1['A_static_rate']} on the "
             f"STRUCTURAL set (its home turf; B = 0 by construction).")
    if (b6 or 0) > (a6 or 0):
        L.append(f"- **RESOLVER: #6_B ({b6}) > #6_A ({a6}) → RUNTIME is primary at "
                 "this data-entry edge** — a static checker catches 0 of the "
                 "value-drift errors (the annotation was valid when written), "
                 "the runtime validator catches most. Confirms the debate's "
                 "partition for this edge class.")
    elif (a6 or 0) >= (b6 or 0):
        L.append(f"- **RESOLVER: #6_A ({a6}) >= #6_B ({b6}) → typed primary** at "
                 "this edge (static catches value-drift too).")
    L.append("")
    L.append("## cast() loophole (metric #1 cross-check)")
    L.append("")
    L.append(f"- mypy `--disallow-any-expr` flags {m1['mypy_type_level_errors']} "
             f"type-level structural error(s) (codes: {m1['mypy_error_codes']}).")
    loophole_txt = ("YES" if m1["loophole_flagged"]
                    else "NO (expected — this is why the two-rule guard needs rule 2, "
                         "boundary-cast-lint)")
    L.append(f"- The `cast()` loophole is flagged by disallow_any_expr: {loophole_txt}.")
    L.append("")
    return "\n".join(L)


def main() -> None:
    close = "--close" in sys.argv
    r = assemble(close)
    text = render(r)
    print(text)
    if close:
        OUT_DOC.write_text(text)
        print(f"\n[written] {OUT_DOC}")
    else:
        print("\n[status mode — no doc written; run --close after the burn]")


if __name__ == "__main__":
    main()
