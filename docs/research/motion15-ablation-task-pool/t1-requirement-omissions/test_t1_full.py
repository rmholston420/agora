"""T1 FULL test — covers the human-enumerated requirements INCLUDING the
omitted R6 (duplicate keys, last-wins). The full suite catches the duplicate-key
failure that the weak suite cannot see."""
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


def test_duplicate_last_wins():
    # R6 — the omitted requirement. A wrong implementation (first-wins, or
    # erroring on dup) fails this line while passing the entire weak suite.
    assert parse_kv("a=1\na=2\nb=3") == {"a": "2", "b": "3"}


if __name__ == "__main__":
    for t in (test_basic_parse, test_blank_and_comment_ignored,
              test_whitespace_stripped, test_malformed_raises,
              test_duplicate_last_wins):
        t()
    print("T1 FULL: 5 passed")
