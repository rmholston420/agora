#!/usr/bin/env python3
"""Offline reach probe for the CANDIDATE attempt-15 lever: TRUNCATION salvage.

The committed class-(c) skip-invalid salvage (ADR-SDX-039) drops a schema-
invalid action and keeps the valid ones. Its structural floor is the
`overcap_empty_keptset` class: a SINGLE-action batch (or one where the only
invalid action is the over-cap one) where dropping it leaves kept=[] -> the
salvage returns None and the whole batch fails, even though the ONLY defect
is a string field a few chars over its taught+enforced cap (yield.reason
517-729 vs 500, publish_post.body 8006-11688 vs 8000, declare_stance.
rationale 1251-1922 vs 1200 — all tight overshoots).

This probe re-runs the committed salvage, then for the residuals that the
skip-invalid path cannot reach (kept empty OR rebuilt-batch-invalid), simulates
the extension: truncate every string_too_long field to its cap and re-validate.
Counts how many of the residual invalids would be RECOVERED, and how many
actions survive, WITHOUT any GPU (DB reads + local Pydantic only).

The point is an OFFLINE REACH NUMBER (recoveries / residual over-caps), the
S70h input for deciding whether the truncation lever is worth an attempt-15
round. It does NOT change production code.

Run from backend/:
  uv run python ../ops/benchmarks/section23/probe_truncation_reach.py \
     <run_id> [more...]  --sdx true
"""
from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend" / "src"))


def _worker_db_url() -> str:
    import subprocess
    raw = subprocess.run(
        ["docker", "exec", "agora-app-worker", "sh", "-c", "printenv AGORA_DATABASE_URL"],
        capture_output=True, text=True, check=False,
    ).stdout.strip()
    if not raw:
        sys.exit("could not read the worker's AGORA_DATABASE_URL (stack down?)")
    raw = re.sub(r"postgresql\+?asyncpg?", "postgresql", raw)
    raw = re.sub(r"@postgres:", "@172.25.0.3:", raw)
    return raw


def _descend(node, part):
    """Descend one loc part; a dict part that is ABSENT is a discriminated-
    union variant name (not a data key) — skip it, keeping the node."""
    if isinstance(node, list):
        if isinstance(part, int) and part < len(node):
            return node[part], True
        return node, False
    if isinstance(node, dict):
        if part in node:
            return node[part], True
        return node, True  # variant name — skip
    return node, False


def _assign_parent(root, loc_parts, value) -> bool:
    parent = root
    for part in loc_parts[:-1]:
        parent, ok = _descend(parent, part)
        if not ok:
            return False
    last = loc_parts[-1]
    if isinstance(parent, list) and isinstance(last, int) and last < len(parent):
        parent[last] = value
        return True
    if isinstance(parent, dict) and last in parent:
        parent[last] = value
        return True
    return False


def _truncate_and_revalidate(data, errs, model):
    """Truncate every string_too_long field to its cap; re-validate.

    Returns (recovered: bool, truncated_fields: list[str]).
    Only fields whose error type is string_too_long are touched; if any
    non-string_too_long error remains after truncation, the batch still fails.
    """
    from pydantic import ValidationError
    data2 = json.loads(json.dumps(data))  # deep copy
    touched = []
    non_long = 0
    for e in errs:
        if e["type"] != "string_too_long":
            non_long += 1
            continue
        limit = e.get("ctx", {}).get("limit") or e.get("ctx", {}).get("max_length")
        if limit is None:
            continue
        loc = [str(x) if not isinstance(x, int) else x for x in e["loc"]]
        # find the current value
        node, ok = data2, True
        for part in loc:
            node, ok = _descend(node, part)
            if not ok:
                break
        if not ok or not isinstance(node, str):
            continue
        truncated = node[: int(limit)]
        if _assign_parent(data2, loc, truncated):
            touched.append(f"{'.'.join(str(p) for p in loc)}={len(node)}->{limit}")
    if not touched:
        return False, []
    try:
        model.model_validate(data2)
        return (non_long == 0), touched
    except (ValidationError, TypeError):
        return False, touched


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="+")
    ap.add_argument("--db-url", default=None)
    ap.add_argument("--sdx", default="true")
    args = ap.parse_args()

    import asyncpg
    from pydantic import ValidationError

    from agora.core.forum_actions import _forum_batch_model, _schema_salvage_forum_batch

    sdx = args.sdx.lower() == "true"
    url = args.db_url or _worker_db_url()
    model = _forum_batch_model(sdx)

    async def run() -> int:
        conn = await asyncpg.connect(url)
        print(f"sdx={sdx}  TRUNCATION-salvage offline reach probe (GPU-free)")
        tot_residual = 0
        tot_recoverable = 0
        tot_actions_recovered = 0
        tot_committed_salvage_held = 0
        per_run = {}
        for target in args.targets:
            rows = await conn.fetch("""
                select c.id::text, c.raw_response,
                       split_part(c.logical_key, ':', 2) as act_id
                from model_calls c
                join activations a on c.logical_key like 'act:'||a.id||'%'
                join runs r on r.id = a.run_id
                where c.outcome='invalid_output' and r.id::text like $1
                order by c.created_at
            """, target + "%")
            n_res = n_rec = n_act = n_hold = 0
            for row in rows:
                content = json.loads(row["raw_response"])["choices"][0]["message"]["content"]
                try:
                    data = json.loads(content)
                except json.JSONDecodeError:
                    continue  # not the over-cap class (json floor)
                try:
                    model.model_validate(data)
                    continue  # Pydantic accepts — not a residual invalid
                except ValidationError as pe:
                    errs = pe.errors()
                too_long = [e for e in errs if e["type"] == "string_too_long"]
                if not too_long or len(too_long) != len(errs):
                    continue  # shape error mixed in — not the pure over-cap class
                # 1) does the committed skip-invalid salvage already rescue it?
                summary = data.get("summary")
                held = _schema_salvage_forum_batch(data, summary, model) is not None
                if held:
                    n_hold += 1
                    continue  # already covered by the shipped lever
                # 2) residual — simulate truncation salvage
                n_res += 1
                recovered, touched = _truncate_and_revalidate(data, errs, model)
                if recovered:
                    n_rec += 1
                    n_act += max(1, len(data.get("actions", [])))
                detail = ", ".join(touched)
                print(f"  {row['id'][:13]} recover={recovered}  {detail}")
            per_run[target[:13]] = (len(rows), n_hold, n_res, n_rec, n_act)
            tot_residual += n_res
            tot_recoverable += n_rec
            tot_actions_recovered += n_act
            tot_committed_salvage_held += n_hold
        await conn.close()
        print("\n=== per run: (invalids, holds, residual-overcap, trunc-recover, actions)")
        for k, v in per_run.items():
            print(f"  {k}: {v}")
        print("\n=== TRUNCATION SALVAGE OFFLINE REACH ===")
        print(f"  residual over-cap invalids (committed salvage cannot reach): {tot_residual}")
        print(f"  RECOVERABLE by truncation (pure over-cap, re-validates):      {tot_recoverable}")
        print(f"  actions preserved if recovered:                              {tot_actions_recovered}")
        print(f"  (already rescued by committed skip-invalid salvage: {tot_committed_salvage_held})")
        if tot_residual:
            print(f"  reach = {tot_recoverable}/{tot_residual} = {tot_recoverable/tot_residual:.1%}")
        return 0

    return asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
