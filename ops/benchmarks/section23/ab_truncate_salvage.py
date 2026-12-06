#!/usr/bin/env python3
"""Offline A/B for the attempt-15 lever: TRUNCATION salvage (ADR-SDX-039).

The reach probe (probe_truncation_reach.py) SIMULATED the truncation logic
inline to get the 56/56 offline-reach number. This harness verifies the
SHIPPED code path instead: it feeds the SAME residual over-cap raws through
the real production entry point ``parse_forum_batch`` under each flag state
and reports what actually recovers. This is the S70h "does the lever work
on the real code" confirmation BEFORE deciding whether a full :8090 round
is warranted.

Arms per residual over-cap raw (the Lever-1 floor: committed skip-invalid
salvage returns None, and the batch is PURE string_too_long):
  OFF  = parse_forum_batch(raw, sdx=True, truncate_salvage=False)
  ON   = parse_forum_batch(raw, sdx=True, truncate_salvage=True)

Pre-committed expectation (single-variable, no rationalization):
  OFF recovers 0 (that is the definition of the residual floor),
  ON  recovers every pure over-cap residual, preserving the action.

GPU-free: DB reads + local Pydantic only. Run from backend/:
  uv run python ../ops/benchmarks/section23/ab_truncate_salvage.py <run> [more...]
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


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="+")
    ap.add_argument("--db-url", default=None)
    ap.add_argument("--sdx", default="true")
    args = ap.parse_args()

    import asyncpg
    from pydantic import ValidationError

    from agora.core.forum_actions import (
        _forum_batch_model,
        _schema_salvage_forum_batch,
        parse_forum_batch,
    )

    sdx = args.sdx.lower() == "true"
    url = args.db_url or _worker_db_url()
    model = _forum_batch_model(sdx)

    async def run() -> int:
        conn = await asyncpg.connect(url)
        print(f"sdx={sdx}  TRUNCATION-salvage A/B via REAL parse_forum_batch (GPU-free)")
        tot_residual = 0
        tot_off_recover = 0
        tot_on_recover = 0
        tot_on_actions = 0
        per_run = {}
        for target in args.targets:
            rows = await conn.fetch("""
                select c.id::text, c.raw_response
                from model_calls c
                join activations a on c.logical_key like 'act:'||a.id||'%'
                join runs r on r.id = a.run_id
                where c.outcome='invalid_output' and r.id::text like $1
                order by c.created_at
            """, target + "%")
            n_res = n_off = n_on = n_act = 0
            for row in rows:
                try:
                    content = json.loads(row["raw_response"])["choices"][0]["message"]["content"]
                except (KeyError, json.JSONDecodeError, TypeError):
                    continue
                try:
                    data = json.loads(content)
                except json.JSONDecodeError:
                    continue  # json floor, not the over-cap class
                try:
                    model.model_validate(data)
                    continue  # Pydantic accepts — not a residual invalid
                except ValidationError as pe:
                    errs = pe.errors()
                if any(e["type"] != "string_too_long" for e in errs):
                    continue  # shape error mixed in — not the pure over-cap class
                if _schema_salvage_forum_batch(data, data.get("summary"), model) is not None:
                    continue  # already rescued by the shipped Lever 1
                # ---- this is a RESIDUAL over-cap (the Lever-1 floor) ----
                n_res += 1
                batch_off, err_off = parse_forum_batch(content, sdx=True, truncate_salvage=False)
                batch_on, err_on = parse_forum_batch(content, sdx=True, truncate_salvage=True)
                if batch_off is not None:
                    n_off += 1  # unexpected: OFF should not recover the floor
                if batch_on is not None:
                    n_on += 1
                    n_act += max(1, len(batch_on.actions))
                if batch_on is None or batch_off is not None:
                    print(f"  {row['id'][:13]} off={batch_off is not None} on={batch_on is not None} err_on={err_on}")
            per_run[target[:13]] = (n_res, n_off, n_on, n_act)
            tot_residual += n_res
            tot_off_recover += n_off
            tot_on_recover += n_on
            tot_on_actions += n_act
        await conn.close()
        print("\n=== per run: (residual, off-recover, on-recover, on-actions)")
        for k, v in per_run.items():
            print(f"  {k}: {v}")
        print("\n=== TRUNCATION-SALVAGE A/B (real parse_forum_batch) ===")
        print(f"  residual over-cap (Lever-1 floor):        {tot_residual}")
        print(f"  recovered with truncate_salvage=OFF:      {tot_off_recover}  (expect 0)")
        print(f"  recovered with truncate_salvage=ON:       {tot_on_recover}")
        print(f"  actions preserved with truncate ON:       {tot_on_actions}")
        if tot_residual:
            print(f"  ON reach = {tot_on_recover}/{tot_residual} = {tot_on_recover/tot_residual:.1%}")
        verdict = (tot_off_recover == 0 and tot_on_recover == tot_residual)
        print(f"  VERDICT: {'CONFIRMED (ON reaches the whole floor, OFF recovers none)' if verdict else 'REVIEW (see per-run detail)'}")
        return 0

    return asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
