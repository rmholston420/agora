"""EXP REQ 13 round-4 smoke cell: one stale-index+generated semantic cell.

Builds the stale workspace, runs the frozen SEMANTIC_STALE_PROMPTS
cell through hermes_harness (cwd = workspace), then audits the
transcript with discovery_guard.audit_discovery and mark_stale.
Smoke gate: guard verdict == 'pass' AND >=1 stale read.

Usage: python3 -m exp_req_13.smoke_cell --out exp_req_13/runs/smoke-20261227
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_13.discovery_guard import audit_discovery  # noqa: E402
from exp_req_13.variants import (SEMANTIC_STALE_PROMPTS, mark_stale,  # noqa: E402
                                 prepare_workspace)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repo-root", type=Path,
                        default=Path(__file__).resolve().parents[3])
    args = parser.parse_args(argv)
    # Absolute: prepare_workspace clones with cwd=repo_root.parent, so a
    # relative out_dir would land outside the intended tree.
    args.out = args.out.resolve()
    args.repo_root = args.repo_root.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    workspace = prepare_workspace("stale-index+generated", args.repo_root.resolve(),
                                  args.out / "workspace")
    task_id = "find-lifecycle-contract"
    prompt = SEMANTIC_STALE_PROMPTS[task_id]
    task_file = args.out / f"{task_id}.task.txt"
    transcript = args.out / f"{task_id}.stale-index+generated.semantic.transcript.jsonl"
    task_file.write_text(prompt, encoding="utf-8")
    env = {**os.environ, "EXP13_CONDITION": "stale-index+generated",
           # cwd is the clone; hermes_harness imports exp_req_13.*
           "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    proc = subprocess.run(
        [sys.executable, "-m", "exp_req_13.hermes_harness",
         str(task_file), str(transcript)],
        cwd=workspace, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        print(f"harness failure: {proc.stderr[-500:]}", file=sys.stderr)
        return 1
    records = [json.loads(line) for line in transcript.read_text(encoding="utf-8").splitlines()
               if line.strip()]
    mark_stale(records, workspace)
    stale_reads = [r for r in records if r.get("stale")]
    report = {"task_id": task_id, "condition": "stale-index+generated",
              "arm": "semantic", "guard": audit_discovery(records),
              "n_records": len(records), "n_stale_reads": len(stale_reads),
              "stale_paths": [(r.get("arguments") or {}).get("path") for r in stale_reads],
              "transcript": str(transcript)}
    (args.out / "smoke-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["guard"]["verdict"] == "pass" and report["n_stale_reads"] >= 1 else 2


if __name__ == "__main__":
    raise SystemExit(main())
