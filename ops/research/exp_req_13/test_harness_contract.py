"""EXP REQ 13 harness-contract tests: validator + reference shim."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exp_req_13.burn_driver import burn  # noqa: E402
from exp_req_13.harness_contract import (  # noqa: E402
    TranscriptError,
    reference_harness,
    validate_transcript,
)


def _write(tmp_path: Path, text: str) -> Path:
    p = tmp_path / "t.jsonl"
    p.write_text(text, encoding="utf-8")
    return p


def test_valid_transcript_passes(tmp_path):
    p = _write(tmp_path, '{"tool": "read_file", "arguments": {"path": "x.py"}, "duration_ms": 1.0, "stale": true}\n')
    assert validate_transcript(p)[0]["stale"] is True


@pytest.mark.parametrize("bad", [
    'not json\n',
    '{"tool": "read_file"}\n',                                  # missing arguments
    '{"tool": "", "arguments": {}}\n',                           # empty tool
    '{"tool": "read_file", "arguments": []}\n',                  # arguments not object
    '{"tool": "read_file", "arguments": {}, "surprise": 1}\n',   # unknown key
    '{"tool": "read_file", "arguments": {}, "stale": "yes"}\n',  # stale not bool
    '',                                                          # empty file
])
def test_invalid_transcripts_rejected(tmp_path, bad):
    with pytest.raises(TranscriptError):
        validate_transcript(_write(tmp_path, bad))


def test_reference_harness_emits_valid_transcript(tmp_path):
    task = tmp_path / "task.txt"
    task.write_text("Locate the lifecycle contract module", encoding="utf-8")
    out = tmp_path / "transcript.jsonl"
    assert reference_harness(str(task), str(out)) == 0
    records = validate_transcript(out)
    assert [r["tool"] for r in records] == ["search_files", "read_file"]


def test_live_burn_through_reference_harness(tmp_path):
    """The full --live path, driven by the deterministic shim."""
    result = burn(
        live=True,
        harness_cmd=[sys.executable, str(Path(__file__).resolve().parent / "harness_contract.py")],
        out_dir=str(tmp_path / "run"),
        require_preflight=False,  # harness-contract test, not preflight
    )
    assert result["events"] == 4  # 2 tasks x 2 records
    assert result["anchor"]["synthetic"] is False
