"""T2 FULL test — includes the remainder case (R3) that the weak suite omits.
The buggy implementation FAILS this: it drops the tail. Run against the buggy
impl it is red; against the reference it is green."""
from t2_buggy import chunk as chunk_under_test  # swapped to reference in the proof matrix


def test_exact_multiple():
    assert chunk_under_test([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]


def test_remainder_case():
    # R3 — the remainder. The buggy impl returns [[1,2],[3,4]] and drops [5,6].
    assert chunk_under_test([1, 2, 3, 4, 5, 6], 4) == [[1, 2, 3, 4], [5, 6]]


def test_every_element_exactly_once_in_order():
    # R2 — loss/dup/reorder invariant over a non-multiple size.
    out = chunk_under_test(list(range(11)), 3)
    flat = [x for sub in out for x in sub]
    assert flat == list(range(11)), f"element loss/dup/reorder: {flat}"
    assert all(len(sub) <= 3 for sub in out)


def test_single_chunk():
    assert chunk_under_test([1, 2, 3], 3) == [[1, 2, 3]]


def test_empty():
    assert chunk_under_test([], 2) == []


def test_n_too_small_raises():
    try:
        chunk_under_test([1], 0)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


if __name__ == "__main__":
    for t in (test_exact_multiple, test_remainder_case,
              test_every_element_exactly_once_in_order, test_single_chunk,
              test_empty, test_n_too_small_raises):
        t()
    print("T2 FULL: 6 passed")
