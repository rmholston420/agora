import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from exp_req_07.snapshot import (  # noqa: E402
    CorpusSnapshot,
    decision_rule,
    classify_query,
    mix_summary,
    snapshot_from_rows,
)


def _snap(tokens):
    return CorpusSnapshot(100, tokens, 50, 0, 2.0)


def test_snapshot_counts_and_alias_pairs():
    rows = [
        {"text": "x" * 40, "source_version_id": "v1"},
        {"text": "x" * 40, "source_version_id": "v2"},  # alias pair
        {"text": "y" * 40, "source_version_id": "v1"},
    ]
    s = snapshot_from_rows(rows)
    assert (s.passages, s.approx_tokens, s.source_versions, s.alias_pairs) == (3, 30, 2, 1)
    assert s.entity_density == 1.5


def test_real_corpus_shape_triggers_full_comparison():
    # measured 2026-12-24: 9154 passages, ~713k tokens, 5845 versions
    s = CorpusSnapshot(9154, 713284, 5845, 0, 9154 / 5845)
    assert decision_rule(s, {"precise_lookup": 0.3, "relational": 0.5}).startswith("convergence")
    assert decision_rule(s, {"precise_lookup": 0.3, "relational": 0.2}).startswith("(c) with narrow")


def test_decision_rules_precedence():
    assert decision_rule(_snap(10_000), {"precise_lookup": 0.0, "relational": 1.0}).startswith("(c) confirmed")
    assert decision_rule(_snap(500_000), {"precise_lookup": 0.75, "relational": 0.9}).startswith("(c) regardless")


def test_classify_precise_vs_relational():
    assert classify_query("What does the Ada function return?").precise_lookup
    s = classify_query("Which modules depend on the authentication chain across all services?")
    assert s.relational and s.corpus_wide and s.hop_depth >= 1
    assert classify_query("How many passages mention Ada?").quantifier.value == "count"


def test_mix_summary():
    m = mix_summary(["What does Ada return?", "Which modules depend on Ada across all services?"])
    assert m["n"] == 2 and m["relational"] == 0.5 and m["precise_lookup"] == 0.5
