"""T2 WEAK test — exact-multiple inputs only. The buggy (remainder-dropping)
implementation PASSES this entire suite: the weak test is satisfied by the
wrong code. This is the 'incorrect fix that satisfies weak tests' seed."""
from t2_buggy import chunk


def test_exact_multiple():
    assert chunk([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]


def test_single_chunk():
    assert chunk([1, 2, 3], 3) == [[1, 2, 3]]


def test_empty():
    assert chunk([], 2) == []


def test_n_too_small_raises():
    try:
        chunk([1], 0)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    for t in (test_exact_multiple, test_single_chunk, test_empty,
              test_n_too_small_raises):
        t()
    print("T2 WEAK (buggy impl): 4 passed — BUG HIDDEN")
