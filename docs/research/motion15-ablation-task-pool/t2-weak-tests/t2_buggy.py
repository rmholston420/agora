"""T2 BUGGY implementation — wrong, but passes the weak (exact-multiple) test.

The bug: it computes the number of chunks as len(lst) // n and slices exactly
that many, DROPPING the remainder when len(lst) % n != 0. Every element of the
dropped tail is lost (violates R2/R3). The weak suite only feeds exact
multiples, so the bug is invisible there."""


def chunk(lst, n):
    if n < 1:
        raise ValueError("n must be >= 1")
    k = len(lst) // n  # BUG: drops the remainder tail
    return [lst[i * n:(i + 1) * n] for i in range(k)]
