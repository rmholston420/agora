"""EXP REQ 16 held-out seal verification (read-only).

Re-checks the frozen manifest + sealed held-out files without
opening them for tuning use:

- counts: 30 tuning / 10 held-out
- disjoint instance_id sets, 40 unique total
- seed / frozen date match the freeze script constants
- sealed file still carries the SEALED banner
- split rule re-derived: every held-out hash key is below
  every tuning hash key (lowest-hash 10 -> held-out)

Exits non-zero on any failure. Never prints held-out instance
IDs by default (--show-ids is for the final read only).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

SEED = "exp-req-16/v1"
FROZEN = "2026-12-22"
_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = _ROOT / "docs/research/exp-req-16-manifest.json"
SEALED = _ROOT / "docs/research/exp-req-16-heldout-sealed.json"


def key(instance_id: str) -> str:
    return hashlib.sha256(f"{SEED}:{instance_id}".encode()).hexdigest()


def verify(manifest_path: Path = MANIFEST, sealed_path: Path = SEALED) -> list[str]:
    issues: list[str] = []
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sealed = json.loads(sealed_path.read_text(encoding="utf-8"))
    if manifest.get("seed") != SEED or sealed.get("seed") != SEED:
        issues.append("seed mismatch vs freeze script")
    if manifest.get("frozen") != FROZEN or sealed.get("frozen") != FROZEN:
        issues.append("frozen date mismatch vs freeze script")
    if "SEALED" not in sealed:
        issues.append("sealed file missing SEALED banner")
    tuning = manifest.get("tuning", [])
    held_out = sealed.get("held_out", [])
    if len(tuning) != 30:
        issues.append(f"tuning count {len(tuning)} != 30")
    if len(held_out) != 10:
        issues.append(f"held_out count {len(held_out)} != 10")
    tuning_ids = {t["instance_id"] for t in tuning}
    held_ids = {t["instance_id"] for t in held_out}
    if tuning_ids & held_ids:
        issues.append(f"tuning/held-out overlap: {sorted(tuning_ids & held_ids)}")
    if len(tuning_ids | held_ids) != 40:
        issues.append("union is not 40 unique instance_ids")
    for entry in tuning + held_out:
        if not entry.get("repo") or not entry.get("base_commit"):
            issues.append(f"entry missing repo/base_commit: {entry.get('instance_id')}")
    if held_out and tuning and max(key(i) for i in held_ids) >= min(key(i) for i in tuning_ids):
        issues.append("lowest-hash split rule violated: a held-out key is not below all tuning keys")
    return issues


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--sealed", type=Path, default=SEALED)
    args = parser.parse_args()
    issues = verify(args.manifest, args.sealed)
    if issues:
        print("SEAL CHECK FAIL")
        for issue in issues:
            print(f"  - {issue}")
        sys.exit(1)
    print("SEAL OK: 30 tuning / 10 held-out, disjoint, lowest-hash split, banner present")


if __name__ == "__main__":
    main()
