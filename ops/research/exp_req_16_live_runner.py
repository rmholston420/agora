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
the seed dir, then the test patch applied and FAIL_TO_PASS /
PASS_TO_PASS run (eval_script if the record carries one, else
pytest-direct in the per-instance venv, built and validated at
`base_commit` first).
Exit codes: 0 = passed, 1 = judged failed, 2 = infra (the
tuning-run contract distinguishes infra from task failure).
Fixture engines exercise the full plumbing with zero model calls.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from collections.abc import Callable, Iterable
from pathlib import Path

from exp_req_16_instance_adapter import evaluate, load_manifest_instances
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
        "default engine is unwired: pass --live for the Hermes Agent "
        "driver (hermes -p coder -z in the seed dir + FAIL_TO_PASS/"
        "PASS_TO_PASS test execution), or inject an engine for fixture "
        "tests")


def run_instance(instance_id: str, *, engine: Engine = _unwired_engine,
                 live: bool = False, hermes_runner=None,
                 config: str | None = None,
                 seed_root: str | Path | None = None,
                 usage_file: str | Path | None = None,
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
        # Fresh seed per attempt: a retry must re-clone at base_commit.
        # materialize_seed refuses an existing dir, so a leftover seed
        # from attempt 1 used to turn every retry into infra.
        seed_dir = Path(seed_root or Path("/tmp/exp-req-16-seeds")) / \
            instance_id.replace("/", "_")
        if seed_dir.exists():
            shutil.rmtree(seed_dir, ignore_errors=True)
        task = prepare_task(record, seed_root or Path("/tmp/exp-req-16-seeds"),
                            url=url)
        if live:
            from exp_req_16_configs import extra_argv_for
            from exp_req_16_env import env_preset_for, setup_env, validate_env
            from exp_req_16_hermes_driver import make_engine, run_tests_default

            try:
                extra_argv = extra_argv_for(config) if config else ()
            except ValueError as exc:
                print(f"unknown --config: {exc}", file=sys.stderr)
                return "infra", False

            seed_dir = Path(task["source_path"])
            # Build + validate the per-instance env in the fresh seed
            # BEFORE Hermes edits anything. An invalid env is infra,
            # never a judged failure (fail-closed).
            try:
                preset = env_preset_for(record.instance_id)
                setup_env(seed_dir, **{k: v for k, v in preset.items()
                                       if k in ("python", "test_deps", "pins",
                                                "build_deps", "build_env",
                                                "refresh_ca_bundle")})
                report = validate_env(seed_dir, record)
            except Exception as exc:  # noqa: BLE001 -- fail-closed infra, diagnostic printed below
                print(f"env setup/validation failed for "
                      f"{record.instance_id}: {exc}", file=sys.stderr)
                return "infra", False
            if not report["valid"]:
                print(f"env validation invalid for {record.instance_id}: "
                      f"F2P {report['fail_to_pass_failed']}/"
                      f"{report['fail_to_pass_total']} failed, "
                      f"P2P {report['pass_to_pass_passing']}/"
                      f"{report['pass_to_pass_total']} passing",
                      file=sys.stderr)
                return "infra", False
            venv_python = seed_dir / ".venv" / "bin" / "python"
            engine = make_engine(
                record, hermes_runner=hermes_runner,
                run_tests=run_tests_default, python=str(venv_python),
                pytest_flags=preset.get("pytest_flags"),
                extra_argv=extra_argv, usage_file=usage_file)
        outcomes = engine(task)
        return "valid", evaluate(record, outcomes).resolved
    except Exception as exc:  # noqa: BLE001 -- fail-closed infra, diagnostic printed below
        # Fail-closed, but never silently: this broad catch was the
        # source of unexplainable attempt-1 infra rows.
        print(f"run_instance failed for {instance_id}: "
              f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return "infra", False


def main(argv: Iterable[str] = sys.argv[1:]) -> int:
    args = list(argv)
    live = "--live" in args
    args = [a for a in args if a != "--live"]
    config = None
    if "--config" in args:
        idx = args.index("--config")
        if idx + 1 >= len(args):
            print("usage: exp_req_16_live_runner [--live] [--config NAME] <instance_id>",
                  file=sys.stderr)
            return 2
        config, args = args[idx + 1], args[:idx] + args[idx + 2:]
    seed_root = None
    if "--seed-root" in args:
        idx = args.index("--seed-root")
        if idx + 1 >= len(args):
            print("usage: exp_req_16_live_runner [--live] [--config NAME] [--seed-root DIR] <instance_id>",
                  file=sys.stderr)
            return 2
        seed_root, args = Path(args[idx + 1]).expanduser(), args[:idx] + args[idx + 2:]
    usage_file = None
    if "--usage-file" in args:
        idx = args.index("--usage-file")
        if idx + 1 >= len(args):
            print("usage: exp_req_16_live_runner [--live] [--config NAME] [--seed-root DIR] [--usage-file PATH] <instance_id>",
                  file=sys.stderr)
            return 2
        usage_file, args = Path(args[idx + 1]).expanduser(), args[:idx] + args[idx + 2:]
    if len(args) != 1:
        print("usage: exp_req_16_live_runner [--live] [--config NAME] [--seed-root DIR] [--usage-file PATH] <instance_id>",
              file=sys.stderr)
        return 2
    bucket, passed = run_instance(args[0], live=live, config=config,
                                  seed_root=seed_root, usage_file=usage_file)
    if bucket == "infra":
        return 2
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
