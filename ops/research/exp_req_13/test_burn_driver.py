"""EXP REQ 13 burn driver tests: dry-run (fixture) only."""

from __future__ import annotations

import json
import subprocess

import pytest

from exp_req_13.burn_driver import TASKS, build_task_records, burn, run_fixture_task
from exp_req_13.judge import CONDITIONS, judge
from exp_req_13.navigation_log import (
    NavEvent,
    NavKind,
    ReAnchorDepth,
    load_log,
    measure_anchor,
)


def test_fixture_burn_measures_anchor(tmp_path):
    result = burn(out_dir=str(tmp_path))
    assert result["events"] == 5
    assert result["anchor"]["synthetic"] is True
    assert result["anchor"]["stale_steps"] == 1
    events = load_log(result["log_path"])
    assert len(events) == 5


def test_fixture_task_stamps_session_and_condition(tmp_path):
    log = str(tmp_path / "nav.jsonl")
    events = run_fixture_task(TASKS[0], log, session_id="s1")
    assert {e.session_id for e in events} == {"s1"}
    assert {e.condition for e in events} == {"fixture"}


def test_live_requires_harness_cmd(tmp_path):
    with pytest.raises(SystemExit):
        burn(live=True, out_dir=str(tmp_path))


def test_live_harness_invoked(tmp_path, monkeypatch):
    def fake_run(cmd, **kwargs):
        transcript = cmd[-1]
        with open(transcript, "w", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "tool": "read_file",
                        "arguments": {"path": "x.py"},
                        "duration_ms": 10.0,
                        "success": True,
                        "session_id": "live-1",
                        "condition": "baseline",
                    }
                )
                + "\n"
            )
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr("exp_req_13.burn_driver.subprocess.run", fake_run)
    result = burn(live=True, harness_cmd=["fake-harness"], out_dir=str(tmp_path),
                  require_preflight=False)  # harness-invocation test, not preflight
    assert result["events"] == 2
    assert result["anchor"]["synthetic"] is False


def test_fixture_burn_writes_incomplete_judge_report(tmp_path):
    result = burn(out_dir=str(tmp_path))
    assert result["judge"]["flip"] == "INCOMPLETE"
    assert result["judge"]["missing_cells"]  # fixture tasks are not a 3x4 grid
    with open(result["judge_report_path"], encoding="utf-8") as fh:
        assert json.load(fh) == result["judge"]


def test_build_task_records_full_grid_judges():
    def ev(kind, *, cond, stale, ttff):
        return NavEvent(
            kind=kind,
            identifier_known=False,
            stale=stale,
            reanchor_depth=ReAnchorDepth.DEEP if kind is NavKind.FUSED else ReAnchorDepth.NONE,
            ttff_ms=ttff,
            condition=cond,
            session_id=f"{kind.value}-{cond}",
        )

    events = []
    for cond in CONDITIONS:
        events.append(ev(NavKind.EXACT, cond=cond, stale=False, ttff=800.0))
        # Round 3: identifier_known=True EXACT event populates the
        # exact arm; the known=False one populates exact-unknown.
        events.append(
            NavEvent(
                kind=NavKind.EXACT,
                identifier_known=True,
                stale=False,
                reanchor_depth=ReAnchorDepth.NONE,
                ttff_ms=800.0,
                condition=cond,
                session_id=f"exact-known-{cond}",
            )
        )
        events.append(ev(NavKind.SEMANTIC, cond=cond, stale=True, ttff=200.0))
        events.append(ev(NavKind.FUSED, cond=cond, stale=True, ttff=300.0))
    anchor = measure_anchor(events, synthetic=True)
    report = judge(build_task_records(events), anchor)
    assert report.missing_cells == []
    assert report.metrics["fused"].ttff_unknown_s == 0.3
    assert report.flip != "INCOMPLETE"


def test_live_without_harness_cmd_blocked(tmp_path):
    with pytest.raises(SystemExit, match="requires --harness-cmd"):
        burn(live=True, harness_cmd=None, out_dir=str(tmp_path))


def test_live_blocked_on_preflight_red(tmp_path, monkeypatch):
    from exp_req_13.preflight import Check
    monkeypatch.setattr("exp_req_13.preflight.preflight",
                        lambda: [Check(":8090 healthy", True), Check("no replication_fire running", False)])
    with pytest.raises(SystemExit, match="preflight RED.*replication_fire"):
        burn(live=True, harness_cmd=["python3", "harness"], out_dir=str(tmp_path))


def test_live_preflight_green_proceeds_to_harness(tmp_path, monkeypatch):
    from exp_req_13.preflight import Check
    monkeypatch.setattr("exp_req_13.preflight.preflight",
                        lambda: [Check("all", True)])
    with pytest.raises((SystemExit, FileNotFoundError)):
        burn(live=True, harness_cmd=["nonexistent-harness-xyz"], out_dir=str(tmp_path))


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
