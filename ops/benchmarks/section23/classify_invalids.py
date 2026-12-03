#!/usr/bin/env python3
"""Classify a §23 forum round's invalid model calls by mechanism.

The S70h rule made manual: before attributing a rate to the model, rule out
harness/fix defects. This automates the attempt-5/7 decomposition pass:

  1. pull every `invalid_output` model_call for the named runs (packaged DB)
  2. extract the model's raw content from the OpenAI envelope
  3. classify:
       json_parse          — json.loads fails (mid-string break; salvage
                             structurally cannot help)
       salvageable         — json fails but parse_forum_batch(sdx=True)
                             RESCUES it (ADR-SDX-024/026 trailing-closer
                             class — these skip a repair round-trip when
                             the validator lockstep is live)
       string_too_long     — JSON parses, Pydantic rejects one or more
                             fields over their taught+enforced cap
                             (cap-discipline class; field + length shown)
       pydantic_shape      — JSON parses, Pydantic rejects on shape
       other               — anything else (dumped for manual look)

  4. for each invalid, whether a LATER call on the same activation
     recovered `ok` (repair-loop effectiveness)

GPU-free: DB reads only.

Usage:
  python3 classify_invalids.py <run_id-or-room-title-substr> [more...]
  --sdx true|false   (default: auto from worker env)
  --db-url ...       (default: worker's AGORA_DATABASE_URL, host-swapped)

Run from backend/ so `src` is importable.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend" / "src"))


def _worker_db_url() -> str:
    import subprocess
    raw = subprocess.run(
        ["docker", "exec", "agora-app-worker", "sh", "-c", "printenv AGORA_DATABASE_URL"],
        capture_output=True, text=True,
    ).stdout.strip()
    if not raw:
        sys.exit("could not read the worker's AGORA_DATABASE_URL (stack down?)")
    raw = re.sub(r"postgresql\+?asyncpg?", "postgresql", raw)
    raw = re.sub(r"@postgres:", "@172.25.0.3:", raw)
    return raw


def _sdx_flag(db_url: str | None) -> bool:
    import subprocess
    out = subprocess.run(
        ["docker", "exec", "agora-app-worker", "sh", "-c",
         "printenv AGORA_FEATURE_SOCIAL_DYNAMICS"],
        capture_output=True, text=True,
    ).stdout.strip().lower()
    return out == "true"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="+", help="run id (13-char prefix ok) or room-title substring")
    ap.add_argument("--db-url", default=None)
    ap.add_argument("--sdx", default=None, help="true/false; default = worker env")
    args = ap.parse_args()

    import asyncpg
    from agora.core.forum_actions import parse_forum_batch, _forum_batch_model

    sdx = _sdx_flag(args.db_url) if args.sdx is None else args.sdx.lower() == "true"
    url = args.db_url or _worker_db_url()
    import asyncio

    async def run() -> int:
        conn = await asyncpg.connect(url)
        print(f"sdx={sdx}  (production flag state — §21.5: classify against the model the worker actually uses)")
        rc = 0
        for target in args.targets:
            # run-id prefix (any length >= 8: "01" + hex, optional -suffix) vs room-title substring
            if re.fullmatch(r"01[0-9a-f-]{6,}", target) and " " not in target:
                where, param = "r.id::text like $1", target + "%"
            else:
                where = "r.room_id in (select id from rooms where title like $1)"
                param = f"%{target}%"
            rows = await conn.fetch(f"""
                select c.id::text, c.outcome, c.raw_response,
                       split_part(c.logical_key, ':', 2) as act_id,
                       r.room_id::text
                from model_calls c
                join activations a on c.logical_key like 'act:'||a.id||'%'
                join runs r on r.id = a.run_id
                where c.outcome='invalid_output' and {where}
                order by c.created_at
            """, param)
            # room title for context
            if not (re.fullmatch(r"01[0-9a-f-]{6,}", target) and " " not in target):
                rooms = await conn.fetch(
                    "select title from rooms where title like $1 order by title", f"%{target}%")
                print(f"\n=== {target}: rooms: {', '.join(r['title'] for r in rooms) or '?'}")
            if not rows:
                print(f"\n=== {target}: 0 invalids")
                continue
            print(f"\n=== {target}: {len(rows)} invalids")
            totals = {}
            for row in rows:
                content = json.loads(row["raw_response"])["choices"][0]["message"]["content"]
                cls, detail = "other", ""
                try:
                    data = json.loads(content)
                except json.JSONDecodeError as e:
                    rescued, _ = parse_forum_batch(content, sdx=sdx)
                    if rescued is not None:
                        cls, detail = "salvageable", f"json fails@{e.pos} but parse_forum_batch RESCUES"
                    else:
                        cls = "json_parse"
                        detail = f"json fails @{e.pos} (mid-string break; salvage cannot help)"
                else:
                    model = _forum_batch_model(sdx)
                    try:
                        model.model_validate(data)
                        cls, detail = "other", "Pydantic ACCEPTS it — investigate (validator/policy path?)"
                    except Exception as pe:
                        _e = getattr(pe, "errors", None)
                        errs = _e() if callable(_e) else []
                        too_long = [e for e in errs if e["type"] == "string_too_long"]
                        if too_long and len(too_long) == len(errs):
                            fields = []
                            for e in too_long:
                                loc = ".".join(str(x) for x in e["loc"])
                                limit = e.get("ctx", {}).get("limit") or e.get("ctx", {}).get("max_length") or "?"
                                # walk the full loc path to recover the actual value
                                node = data
                                for part in e["loc"]:
                                    if isinstance(node, list):
                                        node = node[int(part)] if isinstance(part, int) and int(part) < len(node) else None
                                    elif isinstance(node, dict):
                                        # discriminated-union locs insert the
                                        # variant name (not a data key) — skip
                                        # parts absent from the dict
                                        node = node.get(part, node)
                                    else:
                                        node = None
                                actual = len(node) if isinstance(node, str) else -1
                                fields.append(f"{loc}={actual}>cap{limit}")
                            cls = "string_too_long"
                            detail = ", ".join(fields)
                        else:
                            cls = "pydantic_shape"
                            first = errs[0]
                            loc = ".".join(str(x) for x in first["loc"])
                            detail = f"{loc}: {first['type']}"
                # did a later call on the same activation recover ok?
                rec = await conn.fetchval(
                    "select count(*) from model_calls where logical_key like 'act:'||$1||':' and outcome='ok' "
                    "and created_at > (select created_at from model_calls where id::text=$2)",
                    row["act_id"], row["id"])
                totals[cls] = totals.get(cls, 0) + 1
                flag = "  [recovered]" if rec else ""
                print(f"  {row['id'][:13]} {cls:<16} {detail}{flag}")
            print("  " + "  ".join(f"{k}={v}" for k, v in sorted(totals.items())))
        await conn.close()
        return rc

    return asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
