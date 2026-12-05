"""r12-vs-baseline comparison (READ-ONLY, zero GPU).

The post-round deliverable scaffold: for r10/r11 it parses round.log for the
run->arm map and reads the eval CSVs; for r12 (live or final) it queries the
packaged DB with the salvage-hit detector signal (an 'ok' act: call whose raw
content fails json.loads = the committed prefix-salvage rescued a decode-fail).

Prints per-round, per-arm tables:
  calls, invalid, salvage_hits, invalid_rate (w/ salvage), would-be rate
  (w/o salvage) — so the attempt-12 single-variable attribution (salvage ON +
  full-arm cap 70 vs r10/r11 cap 100) is one command.

No writes. Round dirs under ops/benchmarks/section23/out/.
"""
from __future__ import annotations

import asyncio
import csv
import json
import re
import sys
from pathlib import Path

import asyncpg

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"


def _dsn() -> str:
    raw = open("/tmp/worker_dburl.txt").read().strip()
    return raw.replace("+asyncpg", "").replace("@postgres:", "@172.25.0.3:")


def _content(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        env = json.loads(raw)
        ch = env.get("choices") or []
        return (ch[0].get("message") or {}).get("content") if ch else None
    except Exception:
        return raw


def arm_map(round_dir: Path) -> dict[str, tuple[int, str]]:
    """run_id prefix -> (repeat, arm) from round.log session-open lines."""
    text = (round_dir / "round.log").read_text()
    rep = 0
    arm = None
    m = {}
    for line in text.splitlines():
        h = re.search(r"=== repeat (\d+) \| arm (\w+)", line)
        if h:
            rep = int(h.group(1))
            arm = h.group(2)
        s = re.search(r"session opened run=([0-9a-f-]+)", line)
        if s and arm:
            m[s.group(1)[:13]] = (rep, arm)
    return m


def csv_rows(round_dir: Path, name: str) -> list[dict]:
    d = round_dir / f"eval-{name}"
    if not d.exists():
        return []
    rows = []
    for f in sorted(d.glob("*.csv")):
        rows.extend(csv.DictReader(open(f)))
    return rows


def render(round_name: str, rows: list[dict], amap: dict[str, tuple[int, str]],
           salvage: dict[str, int] | None = None) -> None:
    print(f"\n=== {round_name} ===")
    salv = salvage or {}
    def _key(r):
        rep, arm = amap.get(r.get("run_id", "")[:13], (9, "?"))
        return (arm, rep)
    for r in sorted(rows, key=_key):
        rid = r.get("run_id", "")[:13]
        rep, arm = amap.get(rid, (0, "?"))
        n = int(r.get("model_calls_total") or 0)
        inv = int(r.get("model_calls_invalid_output") or 0)
        hits = salv.get(rid, 0)
        base = (inv + hits) / n if n else 0.0
        live = inv / n if n else 0.0
        print(f"  {arm:<6} rep{rep} run={rid} calls={n:<4} invalid={inv:<3} "
              f"salvage_hits={hits} rate={live:.3f} (w/o salvage: {base:.3f}) "
              f"stop={r.get('stop_reason') or '-'}")


async def r12_table(cutoff_utc) -> tuple[list[dict], dict[str, int]]:
    conn = await asyncpg.connect(_dsn())
    try:
        runs = (await conn.fetch(
            "select id, kind, state, stop_reason from runs where created_at >= $1 "
            "order by created_at", cutoff_utc))
        rows, salv = [], {}
        for r in runs:
            rid = r["id"]
            mc = (await conn.fetch(
                """select m.outcome, m.logical_key, m.raw_response
                   from model_calls m where substr(m.logical_key,5,36) in
                     (select a.id::text from activations a where a.run_id=$1)""", rid))
            n = len(mc)
            inv = sum(1 for m in mc if m["outcome"] == "invalid_output")
            hits = 0
            for m in mc:
                if m["outcome"] != "ok" or not (m["logical_key"] or "").startswith("act:"):
                    continue
                c = _content(m["raw_response"])
                if c is None:
                    continue
                try:
                    json.loads(c)
                except Exception:
                    hits += 1
            salv[str(rid)[:13]] = hits
            rows.append({"run_id": str(rid), "model_calls_total": str(n),
                         "model_calls_invalid_output": str(inv),
                         "stop_reason": r["stop_reason"] or ""})
        return rows, salv
    finally:
        await conn.close()


def main() -> None:
    for rd, name in (("r10-forum", "r7"), ("r11-forum", "r11")):
        d = OUT / rd
        if not d.exists():
            continue
        amap = arm_map(d)
        rows = csv_rows(d, name)
        render(rd, rows, amap)

    import sys as _s
    if "--live" in _s.argv:
        from datetime import datetime, timezone
        rows, salv = asyncio.run(r12_table(datetime(2026, 12, 5, 5, 40, tzinfo=timezone.utc)))
        # r12 arm order from its round.log (same format)
        amap = arm_map(OUT / "r12-forum") if (OUT / "r12-forum").exists() else {}
        render("r12-forum (LIVE — cap 70 + salvage ON)", rows, amap, salv)


if __name__ == "__main__":
    main()
