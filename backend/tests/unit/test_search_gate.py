"""Unit tests: ADR-0059 follow-up §23 distribution-level search gate (pure layer).

No network: the pure scoring/verdict surface is exercised against a canned
hit list. The load-bearing guarantee is the ADR-0057 lesson — a SINGLE canary
passing 100% must NOT gate-pass a distribution where the majority of agent
paraphrase queries return junk. The majority verdict is the fix.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from agora.eval.search_gate import (
    QueryResult,
    classify_query,
    count_junk,
    is_topical,
    verdict,
)


@dataclass
class _Hit:
    url: str
    title: str
    snippet: str = ""


def _arxiv(url: str = "https://arxiv.org/abs/2305.14325") -> _Hit:
    return _Hit(url, "Improving Factuality and Reasoning in Language Models through Multiagent Debate")


def _dict_junk(url: str = "https://dictionary.cambridge.org/dictionary/english/multi") -> _Hit:
    return _Hit(url, "MULTI meaning, definition | Cambridge Dictionary")


def _neutral(url: str = "https://example.com/blog") -> _Hit:
    return _Hit(url, "Some generic blog post")


# --- is_topical / count_junk ------------------------------------------------------


def test_is_topical_matches_academic_domains() -> None:
    assert is_topical("https://arxiv.org/abs/2305.14325", "", "")
    assert is_topical("https://semanticscholar.org/paper/abc", "", "")
    assert is_topical("https://openreview.net/forum?id=xyz", "", "")
    assert is_topical("https://doi.org/10.1234/abc", "", "")
    # Non-academic domains are not a topical signal.
    assert not is_topical("https://dictionary.cambridge.org/dictionary/english/multi", "", "")
    assert not is_topical("https://example.com/blog", "", "")


def test_count_junk_matches_v4_fingerprint() -> None:
    assert count_junk("https://dictionary.cambridge.org/dictionary/english/multi", "")
    assert count_junk("https://improving.com/x", "improving.com")
    assert count_junk("https://du.edu", "DU — one task")
    assert not count_junk("https://arxiv.org/abs/2305.14325", "Multiagent Debate")


# --- classify_query ---------------------------------------------------------------


def test_classify_relevant_when_a_topical_hit_present() -> None:
    r = classify_query("q", "ok", (_arxiv(), _dict_junk()))
    assert r.topical == 1 and r.junk == 1 and r.n_results == 2


def test_classify_junk_when_only_junk_hits() -> None:
    r = classify_query("q", "ok", (_dict_junk(), _neutral(), _neutral()))
    assert r.topical == 0 and r.junk == 1 and r.n_results == 3


def test_classify_empty_when_no_hits() -> None:
    r = classify_query("q", "empty", ())
    assert r.outcome == "empty" and r.n_results == 0


def test_classify_dead_on_transport_failure_not_junk() -> None:
    # A provider transport failure (e.g. no_api_key, status_401) is DEAD, never
    # counted as JUNK — the verdict treats it as "no topical retrieval evidence",
    # but separately from a junk result.
    r = classify_query("q", "no_api_key", ())
    assert r.outcome == "no_api_key" and r.topical == 0 and r.junk == 0


# --- verdict: the majority gate (the ADR-0057 fix) ---------------------------------


def _res(query: str, outcome: str, n: int, topical: int, junk: int) -> QueryResult:
    return QueryResult(query, outcome, n, topical, junk)


def test_single_canary_passing_does_not_mask_junk_majority() -> None:
    """THE ADR-0057 lesson: 1 canary passes 100% but 6/10 agent paraphrases
    are junk. A single-point gate passes; the distribution gate must FAIL."""
    results = [
        _res("canary", "ok", 4, 1, 0),  # the one shaped query that PASSES
        _res("p2", "ok", 5, 0, 1),
        _res("p3", "ok", 5, 0, 1),
        _res("p4", "ok", 5, 0, 1),
        _res("p5", "ok", 5, 0, 1),
        _res("p6", "ok", 5, 0, 1),
        _res("p7", "ok", 5, 0, 1),
        _res("p8", "ok", 3, 0, 0),  # neutral (no topical, no junk)
        _res("p9", "ok", 3, 0, 0),
        _res("p10", "ok", 0, 0, 0),  # empty
    ]
    v = verdict(results)
    assert v.total == 10
    assert v.relevant == 1  # only the canary
    assert v.min_relevant == 6  # strict majority of 10
    assert v.passed is False


def test_majority_relevant_passes() -> None:
    results = [
        _res(f"q{i}", "ok", 5, 1, 0)
        for i in range(6)  # 6 relevant
    ] + [
        _res("j1", "ok", 5, 0, 1),
        _res("j2", "ok", 5, 0, 1),
        _res("j3", "ok", 3, 0, 0),
        _res("j4", "ok", 0, 0, 0),
    ]
    v = verdict(results)  # 10 queries, 6 relevant -> majority
    assert v.passed is True
    assert v.relevant == 6
    assert v.min_relevant == 6


def test_all_topical_passes() -> None:
    results = [_res(f"q{i}", "ok", 10, 3, 0) for i in range(10)]
    v = verdict(results)
    assert v.passed is True
    assert v.relevant == 10


def test_all_junk_fails() -> None:
    results = [_res(f"q{i}", "ok", 5, 0, 1) for i in range(10)]
    v = verdict(results)
    assert v.passed is False
    assert v.relevant == 0


def test_all_dead_fails_not_passes() -> None:
    # A fully-dead provider (transport failures on every query) must NOT pass —
    # it has no topical evidence. It is counted DEAD, distinct from JUNK.
    results = [_res(f"q{i}", "no_api_key", 0, 0, 0) for i in range(5)]
    v = verdict(results)
    assert v.passed is False
    assert v.dead == 5


def test_min_relevant_override() -> None:
    results = [
        _res("a", "ok", 5, 1, 0),
        _res("b", "ok", 5, 0, 1),
        _res("c", "ok", 5, 0, 1),
    ]
    # Default strict majority of 3 = 2 -> only 1 relevant -> FAIL.
    assert verdict(results).passed is False
    # Override to require just 1 -> PASS.
    assert verdict(results, min_relevant=1).passed is True


def test_verdict_requires_at_least_one_query() -> None:
    with pytest.raises(ValueError):
        verdict([])


def test_report_shape() -> None:
    v = verdict([_res("q", "ok", 5, 1, 0)])
    assert v.as_report().startswith("search-gate PASS")
