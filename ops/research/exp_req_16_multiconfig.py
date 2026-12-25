"""EXP REQ 16 — multi-config tuning driver (pre-stage, 2026-12-25).

Runs the frozen 30-instance tuning set under each of the 3
compute-matched configs and produces the local-30 pass rates that
`exp_req_16_rho.compute_rho` consumes. The config identities
themselves are mcl-lab container-arm runners (scope Blocker 1) and
are injected as per-config runner callables; this module never
names a method, never opens the sealed held-out file, and never
pre-commits a rho default (scope Blocker 3).

Fixture mode (default): deterministic per-config runners derived
from the instance hash, so the plumbing (30 instances x 3 configs,
first/multi-attempt rates, rho wiring) is proven with zero
containers and zero GPU. Live mode requires a runner per config.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp_req_16_rho import RhoReport, compute_rho  # noqa: E402
from exp_req_16_tuning_run import (  # noqa: E402
    TuningRun, fixture_runner, load_tuning, live_runner_factory, run_tuning,
)
from exp_req_16_verify import verify  # noqa: E402

CONFIGS = ("config_a", "config_b", "config_c")  # identities injected at fire


@dataclass
class MultiConfigResult:
    local30: dict[str, float] = field(default_factory=dict)
    runs: dict[str, TuningRun] = field(default_factory=dict)


def make_fixture_runner(config: str):
    """Deterministic per-config runner: pass iff hash(config:id) is
    even. Configs differ only by seed salt, so rankings vary."""
    def run(instance: dict) -> tuple[str, bool]:
        h = hashlib.sha256(f"{config}:{instance['instance_id']}".encode()).hexdigest()
        return "valid", h[-1] in "02468"
    return run


def run_multi_config(runners: dict[str, object], *, tuning: list[dict] | None = None) -> MultiConfigResult:
    missing = [c for c in CONFIGS if c not in runners]
    if missing:
        raise ValueError(f"missing runners for configs: {missing}")
    out = MultiConfigResult()
    for config in CONFIGS:
        run = run_tuning(runners[config], tuning=tuning)  # type: ignore[arg-type]
        out.runs[config] = run
        out.local30[config] = run.multi_attempt_rate
    return out


def decide_from_rates(result: MultiConfigResult, public500: dict[str, float],
                      costs: dict[str, float] | None = None) -> RhoReport:
    """local30 from the tuning fire; public500 + costs are supplied
    by the fire operator (public rankings are external data, not
    computed here). Held-out ranks are never opened by this path."""
    return compute_rho(result.local30, public500, costs=costs)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--runner", action="append", default=[],
                        help="CONFIG=command (repeat per config; live only)")
    args = parser.parse_args()
    problems = verify()
    if problems:
        print(f"SEAL VERIFY FAILED: {problems}", file=sys.stderr)
        return 1
    if args.live:
        runners = {}
        for spec in args.runner:
            name, _, cmd = spec.partition("=")
            if not name or not cmd:
                print(f"bad --runner {spec!r}; expected CONFIG=command", file=sys.stderr)
                return 2
            runners[name] = live_runner_factory(cmd)
        missing = [c for c in CONFIGS if c not in runners]
        if missing:
            print(f"--live requires a --runner for each of {CONFIGS}; missing: {missing}",
                  file=sys.stderr)
            return 2
    else:
        runners = {c: make_fixture_runner(c) for c in CONFIGS}
    result = run_multi_config(runners)
    for config in CONFIGS:
        run = result.runs[config]
        print(f"{config}: n={len(run.results)} first-attempt={run.first_attempt_rate:.2f} "
              f"multi-attempt={run.multi_attempt_rate:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
