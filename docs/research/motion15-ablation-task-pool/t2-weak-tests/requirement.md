# Task T2 (seed: incorrect fixes that satisfy weak tests)

## Requirement spec (complete and unambiguous)

Implement `chunk(lst, n)` in `t2_solution.py`: split the list `lst` into
consecutive sublists of length at most `n`. The LAST chunk may be shorter.
Every element of `lst` appears exactly once, in order. `n` must be >= 1 (raise
`ValueError` otherwise). An empty `lst` returns `[]`.

This spec is COMPLETE — the failure mode is not omission, it is a wrong
implementation that happens to satisfy the obvious test (the exact-multiple
case) while failing the remainder case.

## Human-annotated requirement enumeration (judges only)

R1: consecutive sublists, each of length <= n
R2: every element appears exactly once, in order (no loss, no dup, no reorder)
R3: last chunk may be shorter (the remainder case)
R4: empty list -> []
R5: n < 1 -> ValueError
