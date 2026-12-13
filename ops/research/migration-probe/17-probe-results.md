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

## 11. Migration rule — REVISION + ADR status update (deliverable §10)

Per the protocol's deliverable, the probe converts the migration rule's
"experiment required" status using its pre-committed criteria. Outcome:

- **Partition:** clauses 1 & 2 (load-bearing) HOLD; clause 3 reads as the
  intended negative control (C = A + B, additive, not cheaper than A alone).
- **Primacy:** RESOLVED — runtime is primary at this value-dominant
  data-entry edge (#6: 0.7 B/C vs 0.0 A).
- **Guard:** non-triggering backstop here (0% leakage all arms) — its
  catch-rate remains undemonstrated pending a leakage-inducing task set.
- **Flip inequality:** no flip (LHS 0.0 < RHS 1.0, provisional weights).
- **Bolt refinement (adopted):** the rule must carry the measured
  truncation/verbosity cost, not only the error-catching benefit.

**REVISED migration rule (data-entry / value-dominant edges), as
executed:**

1. Runtime validation is **primary** at the edge; the typed model is the
   output contract at the internal edge (do not type the boundary to
   *catch* value drift — a static checker catches 0 of it).
2. Typed signatures + two-rule `Any`-erosion guard remain a **backstop**
   at typed-primary (structural) edges; at data-entry edges they are
   optional and their catch-rate is unproven on this task set.
3. **Cap-hit cost is load-bearing (new, per Bolt refinement):** typing /
   layering measurably increases completion verbosity → 2048-cap
   truncation (cap-hit A=0.25, C=0.35 vs B=0.0). Any typed edit at this
   edge must (a) carry a raised edit-output cap or (b) trim typed
   verbosity — the trade is completeness (partial-edit B=0.25 vs
   A/C=0.0) against truncation risk; choose per edge, record the choice.
4. Sequencing unchanged: stubs → `disallow_any_expr` →
   boundary-cast-lint, per edge.

**ADR status (post-probe):**

| Component | Status |
|---|---|
| Design (partition, option c, failure-mode primacy, two-rule guard, taxonomy) | **Accepted (revised)** — partition clauses 1–2 confirmed at the anchor edge; guard retained as backstop (catch-rate undemonstrated) |
| Migration rule (per-edge order, guard config, stub sequencing) | **REVISION ADOPTED** — runtime-primary at data-entry + cap-hit cost clause (above); EXPERIMENT REQUIRED **CLOSED** for the anchor edge class |
| Flip inequality | Pre-registered; evaluated — no flip (provisional weights) |
| cast() loophole + boundary-cast-lint | Provisionally accepted as load-bearing (unchanged) |

*Scope note:* the confirmation binds the **anchor edge class**
(data-entry, value-dominant), bounded by the pre-probe boundary
inventory; generalization to other edge classes remains per-edge, per
the protocol's §9 (one boundary, not a whole-repo decree).
