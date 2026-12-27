"""EXP REQ 16 rho-enrichment: offline selection layer (design 2026-12-26).

The sensitivity proxies (A: reasoning-token spread, B: attempt-count
spread) need model calls and are computed elsewhere. This module owns
everything downstream of a frozen proxy-evidence file:

- enriched(instance) = trips Proxy A (>=2x reasoning-token spread)
  OR Proxy B (some config succeeds, another fails >=2/3 attempts).
- build_enriched_set(): deterministic, tuning-only selection with a
  60% enriched / 40% control mix. Sealed ids and ids outside the
  frozen tuning manifest are refused outright.
- preflight(): read-only, fail-closed checks; no model calls.

Selection order is sha256(seed:instance_id) — the same scheme the
frozen manifest used — so a given (proxy file, size, seed) always
reproduces the identical set.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
MANIFEST_PATH = REPO_ROOT / "docs" / "research" / "exp-req-16-manifest.json"
SEALED_PATH = REPO_ROOT / "docs" / "research" / "exp-req-16-heldout-sealed.json"

PROXY_A_MIN_SPREAD = 2.0
ENRICHED_SHARE = 0.60
DEFAULT_SIZE = 120  # floor per design; 160 preferred (CLI --size)


class EnrichmentError(ValueError):
    """Proxy evidence or selection request violates the frozen design."""


def _hash_key(seed: str, instance_id: str) -> str:
    return hashlib.sha256(f"{seed}:{instance_id}".encode()).hexdigest()


def load_tuning(manifest_path: Path = MANIFEST_PATH) -> tuple[str, list[str]]:
    data = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    ids = [e["instance_id"] for e in data["tuning"]]
    if len(ids) != len(set(ids)):
        raise EnrichmentError("tuning manifest contains duplicate instance_ids")
    return data["seed"], ids


def load_sealed_ids(sealed_path: Path = SEALED_PATH) -> set[str]:
    data = json.loads(Path(sealed_path).read_text(encoding="utf-8"))
    return {e["instance_id"] for e in data.get("held_out", [])}


def load_proxy_evidence(path: Path) -> dict[str, dict]:
    """Proxy evidence JSONL. Each row:

    {"instance_id": ..., "reasoning_tokens": {config: n, ...},
     "attempt_outcomes": {config: [bool, ...], ...}}

    Either field may be absent (proxy not run); an instance with
    neither field is unclassified and cannot be enriched.
    """
    evidence: dict[str, dict] = {}
    for lineno, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        iid = row.get("instance_id")
        if not iid:
            raise EnrichmentError(f"{path}:{lineno}: row missing instance_id")
        if iid in evidence:
            raise EnrichmentError(f"{path}:{lineno}: duplicate evidence for {iid}")
        evidence[iid] = row
    return evidence


def trips_proxy_a(row: dict) -> bool:
    tokens = row.get("reasoning_tokens") or {}
    vals = [v for v in tokens.values() if isinstance(v, (int, float)) and v > 0]
    return len(vals) >= 2 and max(vals) / min(vals) >= PROXY_A_MIN_SPREAD


def trips_proxy_b(row: dict) -> bool:
    outcomes = row.get("attempt_outcomes") or {}
    successes: list[bool] = []
    for draws in outcomes.values():
        if isinstance(draws, list) and draws:
            successes.append(any(draws))
    # Some config succeeds; another fails >=2/3 of its draws.
    return any(successes) and any(
        isinstance(d, list) and d and sum(d) * 3 <= len(d)
        for d in outcomes.values()
    )


def is_enriched(row: dict) -> bool:
    return trips_proxy_a(row) or trips_proxy_b(row)


def build_enriched_set(
    *,
    manifest_path: Path | None = None,
    sealed_path: Path | None = None,
    proxy_path: Path,
    size: int = DEFAULT_SIZE,
    enriched_share: float = ENRICHED_SHARE,
) -> dict:
    manifest_path = manifest_path or MANIFEST_PATH
    sealed_path = sealed_path or SEALED_PATH
    seed, tuning_ids = load_tuning(manifest_path)
    sealed = load_sealed_ids(sealed_path)
    evidence = load_proxy_evidence(proxy_path)
    leaked = set(evidence) & sealed
    if leaked:
        raise EnrichmentError(f"proxy evidence touches sealed instances: {sorted(leaked)}")
    unknown = set(evidence) - set(tuning_ids)
    if unknown:
        raise EnrichmentError(f"proxy evidence ids not in tuning manifest: {sorted(unknown)}")

    def ordered(ids: list[str]) -> list[str]:
        return sorted(ids, key=lambda i: _hash_key(seed, i))

    enriched_ids = ordered([i for i in tuning_ids if i in evidence and is_enriched(evidence[i])])
    control_ids = ordered([i for i in tuning_ids if i not in evidence or not is_enriched(evidence[i])])
    n_enriched = round(size * enriched_share)
    n_controls = size - n_enriched
    if len(enriched_ids) < n_enriched:
        raise EnrichmentError(
            f"need {n_enriched} enriched instances, only {len(enriched_ids)} trip a proxy")
    if len(control_ids) < n_controls:
        raise EnrichmentError(
            f"need {n_controls} control instances, only {len(control_ids)} available")
    selected = enriched_ids[:n_enriched] + control_ids[:n_controls]
    return {
        "seed": seed,
        "size": size,
        "enriched_share": enriched_share,
        "enriched": enriched_ids[:n_enriched],
        "controls": control_ids[:n_controls],
        "selected": selected,
        "pool_enriched": len(enriched_ids),
        "pool_controls": len(control_ids),
    }


def preflight(*, proxy_path: Path | None = None, size: int = DEFAULT_SIZE) -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []
    try:
        seed, tuning = load_tuning()
        checks.append(("tuning manifest loads", True, f"{len(tuning)} tuning ids, seed={seed}"))
    except Exception as exc:  # noqa: BLE001 - report, don't crash the preflight
        checks.append(("tuning manifest loads", False, str(exc)))
        return checks
    sealed = load_sealed_ids()
    checks.append(("sealed disjoint from tuning", not (sealed & set(tuning)),
                   f"{len(sealed)} sealed, {len(sealed & set(tuning))} overlap"))
    if proxy_path is None:
        checks.append(("proxy evidence supplied", False, "no --proxy file (GPU-side screen not run)"))
        return checks
    try:
        evidence = load_proxy_evidence(proxy_path)
        checks.append(("proxy evidence parses", True, f"{len(evidence)} rows"))
    except Exception as exc:  # noqa: BLE001
        checks.append(("proxy evidence parses", False, str(exc)))
        return checks
    try:
        built = build_enriched_set(proxy_path=proxy_path, size=size)
        checks.append(("enriched set builds at target size", True,
                       f"{len(built['enriched'])} enriched + {len(built['controls'])} controls"))
    except EnrichmentError as exc:
        checks.append(("enriched set builds at target size", False, str(exc)))
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proxy", type=Path, help="proxy evidence JSONL (GPU-side screen output)")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE)
    parser.add_argument("--out", type=Path, help="write built enriched set as JSON")
    args = parser.parse_args(argv)
    for name, ok, detail in preflight(proxy_path=args.proxy, size=args.size):
        print(f"{'GREEN' if ok else 'RED'}  {name} — {detail}")
    if args.proxy is not None and args.out:
        built = build_enriched_set(proxy_path=args.proxy, size=args.size)
        args.out.write_text(json.dumps(built, indent=2), encoding="utf-8")
        print(f"wrote {args.out}")
    return 0 if all(ok for _, ok, _ in preflight(proxy_path=args.proxy, size=args.size)) else 1


if __name__ == "__main__":
    sys.exit(main())
