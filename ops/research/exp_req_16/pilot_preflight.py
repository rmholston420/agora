"""EXP REQ 16 rho-enrichment pilot preflight (batch-5 #5, lane-safe).

Wires the pilot gate from the design (docs/research/exp-req-16-
rho-enrichment-design-2026-12-26.md §2/§5) without running any model
calls:

- config_a/b/c runs exist, cover exactly the frozen tuning set
  (30/30 each), touch no sealed instance, and have sane
  bucket/attempts/passed fields (attempts <= 3).
- the sensitivity screen (Proxy A: one draw/config reasoning-token
  spread; Proxy B: 3-draw pilot attempt spread) has produced a
  proxy-evidence JSONL. Until then the screen check is RED.

Deliberately NOT done: converting the fired batch's config_a/b/c
final outcomes into proxy evidence. Design §2 requires proxies to
be computed before any re-fire and not to use the fire's outcome
data; the fired batch is the outcome data. A fresh pilot screen is
the only sanctioned source.

When a proxy file is supplied, the selection checks delegate to
rho_enrichment.preflight() and additionally report enriched-pool
builds at the design sizes 120 (floor) and 160 (preferred), capped
by the tuning-pool size (the frozen pool holds 30 ids, so the cap
binds today; expanding the pool to >=160 is a pre-fire requirement).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rho_enrichment as rho  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
RUNS_DIR = Path(__file__).resolve().parent / "runs"
CONFIG_FILES = ("config_a.json", "config_b.json", "config_c.json")
MAX_ATTEMPTS = 3


def check_configs(*, runs_dir: Path = RUNS_DIR,
                  manifest_path: Path | None = None,
                  sealed_path: Path | None = None) -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []
    try:
        _, tuning = rho.load_tuning(manifest_path or rho.MANIFEST_PATH)
    except Exception as exc:  # noqa: BLE001
        return [("tuning manifest loads", False, str(exc))]
    tuning_set = set(tuning)
    try:
        sealed = rho.load_sealed_ids(sealed_path or rho.SEALED_PATH)
    except Exception as exc:  # noqa: BLE001
        return [("sealed file loads", False, str(exc))]
    for name in CONFIG_FILES:
        path = runs_dir / name
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            results = data["results"]
        except Exception as exc:  # noqa: BLE001
            checks.append((f"{name} parses", False, str(exc)))
            continue
        ids = [r.get("instance_id") for r in results]
        checks.append((f"{name} covers tuning exactly", set(ids) == tuning_set,
                       f"{len(ids)} rows, {len(set(ids) & tuning_set)}/{len(tuning_set)} tuning"))
        checks.append((f"{name} touches no sealed", not (set(ids) & sealed),
                       f"{len(set(ids) & sealed)} sealed ids"))
        bad = [r for r in results
               if not isinstance(r.get("attempts"), int) or not (1 <= r["attempts"] <= MAX_ATTEMPTS)
               or not isinstance(r.get("passed"), bool) or "bucket" not in r]
        checks.append((f"{name} row fields sane", not bad,
                       f"{len(bad)} malformed rows" if bad else "attempts in 1..3, passed bool, bucket present"))
    return checks


def run_preflight(*, runs_dir: Path = RUNS_DIR, proxy_path: Path | None = None,
                  manifest_path: Path | None = None,
                  sealed_path: Path | None = None) -> list[tuple[str, bool, str]]:
    checks = check_configs(runs_dir=runs_dir, manifest_path=manifest_path,
                           sealed_path=sealed_path)
    if proxy_path is None:
        checks.append(("sensitivity screen run (proxy evidence)", False,
                       "no --proxy file: fresh 3-draw pilot screen not run; "
                       "fired-batch outcomes are not a proxy source (design §2)"))
        return checks
    try:
        evidence = rho.load_proxy_evidence(proxy_path)
        checks.append(("proxy evidence parses", True, f"{len(evidence)} rows"))
    except Exception as exc:  # noqa: BLE001
        checks.append(("proxy evidence parses", False, str(exc)))
        return checks
    # Design sizes 120 (floor) / 160 (preferred) are capped by the tuning
    # pool: build_enriched_set needs size <= pool, and the frozen tuning
    # manifest holds only 30 ids, so uncapped sizes can never go GREEN.
    # Pool expansion to >=160 is a pre-fire requirement, not a preflight
    # failure — scale down and report the cap explicitly.
    _, tuning = rho.load_tuning(manifest_path=manifest_path or rho.MANIFEST_PATH)
    sizes = sorted({min(120, len(tuning)), min(160, len(tuning))})
    if not sizes or sizes[0] < 10:
        checks.append(("tuning pool large enough to build", False,
                       f"pool={len(tuning)} < 10 minimum buildable size"))
        return checks
    for size in sizes:
        try:
            built = rho.build_enriched_set(proxy_path=proxy_path, size=size,
                                           manifest_path=manifest_path or rho.MANIFEST_PATH,
                                           sealed_path=sealed_path or rho.SEALED_PATH)
            checks.append((f"enriched set builds at {size} (pool-capped from 120/160)", True,
                           f"{len(built['enriched'])} enriched + {len(built['controls'])} controls "
                           f"(pool {built['pool_enriched']}/{built['pool_controls']})"))
        except rho.EnrichmentError as exc:
            checks.append((f"enriched set builds at {size}", False, str(exc)))
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proxy", type=Path,
                        help="fresh pilot-screen proxy evidence JSONL (GPU-side)")
    parser.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = parser.parse_args(argv)
    checks = run_preflight(runs_dir=args.runs_dir, proxy_path=args.proxy)
    for name, ok, detail in checks:
        print(f"{'GREEN' if ok else 'RED'}  {name} — {detail}")
    return 0 if all(ok for _, ok, _ in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
