"""EXP REQ 13 burn driver: task -> transcript -> anchor.

The capture layer (`capture.py`) classifies tool calls; this
driver runs a task against a coding-agent harness and records
the transcript in the JSONL shape `import_transcript` consumes,
then measures the calibration anchor with
`navigation_log.measure_anchor`.

Two modes:

- ``--dry-run`` (default): uses a scripted fixture transcript —
  zero GPU, zero agent. Proves the pipeline end to end.
- ``--live``: requires a harness command that takes a task file
  and writes a JSONL transcript to a path. The harness is an
  external coding agent (Hermes/coder); this driver never
  imports or spawns a model directly. Fire-gated by the caller
  (exclusive :8090 window + the EXP REQ 13 pre-flight).

Transcript records are emitted exactly as `capture.py`
documents; `stale` is set only when the harness reports it
explicitly — the driver never infers staleness.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from exp_req_13.capture import capture, import_transcript
from exp_req_13.harness_contract import validate_transcript
from exp_req_13.judge import TaskRecord, judge
from exp_req_13.navigation_log import NavEvent, NavKind, load_log, measure_anchor

_ARM_BY_KIND = {NavKind.EXACT: "exact", NavKind.SEMANTIC: "semantic", NavKind.FUSED: "fused"}


def build_task_records(
    events: list[NavEvent],
    outcomes: dict[str, tuple[bool, bool]] | None = None,
) -> list[TaskRecord]:
    """Group NavEvents into TaskRecords keyed by (arm, condition, session_id).

    Arm is measured from the event kind (navigation_log contract).
    Round-3 refinement: an EXACT-kind event with
    ``identifier_known=False`` belongs to the ``exact-unknown``
    arm (prompt gave no identifier); one with it True is ``exact``.
    `outcomes` maps session_id -> (localized, patch_success). When a session
    has no recorded outcome, `localized` defaults to "any successful event"
    and `patch_success` defaults to False — callers with ground truth must
    pass outcomes explicitly; the judge stays INCOMPLETE until the grid is
    complete, so defaults never fabricate a verdict on a partial battery.
    """
    outcomes = outcomes or {}
    sessions: dict[tuple[str, str, str], list[NavEvent]] = {}
    for e in events:
        if e.kind is NavKind.EXACT:
            arm = "exact-unknown" if not e.identifier_known else "exact"
        else:
            arm = _ARM_BY_KIND.get(e.kind)
        if arm is None:
            continue
        sessions.setdefault((arm, e.condition, e.session_id), []).append(e)
    records: list[TaskRecord] = []
    for (arm, condition, session_id), evs in sessions.items():
        localized, patch_success = outcomes.get(
            session_id, (any(e.success for e in evs), False)
        )
        records.append(
            TaskRecord(
                arm=arm,
                condition=condition,
                localized=localized,
                patch_success=patch_success,
                index_cost_units=0.0,  # measured separately by the battery; driver has no cost model
                events=tuple(evs),
            )
        )
    return records

# Fixed task set: small, deterministic, navigation-heavy.
TASKS: tuple[dict, ...] = (
    {
        "task_id": "find-lifecycle-contract",
        "prompt": "Locate the lifecycle contract module and report its invariants.",
        "fixture_records": [
            {"tool": "search_files", "arguments": {"pattern": "ALLOWED_TRANSITIONS"}, "duration_ms": 120.0, "success": True},
            {"tool": "read_file", "arguments": {"path": "backend/src/agora/contracts/lifecycle.py"}, "duration_ms": 40.0, "success": True},
            {"tool": "terminal", "arguments": {"command": "git log --oneline -3"}, "duration_ms": 90.0, "success": True},
        ],
    },
    {
        "task_id": "semantic-lookup",
        "prompt": "Find where single-seat validation lives, without knowing the file.",
        "fixture_records": [
            {"tool": "web_search", "arguments": {"query": "single_seat validation agora"}, "duration_ms": 800.0, "success": True},
            {"tool": "read_file", "arguments": {"path": "backend/src/agora/services/composition.py"}, "duration_ms": 35.0, "success": True, "stale": True},
        ],
    },
)


def run_fixture_task(task: dict, log_path: str, *, session_id: str) -> list:
    records = [
        {**r, "session_id": session_id, "condition": "fixture"} for r in task["fixture_records"]
    ]
    return capture(records, log_path)


def run_live_task(task: dict, harness_cmd: list[str], transcript_path: str, log_path: str) -> list:
    task_file = Path(transcript_path).with_suffix(".task.txt")
    task_file.write_text(task["prompt"], encoding="utf-8")
    subprocess.run(
        [*harness_cmd, str(task_file), transcript_path],
        check=True,
        capture_output=True,
        text=True,
    )
    validate_transcript(transcript_path)  # fail before any event is written
    return import_transcript(transcript_path, log_path)


def burn(*, live: bool = False, harness_cmd: list[str] | None = None, out_dir: str,
         require_preflight: bool = True) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if live:
        if not harness_cmd:
            raise SystemExit("--live requires --harness-cmd")
        if require_preflight:
            from exp_req_13.preflight import preflight
            red = [c.name for c in preflight() if not c.ok]
            if red:
                raise SystemExit(f"preflight RED, burn blocked: {', '.join(red)}")
    log_path = str(out / "navigation.jsonl")
    for task in TASKS:
        if live:
            if not harness_cmd:
                raise SystemExit("--live requires --harness-cmd")
            run_live_task(task, harness_cmd, str(out / f"{task['task_id']}.transcript.jsonl"), log_path)
        else:
            run_fixture_task(task, log_path, session_id=f"fixture-{task['task_id']}")
    events = load_log(log_path)
    anchor = measure_anchor(events, synthetic=not live)
    report = judge(build_task_records(events), anchor)
    judge_path = str(out / "judge_report.json")
    with open(judge_path, "w", encoding="utf-8") as fh:
        json.dump(report.to_dict(), fh, indent=2)
    return {
        "events": len(events),
        "log_path": log_path,
        "anchor": anchor.to_dict(),
        "judge": report.to_dict(),
        "judge_report_path": judge_path,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--harness-cmd", nargs="*", default=None)
    parser.add_argument("--out-dir", default="ops/research/exp_req_13/runs/local")
    args = parser.parse_args()
    result = burn(live=args.live, harness_cmd=args.harness_cmd, out_dir=args.out_dir)
    print(json.dumps({"events": result["events"], "log_path": result["log_path"], "anchor": result["anchor"]}, indent=2, default=str))


if __name__ == "__main__":
    main()
