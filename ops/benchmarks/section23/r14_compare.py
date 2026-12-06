"""r14 (attempt-14, ADR-SDX-039 LEVER 2) stance verdict — READ-ONLY, zero GPU.

r14 = r13 floor (both salvage flags ON) + the stance-independence clause.
The lever's target population is the STANCE distribution, so this tool
reuses r13_compare's DB helpers (dsn / content / classify / arm map) and
adds, per arm + per rep:
  - position breakdown (support / oppose / uncertain / needs_more_evidence)
  - stance count
  - invalid live rate + would-be (no-salvage) rate + salvage hits
and applies the PRE-COMMITTED r14 gate (see ADR-SDX-039 'r14 pre-committed
verdict criteria') — no post-hoc thresholds:

  CONFIRMED   = full oppose+nme >= 3
                AND no invalid regression vs the r13 floor (per-arm ceilings)
                AND full-arm stances >= 252 (no >25% stance suppression)
                AND integrity (see --clean, passed by the driver)
  INEFFECTIVE = full oppose+nme == 0  (dead-dissent persists -> Part B next)
  REGRESSION  = any arm crosses its invalid ceiling OR full stances < 252

r13 floor (from sdx_stances, the ADR baseline):
  400 stances = 309 support / 91 uncertain / 0 oppose / 0 nme
  full arm = 336 stances (234/48/54 across the 3 reps)
Invalid ceilings (r13 per-arm, +1pt slack, solo +2pt since n=44 = 2.3pt):
  full worst-rep <= 0.118+0.01   full mean <= 0.063+0.01
  panel           <= 0.074+0.01   solo       <= 0.045+0.02

Read-only: queries the packaged DB, writes nothing. Use `uv run` from
backend/ (asyncpg lives in the backend venv), e.g.:
  cd backend && uv run python ../ops/benchmarks/section23/r14_compare.py \
      --start 2026-12-06T12:40:00 --clean
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime
from pathlib import Path

import asyncpg
import r13_compare as base  # shared helpers: _dsn, _content, _forum_models, arm_map

POSITIONS = ("support", "oppose", "uncertain", "needs_more_evidence")

# r13 floor (ADR-SDX-039, verified room-join after the 2026-12-06 erratum
# corrected the 400/336 fan-out figures): r13 stances = solo 3 / panel 6 /
# full 28 (18+4+6), 0 oppose / 0 nme. Invalid ceilings from the verified
# r13 per-arm table (full worst-rep 0.118, full mean 0.063, panel 0.074,
# solo 0.045) + slack.
CEIL = {"full_worst": 0.128, "full_mean": 0.073, "panel": 0.084, "solo": 0.065}
FULL_OPPOSE_NME_MIN = 3
FULL_STANCES_MIN = 21  # 75% of r13's VERIFIED 28 full-arm stances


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
            ph = sh = 0
            for m in mc:
                if m["outcome"] != "ok" or not (m["logical_key"] or "").startswith(
                    "act:"
                ):
                    continue
                c = base._content(m["raw_response"])
                if c is None:
                    continue
                cls = base._classify_ok_act(c, model)
                ph += cls == "prefix"
                sh += cls == "schema"
            per_run[rid] = {
                "run_id": rid,
                "state": r["state"],
                "stop": r["stop_reason"] or "",
                "calls": n,
                "invalid": inv,
                "prefix": ph,
                "schema": sh,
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
    reasons = []
    if full and full_stances < FULL_STANCES_MIN:
        reasons.append(
            f"full stances {full_stances} < {FULL_STANCES_MIN} (suppression)"
        )
    inv_full = [x["invalid"] / x["calls"] for x in full if x["calls"]]
    if inv_full:
        worst = max(inv_full)
        mean = sum(inv_full) / len(inv_full)
        if worst > CEIL["full_worst"]:
            reasons.append(f"full worst-rep invalid {worst:.3f} > {CEIL['full_worst']}")
        if mean > CEIL["full_mean"]:
            reasons.append(f"full mean invalid {mean:.3f} > {CEIL['full_mean']}")
    for arm, key in (("panel", "panel"), ("solo", "solo")):
        for x in arms.get(arm, []):
            if x["calls"] and x["invalid"] / x["calls"] > CEIL[key]:
                reasons.append(
                    f"{arm} invalid {x['invalid']}/{x['calls']} > {CEIL[key]}"
                )
    if not clean:
        reasons.append("integrity not [CLEAN]x5")
    if reasons:
        return f"REGRESSION — {'; '.join(reasons)}"
    if opp_nme_full >= FULL_OPPOSE_NME_MIN:
        return (
            f"CONFIRMED — full oppose+nme={opp_nme_full} >= "
            f"{FULL_OPPOSE_NME_MIN}; no invalid regression; "
            f"full stances={full_stances} >= {FULL_STANCES_MIN}"
        )
    if opp_nme_full == 0:
        return "INEFFECTIVE — full oppose+nme = 0 (dead-dissent persists; Part B next)"
    return (
        f"PARTIAL — full oppose+nme={opp_nme_full} (1..2, directional but "
        f"below the {FULL_OPPOSE_NME_MIN} confirm floor); report, do NOT promote"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True, help="round start (UTC iso)")
    ap.add_argument("--end", default=None)
    ap.add_argument("--round-dir", default=str(base.OUT / "r14-forum"))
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
    print(f"\n=== r14 (attempt-14, ADR-SDX-039 LEVER 2) — {len(per_run)} runs ===")
    for rid, d in per_run.items():
        arm, rep = _arm_of(rid, amap)
        live = d["invalid"] / d["calls"] if d["calls"] else 0.0
        would = (
            (d["invalid"] + d["prefix"] + d["schema"]) / d["calls"]
            if d["calls"]
            else 0.0
        )
        dist = "/".join(str(d[p]) for p in POSITIONS)
        print(
            f"  {arm:<6} rep{rep} run={rid[:13]} calls={d['calls']:<4} "
            f"inv={d['invalid']:<3} salv[p={d['prefix']},s={d['schema']}] "
            f"live={live:.3f} wbe={would:.3f} stances={d['stances_total']:<4} "
            f"[sup/opp/unc/nme]={dist} stop={d['stop']}"
        )
        arms.setdefault(arm, []).append(d)
    print(f"\n  gate (--clean={args.clean}): {_gate(arms, args.clean)}")


if __name__ == "__main__":
    main()
