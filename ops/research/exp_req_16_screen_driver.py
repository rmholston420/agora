"""EXP REQ 16 sensitivity-screen driver (design 2026-12-26 §2).

The missing loop between `exp_req_16_live_runner.run_instance` and
`exp_req_16/proxy_screen.collect`: fires fresh pilot draws over the
frozen tuning set (never the fired batch's outcome data) and writes
per-draw records that `proxy_screen` turns into proxy evidence.

For each (instance, config, draw): run the live runner with a
per-draw `--usage-file`, read its `total_tokens`, and append one
record:

    {"instance_id": ..., "config": "config_a", "draw": 0,
     "reasoning_tokens": <total_tokens>, "passed": <bool>}

Proxy A (reasoning-token spread) uses `total_tokens` from the
hermes `--usage-file` — the only token signal the CLI exposes
(flat or nested `usage` object; both shapes handled). That is a
prompt-inclusive proxy for the design's "reasoning trace length":
spread across configs still tracks reasoning effort, and the
deviation is frozen here rather than silently substituted. Proxy B
comes from `attempt_outcomes` across draws.

Guards, fail-closed:
- tuning manifest only; sealed ids refused before any model call;
- infra buckets are recorded with `passed: false` but no
  `reasoning_tokens` (an infra run has no usage signal) and are
  counted, never silently dropped;
- resume-safe: (instance, config, draw) triples already in the
  output JSONL are skipped, so a killed screen restarts cleanly;
- `--live` required for real draws (mirrors the runner's gate);
  tests inject a fake `run_fn` / usage files.

No model calls happen at import; `main()` with `--dry-run` prints
the planned (instance, config, draw) grid without firing.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import exp_req_16_live_runner as runner  # noqa: E402
from exp_req_16 import rho_enrichment as rho  # noqa: E402

DEFAULT_CONFIGS = ("config_a", "config_b", "config_c")
DEFAULT_DRAWS = 3  # Proxy B needs 3 draws; Proxy A uses the max over them.


class ScreenDriverError(ValueError):
    """Screen grid or usage file violates the frozen design."""


def read_total_tokens(usage_path: str | Path) -> int | None:
    """`total_tokens` from a hermes `--usage-file`; None if absent.

    Accepts the flat `{"total_tokens": N}` shape and the nested
    `{"usage": {"total_tokens": N}}` shape. Missing file -> None
    (caller records the draw without a token proxy); malformed
    JSON / non-int value -> ScreenDriverError.
    """
    path = Path(usage_path)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ScreenDriverError(f"usage file {path} is not JSON: {exc}") from exc
    value = data.get("total_tokens")
    if value is None and isinstance(data.get("usage"), dict):
        value = data["usage"].get("total_tokens")
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ScreenDriverError(f"usage file {path}: bad total_tokens {value!r}")
    return value


def plan_grid(instance_ids: list[str], configs: tuple[str, ...],
              draws: int, *, sealed: set[str] | None = None,
              done: set[tuple[str, str, int]] | None = None) -> list[tuple[str, str, int]]:
    """Deterministic (instance, config, draw) grid, sealed/done removed."""
    if draws < 1:
        raise ScreenDriverError(f"draws must be >= 1, got {draws}")
    if not configs:
        raise ScreenDriverError("configs must be non-empty")
    sealed = sealed or set()
    done = done or set()
    grid: list[tuple[str, str, int]] = []
    for iid in instance_ids:
        if iid in sealed:
            raise ScreenDriverError(f"sealed instance in screen grid: {iid}")
        for config in configs:
            for draw in range(draws):
                if (iid, config, draw) not in done:
                    grid.append((iid, config, draw))
    return grid


def load_done(path: Path) -> set[tuple[str, str, int]]:
    done: set[tuple[str, str, int]] = set()
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                done.add((row["instance_id"], row["config"], row["draw"]))
    return done


def run_screen(instance_ids: list[str], *, configs: tuple[str, ...] = DEFAULT_CONFIGS,
               draws: int = DEFAULT_DRAWS, out: Path,
               usage_root: Path | None = None,
               run_fn=None, sealed: set[str] | None = None,
               manifest_path: Path | None = None) -> dict:
    """Fire the grid (or resume it) and append draw records to `out`.

    `run_fn(instance_id, *, config, usage_file) -> (bucket, passed)`
    defaults to the live runner; tests inject a fake. Returns a
    summary dict (fired / infra / skipped counts).
    """
    if sealed is None:
        sealed = rho.load_sealed_ids(
            manifest_path.parent / "exp-req-16-heldout-sealed.json"
            if manifest_path else rho.SEALED_PATH)
    usage_root = usage_root or out.parent / "usage"
    usage_root.mkdir(parents=True, exist_ok=True)
    grid = plan_grid(instance_ids, configs, draws, sealed=sealed,
                     done=load_done(out))
    summary = {"planned": len(grid), "fired": 0, "infra": 0,
               "passed": 0, "missing_usage": 0}
    if run_fn is None:
        run_fn = lambda iid, *, config, usage_file: runner.run_instance(
            iid, live=True, config=config, usage_file=usage_file)
    with out.open("a", encoding="utf-8") as fh:
        for iid, config, draw in grid:
            usage_file = usage_root / f"{iid.replace('/', '_')}-{config}-{draw}.usage.json"
            bucket, passed = run_fn(iid, config=config, usage_file=usage_file)
            row: dict = {"instance_id": iid, "config": config, "draw": draw,
                         "passed": bool(passed), "bucket": bucket}
            if bucket == "infra":
                summary["infra"] += 1
            else:
                tokens = read_total_tokens(usage_file)
                if tokens is None:
                    summary["missing_usage"] += 1
                else:
                    row["reasoning_tokens"] = tokens
                summary["passed"] += bool(passed)
            summary["fired"] += 1
            fh.write(json.dumps(row, sort_keys=True) + "\n")
            fh.flush()
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True,
                        help="draw-records JSONL (appended, resume-safe)")
    parser.add_argument("--draws", type=int, default=DEFAULT_DRAWS)
    parser.add_argument("--configs", nargs="+", default=list(DEFAULT_CONFIGS))
    parser.add_argument("--instance", action="append", default=None,
                        help="restrict to these instance ids (default: all tuning)")
    parser.add_argument("--usage-root", type=Path, default=None)
    parser.add_argument("--live", action="store_true",
                        help="fire real draws (required; without it only --dry-run)")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the planned grid and exit")
    args = parser.parse_args(argv)
    if args.instance:
        instance_ids = args.instance
    else:
        _, instance_ids = rho.load_tuning()
    if args.dry_run:
        grid = plan_grid(instance_ids, tuple(args.configs), args.draws,
                         sealed=rho.load_sealed_ids(),
                         done=load_done(args.out))
        for iid, config, draw in grid:
            print(f"{iid} {config} draw={draw}")
        print(f"planned {len(grid)} draws")
        return 0
    if not args.live:
        print("refusing to fire without --live (use --dry-run to inspect the grid)",
              file=sys.stderr)
        return 2
    summary = run_screen(instance_ids, configs=tuple(args.configs),
                         draws=args.draws, out=args.out,
                         usage_root=args.usage_root)
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
