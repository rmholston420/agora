"""r13-vs-baseline comparison (READ-ONLY, zero GPU).

r13 (ADR-SDX-039) runs BOTH salvage flags ON:
  - prefix salvage (ADR-SDX-038) rescues CLASS (b) decode-fails — an 'ok'
    act: call whose raw content fails json.loads.
  - schema salvage (ADR-SDX-039) rescues CLASS (c) complete-JSON
    schema-invalids — an 'ok' act: call whose raw content json.loads' fine
    but whose FULL batch fails model_validate (the committed flag-OFF parse
    rejects it).
This is the post-round deliverable: for r10/r11 it parses round.log + eval
CSVs; for r12/r13 (live or final) it queries the packaged DB with the
TWO-CLASS salvage-hit detector so the per-lever attribution is one command:
  prefix_hits  = class-(b) decode-fails rescued
  schema_hits  = class-(c) complete-JSON-invalids rescued
  would-be rate (no salvage at all) = (invalid + prefix_hits + schema_hits)/n
  live rate (both salvages)         = invalid/n
Per-lever attribution: r13 vs r12 isolates the schema flag (prefix salvage
was already ON in r12), so schema_hits IS the attempt-13 lever delta.

No writes. Round dirs under ops/benchmarks/section23/out/.
"""
from __future__ import annotations

import asyncio
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import asyncpg

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"

sys_path_bootstrapped = False


def _forum_models():
    """Lazily import the committed batch model (backend src on sys.path)."""
    global sys_path_bootstrapped
    if not sys_path_bootstrapped:
        import sys
        sys.path.insert(0, str(HERE.parents[1] / "backend" / "src"))
        sys_path_bootstrapped = True
    from agora.core.forum_actions import _forum_batch_model
    return _forum_batch_model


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


def _classify_ok_act(c: str, model) -> str:
    """An 'ok' act: call's raw content, classed by the salvage it needed.

    'prefix'  = json.loads fails (class b — the prefix salvage rescued it).
    'schema'  = json.loads OK but the flag-OFF full batch is
                schema-invalid (class c — the schema salvage rescued it).
    'none'    = the flag-OFF batch was valid (no salvage needed).
    """
    try:
        d = json.loads(c)
    except Exception:
        return "prefix"
    try:
        model.model_validate(d)
        return "none"
    except Exception:
        return "schema"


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
           salvage: dict[str, tuple[int, int]] | None = None) -> None:
    """salvage: run_id-prefix -> (prefix_hits, schema_hits)."""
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
        ph, sh = salv.get(rid, (0, 0))
        base = (inv + ph + sh) / n if n else 0.0
        live = inv / n if n else 0.0
        print(f"  {arm:<6} rep{rep} run={rid} calls={n:<4} invalid={inv:<3} "
              f"salv[prefix={ph},schema={sh}] rate={live:.3f} "
              f"(w/o any salvage: {base:.3f}) stop={r.get('stop_reason') or '-'}")


async def live_table(start_utc, end_utc=None) -> tuple[list[dict], dict[str, tuple[int, int]]]:
    conn = await asyncpg.connect(_dsn())
    model = _forum_models()(True)
    try:
        q = "select id, kind, state, stop_reason from runs where created_at >= $1"
        args = [start_utc]
        if end_utc is not None:
            q += " and created_at < $2"
            args.append(end_utc)
        q += " order by created_at"
        runs = await conn.fetch(q, *args)
        rows, salv = [], {}
        for r in runs:
            rid = r["id"]
            mc = (await conn.fetch(
                """select m.outcome, m.logical_key, m.raw_response
                   from model_calls m where substr(m.logical_key,5,36) in
                     (select a.id::text from activations a where a.run_id=$1)""", rid))
            n = len(mc)
            inv = sum(1 for m in mc if m["outcome"] == "invalid_output")
            ph = sh = 0
            for m in mc:
                if m["outcome"] != "ok" or not (m["logical_key"] or "").startswith("act:"):
                    continue
                c = _content(m["raw_response"])
                if c is None:
                    continue
                cls = _classify_ok_act(c, model)
                if cls == "prefix":
                    ph += 1
                elif cls == "schema":
                    sh += 1
            salv[str(rid)[:13]] = (ph, sh)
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

    # r12 (single salvage: prefix) and r13 (both salvages) via the DB.
    if "--live" in __import__("sys").argv:
        # r13 window: pass --since 'YYYY-MM-DD HH:MM' (LOCAL, explicit — the
        # journalctl pitfall: 'HH:MM' without a date resolves to TODAY and
        # goes FUTURE across a midnight rollover = silently zero runs).
        # Parsed FIRST so it can also bound the r12 window's END (otherwise
        # the in-flight r13 run leaks into the r12 table as '? rep0').
        import sys
        since = None
        if "--since" in sys.argv:
            s = sys.argv[sys.argv.index("--since") + 1]
            since = datetime.strptime(s, "%Y-%m-%d %H:%M")
            # the host clock is local (EST); convert to UTC for the DB
            since = since.astimezone(timezone.utc)

        # r12 window (attempt-12 round start), bounded by the r13 start.
        rows12, salv12 = asyncio.run(
            live_table(datetime(2026, 12, 5, 5, 40, tzinfo=timezone.utc), since))
        amap12 = arm_map(OUT / "r12-forum") if (OUT / "r12-forum").exists() else {}
        render("r12-forum (LIVE — cap 70 + prefix salvage ON)", rows12, amap12, salv12)

        if since is not None:
            rows13, salv13 = asyncio.run(live_table(since))
            amap13 = arm_map(OUT / "r13-forum") if (OUT / "r13-forum").exists() else {}
            render("r13-forum (LIVE — cap 70 + prefix + SCHEMA salvage ON)",
                   rows13, amap13, salv13)
        else:
            print("\n=== r13-forum: pass --since 'YYYY-MM-DD HH:MM' (local round start) ===")


if __name__ == "__main__":
    main()
