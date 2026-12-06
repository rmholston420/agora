"""Missed-salvage integrity probe (read-only, zero GPU).

For each given run, re-run the COMMITTED `_schema_salvage_forum_batch` over
every residual `invalid_output` act: row's raw content. If it yields a
non-empty valid batch, that is a MISSED salvage — a lever defect (the flag
was ON; the salvage should have recovered it). If it yields nothing, the
break is floor-class (no valid kept-set exists: mid-string decode fail, or
over-cap/shape-invalid actions where dropping the invalids leaves an empty
or still-invalid batch) — expected, unfixable by the schema salvage.

Usage:
  uv run python ../ops/benchmarks/section23/check_missed_salvage.py \
      <run_id-or-prefix> [more...]
  (run from backend/; reads /tmp/worker_dburl.txt like the other §23 tools)

Verdict: exit 0 + "PASS" = zero missed salvage across all given runs.
"""

from __future__ import annotations

import json
import sys
import uuid
from collections import Counter
from pathlib import Path

import asyncpg

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend" / "src"))
from agora.core import forum_actions as fa


def _dsn() -> str:
    with open("/tmp/worker_dburl.txt") as f:
        raw = f.read().strip()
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


async def _resolve_ids(conn, specs: list[str]) -> list[uuid.UUID]:
    ids: list[uuid.UUID] = []
    for s in specs:
        try:
            ids.append(uuid.UUID(s))
        except ValueError:
            rows = await conn.fetch("select id from runs where id::text like $1", s + "%")
            if not rows:
                print(f"WARNING: no run matches prefix {s!r}")
            ids.extend(r["id"] for r in rows)
    return ids


async def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    conn = await asyncpg.connect(_dsn())
    try:
        ids = await _resolve_ids(conn, sys.argv[1:])
        rows = await conn.fetch(
            """select m.logical_key, m.raw_response from model_calls m
               where m.outcome='invalid_output' and substr(m.logical_key,5,36) in
                 (select a.id::text from activations a where a.run_id = any($1::uuid[]))
               and m.logical_key like 'act:%'""",
            ids,
        )
        print(f"residual invalid_output act: rows across {len(ids)} run(s) = {len(rows)}")
        missed: list[tuple[str, int]] = []
        floor = Counter()
        model = fa._forum_batch_model(True)
        for r in rows:
            c = _content(r["raw_response"])
            if c is None:
                floor["no_content"] += 1
                continue
            try:
                data = json.loads(c)
            except Exception:
                floor["mid_string_decode_fail"] += 1
                continue
            # exact committed salvage path
            salvaged = fa._schema_salvage_forum_batch(data, c, model)
            n_kept = len(salvaged.actions) if salvaged is not None else 0
            if n_kept > 0:
                missed.append((r["logical_key"][:14], n_kept))
            else:
                try:
                    model.model_validate(data)
                    floor["???_validate_ok_but_salvage_none"] += 1
                except Exception as e:
                    msg = str(e)
                    if "too long" in msg or ">cap" in msg or "String" in msg:
                        floor["overcap_empty_keptset"] += 1
                    else:
                        floor["schema_shape_empty_keptset"] += 1
        print(f"MISSED salvages (lever defect if any): {len(missed)} {missed}")
        print(f"floor-class breakdown: {dict(floor)}")
        ok = not missed
        print(
            "VERDICT:",
            "PASS — zero missed salvage; all residuals floor-class"
            if ok
            else "FAIL — missed salvages present",
        )
        return 0 if ok else 1
    finally:
        await conn.close()


if __name__ == "__main__":
    import asyncio

    sys.exit(asyncio.run(main()))
