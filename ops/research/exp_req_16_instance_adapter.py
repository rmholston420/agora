"""EXP REQ 16 — SWE-bench instance adapter + evaluation core.

Unblocks the tuning-run fire (Blocker 1, surveyed 2026-12-25):
maps a SWE-bench instance (JSONL record) onto the Hermes Agent
driver's task contract (`task_id`, `prompt`, `source_path`), and
evaluates a finished run from per-test pass/fail outcomes using
FAIL_TO_PASS / PASS_TO_PASS.

Agora's only agent is Hermes Agent — no OpenHands, no mini-swe.
The driver runs `hermes -p coder -z <prompt>` with cwd at the seed
dir (same harness pattern as EXP REQ 13), then applies the test
patch and runs FAIL_TO_PASS / PASS_TO_PASS in that dir.

Pure functions only: no containers, no GPU, no model calls. The
seed dir must contain the repo at `base_commit`; materializing it
is the caller's job (fixture here uses a synthetic dir).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED_FIELDS = ("instance_id", "repo", "base_commit", "problem_statement",
                   "FAIL_TO_PASS", "PASS_TO_PASS")


@dataclass(frozen=True)
class Instance:
    instance_id: str
    repo: str
    base_commit: str
    problem_statement: str
    fail_to_pass: tuple[str, ...]
    pass_to_pass: tuple[str, ...]
    patch: str = ""
    test_patch: str = ""
    eval_script: str = ""


def _as_str_list(value, field: str, instance_id: str) -> tuple[str, ...]:
    """SWE-bench records carry FAIL_TO_PASS/PASS_TO_PASS either as a
    list or as a JSON-encoded string of one (datasets-server returns
    the string form). Decode both; fail-closed on anything else."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"instance {instance_id}: {field} is not valid JSON: {exc}"
            ) from exc
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(
            f"instance {instance_id}: {field} must be a list of test ids")
    return tuple(value)


def load_instance(record: dict) -> Instance:
    """Validate a raw SWE-bench JSONL record. Fail-closed on any
    missing required field — a malformed instance must never run."""
    missing = [f for f in REQUIRED_FIELDS if f not in record]
    if missing:
        raise ValueError(f"instance {record.get('instance_id', '?')}: "
                         f"missing fields {missing}")
    iid = str(record["instance_id"])
    return Instance(
        instance_id=iid,
        repo=str(record["repo"]),
        base_commit=str(record["base_commit"]),
        problem_statement=str(record["problem_statement"]),
        fail_to_pass=_as_str_list(record["FAIL_TO_PASS"], "FAIL_TO_PASS", iid),
        pass_to_pass=_as_str_list(record["PASS_TO_PASS"], "PASS_TO_PASS", iid),
        patch=str(record.get("patch", "")),
        test_patch=str(record.get("test_patch", "")),
        eval_script=str(record.get("eval_script", "")),
    )


def instance_to_task(instance: Instance, seed_dir: str | Path) -> dict:
    """Hermes-driver task dict. `source_path` is the seed dir the
    driver runs `hermes -p coder -z` in; `prompt` is the problem
    statement with the SWE-bench conventions stated explicitly."""
    return {
        "task_id": instance.instance_id,
        "source_path": str(seed_dir),
        "prompt": (
            f"Repository: {instance.repo} @ {instance.base_commit}\n\n"
            f"{instance.problem_statement}\n\n"
            "Fix the issue in the repository. Do not modify tests. "
            "When the fix is complete, stop and summarize the change."
        ),
    }


@dataclass
class Evaluation:
    resolved: bool
    fail_to_pass: dict[str, bool] = field(default_factory=dict)
    pass_to_pass: dict[str, bool] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


def evaluate(instance: Instance, test_outcomes: dict[str, bool]) -> Evaluation:
    """Resolve iff every FAIL_TO_PASS test passes AND every
    PASS_TO_PASS test still passes. A required test with no
    outcome recorded is a failure with an explicit reason —
    absence of evidence is not a pass."""
    ev = Evaluation(resolved=False)
    for name in instance.fail_to_pass:
        passed = bool(test_outcomes.get(name, False))
        ev.fail_to_pass[name] = passed
        if name not in test_outcomes:
            ev.reasons.append(f"FAIL_TO_PASS {name}: no outcome recorded")
        elif not passed:
            ev.reasons.append(f"FAIL_TO_PASS {name}: failed")
    for name in instance.pass_to_pass:
        passed = bool(test_outcomes.get(name, False))
        ev.pass_to_pass[name] = passed
        if name not in test_outcomes:
            ev.reasons.append(f"PASS_TO_PASS {name}: no outcome recorded")
        elif not passed:
            ev.reasons.append(f"PASS_TO_PASS {name}: regressed")
    ev.resolved = not ev.reasons and bool(instance.fail_to_pass)
    return ev


def load_manifest_instances(path: str | Path) -> list[Instance]:
    """Read a JSONL of SWE-bench records. Order preserved; the
    frozen manifest pins which instance_ids are the tuning set."""
    instances = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            instances.append(load_instance(json.loads(line)))
    return instances
