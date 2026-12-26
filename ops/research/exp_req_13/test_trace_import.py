import json

from exp_req_13.trace_import import convert_trace


def _trace(tmp_path, lines):
    path = tmp_path / "trace.jsonl"
    path.write_text("".join(json.dumps(o) + "\n" for o in lines), encoding="utf-8")
    return str(path)


def test_convert_trace_pairs_tool_results_and_success(tmp_path):
    lines = [
        {"sessionId": "s1", "message": {"content": [
            {"type": "tool_use", "id": "c1", "name": "terminal", "input": {"command": "echo hi"}},
        ]}},
        {"sessionId": "s1", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "c1", "content": "hi\nexit 0"},
        ]}},
        {"sessionId": "s1", "message": {"content": [
            {"type": "tool_use", "id": "c2", "name": "write_file", "input": {"path": "/tmp/x"}},
        ]}},
        {"sessionId": "s1", "message": {"content": [
            {"type": "tool_result", "tool_use_id": "c2", "content": "boom exit 1"},
        ]}},
    ]
    out = tmp_path / "transcript.jsonl"
    records = convert_trace(_trace(tmp_path, lines), str(out))
    assert [r["tool"] for r in records] == ["terminal", "write_file"]
    assert records[0]["success"] is True
    assert records[1]["success"] is False
    assert records[0]["session_id"] == "s1"
    assert "stale" not in records[0]  # never inferred
    assert len(out.read_text().splitlines()) == 2


def test_convert_trace_duration_ms_from_first_line(tmp_path):
    lines = [
        {"sessionId": "s1", "timestamp": "2026-12-26T20:00:00.000Z",
         "message": {"content": [{"type": "text", "text": "prompt"}]}},
        {"sessionId": "s1", "timestamp": "2026-12-26T20:00:12.500Z",
         "message": {"content": [
             {"type": "tool_use", "id": "c1", "name": "read_file", "input": {"path": "/x"}},
         ]}},
        {"sessionId": "s1", "timestamp": "2026-12-26T20:00:13.000Z",
         "message": {"content": [
             {"type": "tool_result", "tool_use_id": "c1", "content": "ok"},
         ]}},
        {"sessionId": "s1", "timestamp": "2026-12-26T20:00:20.000Z",
         "message": {"content": [
             {"type": "tool_use", "id": "c2", "name": "read_file", "input": {"path": "/y"}},
         ]}},
    ]
    records = convert_trace(_trace(tmp_path, lines), str(tmp_path / "t.jsonl"))
    assert records[0]["duration_ms"] == 12500.0  # prompt -> first tool_use (TTFF)
    assert records[1]["duration_ms"] == 20000.0
    assert records[0]["timestamp"] == "2026-12-26T20:00:12.500000+00:00"


def test_real_export_probe():
    """Smoke against the verified real export (skipped if absent)."""
    import pytest

    probe = "/tmp/trace-probe.jsonl"
    import os

    if not os.path.exists(probe):
        pytest.skip("probe export not present")
    records = convert_trace(probe, "/tmp/trace-probe-transcript.jsonl")
    assert len(records) >= 40
    assert all(r["tool"] for r in records)
