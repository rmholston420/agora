"""EXP REQ 16 — tuning-run scaffold (30 tuning instances only).

Drives the tuning half of the frozen 40-task manifest against the
Hermes Agent live runner (`exp_req_16_live_runner --live`).
The held-out 10 are sealed: this module never opens the sealed file,
never reads held-out ids, and refuses any instance_id not present in
the manifest's ``tuning`` list. Fire is gated: without ``--live`` it runs
a fixture runner (zero containers, zero GPU) and proves the plumbing.
The runner contract is exit 0 = pass, 1 = judged fail, 2/other =
infra (never retried as a task attempt).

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
from exp_req_16_verify import MANIFEST, verify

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


def live_runner_factory(command: str, *, usage_dir: str | Path | None = None) -> Callable[[dict], tuple[str, bool]]:
    """Map the live runner's exit contract: 0=pass, 1=judged fail,
    anything else=infra. Exit 1 MUST be 'task-failure' (retryable),
    not 'valid' with passed=False — the old mapping made every
    judged failure retry into a FileExistsError infra. When
    `usage_dir` is set, each attempt appends `--usage-file
    <usage_dir>/<instance_id>.<attempt>.json` so token capture
    lands per attempt (a retry must not overwrite attempt 1)."""
    attempts: dict[str, int] = {}

    def run(instance: dict) -> tuple[str, bool]:
        argv = command.split()
        if usage_dir is not None:
            attempts[instance["instance_id"]] = attempts.get(instance["instance_id"], 0) + 1
            usage_path = Path(usage_dir).expanduser() / (
                f"{instance['instance_id'].replace('/', '_')}"
                f".{attempts[instance['instance_id']]}.json")
            usage_path.parent.mkdir(parents=True, exist_ok=True)
            argv += ["--usage-file", str(usage_path)]
        try:
            proc = subprocess.run(
                argv + [instance["instance_id"]],
                capture_output=True, text=True, timeout=3600, check=False,
            )
        except subprocess.TimeoutExpired:
            print(f"runner timed out: {instance['instance_id']}", flush=True)
            return "infra", False
        # Retain diagnostics: without this the per-instance log had
        # only summary lines and infra causes were unrecoverable.
        for label, text in (("stdout", proc.stdout), ("stderr", proc.stderr)):
            tail = (text or "")[-2000:]
            if tail.strip():
                print(f"--- {instance['instance_id']} {label} (rc={proc.returncode}) ---\n"
                      f"{tail}", flush=True)
        if proc.returncode == 0:
            return "valid", True
        if proc.returncode == 1:
            return "task-failure", False
        return "infra", False

    return run


def run_tuning(runner: Callable[[dict], tuple[str, bool]], *, tuning: list[dict] | None = None,
               max_attempts: int = MAX_ATTEMPTS, limit: int | None = None,
               on_result: Callable[[InstanceResult], None] | None = None) -> TuningRun:
    tuning = tuning if tuning is not None else load_tuning()
    if limit is not None:
        tuning = tuning[:limit]
    out = TuningRun()

    def _record(result: InstanceResult) -> None:
        out.results.append(result)
        if on_result is not None:
            on_result(result)
    for instance in tuning:
        assert_tuning_only(instance["instance_id"], tuning)
        attempts = 0
        while attempts < max_attempts:
            attempts += 1
            bucket, passed = runner(instance)
            if bucket == "infra":
                break  # infra failures are not retried as task attempts
            if passed:
                _record(InstanceResult(instance["instance_id"], "valid", True, attempts))
                break
        else:
            _record(InstanceResult(instance["instance_id"], "task-failure", False, attempts))
            continue
        if not out.results or out.results[-1].instance_id != instance["instance_id"]:
            _record(InstanceResult(instance["instance_id"], bucket, passed, attempts))
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--runner", default="", help="external runner command; instance_id appended")
    parser.add_argument("--max-attempts", type=int, default=MAX_ATTEMPTS,
                        help="task-failure retry window (infra never retried)")
    parser.add_argument("--limit", type=int, default=None,
                        help="fire only the first N tuning instances (bounded smoke; omit for the full 30)")
    parser.add_argument("--out", default="",
                        help="JSON artifact path; rewritten after each instance so a killed run keeps progress")
    parser.add_argument("--config", default="",
                        help="config name recorded in the --out artifact")
    parser.add_argument("--usage-dir", default="",
                        help="per-attempt hermes --usage-file JSONs land here as <instance>.<attempt>.json")
    args = parser.parse_args()
    problems = verify()
    if problems:
        print(f"SEAL VERIFY FAILED: {problems}", file=sys.stderr)
        return 1
    if args.live:
        if not args.runner:
            print("--live requires --runner <command>", file=sys.stderr)
            return 2
        runner = live_runner_factory(args.runner, usage_dir=args.usage_dir or None)
    else:
        runner = fixture_runner
    collected: list[InstanceResult] = []

    def on_result(result: InstanceResult) -> None:
        collected.append(result)
        print(f"  {result.instance_id} bucket={result.bucket} "
              f"passed={result.passed} attempts={result.attempts}", flush=True)
        if args.out:
            payload = {"config": args.config, "results": [
                {"instance_id": r.instance_id, "bucket": r.bucket,
                 "passed": r.passed, "attempts": r.attempts}
                for r in collected]}
            Path(args.out).write_text(json.dumps(payload, indent=2), encoding="utf-8")

    run = run_tuning(runner, max_attempts=args.max_attempts, limit=args.limit,
                     on_result=on_result)
    print(f"tuning instances: {len(run.results)} "
          f"first-attempt={run.first_attempt_rate:.2f} multi-attempt={run.multi_attempt_rate:.2f}",
          flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
