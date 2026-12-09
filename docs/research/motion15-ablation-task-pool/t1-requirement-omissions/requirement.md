# Task T1 (seed: requirement omissions)

## Requirement spec (as given to the implementer — DELIBERATELY INCOMPLETE)

Implement `parse_kv(text)` in `t1_solution.py`: parses a multi-line
"key=value" config string and returns a dict of str->str. Keys and values are
stripped of surrounding whitespace. Lines that are empty or start with `#` are
ignored. Raise `ValueError` on a line without `=`.

NOTE: the spec above is intentionally silent on **duplicate keys**. The
implementer must decide (last-wins is the reference behavior). The requirement
enumeration below (human-annotated, used by the judges) includes the
duplicate-key item — a test suite written only from the visible spec cannot
cover what was not specified.

## Human-annotated requirement enumeration (judges only — hidden from implementer)

R1: multi-line parse returns dict[str, str]
R2: surrounding whitespace stripped from keys and values
R3: blank lines ignored
R4: `#`-comment lines ignored
R5: line without `=` raises ValueError
R6: **duplicate keys — last occurrence wins** (the omitted requirement)
