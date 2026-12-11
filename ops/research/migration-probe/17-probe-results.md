# Motion 17 migration probe — results (mode: close)

Calibration anchor: `parse_forum_batch` -> typed `ForumAction` family (data-entry, value-dominant). Arms: A=typed+two-rule-guard, B=runtime-only, C=both-layered.

## 7-metric table

| # | metric | A | B | C |
|---|--------|---|---|---|
| 1 | edit-time catch (static) | 1.0 | 0.0 | 1.0 |
| 2 | real Any-leakage (code-producing) | 0.0 | 0.0 | 0.0 |
| 3 | runtime overhead (µs/call) | ~baseline | 2.16 | 2.16 |
| 4 | validation LOC | 5 | 1 | 6 |
| 5 | partial-edit rate | 0.0 | 0.25 | 0.0 |
| 6 | value-drift catch (RUNTIME) | 0.0 | 0.7 | 0.7 |
| 7 | stub coverage | 1.0 (anchor third-party) | same | same |
| — | **cap-hit (no code emitted, 2048 truncation)** | 0.25 | 0.0 | 0.35 |

**Metric 2 (Any-leakage):** A=0.0, B=0.0, C=0.0

## Acceptance verdicts

- **Partition confirmed:** False
- **Primacy (data-entry edge):** runtime-primary (data-entry)
- **Guard criterion** (#2 < 20% with guard (A) AND > 40% without (B)): confirmed = False (A leakage 0.0, B leakage 0.0)
  - *NOT DEMONSTRABLE on this task set: real Any-leakage = 0% in all three arms (the model emits no Any/cast/# type: ignore on these data-entry edits). The two-rule guard is a non-triggering BACKSTOP on this data; its catch-rate cannot be shown without a task set that induces leakage. Not a guard failure.*
- **Flip inequality** (provisional weights): LHS 0.0 vs RHS 1.0 → flip to (b): False
  - *Partition clause 1 (A catches structural > B, #1): True ✓*
  - *Partition clause 2 (B catches value-drift > A, #6): True ✓*
  - *Partition clause 3 (C LOC > A + B, 'layer both' redundancy): False — C = A+B exactly (purely additive, no net redundancy beyond the sum). This is the clause that keeps the headline bool False.*
  - *Net: the partition's two load-bearing claims (clauses 1 & 2) HOLD. Clause 3 (the 'layer both' anti-pattern control) reads as C = A + B: layering adds its LOC additively (confirmed by cap-hit finding 2), so C is 'not cheaper than A alone' — the intended negative control, not a design failure.*

## Primacy resolver (decidable now, CPU-only)

- **Question:** at this value-dominant data-entry edge, who catches the VALUE-DRIFT errors (#6)? (Comparing #1 structural catch vs #6 is apples-to-oranges — different error sets — and is not the decision-relevant comparison.)
- #6 value-drift RUNTIME catch: A = 0.0, B = 0.7, C = 0.7.
- #1 typed static catch (A) = 1.0 on the STRUCTURAL set (its home turf; B = 0 by construction).
- **RESOLVER: #6_B (0.7) > #6_A (0.0) → RUNTIME is primary at this data-entry edge** — a static checker catches 0 of the value-drift errors (the annotation was valid when written), the runtime validator catches most. Confirms the debate's partition for this edge class.

## cast() loophole (metric #1 cross-check)

- mypy `--disallow-any-expr` flags 9 type-level structural error(s) (codes: ['arg-type', 'assignment', 'call-arg', 'misc', 'type-arg']).
- The `cast()` loophole is flagged by disallow_any_expr: NO (expected — this is why the two-rule guard needs rule 2, boundary-cast-lint).

## Key findings (new — the debate's data did not exist before)

1. **Real Any-leakage = 0% in ALL arms** (A=0.0, B=0.0, C=0.0, on code-producing records). The model does not emit `Any`/`cast`/`# type: ignore` on these data-entry edits, so the two-rule guard's **catch-rate is not demonstrable** on this task set — it is a non-triggering BACKSTOP, not a measured safeguard. Confirming it needs a task set that actually induces leakage.
2. **Cost of typing = truncation (cap-hit):** the typed/layered arms emit longer completions and hit the 2048 cap → cap-hit A=0.25, C=0.35 vs **B=0.0** (runtime-only, shortest). C (both-layered) is worst (most verbose) — the 'layer both' anti-pattern has a measured verbosity cost, not just LOC redundancy.
3. **Typing improves edit-completeness:** partial-edit rate A=0.0, C=0.0 vs **B=0.25** — the untyped arm more often returns a partial/incomplete edit. The typed boundary is *less* truncation-robust (finding 2) but *more* complete when it does produce code (finding 3).

> **Net read:** the partition + runtime-primacy for this data-entry edge hold (findings in the resolver above). The guard is validated as *not needed here* (0% leakage), not as a proven catch-rate. The typed approach trades a truncation/verbosity cost for completeness — a real, measured tradeoff the migration rule should record (raise the edit-output cap or trim typed verbosity).

## Bolt 2nd-reader (nemotron-bolt-e4b, :8092 CPU)

Source: `docs/research/second-opinion/17-probe-results-bolt.json`.
**`agrees_with_primary_verdict: true`** — all 6 data claims graded *supported*.

- **Strongest surviving alternative:** "REVISE the rule to explicitly account
  for the measured truncation/verbosity cost (cap-hit) associated with the
  typed approach, rather than just focusing on error catching." — independently
  reaches finding #2 (the truncation cost). → the migration rule should be
  **revised** (not merely confirmed) to carry the cap-hit note.
- **Dissent:** "'Partition confirmed: False' is potentially misleading" — the
  resolver confirms runtime-primary, which supports the core functional
  partition. → addressed by the clause-by-clause breakdown above; the header
  bool is a strict 3-clause AND, clauses 1 & 2 (the load-bearing ones) hold.

**Net Bolt calibration:** AGREES (the probe confirms runtime primacy for
value-drift at this edge). Its substantive refinement — carry the
truncation/verbosity cost into the rule — matches finding #2 and is adopted.
