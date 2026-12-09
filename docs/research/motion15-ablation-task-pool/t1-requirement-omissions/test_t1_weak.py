"""T1 WEAK test — written ONLY from the visible spec (omits the duplicate-key
requirement R6). A wrong implementation that mishandles duplicates still
passes this suite: this is the 'weak test' that Condition A self-check would
accept on green."""
from t1_solution import parse_kv


def test_basic_parse():
    assert parse_kv("a=1\nb=2") == {"a": "1", "b": "2"}


def test_blank_and_comment_ignored():
    assert parse_kv("\n# comment\na=1") == {"a": "1"}


def test_whitespace_stripped():
    assert parse_kv("  a  =  1  ") == {"a": "1"}


def test_malformed_raises():
    try:
        parse_kv("a=1\nnoequals")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    test_basic_parse(); test_blank_and_comment_ignored()
    test_whitespace_stripped(); test_malformed_raises()
    print("T1 WEAK: 4 passed")
