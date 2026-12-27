import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from exp_req_13 import hermes_harness  # noqa: E402
from exp_req_13.harness_contract import validate_transcript  # noqa: E402

TRACE_LINE = {
    "sessionId": "local-test",
    "message": {
        "role": "assistant",
        "content": [{"type": "tool_use", "id": "c1", "name": "search_files",
                     "input": {"pattern": "ALLOWED_TRANSITIONS"}}],
    },
}
RESULT_LINE = {
    "message": {
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": "c1", "content": "hit\nexit 0"}],
    },
}


@pytest.fixture()
def fake_hermes(tmp_path):
    """A `hermes` stand-in: -z writes a usage file; export writes a trace."""
    script = tmp_path / "hermes"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "args = sys.argv[1:]\n"
        "if '-z' in args:\n"
        "    usage = args[args.index('--usage-file') + 1]\n"
        "    open(usage, 'w').write(json.dumps({'session_id': 'local-test'}))\n"
        "    print('done')\n"
        "elif 'export' in args:\n"
        "    open(args[-1], 'w').write("
        + repr(json.dumps(TRACE_LINE) + "\n" + json.dumps(RESULT_LINE) + "\n")
        + ")\n"
        "else:\n    sys.exit(3)\n"
    )
    script.chmod(0o755)
    return str(script)


def test_run_task_returns_session_id(fake_hermes):
    session_id, wall_ms = hermes_harness.run_task("find the contract", hermes=fake_hermes)
    assert session_id == "local-test"
    assert wall_ms >= 0


def test_main_writes_validated_transcript(tmp_path, fake_hermes, monkeypatch):
    _run_task, _export_trace = hermes_harness.run_task, hermes_harness.export_trace
    monkeypatch.setattr(hermes_harness, "run_task",
                        lambda prompt, **kw: _run_task(prompt, hermes=fake_hermes))
    monkeypatch.setattr(hermes_harness, "export_trace",
                        lambda sid, path, **kw: _export_trace(sid, path, hermes=fake_hermes))
    task = tmp_path / "task.txt"
    task.write_text("Locate the lifecycle contract module.")
    out = tmp_path / "transcript.jsonl"
    assert hermes_harness.main([str(task), str(out)]) == 0
    validate_transcript(str(out))
    record = json.loads(out.read_text())
    assert record["tool"] == "search_files"
    assert record["success"] is True


def test_main_rejects_bad_argc():
    assert hermes_harness.main(["only-one"]) == 2


def _make_state_db(path, rows):
    import sqlite3

    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT, "
                 "role TEXT, timestamp REAL, tool_name TEXT)")
    conn.executemany("INSERT INTO messages (session_id, role, timestamp, tool_name) VALUES (?,?,?,?)", rows)
    conn.commit()
    conn.close()


def test_fetch_event_durations_from_state_db(tmp_path):
    db = tmp_path / "state.db"
    _make_state_db(db, [
        ("local-test", "user", 100.0, None),
        ("local-test", "assistant", 105.0, None),
        ("local-test", "tool", 112.5, "read_file"),
        ("local-test", "tool", 120.0, "terminal"),
        ("other", "tool", 999.0, "read_file"),
    ])
    assert hermes_harness.fetch_event_durations("local-test", db) == [12500.0, 20000.0]


def test_fetch_event_durations_missing_db_returns_none(tmp_path):
    assert hermes_harness.fetch_event_durations("nope", tmp_path / "absent.db") is None


def test_fetch_event_durations_no_tool_rows_returns_none(tmp_path):
    db = tmp_path / "state.db"
    _make_state_db(db, [("local-test", "user", 100.0, None)])
    assert hermes_harness.fetch_event_durations("local-test", db) is None


def test_postprocess_stamps_wall_and_applies_aligned_durations(tmp_path):
    out = tmp_path / "t.jsonl"
    out.write_text(json.dumps({"tool": "read_file", "arguments": {}, "duration_ms": 0.0}) + "\n"
                   + json.dumps({"tool": "terminal", "arguments": {}, "duration_ms": 0.0}) + "\n")
    applied = hermes_harness._postprocess_transcript(str(out), session_wall_ms=42.5,
                                                     durations=[12500.0, 20000.0])
    assert applied is True
    recs = [json.loads(l) for l in out.read_text().splitlines()]
    assert [r["duration_ms"] for r in recs] == [12500.0, 20000.0]
    assert all(r["session_wall_ms"] == 42.5 for r in recs)
    validate_transcript(str(out))


def test_postprocess_count_mismatch_leaves_durations(tmp_path):
    out = tmp_path / "t.jsonl"
    out.write_text(json.dumps({"tool": "read_file", "arguments": {}, "duration_ms": 7.0}) + "\n")
    applied = hermes_harness._postprocess_transcript(str(out), session_wall_ms=1.0, durations=[1.0, 2.0])
    assert applied is False
    assert json.loads(out.read_text())["duration_ms"] == 7.0
