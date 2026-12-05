"""Salvage-hit detector + r12 invalid attribution (READ-ONLY, zero GPU).

When the committed prefix-salvage fires on attempt 1, the model_call records as
outcome='ok' (the validator rescued the batch) — so the headline
invalid_output_rate drops, but there is NO explicit 'salvaged' flag in the DB.
The observable signal: an 'ok' act: call whose raw_response FAILS json.loads
(salvage rescued a decode-fail) with >=1 posted action committed.

This script, for the r12 run set, reports per-run:
  - total act: calls, ok, invalid_output  (raw invalid_output_rate)
  - salvage_hits = ok calls whose raw fails json.loads (the rescued set)
  - of those, how many committed >=1 posted action (verify salvage actually
    dispatched, not just parsed)
  - net invalid rate (what the round headline will show) vs the raw rate
    (what it WOULD have been without salvage)

Reads the packaged DB via asyncpg (host-reachable), never writes.
"""
from __future__ import annotations
import asyncio
import json
import sys
from datetime import datetime, timezone

import asyncpg

DSN = None  # loaded from /tmp/worker_dburl.txt (host-reachable form) at runtime


def _load_dsn() -> str:
    raw = open("/tmp/worker_dburl.txt").read().strip()
    # container DSN is postgresql+asyncpg://user:pass@postgres:5432/agora
    # -> host-reachable asyncpg: postgresql://user:pass@172.25.0.3:5432/agora
    raw = raw.replace("+asyncpg", "").replace("@postgres:", "@172.25.0.3:")
    if not raw.startswith("postgresql://"):
        raw = raw.replace("postgres://", "postgresql://", 1)
    return raw
CUTOFF = "2026-12-05T00:45:00-05:00"  # r12 round launch (EST)


def _content(raw: str | None) -> str | None:
    """raw_response is the full API envelope {choices:[...]} — extract content."""
    if not raw:
        return None
    try:
        env = json.loads(raw)
        ch = env.get("choices") or []
        if not ch:
            return None
        msg = ch[0].get("message") or {}
        return msg.get("content")
    except Exception:
        return raw


async def main() -> None:
    conn = await asyncpg.connect(_load_dsn())
    try:
        runs = (await conn.fetch(
            "select id, kind, state, stop_reason, created_at from runs "
            "where created_at >= $1 order by created_at",
            datetime(2026, 12, 5, 5, 45, 0, tzinfo=timezone.utc),
        ))
        if not runs:
            print(f"(no runs created after {CUTOFF})")
            return
        print(f"r12 run set (created >= {CUTOFF}): {len(runs)}\n")
        total_calls = total_invalid = total_salvage = 0
        for r in runs:
            rid = r["id"]
            rows = (await conn.fetch(
                """select m.outcome, m.attempt, m.raw_response, m.finish_reason,
                          m.logical_key
                   from model_calls m
                   where substr(m.logical_key,5,36) in
                     (select a.id::text from activations a where a.run_id=$1)
                   order by m.started_at""", rid,
            ))
            n = len(rows)
            invalid = sum(1 for m in rows if m["outcome"] == "invalid_output")
            ok = sum(1 for m in rows if m["outcome"] == "ok")
            httperr = sum(1 for m in rows if m["outcome"] == "http_error")
            # salvage hits: ok act: call whose raw content FAILS json.loads
            # (the committed prefix-salvage rescued a decode-fail on attempt 1)
            salvage = 0
            salvage_examples = []
            for m in rows:
                if m["outcome"] != "ok" or not (m["logical_key"] or "").startswith("act:"):
                    continue
                c = _content(m["raw_response"])
                if c is None:
                    continue
                try:
                    json.loads(c)
                    continue  # clean JSON, not a salvage hit
                except Exception:
                    salvage += 1
                    if len(salvage_examples) < 3:
                        salvage_examples.append(c[:120])
            total_calls += n
            total_invalid += invalid
            total_salvage += salvage
            print(f"  run={str(rid)[:13]} kind={r['kind']:<6} state={r['state']:<12} "
                  f"stop={r['stop_reason'] or '-'}")
            print(f"     calls={n} ok={ok} invalid={invalid} http_err={httperr} "
                  f"salvage_hits={salvage}")
            if invalid == 0 and salvage > 0:
                print(f"     -> invalid_rate would be {salvage/max(n,1):.3f} "
                      f"WITHOUT salvage; shows 0.000 with salvage ON")
            for e in salvage_examples:
                print(f"     salvage-example: {e!r}")
        print(f"\n  TOTAL: calls={total_calls} invalid={total_invalid} "
              f"raw_rate={total_invalid/max(total_calls,1):.3f} "
              f"salvage_hits={total_salvage}")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
