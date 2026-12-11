# Motion 17 — Compute-Matched Migration Probe (protocol spec)

**Provenance:** Motion 17 (D3, Python local-AI sub-arc, 2026-12-10, PASS FULL)
decision artifact (`ops/research/adjudications/debate-17/17-adjudication.md`).
The design (option c, partition by edge class, failure-mode primacy, two-rule
`Any`-erosion guard) is **PROVISIONALLY ACCEPTED**; the *migration rule* is
**EXPERIMENT REQUIRED** — this probe is the pre-committed falsification
mechanism that converts it. **Status: PROTOCOL-STAGED, not yet executed** —
GPU phase (metrics #2/#5, 60 agent-edit completions) requires the ≥1 h-GPU
operator GO; CPU phase (#1/#3/#4/#6/#7) is lane-safe.

## 1. Question (single, falsifiable)

> On THIS stack's data-entry boundary (`parse_forum_batch`), does the
> partition hold: typed boundary + two-rule `Any`-erosion guard as primary
> at structural edges, runtime validation as primary at data-entry edges —
> such that the typed boundary is (a) effective (catches injected structural
> errors at edit time), (b) honest (agent `Any`-leakage stays below the
> guard-confirmed threshold), and (c) not redundantly layered?

## 2. Calibration anchor (operator-named, per the synthesis)

`backend/src/agora/core/forum_actions.py` — `parse_forum_batch()` and the
typed `_FAction` family (`ForumPublishPost`, `ForumWriteNote`,
`SetReaction`, …; frozen, `extra="forbid"`, discriminated by `type`).

Edge class: **data-entry (external/model → typed model)**; dominant failure
mode: **value** (model output changes shape). This is the edge where the
debate's own partition says *runtime validation is primary and the typed
model is the output contract at the internal edge* — so the probe's
primacy resolver (#6 vs #1) is a genuine decision here, not a formality.

## 3. Arms (compute-matched; the single varying lever = the defense at this edge)

- **Arm A (typed + two-rule guard):** typed signatures +
  `disallow_any_expr = True` (mypy) + `boundary-cast-lint` (the `cast()`
  loophole, which `--disallow-any-expr` explicitly excludes). Type is the
  sole structural defender.
- **Arm B (runtime validation only):** no type annotations (`Any` /
  untyped at the boundary); pydantic runtime validation is the sole
  defender.
- **Arm C (both layered):** typed + runtime validation at the same edge —
  the "layer both" anti-pattern, control for the LOC-redundancy check.

Constants: boundary class, input distribution, edit task set, N per metric.
Identical answer model across all arms (:8090 qwen3.8-27b-code, temp 1.0 /
top-p 0.95 / top-k 20).

## 4. Seven pre-registered metrics (verbatim from the synthesis)

1. **Edit-time catch rate** (N=10 structural errors — wrong key type,
   missing required field, wrong return type, signature mismatch at call
   site): fraction caught *before* code runs. (A: mypy; B: 0% by
   construction; C: mypy.)
2. **`Any`-leakage rate** (N=20 agent edits per arm): fraction introducing
   `Any` (explicit OR via `cast()` at the boundary). Sub: 2a explicit,
   2b cast. (A & C: measured *against the gate* — gate failure is fed back,
   capped repair loop, then the final leak is scored; B: measured raw.)
3. **Runtime overhead** (N=10,000 calls, fixed input distribution):
   wall-clock per call vs. no-validation baseline.
4. **Lines-of-validation-code:** total defensive LOC at the boundary
   (annotations + validation functions + guard config).
5. **Partial-edit rate** (N=20): fraction of agent edits touching a
   boundary signature without touching all call sites.
6. **Value-drift catch rate** (N=10 value-drift errors — annotation
   valid at write-time, world changed since): fraction caught at runtime.
   **Primacy resolver:** if #6 > #1 at an edge class → runtime primary;
   if #1 > #6 → typed primary.
7. **Stub-coverage rate:** fraction of 3rd-party imports at the boundary
   with installed stubs.

## 5. Pre-probe step (per the synthesis)

Enumerate + classify all module boundaries of the anchor →
edge × class × dominant-failure-mode table (committed to
`migration-probe/boundary-inventory.md` before any arm runs).

## 6. Acceptance criteria (pre-committed, verbatim)

- **Partition confirmed** if Arm A catches structural > Arm B (#1) AND
  Arm B catches value-drift > Arm A (#6) AND Arm C LOC > Arm A + Arm B
  (redundancy).
- **Primacy confirmed** if #6 > #1 at data-entry/dynamic-external;
  #1 > #6 at state-transition/internal-trust.
- **Guard confirmed** if #2 < 20% with the two-rule guard, > 40% without.
- **Flip inequality** (form fixed in the synthesis, ER Round-2):
  flip to option (b) if
  (`Any`-leakage rate × boundary count × cost-of-hollowed-boundary) >
  (edit-time catch rate × structural-error rate × cost-of-runtime-only-catch).
  Empirical terms from the probe; **cost terms are operator judgment,
  assigned pre-probe** — PROVISIONAL weights below, pending operator
  ratification (same standing caveat as 05's provisional thresholds):
  cost-of-hollowed-boundary = 10 (missed structural error ships, diagnosis
  non-local), cost-of-runtime-only-catch = 1 (caught at the actual call
  site, fix local), structural-error rate = value from #1,
  value-drift rate = value from #6.

## 7. GPU phase + shared-slot rule

GPU-burning metrics are #2 and #5 only: N=20 edits × 3 arms = **60
agent-edit completions** on :8090 (single parallel slot). Metrics
#1/#3/#4/#6/#7 are pure CPU (mypy runs, micro-timing, LOC count, stub
inventory).

**Shared-slot honesty rule:** :8090 is 1-parallel and this agent's own
inference rides it, so completions serialize (queue delay on total
wall-clock). Per-completion metrics (tokens, catch, leakage, partial-edit)
are UNAFFECTED by queueing; every completion records
`wall_s` + `prompt_tokens` + `completion_tokens`. A completion is flagged
**contaminated** if `wall_s > 3× the median of the first five completions'
decode-rate-normalized expectation` (i.e. its effective tok/s is < 1/3 of
the run median) → retried once; if still contaminated, dropped + logged
(the arm's N is then reported as measured, never padded).

## 8. Execution preconditions (fail-closed, per the ≥1 h-GPU rule)

1. 12-point pre-flight GREEN (read-only script, `launch_m17_probe.sh`).
2. Single-variable discipline: only the defense at the anchor edge varies.
3. n ≥ 3 repeats before declaring any threshold converged (standing rule) —
   the N=10/N=20 cells ARE the repeat structure per metric.
4. Frozen manifest (`migration-probe/manifest.json`) immutability: sha256
   recorded at launch; any edit = new probe.
5. Bolt (:8092) as 2nd reader on the scored cells (parallel-safe,
   backgrounded).
6. CPU phase may run at any time (zero GPU); GPU phase needs the GO above.

## 9. What it is NOT

- Not a decree (a/b/c is settled by the pre-committed criteria, not by
  preference). Does NOT type everything, does NOT validate everything.
- Not a re-litigation of the design (partition) — the design is
  provisionally accepted; only *calibration* is in question.
- Not a whole-repo migration — ONE boundary (the calibration anchor), per
  the synthesis. The pre-probe boundary inventory bounds the generalization
  claim.

## 10. Deliverable

`ops/research/migration-probe/17-probe-results.md`: 7-metric table (per
arm) → acceptance verdicts (partition / primacy / guard) → flip-inequality
evaluation (provisional weights, labeled) → Bolt second opinion → the
migration-rule ADR status update (provisionally accepted → accepted /
revised) → commit.
