"""EXP REQ 16 tuning-pool expansion: merge candidate ids into a NEW draft
manifest without touching the frozen manifest or the sealed set.

The frozen tuning pool has 30 ids; a preferred size-160 build needs
96 enriched + 64 controls (rho_enrichment.ENRICHED_SHARE=0.60), so the
pool must reach >=160 tuning ids before the pilot can fire at preferred
size (120 is the floor: 72+48). This collector is the only sanctioned
path for growing the pool: sealed ids are refused, duplicates refused,
and the frozen files are never written — output is a draft manifest
for operator review.

Usage:
  PYTHONPATH=. python3 -m exp_req_16.collect_tuning_pool \
      --candidates candidates.jsonl --out docs/research/exp-req-16-manifest-draft.json
Candidate file: JSONL, one {"instance_id": ...} per line.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
MANIFEST_PATH = REPO_ROOT / "docs" / "research" / "exp-req-16-manifest.json"
SEALED_PATH = REPO_ROOT / "docs" / "research" / "exp-req-16-heldout-sealed.json"
FLOOR_SIZE = 120
PREFERRED_SIZE = 160
ENRICHED_SHARE = 0.60


class PoolError(ValueError):
    """Candidate batch violates expansion rules."""


def load_candidates(path: Path) -> list[str]:
    ids: list[str] = []
    for lineno, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        iid = row.get("instance_id")
        if not iid:
            raise PoolError(f"{path}:{lineno}: row missing instance_id")
        ids.append(iid)
    return ids


def merge_pool(
    *,
    manifest_path: Path = MANIFEST_PATH,
    sealed_path: Path = SEALED_PATH,
    candidates: list[str],
) -> dict:
    data = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    existing = [e["instance_id"] for e in data["tuning"]]
    sealed = {
        e["instance_id"]
        for e in json.loads(Path(sealed_path).read_text(encoding="utf-8")).get("held_out", [])
    }
    leaked = sorted(set(candidates) & sealed)
    if leaked:
        raise PoolError(f"candidates touch sealed instances: {leaked}")
    if len(candidates) != len(set(candidates)):
        raise PoolError("candidate batch contains duplicates")
    overlap = sorted(set(candidates) & set(existing))
    if overlap:
        raise PoolError(f"candidates already in frozen tuning pool: {overlap}")
    merged = existing + candidates
    n = len(merged)
    return {
        "seed": data["seed"],
        "tuning": [{"instance_id": i} for i in merged],
        "n_tuning": n,
        "floor_120_feasible_pool": n >= FLOOR_SIZE,
        "preferred_160_feasible_pool": n >= PREFERRED_SIZE,
        "needed_for_160": {
            "enriched": round(PREFERRED_SIZE * ENRICHED_SHARE),
            "controls": PREFERRED_SIZE - round(PREFERRED_SIZE * ENRICHED_SHARE),
        },
        "added": candidates,
        "status": "DRAFT — operator review required; frozen manifest untouched",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    try:
        draft = merge_pool(candidates=load_candidates(args.candidates))
    except (PoolError, json.JSONDecodeError, KeyError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    args.out.write_text(json.dumps(draft, indent=2) + "\n", encoding="utf-8")
    print(f"draft: {args.out} n_tuning={draft['n_tuning']} "
          f"floor120={draft['floor_120_feasible_pool']} preferred160={draft['preferred_160_feasible_pool']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
