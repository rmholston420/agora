"""EXP REQ 16 — tuning-run scaffold (30 tuning instances only).

Drives the tuning half of the frozen 40-task manifest against an
external container-arm runner (mcl-lab machinery). The held-out 10
are sealed: this module never opens the sealed file, never reads
held-out ids, and refuses any instance_id not present in the
manifest's ``tuning`` list. Fire is gated: without ``--live`` it runs
a fixture runner (zero containers, zero GPU) and proves the plumbing.

Per-instance failure-bucket separation (scope §Specified):
infra (runner error/timeout) / valid (runner ran, tests judged) /
task-failure (runner ran, tests failed). First-attempt + multi-
attempt success tracked per instance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from exp_req_16_verify import MANIFEST, SEALED, verify  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MAX_ATTEMPTS = 3  # multi-attempt success window (scope §Specified)


@dataclass(frozen=True)
class InstanceResult:
    instance_id: str
    bucket: str  # infra | valid | task-failure
    passed: bool
    attempts: int

    @property
    def first_attempt(self) -> bool:
        return self.attempts == 1 and self.passed


@dataclass
class TuningRun:
    results: list[InstanceResult] = field(default_factory=list)

    @property
    def first_attempt_rate(self) -> float:
        return sum(1 for r in self.results if r.first_attempt) / len(self.results) if self.results else 0.0

    @property
    def multi_attempt_rate(self) -> float:
        return sum(1 for r in self.results if r.passed) / len(self.results) if self.results else 0.0


def load_tuning(manifest_path: Path = MANIFEST) -> list[dict]:
    """Tuning instances only. The sealed file is never touched here."""
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    tuning = manifest.get("tuning", [])
    if len(tuning) != 30:
        raise ValueError(f"expected 30 tuning instances, got {len(tuning)}")
    return tuning


def assert_tuning_only(instance_id: str, tuning: list[dict]) -> None:
    if instance_id not in {t["instance_id"] for t in tuning}:
        raise ValueError(f"{instance_id} is not a tuning instance (held-out or unknown) — refusing")


def fixture_runner(instance: dict) -> tuple[str, bool]:
    """Deterministic dry-run runner: passes when the hash of the id is even."""
    return "valid", hashlib.sha256(instance["instance_id"].encode()).hexdigest()[-1] in "02468"


def live_runner_factory(command: str) -> Callable[[dict], tuple[str, bool]]:
    def run(instance: dict) -> tuple[str, bool]:
        try:
            proc = subprocess.run(
                command.split() + [instance["instance_id"]],
                capture_output=True, text=True, timeout=3600, check=False,
            )
        except subprocess.TimeoutExpired:
            return "infra", False
        if proc.returncode not in (0, 1):
            return "infra", False
        return "valid", proc.returncode == 0

    return run


def run_tuning(runner: Callable[[dict], tuple[str, bool]], *, tuning: list[dict] | None = None) -> TuningRun:
    tuning = tuning if tuning is not None else load_tuning()
    out = TuningRun()
    for instance in tuning:
        assert_tuning_only(instance["instance_id"], tuning)
        attempts = 0
        while attempts < MAX_ATTEMPTS:
            attempts += 1
            bucket, passed = runner(instance)
            if bucket == "infra":
                break  # infra failures are not retried as task attempts
            if passed:
                out.results.append(InstanceResult(instance["instance_id"], "valid", True, attempts))
                break
        else:
            out.results.append(InstanceResult(instance["instance_id"], "task-failure", False, attempts))
            continue
        if not out.results or out.results[-1].instance_id != instance["instance_id"]:
            out.results.append(InstanceResult(instance["instance_id"], bucket, passed, attempts))
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--runner", default="", help="external runner command; instance_id appended")
    args = parser.parse_args()
    problems = verify()
    if problems:
        print(f"SEAL VERIFY FAILED: {problems}", file=sys.stderr)
        return 1
    if args.live:
        if not args.runner:
            print("--live requires --runner <command>", file=sys.stderr)
            return 2
        runner = live_runner_factory(args.runner)
    else:
        runner = fixture_runner
    run = run_tuning(runner)
    print(f"tuning instances: {len(run.results)} "
          f"first-attempt={run.first_attempt_rate:.2f} multi-attempt={run.multi_attempt_rate:.2f}")
    for r in run.results:
        print(f"  {r.instance_id} bucket={r.bucket} passed={r.passed} attempts={r.attempts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
