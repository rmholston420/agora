"""EXP REQ 13 burn driver tests: dry-run (fixture) only."""

from __future__ import annotations

import json
import subprocess

import pytest

from exp_req_13.burn_driver import TASKS, burn, run_fixture_task
from exp_req_13.navigation_log import load_log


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
    result = burn(live=True, harness_cmd=["fake-harness"], out_dir=str(tmp_path))
    assert result["events"] == 2
    assert result["anchor"]["synthetic"] is False


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
