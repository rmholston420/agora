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
    assert hermes_harness.run_task("find the contract", hermes=fake_hermes) == "local-test"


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
