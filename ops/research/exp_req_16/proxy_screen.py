"""EXP REQ 16 pilot-screen proxy collector (batch-6 #6, lane-safe build).

Turns FRESH 3-draw pilot-screen draws into the proxy-evidence JSONL
that `rho_enrichment.load_proxy_evidence` / `pilot_preflight --proxy`
consume (design §2: proxies come from a fresh pilot screen only,
never from the fired batch's outcome data).

Input: a JSONL of per-draw records, one per (instance, config, draw):

    {"instance_id": ..., "config": "config_a", "draw": 0,
     "reasoning_tokens": 1234, "passed": true}

Output: one proxy-evidence row per instance (the exact schema
`load_proxy_evidence` expects):

    {"instance_id": ..., "reasoning_tokens": {config: n, ...},
     "attempt_outcomes": {config: [bool, ...], ...}}

`reasoning_tokens` per config uses the MAX over draws (spread is a
per-config quantity; max is the conservative proxy-A read). Sealed
and non-tuning ids are refused at collection time, so a leaked row
can never reach the selection layer. This module makes NO model
calls — the GPU-side screen writes the draw records; this collects.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rho_enrichment as rho  # noqa: E402


class ScreenError(ValueError):
    """Pilot-screen draw records violate the frozen design."""


def collect(draws: list[dict], *, manifest_path: Path | None = None,
            sealed_path: Path | None = None) -> list[dict]:
    _, tuning = rho.load_tuning(manifest_path or rho.MANIFEST_PATH)
    tuning_set = set(tuning)
    sealed = rho.load_sealed_ids(sealed_path or rho.SEALED_PATH)
    by_instance: dict[str, dict] = {}
    for lineno, row in enumerate(draws, 1):
        iid = row.get("instance_id")
        config = row.get("config")
        if not iid or not config:
            raise ScreenError(f"draw {lineno}: missing instance_id/config")
        if iid in sealed:
            raise ScreenError(f"draw {lineno}: sealed instance {iid}")
        if iid not in tuning_set:
            raise ScreenError(f"draw {lineno}: {iid} not in tuning manifest")
        entry = by_instance.setdefault(iid, {"instance_id": iid,
                                            "reasoning_tokens": {},
                                            "attempt_outcomes": {}})
        if "reasoning_tokens" in row:
            tokens = row["reasoning_tokens"]
            if not isinstance(tokens, (int, float)) or tokens < 0:
                raise ScreenError(f"draw {lineno}: bad reasoning_tokens {tokens!r}")
            entry["reasoning_tokens"][config] = max(
                tokens, entry["reasoning_tokens"].get(config, 0))
        if "passed" in row:
            entry["attempt_outcomes"].setdefault(config, []).append(bool(row["passed"]))
    # Instances with neither proxy field cannot be classified; drop
    # rather than emit an unclassifiable row (matches load_proxy_evidence).
    return [r for r in by_instance.values()
            if r["reasoning_tokens"] or r["attempt_outcomes"]]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--draws", type=Path, required=True,
                        help="per-draw pilot-screen records JSONL")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    rows = [json.loads(line) for line in
            args.draws.read_text(encoding="utf-8").splitlines() if line.strip()]
    evidence = collect(rows)
    args.out.write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in evidence),
        encoding="utf-8")
    print(f"wrote {len(evidence)} proxy-evidence rows to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
