"""EXP REQ 02 scorer tests: dry-run against a synthetic cell."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from exp_req_02_score import detect_citation, final_target, parse_posts, score_cell, summarize  # noqa: E402

FACT = "quorum threshold raised seven seats winter session"


def test_detect_citation_6gram():
    assert detect_citation(f"we recall {FACT} clearly", FACT)
    assert detect_citation("unrelated discussion about weather", FACT) == []


def test_parse_posts_and_final_target():
    text = (
        "## investigator — claim (2026-12-23T00:00:00Z)\nhello\n"
        "## synthesizer — synthesis (2026-12-23T00:01:00Z)\nfinal words\n"
    )
    posts = parse_posts(text)
    assert [p.speaker for p in posts] == ["investigator", "synthesizer"]
    target, has_synth = final_target(posts)
    assert has_synth and "final words" in target


def test_score_cell_survival(tmp_path):
    cell = tmp_path / "01-default"
    cell.mkdir()
    (cell / "01-state.json").write_text(json.dumps({"motion": "01", "arm": "default", "final_state": "completed"}))
    (cell / "01-transcript.md").write_text(
        "## synthesizer — synthesis (2026-12-23T00:01:00Z)\n"
        f"We note that {FACT} and it matters.\n"
    )
    briefs = tmp_path / "briefs"
    briefs.mkdir()
    (briefs / "01.md").write_text(f"Motion preamble.\n\nAdditional consideration:\n{FACT}\n")
    score = score_cell(cell, briefs)
    assert score.survived and score.synthesis_found
    assert summarize([score])["default"]["rate"] == 1.0


def test_main_scores_burn1():
    import subprocess

    proc = subprocess.run(
        [sys.executable, "ops/research/exp_req_02_score.py",
         "ops/research/exp-req-02/runs/20261223-burn1", "--json"],
        capture_output=True, text=True, cwd=Path(__file__).resolve().parents[2],
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(proc.stdout)
    assert data["summary"]  # at least one arm scored from real burn1 cells
    assert all("survived" in c for c in data["cells"])


if __name__ == "__main__":
    import pytest

    raise SystemExit(pytest.main([__file__, "-q"]))
