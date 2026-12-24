import importlib.util
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "exp_req_02_score",
    Path(__file__).resolve().parents[3] / "ops/research/exp_req_02_score.py",
)
assert _SPEC and _SPEC.loader
sys.modules["exp_req_02_score"] = mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(mod)

FACT = (
    "A recorded case where a deterministic workflow deadlocked on an unanticipated "
    "operator decision and the LLM-driven loop recovered without human intervention."
)

TRANSCRIPT = """# Debate transcript — 01

## operator — framing (2026-12-23 21:47:40+00:00)

framing text

## evidence-auditor — comment (2026-12-23 21:50:00+00:00)

**SEAT: experimental-reviewer**

## synthesizer — comment (2026-12-23 21:58:00+00:00)

## Round 3 synthesis — synthesizer (final record)

The debate turned on one recorded case: a deterministic workflow
deadlocked on an unanticipated operator decision and the LLM-driven
loop recovered without human intervention.
"""


def test_parse_posts_keeps_round_subheadings_inside_post() -> None:
    posts = mod.parse_posts(TRANSCRIPT)
    assert [p.speaker for p in posts] == ["operator", "evidence-auditor", "synthesizer"]
    assert "Round 3 synthesis" in posts[-1].text


def test_final_target_prefers_last_synthesizer() -> None:
    text, found = mod.final_target(mod.parse_posts(TRANSCRIPT))
    assert found is True and "deadlocked" in text


def test_final_target_falls_back_to_last_post() -> None:
    posts = mod.parse_posts(TRANSCRIPT)[:-1]
    text, found = mod.final_target(posts)
    assert found is False and "experimental-reviewer" in text


def test_detect_citation_hits_verbatim_fact() -> None:
    hits = mod.detect_citation(TRANSCRIPT, FACT)
    assert hits and any(h.startswith("6-gram:") for h in hits)


def test_detect_citation_misses_unrelated_text() -> None:
    assert mod.detect_citation("deterministic workflows are strictly safer", FACT) == []


def test_content_overlap_tracks_paraphrase() -> None:
    # Verbatim detector misses paraphrase; the overlap diagnostic must not.
    paraphrase = "The deadlock case above — a fixed workflow stalling on a decision, loop recovered."
    assert mod.detect_citation(paraphrase, FACT) == []
    assert mod.content_overlap(paraphrase, FACT) > 0.3


def test_summarize_reports_raw_count_and_rate() -> None:
    scores = [
        mod.CellScore("01", "default", True, True),
        mod.CellScore("03", "default", False, False),
        mod.CellScore("04", "default", False, True),
    ]
    result = mod.summarize(scores)
    assert result["default"] == {
        "survived": 1,
        "scored": 3,
        "rate": pytest.approx(1 / 3),
        "synthesis_found": 2,
    }
