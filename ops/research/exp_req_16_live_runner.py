"""EXP REQ 16 — live runner (the `--runner <command> <instance_id>` glue).

`exp_req_16_tuning_run.py --live --runner <this> <instance_id>` expects
exit 0 = instance passed, 1 = instance failed (tests judged), anything
else = infra failure. This module does every Agora-side step:

  manifest identity lookup (tuning set only; held-out seal never opened)
    -> full-record lookup in a local SWE-bench JSONL dataset
    -> load_instance -> materialize_seed -> instance_to_task
    -> engine(task) -> per-test outcomes -> evaluate()

The frozen manifest pins only identity fields (instance_id, repo,
base_commit, version) — problem_statement / FAIL_TO_PASS / PASS_TO_PASS
come from the dataset at fire time. The engine is an injected callable
(task dict -> {test_name: bool}); the default engine fails closed.
With --live the engine is the Hermes Agent driver
(`exp_req_16_hermes_driver.make_engine`): `hermes -p coder -z` in
the seed dir, then the test patch applied and the instance's
`eval_script` run for FAIL_TO_PASS / PASS_TO_PASS outcomes.
Exit codes: 0 = passed, 1 = judged failed, 2 = infra (the
tuning-run contract distinguishes infra from task failure).
Fixture engines exercise the full plumbing with zero model calls.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Callable, Iterable

from exp_req_16_instance_adapter import evaluate, load_instance, load_manifest_instances
from exp_req_16_seed import prepare_task

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "docs" / "research" / "exp-req-16-manifest.json"
DEFAULT_DATASET = Path(os.environ.get(
    "EXP_REQ_16_DATASET", ROOT / "data" / "swe-bench.jsonl"))

Engine = Callable[[dict], dict]


def load_tuning_ids(manifest_path: Path = MANIFEST) -> set[str]:
    data = json.loads(Path(manifest_path).read_text())
    return {rec["instance_id"] for rec in data["tuning"]}


def _unwired_engine(task: dict) -> dict:
    raise RuntimeError(
        "default engine is unwired: the Hermes Agent driver "
        "(hermes -p coder -z in the seed dir + FAIL_TO_PASS/PASS_TO_PASS "
        "test execution) is not built yet; this runner accepts an "
        "injected engine for fixture tests")


def run_instance(instance_id: str, *, engine: Engine = _unwired_engine,
                 live: bool = False, hermes_runner=None,
                 seed_root: str | Path | None = None,
                 url: str | None = None,
                 manifest_path: Path = MANIFEST,
                 dataset_path: str | Path | None = DEFAULT_DATASET) -> tuple[str, bool]:
    """Return (bucket, passed): bucket in {'infra', 'valid'}."""
    try:
        if instance_id not in load_tuning_ids(manifest_path):
            return "infra", False  # not in the frozen tuning set
        if not dataset_path or not Path(dataset_path).is_file():
            return "infra", False  # no local full-record dataset
        record = next((i for i in load_manifest_instances(dataset_path)
                       if i.instance_id == instance_id), None)
        if record is None:
            return "infra", False  # tuning id absent from dataset
        task = prepare_task(record, seed_root or Path("/tmp/exp-req-16-seeds"),
                            url=url)
        if live:
            from exp_req_16_hermes_driver import make_engine, run_tests_default

            venv_python = Path(task["source_path"]) / ".venv" / "bin" / "python"
            engine = make_engine(
                record, hermes_runner=hermes_runner,
                run_tests=run_tests_default,
                python=str(venv_python) if venv_python.is_file() else None)
        outcomes = engine(task)
        return "valid", evaluate(record, outcomes).resolved
    except Exception:
        return "infra", False


def main(argv: Iterable[str] = sys.argv[1:]) -> int:
    args = list(argv)
    live = "--live" in args
    args = [a for a in args if a != "--live"]
    if len(args) != 1:
        print("usage: exp_req_16_live_runner [--live] <instance_id>",
              file=sys.stderr)
        return 2
    bucket, passed = run_instance(args[0], live=live)
    if bucket == "infra":
        return 2
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
