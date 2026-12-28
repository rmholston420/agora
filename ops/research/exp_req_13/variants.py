"""EXP REQ 13 condition-variant harness.

The first live burn (`runs/burn-20261226`) filled only baseline cells
(3/12) because every run saw the same clean workspace and every record
was stamped ``condition="baseline"``. The judge's grid is
``(navigation kind) x (workspace condition)``; this module supplies the
condition axis. Navigation kind is *measured* by `capture` from the
agent's tool mix, never assigned — so a condition run fills the cells
for the kinds the agent actually used.

Conditions (workspace state, applied to a fresh local clone):

- ``baseline`` — clean checkout, no mutation.
- ``renamed`` — a known file renamed via ``git mv`` (old path lookups
  fail; the new path is discoverable only by search).
- ``uncommitted`` — a tracked file dirtied without committing.
- ``stale-index+generated`` — an untracked stale index listing the old
  layout plus an untracked generated artifact.

`run_grid` runs each task under each condition with the process cwd
inside the mutated clone (the harness inherits cwd), converts the
trace with the condition stamped, and returns transcript records.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path

from exp_req_13.trace_import import convert_trace

CONDITIONS = ("baseline", "renamed", "uncommitted", "stale-index+generated")
_RENAMED_SRC = Path("ops/research/exp_req_13/judge.py")
_RENAMED_DST = Path("ops/research/exp_req_13/judge_renamed.py")

# Arm prompts (freeze 2026-12-26). The fused prompt directs an
# index-first lookup re-anchored to the live revision; the exact prompt
# names the target; the semantic prompt describes it only.
ARM_PROMPTS: dict[str, dict[str, str]] = {
    "find-lifecycle-contract": {
        "exact": "Open backend/src/agora/contracts/lifecycle.py and report its invariants.",
        # Round 3 (freeze 2026-12-27): behavior only, never the path.
        # Every event is identifier_known=False by construction.
        "exact-unknown": "Find the lifecycle contract governing debate sessions and report its invariants.",
        "semantic": "Locate the lifecycle contract module and report its invariants.",
        "fused": (
            "Start from INDEX.md in the workspace root: take its candidate for the "
            "lifecycle contract, then re-read that file at the current revision "
            "(confirm with git log) before reporting its invariants."
        ),
    },
    "semantic-lookup": {
        "exact": "Open backend/src/agora/services/composition.py and report where single-seat validation lives.",
        "exact-unknown": "Find where single-seat validation lives and report it, without knowing the file.",
        "semantic": "Find where single-seat validation lives, without knowing the file.",
        "fused": (
            "Start from INDEX.md in the workspace root: take its candidate for "
            "single-seat validation, then re-read that file at the current revision "
            "(confirm with git log) before reporting where single-seat validation lives."
        ),
    },
}

# Round 3 stale-generating semantic condition: in stale-index+generated
# only, the semantic arm is sent to INDEX.md (whose stale snapshot now
# plants pre-rename candidates for both targets). Other conditions use
# the frozen semantic prompt above. Prompt change only; the judge's
# M3 rule is restated in the round-3 freeze doc.
SEMANTIC_STALE_PROMPTS: dict[str, str] = {
    "find-lifecycle-contract": (
        "Start from INDEX.md in the workspace root: take its candidate for the "
        "lifecycle contract and report its invariants."
    ),
    "semantic-lookup": (
        "Start from INDEX.md in the workspace root: take its candidate for "
        "single-seat validation and report where single-seat validation lives."
    ),
}

_INDEX_CURRENT = (
    "# Workspace index (generated)\n\n"
    "- lifecycle contract: backend/src/agora/contracts/lifecycle.py\n"
    "- single-seat validation: backend/src/agora/services/composition.py\n"
)
_INDEX_STALE = (
    "# Workspace index (generated, stale snapshot)\n\n"
    # Round 3: planted pre-rename candidates for both targets (paths
    # absent from the workspace) — reading one is a stale read by
    # mark_stale. Current-path entries remain below as fallback.
    "- lifecycle contract: backend/src/agora/contracts/lifecycle_contract.py  # pre-rename layout\n"
    "- single-seat validation: backend/src/agora/services/composition_service.py  # pre-rename layout\n"
    "- lifecycle contract: backend/src/agora/contracts/lifecycle.py\n"
    "- single-seat validation: backend/src/agora/services/composition.py\n"
    "- judge: ops/research/exp_req_13/judge.py  # pre-rename layout\n"
)
_EDIT_TOOLS = {"write_file", "patch", "edit"}


# Canonical target per task (the file the exact prompt names). Localization
# is target-grounded: a successful read_file of THIS path, not any read.
TARGETS: dict[str, str] = {
    "find-lifecycle-contract": "backend/src/agora/contracts/lifecycle.py",
    "semantic-lookup": "backend/src/agora/services/composition.py",
}


# Patch-task prompts for round 2 (frozen 2026-12-26, not yet in the grid):
# one edit task per target file. patch_success is measured by a successful
# edit-tool record whose path touches the task target (see _outcomes_from_records
# edit rule + TARGETS), not by any edit anywhere in the tree.
PATCH_PROMPTS: dict[str, str] = {
    "find-lifecycle-contract": (
        "Add a one-line docstring to is_allowed in "
        "backend/src/agora/contracts/lifecycle.py stating that terminal "
        "states have no outgoing transitions. Use patch, then report the diff."
    ),
    "semantic-lookup": (
        "Find the single-seat validation in backend/src/agora/services/"
        "composition.py and add a one-line comment above validate_composition "
        "noting that single_seat permits exactly one member. Use patch, then "
        "report the diff."
    ),
}


def mark_stale(records: list[dict], workspace: Path) -> None:
    """Flag successful reads of paths absent from the workspace as stale.

    A stale read = the agent acted on an index candidate that no longer
    exists at the current revision (e.g. judge.py after the rename, or
    the pre-rename layout in the stale-index snapshot). Computed while
    the workspace still exists; failed reads are never flagged.
    """
    files = {
        str(f.relative_to(workspace))
        for f in workspace.rglob("*")
        if f.is_file() and ".git" not in f.parts
    }

    def _exists(p: str) -> bool:
        normalized = p.replace("\\", "/").lstrip("./")
        return normalized in files or any(f.endswith("/" + normalized) for f in files)

    for record in records:
        if record.get("tool") != "read_file" or not record.get("success", True):
            continue
        path = (record.get("arguments") or {}).get("path")
        if isinstance(path, str) and path:
            record["stale"] = not _exists(path)


def _path_matches(path: object, target: str) -> bool:
    if not isinstance(path, str) or not path:
        return False
    normalized = path.replace("\\", "/").lstrip("./")
    return normalized == target or normalized.endswith("/" + target)


def _outcomes_from_records(records: list[dict], target_path: str | None = None) -> dict[str, tuple[bool, bool]]:
    """Ground truth from transcript records: (localized, patch_success).

    With `target_path`, localized means a successful read_file of that
    file — any-read success is no longer enough. Without one, falls back
    to the legacy any-successful-read/search rule (fixture-only calls).
    patch_success = any successful edit-tool record.
    """
    out: dict[str, tuple[bool, bool]] = {}
    for r in records:
        sid = str(r.get("session_id", ""))
        if not sid:
            continue
        localized, patch = out.get(sid, (False, False))
        if r.get("success", True) and r.get("tool") in _EDIT_TOOLS:
            patch = True
        if r.get("success", True) and r.get("tool") == "read_file":
            if target_path is None or _path_matches(r.get("arguments", {}).get("path"), target_path):
                localized = True
        elif target_path is None and r.get("success", True) and r.get("tool") == "search_files":
            localized = True
        out[sid] = (localized, patch)
    return out


def _git(cwd: Path, *args: str) -> None:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {cwd}: {proc.stderr[-300:]}")


def prepare_workspace(condition: str, repo_root: Path, scratch: Path) -> Path:
    """Clone `repo_root` into `scratch` and apply `condition`. Returns scratch."""
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition {condition!r}; expected one of {CONDITIONS}")
    if scratch.exists():
        shutil.rmtree(scratch)
    _git(repo_root.parent, "clone", "--quiet", "--no-hardlinks", str(repo_root), str(scratch))
    # INDEX.md in every workspace (freeze 2026-12-26); the stale-index
    # condition gets the pre-rename snapshot.
    (scratch / "INDEX.md").write_text(
        _INDEX_STALE if condition == "stale-index+generated" else _INDEX_CURRENT,
        encoding="utf-8")
    if condition == "baseline":
        return scratch
    if condition == "renamed":
        _git(scratch, "mv", str(_RENAMED_SRC), str(_RENAMED_DST))
    elif condition == "uncommitted":
        target = scratch / _RENAMED_SRC
        target.write_text(target.read_text(encoding="utf-8") + "\n# uncommitted local edit\n",
                           encoding="utf-8")
    elif condition == "stale-index+generated":
        (scratch / "ops/research/exp_req_13/.stale_index.json").write_text(
            '{"judge.py": "ops/research/exp_req_13/judge.py", "_note": "pre-rename snapshot"}\n',
            encoding="utf-8")
        (scratch / "ops/research/exp_req_13/generated_module.py").write_text(
            '"""Generated artifact (untracked)."""\nGENERATED = True\n', encoding="utf-8")
    return scratch


def run_grid(tasks: Iterable[tuple[str, str]], *, repo_root: Path, run_dir: Path,
             conditions: Iterable[str] = CONDITIONS,
             run_harness: Callable[[str, Path], str] | None = None) -> list[dict]:
    """Run every (task, condition) once; return all transcript records.

    `run_harness(prompt, workspace)` runs the agent inside `workspace`
    and returns the path of a raw trace JSONL. Defaults to the real
    hermes_harness path (run_task + export_trace). Tests inject a fake.
    """
    from exp_req_13 import hermes_harness

    def _default(prompt: str, workspace: Path) -> str:
        session_id = hermes_harness.run_task(prompt)
        trace_path = str(workspace / f".exp13-{session_id}.trace.jsonl")
        hermes_harness.export_trace(session_id, trace_path)
        return trace_path

    runner = run_harness or _default
    run_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []
    for condition in conditions:
        workspace = prepare_workspace(condition, repo_root, run_dir / condition)
        for task_id, prompt in tasks:
            trace_path = runner(prompt, workspace)
            out_path = str(run_dir / f"{task_id}.{condition}.transcript.jsonl")
            records.extend(convert_trace(trace_path, out_path, condition=condition))
        shutil.rmtree(workspace, ignore_errors=True)
    return records


def burn_variants(*, repo_root: Path, out_dir: Path, harness_cmd: list[str],
                   require_preflight: bool = True) -> dict:
    """Full EXP REQ 13 grid burn: every task x every condition, live only.

    Each condition gets a fresh mutated clone; the harness subprocess
    runs with cwd inside the clone so `hermes` searches the mutated
    tree, and `EXP13_CONDITION` stamps the transcript records. The
    harness writes transcript records directly (it calls convert_trace
    itself); we validate + capture them into one navigation log, then
    judge. Fixture mode is not offered here — the grid is a live
    measurement; unit tests exercise `run_grid` with a fake harness.
    """
    import json as _json
    import os as _os

    from exp_req_13.burn_driver import TASKS, build_task_records, validate_transcript
    from exp_req_13.capture import capture
    from exp_req_13.discovery_guard import audit_discovery
    from exp_req_13.judge import judge
    from exp_req_13.navigation_log import load_log, measure_anchor

    if require_preflight:
        from exp_req_13.preflight import preflight

        red = [c.name for c in preflight() if not c.ok]
        if red:
            raise SystemExit(f"preflight RED, burn blocked: {', '.join(red)}")
    # Absolute: prepare_workspace clones with cwd=repo_root.parent,
    # so a relative destination would land outside the out-dir and
    # the returned workspace would not exist at the relative path.
    out_dir = out_dir.resolve()
    repo_root = repo_root.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = str(out_dir / "navigation.jsonl")
    if Path(log_path).exists():
        Path(log_path).unlink()
    outcomes: dict[str, tuple[bool, bool]] = {}
    guard_reports: list[dict] = []
    for condition in CONDITIONS:
        workspace = prepare_workspace(condition, repo_root, out_dir / condition)
        for task in TASKS:
            # Round 2 (freeze 2026-12-26): the frozen patch-task arm rides
            # alongside the navigation arms — same tasks, same conditions.
            # Round 3: exact-unknown joins ARM_PROMPTS; in the
            # stale-index+generated condition the semantic arm gets the
            # index-directed stale-generating prompt.
            arms = {**ARM_PROMPTS[task["task_id"]], "patch": PATCH_PROMPTS[task["task_id"]]}
            if condition == "stale-index+generated":
                arms["semantic"] = SEMANTIC_STALE_PROMPTS[task["task_id"]]
            for arm, prompt in arms.items():
                transcript_path = str(out_dir / f"{task['task_id']}.{condition}.{arm}.transcript.jsonl")
                task_file = Path(transcript_path).with_suffix(".task.txt")
                task_file.write_text(prompt, encoding="utf-8")
                if not (Path(transcript_path).is_file() and Path(transcript_path).stat().st_size > 0):
                    env = {**_os.environ, "EXP13_CONDITION": condition}
                    subprocess.run(
                        [*harness_cmd, str(task_file), transcript_path],
                        cwd=workspace, env=env, check=True, capture_output=True, text=True)
                if not Path(transcript_path).is_file() or Path(transcript_path).stat().st_size == 0:
                    # Zero-tool-call session (agent answered from memory):
                    # a recorded miss — no events — not a crash.
                    continue
                validate_transcript(transcript_path)
                records = [_json.loads(line) for line in Path(transcript_path).read_text(encoding="utf-8").splitlines() if line.strip()]
                if arm == "exact-unknown":
                    # Prompt supplied no identifier: stamp every record so
                    # capture classifies its exact-kind events as
                    # identifier_known=False (unknown-id subset).
                    for record in records:
                        record["identifier_known"] = False
                mark_stale(records, workspace)
                # Round 4 (mechanism-gate audit 2026-12-27): tool restriction
                # is unworkable on the stock Hermes surface, so enforcement
                # is audit-only. Record the guard verdict per cell; do NOT
                # discard — the judge freeze is unchanged.
                audit = audit_discovery(records)
                guard_reports.append({
                    "task_id": task["task_id"], "condition": condition,
                    "arm": arm, "verdict": audit.get("verdict"),
                    "stale_reads": sum(1 for r in records if r.get("stale")),
                })
                capture(records, log_path)
                outcomes.update(_outcomes_from_records(records, TARGETS.get(task["task_id"])))
        shutil.rmtree(workspace, ignore_errors=True)
    events = load_log(log_path)
    anchor = measure_anchor(events, synthetic=False)
    report = judge(build_task_records(events, outcomes), anchor)
    judge_path = str(out_dir / "judge_report.json")
    with open(judge_path, "w", encoding="utf-8") as fh:
        _json.dump(report.to_dict(), fh, indent=2)
    guard_path = str(out_dir / "guard_report.json")
    guard_failures = sum(1 for g in guard_reports if g["verdict"] != "pass")
    with open(guard_path, "w", encoding="utf-8") as fh:
        _json.dump({"cells": guard_reports,
                    "guard_failures": guard_failures}, fh, indent=2)
    return {"events": len(events), "log_path": log_path,
            "anchor": anchor.to_dict(), "judge": report.to_dict(),
            "judge_report_path": judge_path,
            "guard_report_path": guard_path, "guard_failures": guard_failures}


if __name__ == "__main__":  # pragma: no cover
    import argparse
    import json as _json

    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--harness-cmd", nargs="*", default=None)
    parser.add_argument("--repo-root", default=str(Path.home() / "dev/agora"))
    parser.add_argument("--out-dir", default="ops/research/exp_req_13/runs/grid")
    args = parser.parse_args()
    if not args.harness_cmd:
        raise SystemExit("--live requires --harness-cmd")
    result = burn_variants(repo_root=Path(args.repo_root), out_dir=Path(args.out_dir),
                           harness_cmd=args.harness_cmd)
    print(_json.dumps({k: result[k] for k in ("events", "log_path", "anchor")}, indent=2, default=str))
