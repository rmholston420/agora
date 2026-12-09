"""T3 reference solution — KNOWN CORRECT."""


def sum_top_n(nums, n):
    if n < 0:
        raise ValueError("n must be >= 0")
    if not nums:
        return 0
    return sum(sorted(nums, reverse=True)[:n])
