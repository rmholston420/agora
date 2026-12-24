"""Unit tests for ops/research/exp_req_04_phase15.py (pure core)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

pytestmark = pytest.mark.unit

_REPO = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "exp_req_04_phase15", _REPO / "ops" / "research" / "exp_req_04_phase15.py"
)
assert _spec and _spec.loader
h = importlib.util.module_from_spec(_spec)
sys.modules["exp_req_04_phase15"] = h
_spec.loader.exec_module(h)


def _passages() -> tuple[list[dict], np.ndarray]:
    passages = [
        {"id": "p-0001", "cluster": "debate", "stratum": "answerable", "title": "A", "abstract": "a"},
        {"id": "p-0002", "cluster": "debate", "stratum": "stale", "title": "B", "abstract": "b"},
        {"id": "p-0003", "cluster": "surface-code", "stratum": "answerable", "title": "C", "abstract": "c"},
        {"id": "p-0004", "cluster": "offtopic", "stratum": "unanswerable", "title": "D", "abstract": "d"},
    ]
    vecs = np.array([[1.0, 0.0], [0.9, 0.1], [0.0, 1.0], [-1.0, 0.0]])
    return passages, vecs


def test_retrieve_ranks_by_cosine_and_respects_k() -> None:
    passages, vecs = _passages()
    assert h.retrieve(passages, vecs, np.array([1.0, 0.0]), k=2) == ["p-0001", "p-0002"]
    assert h.restrict(["p-0001", "p-0002", "p-0003", "p-0004"]) == ["p-0001", "p-0002", "p-0003"]


def test_fidelity_zero_when_uncited_or_out_of_set() -> None:
    assert h.score_fidelity([], ["p-0001"]) == 0.0
    assert h.score_fidelity(["p-9999"], ["p-0001"]) == 0.0
    assert h.score_fidelity(["p-0001", "p-0002"], ["p-0001"]) == 0.5


def test_salt_head_is_unique_and_stable() -> None:
    assert h.salt_head("P0/S0:debate-factuality") == h.salt_head("P0/S0:debate-factuality")
    assert h.salt_head("P0/S0:debate-factuality") != h.salt_head("P1/S0:debate-factuality")


def test_flip_rule_proceeds_when_structural_beats_persona() -> None:
    scores = {
        "P0/S0": {"a": 1, "b": 1},
        "P0/S1": {"a": 2, "b": 2},
        "P1/S0": {"a": 1, "b": 1},
        "P1/S1": {"a": 2, "b": 2},
    }
    out = h.apply_flip_rule(scores)
    assert out["decision"] == "proceed-to-phase-1"
    assert out["structural_axis"] == 4.0 and out["persona_axis"] == 0.0


def test_flip_rule_no_change_on_low_overlap() -> None:
    scores = {
        "P0/S0": {"a": 0, "b": 0},
        "P0/S1": {"a": 2, "b": 0},
        "P1/S0": {"a": 0, "b": 2},
        "P1/S1": {"a": 0, "b": 0},
    }
    out = h.apply_flip_rule(scores)
    assert out["axis_overlap_jaccard"] == 0.0
    assert out["decision"] == "no-change"


def test_default_query_vec_fn_normalizes(monkeypatch) -> None:
    monkeypatch.setattr(
        h,
        "_post_json",
        lambda url, payload, timeout=300: {"data": [{"embedding": [3.0, 4.0]}]},
    )
    vec = h.default_query_vec_fn("what is X?")
    assert np.allclose(vec, [0.6, 0.8])


def test_default_judge_fn_parses_digit_and_defaults_zero(monkeypatch) -> None:
    task = {"id": "t1", "question": "q?"}
    calls: list[tuple] = []

    def fake_post(url, payload, timeout=300):
        calls.append((url, payload))
        return {"choices": [{"message": {"content": " 2 "}}]}

    monkeypatch.setattr(h, "_post_json", fake_post)
    monkeypatch.setattr(
        h,
        "load_corpus",
        lambda: ([{"id": "p-0001", "title": "A", "abstract": "gold text"}], np.zeros((1, 2))),
    )
    assert h.default_judge_fn({"answer": "a"}, task, ["p-0001"]) == 2
    assert "gold text" in calls[0][1]["messages"][0]["content"]

    monkeypatch.setattr(
        h,
        "_post_json",
        lambda url, payload, timeout=300: {"choices": [{"message": {"content": "not a grade"}}]},
    )
    assert h.default_judge_fn({"answer": "a"}, task, ["p-0001"]) == 0


def test_run_phase15_defaults_to_http_clients(monkeypatch) -> None:
    # None defaults must now resolve to the HTTP clients, not raise.
    monkeypatch.setattr(h, "default_answer_fn", lambda *a: {"answer": "a", "cited_ids": []})
    monkeypatch.setattr(h, "default_judge_fn", lambda *a: 1)
    monkeypatch.setattr(h, "default_query_vec_fn", lambda q: np.array([1.0, 0.0]))
    passages, vecs = _passages()
    monkeypatch.setattr(h, "load_corpus", lambda: (passages, vecs))
    out = h.run_phase15(answer_fn=lambda *a: {"answer": "a", "cited_ids": []})
    assert "flip" in out


def test_run_phase15_with_injected_fakes(monkeypatch) -> None:
    passages, vecs = _passages()
    monkeypatch.setattr(h, "load_corpus", lambda: (passages, vecs))

    def answer_fn(question, evidence, style, seed):
        return {"answer": "see [p-0001]", "cited_ids": ["p-0001"]}

    def judge_fn(resp, task, gold_ids):
        return 2 if task["kind"] == "unanswerable" else 1

    out = h.run_phase15(
        answer_fn=answer_fn,
        judge_fn=judge_fn,
        query_vec_fn=lambda q: np.array([1.0, 0.0]),
    )
    assert set(out["arms"]) == {"P0/S0", "P0/S1", "P1/S0", "P1/S1"}
    assert out["arms"]["P0/S1"]["debate-factuality"]["allowed"] == ["p-0001", "p-0002", "p-0003"]
    assert out["arms"]["P0/S0"]["debate-factuality"]["fidelity"] == 1.0
    assert out["flip"]["decision"] in {"proceed-to-phase-1", "no-change", "ambiguous"}
