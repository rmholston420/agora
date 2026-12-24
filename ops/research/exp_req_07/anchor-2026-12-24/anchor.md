# EXP REQ 07 anchor measurement — 2026-12-24

Corpus: 9154 passages, ~339,558 tokens (chars/4), 5845 source versions.

Query mix: n=200 (sufficient: True), precise-lookup 3.0%, relational 18.0%, corpus-wide 15.5%.

**Decision: (c) with narrow triggers (strata 3-4 only)**

Bias (declared): Query mix reconstructed from Hermes session history (agent-generated / operator-to-agent traffic), not a neutral operator query log. Re-measure against a real query log if/when one accumulates.

Note: the frozen protocol stated ~713,284 tokens; this measurement
counts the `text` column only (chars/4 = 339,558). The discrepancy
does not affect the decision — both are far above the 120K
full-comparison threshold.
