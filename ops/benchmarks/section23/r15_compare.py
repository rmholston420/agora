"""r15 (attempt-15, ADR-SDX-039 LEVER 3) truncation-salvage verdict —
READ-ONLY, zero GPU.

r15 = r14 floor (Lever 1 + Lever 2 + prefix salvage, all ON) + the
truncation salvage (AGORA_FORUM_TRUNCATE_SALVAGE=true — the ONE new
variable). The lever's target population is the over-cap floor, so this
tool reuses r13_compare's DB helpers and adds, per arm + per rep:
  - invalid live rate + would-be (no-salvage) rate
  - salvage attribution: prefix / schema / trunc (NEW)
and applies the PRE-COMMITTED r15 gate (ADR-SDX-039 'r15 pre-committed
gate criteria', written 2026-12-06 BEFORE the launch) — no post-hoc
thresholds:

  G1 reach holds live   = trunc recoveries >= 50% of the live over-cap
                          floor (recoveries + residual over-cap invalids);
                          a 0 floor = vacuous pass (the lever was not
                          exercised — reported, not a failure)
  G2 no regression      = per-arm live invalid rate <= r14 per-arm
                          (solo 0.024 / panel 0.000 / full worst 0.080)
  G3 integrity          = driver reported [CLEAN]x5
  G4 no interference    = full oppose+nme >= 3 AND full stances >= 21

Attribution: an 'ok' act-call's raw content is classed by the salvage it
NEEDED with the r15 flags removed one at a time:
  'prefix' = json.loads fails (class b — only prefix salvage reaches it)
  'none'   = flag-OFF full batch valid (no salvage needed)
  'schema' = complete JSON, flag-OFF batch invalid with >= 1 non-
             string_too_long error (class c — only skip-invalid reaches it)
  'trunc'  = complete JSON, flag-OFF batch invalid with EVERY error
             string_too_long (the over-cap floor — only truncation
             salvage reaches it; the G1 numerator)
An invalid_output call whose content is pure string_too_long is a
trunc-FLOOR residual (should be 0 with the flag ON — non-zero means a
wiring bug, and it counts in G1's floor).

Read-only: queries the packaged DB, writes nothing. Use `uv run` from
backend/ (asyncpg lives in the backend venv), e.g.:
  cd backend && uv run python ../ops/benchmarks/section23/r15_compare.py \
      --start 2026-12-06T22:17:00 --clean
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import asyncpg
import r13_compare as base  # shared helpers: _dsn, _content, _forum_models, arm_map

POSITIONS = ("support", "oppose", "uncertain", "needs_more_evidence")

# r14 per-arm invalid ceilings (the pre-committed G2 lines, strict).
CEIL = {"solo": 0.024, "panel": 0.000, "full_worst": 0.080}
FULL_OPPOSE_NME_MIN = 3  # G4a (the r14 gate line, re-asserted)
FULL_STANCES_MIN = 21  # G4b (the r14 gate line, re-asserted)
G1_REACH_FRAC = 0.5  # G1: recoveries >= 50% of the live floor


def _classify_ok_act(c: str, model) -> str:
    """An 'ok' act: classed by the r15 salvage it needed (see module doc).

    The 'trunc' class requires that Lever 1 (schema salvage) CANNOT reach
    the batch (its kept-set would be empty) — otherwise a pure over-cap
    batch with valid sibling actions was recovered by the r13 lever and
    belongs to 'schema', not the G1 numerator.
    """
    from agora.core.forum_actions import _schema_salvage_forum_batch

    try:
        d = json.loads(c)
    except Exception:
        return "prefix"
    try:
        model.model_validate(d)
        return "none"
    except Exception as e:
        from pydantic import ValidationError

        if isinstance(e, ValidationError):
            errs = e.errors()
            if errs and all(x["type"] == "string_too_long" for x in errs):
                if _schema_salvage_forum_batch(d, d.get("summary", ""), model) is not None:
                    return "schema"  # Lever 1 (r13) reaches this one
                return "trunc"
        return "schema"


def _arm_of(rid: str, amap: dict[str, tuple[int, str]]) -> tuple[str, int]:
    rep, arm = amap.get(rid[:13], (0, "?"))
    return arm, rep


def _parse(ts: str | None) -> datetime | None:
    if ts is None:
        return None
    return datetime.fromisoformat(ts).replace(tzinfo=UTC)


async def _gather(start_utc: str, end_utc: str | None, round_dir: Path) -> dict:
    conn = await asyncpg.connect(base._dsn())
    model = base._forum_models()(True)
    start = _parse(start_utc)
    q = (
        "select id, state, stop_reason from runs "
        "where kind='forum_session' and created_at >= $1"
    )
    args: list = [start]
    if end_utc:
        q += " and created_at < $2"
        args.append(_parse(end_utc))
    q += " order by created_at"
    try:
        runs = await conn.fetch(q, *args)
        per_run: dict[str, dict] = {}
        for r in runs:
            rid = str(r["id"])
            room_rows = await conn.fetch(
                "select a.id::text act, a.room_id::text room from activations a "
                "where a.run_id=$1",
                r["id"],
            )
            room_ids = [row["room"] for row in room_rows]
            stances = {p: 0 for p in POSITIONS}
            if room_ids:
                for srow in await conn.fetch(
                    "select position from sdx_stances where room_id = any($1::uuid[])",
                    room_ids,
                ):
                    p = srow["position"]
                    if p in stances:
                        stances[p] += 1
            mc = await conn.fetch(
                """select m.outcome, m.logical_key, m.raw_response
                   from model_calls m where substr(m.logical_key,5,36) in
                     (select a.id::text from activations a where a.run_id=$1)""",
                r["id"],
            )
            n = len(mc)
            inv = sum(1 for m in mc if m["outcome"] == "invalid_output")
            ph = sh = tr = tf = 0
            for m in mc:
                if not (m["logical_key"] or "").startswith("act:"):
                    continue
                c = base._content(m["raw_response"])
                if c is None:
                    continue
                if m["outcome"] == "ok":
                    cls = _classify_ok_act(c, model)
                    ph += cls == "prefix"
                    sh += cls == "schema"
                    tr += cls == "trunc"
                else:
                    # invalid: is it a pure over-cap floor the trunc flag
                    # should have recovered? (0 expected with the flag ON)
                    try:
                        d = json.loads(c)
                        model.model_validate(d)
                    except Exception as e:
                        from pydantic import ValidationError

                        if isinstance(e, ValidationError) and e.errors() and all(
                            x["type"] == "string_too_long" for x in e.errors()
                        ):
                            tf += 1
            per_run[rid] = {
                "run_id": rid,
                "state": r["state"],
                "stop": r["stop_reason"] or "",
                "calls": n,
                "invalid": inv,
                "prefix": ph,
                "schema": sh,
                "trunc": tr,
                "trunc_floor_residual": tf,
                **stances,
                "stances_total": sum(stances.values()),
            }
        return per_run
    finally:
        await conn.close()


def _gate(arms: dict[str, list[dict]], clean: bool) -> str:
    full = arms.get("full", [])
    opp_nme_full = sum(x["oppose"] + x["needs_more_evidence"] for x in full)
    full_stances = sum(x["stances_total"] for x in full)
    trunc_recover = sum(x["trunc"] for a in arms.values() for x in a)
    trunc_floor = trunc_recover + sum(
        x["trunc_floor_residual"] for a in arms.values() for x in a
    )
    reasons = []
    # G1 reach holds live
    if trunc_floor > 0 and trunc_recover < G1_REACH_FRAC * trunc_floor:
        reasons.append(
            f"G1 reach {trunc_recover}/{trunc_floor} < {G1_REACH_FRAC:.0%} "
            f"of the live over-cap floor"
        )
    # G2 no regression (per-arm ceilings, strict r14 lines)
    inv_full = [x["invalid"] / x["calls"] for x in full if x["calls"]]
    if inv_full:
        worst = max(inv_full)
        if worst > CEIL["full_worst"]:
            reasons.append(f"G2 full worst-rep invalid {worst:.3f} > {CEIL['full_worst']}")
    for arm, key in (("panel", "panel"), ("solo", "solo")):
        for x in arms.get(arm, []):
            if x["calls"] and x["invalid"] / x["calls"] > CEIL[key]:
                reasons.append(f"G2 {arm} invalid {x['invalid']}/{x['calls']} > {CEIL[key]}")
    # G3 integrity
    if not clean:
        reasons.append("G3 integrity not [CLEAN]x5")
    # G4 no interference with the Lever 2 stance distribution
    if full and opp_nme_full < FULL_OPPOSE_NME_MIN:
        reasons.append(f"G4 full oppose+nme={opp_nme_full} < {FULL_OPPOSE_NME_MIN}")
    if full and full_stances < FULL_STANCES_MIN:
        reasons.append(f"G4 full stances={full_stances} < {FULL_STANCES_MIN}")
    if reasons:
        return f"REGRESSION — {'; '.join(reasons)}"
    vacuous = " (vacuous: 0 floor — lever not exercised live)" if trunc_floor == 0 else ""
    return (
        f"CONFIRMED — G1 reach {trunc_recover}/{trunc_floor} (>= "
        f"{G1_REACH_FRAC:.0%} or vacuous){vacuous}; G2 no invalid regression; "
        f"G3 [CLEAN]x5; G4 oppose+nme={opp_nme_full} stances={full_stances}"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True, help="round start (UTC iso)")
    ap.add_argument("--end", default=None)
    ap.add_argument("--round-dir", default=str(base.OUT / "r15-forum"))
    ap.add_argument(
        "--clean", action="store_true", help="driver reported [CLEAN]x5 integrity"
    )
    args = ap.parse_args()
    per_run = asyncio.run(_gather(args.start, args.end, Path(args.round_dir)))
    amap = (
        base.arm_map(Path(args.round_dir))
        if (Path(args.round_dir) / "round.log").exists()
        else {}
    )
    arms: dict[str, list[dict]] = {}
    print(f"\n=== r15 (attempt-15, ADR-SDX-039 LEVER 3) — {len(per_run)} runs ===")
    for rid, d in per_run.items():
        arm, rep = _arm_of(rid, amap)
        live = d["invalid"] / d["calls"] if d["calls"] else 0.0
        would = (
            (d["invalid"] + d["prefix"] + d["schema"] + d["trunc"]) / d["calls"]
            if d["calls"]
            else 0.0
        )
        dist = "/".join(str(d[p]) for p in POSITIONS)
        print(
            f"  {arm:<6} rep{rep} run={rid[:13]} calls={d['calls']:<4} "
            f"inv={d['invalid']:<3} salv[p={d['prefix']},s={d['schema']},t={d['trunc']}] "
            f"live={live:.3f} wbe={would:.3f} stances={d['stances_total']:<4} "
            f"[sup/opp/unc/nme]={dist} stop={d['stop']}"
        )
        arms.setdefault(arm, []).append(d)
    print(f"\n  gate (--clean={args.clean}): {_gate(arms, args.clean)}")


if __name__ == "__main__":
    main()
