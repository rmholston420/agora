import json
from pathlib import Path

from exp_req_13.capture import capture, classify, import_transcript
from exp_req_13.navigation_log import NavKind, ReAnchorDepth, load_log, measure_anchor


def test_classify_exact_tools():
    e = classify({"tool": "read_file", "arguments": {}, "duration_ms": 12})
    assert e.kind is NavKind.EXACT and e.identifier_known
    e = classify({"tool": "terminal", "arguments": {"command": "rg foo ."}, "duration_ms": 5})
    assert e.kind is NavKind.EXACT


def test_classify_semantic_and_fused():
    e = classify({"tool": "web_search", "arguments": {"query": "x"}, "duration_ms": 400})
    assert e.kind is NavKind.SEMANTIC and not e.identifier_known
    e = classify({"tool": "index_lookup", "arguments": {}, "duration_ms": 30,
                  "reanchor_depth": "deep", "stale": False})
    assert e.kind is NavKind.FUSED and e.reanchor_depth is ReAnchorDepth.DEEP


def test_capture_roundtrip_and_anchor(tmp_path: Path):
    log = str(tmp_path / "nav.jsonl")
    records = [
        {"tool": "read_file", "arguments": {}, "duration_ms": 10, "success": True,
         "session_id": "s1", "condition": "baseline"}
        for _ in range(35)
    ]
    events = capture(records, log)
    assert len(events) == 35
    loaded = load_log(log)
    assert len(loaded) == 35
    anchor = measure_anchor(loaded)
    assert anchor.total_steps == 35
    # EXACT events are all "identifiable" per the contract; none stale.
    assert anchor.stale_rate == 0.0


def test_import_transcript(tmp_path: Path):
    src = tmp_path / "transcript.jsonl"
    src.write_text(json.dumps({"tool": "search_files", "arguments": {}, "duration_ms": 20}) + "\n")
    log = str(tmp_path / "nav.jsonl")
    events = import_transcript(str(src), log)
    assert events[0].kind is NavKind.EXACT
    assert len(load_log(log)) == 1
