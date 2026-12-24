from exp_req_07.anchor import fetch_user_queries
from exp_req_07.snapshot import mix_summary


def test_fetch_user_queries_read_only_and_bounded():
    queries = fetch_user_queries(limit=10)
    assert 0 < len(queries) <= 10
    assert all(8 <= len(q) <= 500 for q in queries)


def test_mix_summary_on_real_queries_shape():
    mix = mix_summary(fetch_user_queries(limit=50))
    assert set(mix) == {"n", "precise_lookup", "relational", "corpus_wide"}
    assert 0.0 <= mix["precise_lookup"] <= 1.0
    assert 0.0 <= mix["relational"] <= 1.0
