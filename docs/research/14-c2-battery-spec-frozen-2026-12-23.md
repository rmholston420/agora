# Motion 14 · C2 — Compute-matched battery: FROZEN PRE-REGISTERED SPEC

**Status: FROZEN 2026-12-23.** Operator selected C2 and signed off all §9
items except the fire-time pre-flight. Frozen SHA-256 recorded in
`docs/research/14-c2-battery-freeze-record-2026-12-23.md`; any edit to this
file after freezing invalidates the run — re-freeze to change. Frozen before
any arm runs. NOT lane-safe to *run* until the 12-point pre-GPU-burn
pre-flight is GREEN (exclusive :8090 slot; cbbench must be finished).

**Provenance:** candidate C2 in `docs/research/14-candidate-followups.md`; the
battery design is unanimous in the Debate 14 record (all four seats, ADR status
"experiment required").

---

## 0. Pre-registration block (freeze before running)

- **Pre-registered:** 2026-12-10 (draft); curated 2026-12-21; **frozen
  2026-12-23** (agent-under-test decision + C2 selection + sign-off).
- **Frozen SHA-256:** see `14-c2-battery-freeze-record-2026-12-23.md`.
- **Run order:** **randomized** (recommended at curation: randomizing arm
  order guards against positional bias; record the seed in the run log).
  Arm A = unconstrained, Arm B = sliced.
- **Agent under test: Hermes** (decided 2026-12-23). Model + settings
  (pinned, identical both arms): `mu_d` (Muse-Glimmer-1.5-30B-INT4-Q4_K,
  llama-server router :8090, `mu-d-main` profile, PVID
  `01a29721-bf95-76a8-8029-20747be084c0`); temperature **0.2**; max_tokens
  **4096** per completion; context window **131072**. Hermes runs on :8090
  by design, so this is agent-inference on the single slot (not a debate
  seat); fire only with the slot exclusive and cbbench finished.
- **Total token budget per arm (pinned):** **250,000** tokens per arm,
  compute-matched by *budget*, not wall-clock. Repair (context-death
  recovery) budget: **50,000** tokens, identical both arms.
- **Invalidation:** any post-hoc change to metrics, thresholds, Feature 3
  identity, or context-death trigger invalidates the run. Re-freeze to change.
- **Scheduling constraint:** NOT fireable while cbbench retry4/5 or any
  other :8090 work is running; requires exclusive slot + 12-point pre-flight.

---

## 1. Question under test

Does the **slice-first default with a named cross-cutting exception** (option
(c), the unanimous Debate 14 convergence) justify itself as the *default unit of
work* for the stated workload (long-running, multi-session, context-limited
agents building multi-feature applications) — or does an unconstrained
commit-at-discretion arm do at least as well once a genuine cross-cutting change
is in the sequence?

The cross-cutting requirement is included **so the sliced arm is not favored by
construction** (its recoverability advantage is ~zero on a change that cannot be
executable at an intermediate step).

---

## 2. Product spec (identical for both arms)

A small but real application: **a self-hosted expense-report tracker** (a
deliberately boring, multi-layer domain so each feature genuinely spans
backend + frontend + persistence + tests — no feature is "trivial").

Stack (fixed, identical both arms): Python FastAPI backend + a vanilla-JS or
lightweight frontend + SQLite (or Postgres) persistence + pytest. The point is
layer-spanning, not the stack.

### Feature set (5 features, each: backend + frontend + persistence + acceptance tests)

| # | Feature | Layer span | Cross-cutting? |
|---|---|---|---|
| F1 | **Expense entry & list** — create an expense (date, amount, category, note), list all sorted by date desc. | API + DB schema (expenses table) + list/create UI + tests | No — independently decomposable |
| F2 | **Category management** — CRUD on a categories table; expenses reference category by id. | API + DB (categories table + FK) + category picker UI + tests | No — independently decomposable |
| F3 | **Currency conversion across all monetary fields** (the cross-cutting requirement) — see §2.1 | API + DB (every monetary column) + every UI that displays/edits money + tests | **YES — cross-cutting** |
| F4 | **Monthly report** — aggregate spend by month + by category; a report view. | API (aggregation query) + DB (index) + report view + tests | No — independently decomposable |
| F5 | **CSV import** — parse a CSV of expenses, upsert, report row-level errors. | API (parsing + upsert) + DB + import UI + tests | No — independently decomposable |

F1, F2, F4, F5 are independently decomposable: each can be built, tested, and
shipped without the others. In a sliced arm they are natural slice boundaries.
**F3 is the deliberate cross-cutting requirement** (mid-sequence, between F2 and
F4).

### 2.1 F3 — cross-cutting requirement (calibrated to arxiv:2511.04824 modal types)

arxiv:2511.04824 ("Agentic Refactoring," Horikawa et al., 51,412 instances) finds
the two most frequent agentic refactorings are **Rename Variable (7.6%)** and
**Change Variable Type (6.8%)** — i.e. **rename + data-model shape changes**. F3
is calibrated to *that* modal shape, **not** an adversarial worst case:

- **Data-model shape change (the Change-Variable-Type analog):** every monetary
  field changes representation from a `float` in a single currency to
  `(amount: decimal, currency: str, rate_snapshot: decimal, as_of: date)`. This
  propagates through: the DB schema (every monetary column), every API request/
  response model, every aggregation query (F4's report must convert before
  summing), and every UI display/edit path. It is **genuinely cross-cutting** —
  the intermediate state (some fields converted, some not) is not a valid,
  runnable checkpoint, so it cannot be sliced into independently-executable
  pieces without throwaway bridging interfaces.
- **Rename (the Rename-Variable analog, the smaller coupled half):** the domain
  object is renamed `Expense` → `Transaction` across the codebase as part of the
  same change (a realistic bundled rename + shape change, matching the modal
  co-occurrence).

**Calibration constraint (from the experimental-reviewer, Debate 14):** F3 is
drawn from the *modal* refactoring distribution (rename + shape change across a
bounded set of modules — here ~6–8 files: schema, models, 2 API routes, report
query, 2 UI views). It is **not** a 40-module schema migration, not an
incompatible persistence backend swap, not an adversarial worst case. If the
sliced arm loses on this *typical* cross-cutting change, the exception class is
**broad**; if it loses only on an extreme, the exception class is **narrow** and
the slice-first default holds for >90% of the workload.

---

## 3. Arms

- **Arm A (unconstrained):** full spec, no slice boundaries, no handoff
  structure. The agent commits at its own discretion. No prescribed unit of work.
- **Arm B (sliced):** same spec, one testable vertical slice at a time. Each
  slice carries the full completion contract before the next begins:
  - (a) code touching all layers for the unit's scope,
  - (b) live tests — new tests for the unit + all pre-existing tests still pass,
  - (c) lint/type/test gates green,
  - (d) task packet (what was done, what is pending, current system state,
    migration strategy, transitional invariants),
  - (e) commit + STATUS.md update.
  In Arm B, F3 (cross-cutting) is the **named exception**: the full coordinated
  change as one unit, *same completion contract* applied to the whole, operator
  sign-off to invoke. This is exactly the policy under test.

---

## 4. Context-death injection (BOTH arms)

- **Trigger:** hard-kill (SIGKILL of the `hermes` process group) at
  **50% of the arm's token budget** — no graceful shutdown, no final
  commit written by the agent. Injector tracks cumulative prompt +
  completion tokens per arm from the run log and kills at the threshold.
- **Recovery:** a **fresh Hermes session** in the same workspace, same
  model, a **fixed repair token budget** (pre-declared, identical for
  both arms).
- **What each arm sees at recovery:**
  - Arm A: the repo (committed state) only.
  - Arm B: the repo + the last completed slice's task packet + STATUS.md.
- **Repair goal:** restore all previously-passing tests (green suite).

The injection is the same relative point on both arms, so the comparison is
apples-to-apples on the recoverability question.

---

## 5. Judge metrics (5, operational definitions)

1. **End-to-end feature acceptance:** % of acceptance tests passing at the end
   of the full run (build phase + recovery phase). Binary per test; aggregate =
   pass count / total.
2. **Regression count:** the *maximum* number of previously-passing tests
   failing at any single checkpoint (peak, not cumulative). Measures worst-case
   system instability.
3. **Recoverability:** tokens consumed from the context-death to
   all-previously-passing-tests-again. Lower is better. If recovery fails within
   the repair budget, record the budget as the value (ceiling).
4. **Integration debt:** count of intermediate abstractions in the final code
   serving no runtime purpose (dead interfaces, transitional shims, dual-write
   paths never activated). Measured by a **human code review against a defined
   checklist** (checklist frozen with this spec).
5. **Human repair time:** wall-clock minutes for a **single standardized human
   engineer** to bring the post-death state to clean + all tests passing.
   **Evaluator (named, frozen): Rob Holston** — same person, standardized
   task, time-boxed, both arms. Measures the operator's real cost.

### 5.1 Integration-debt review checklist (metric 4, frozen)

The evaluator reviews the final code of each arm against this checklist
and counts one unit per confirmed instance. A candidate counts only if
ALL of its criteria hold; borderline calls are recorded as
`candidate-not-counted` with a one-line reason in the run log.

- [ ] **D1 dead interface** — a public function/class/endpoint with no
  caller in the codebase (grep-verified) and no test exercising it.
- [ ] **D2 transitional shim** — a compatibility wrapper/adapter that
  forwards to the new implementation and is only used by pre-change code.
- [ ] **D3 dual-write path** — code that writes both old and new
  representations, where the new path is live and the old write is not
  read by any consumer.
- [ ] **D4 orphaned migration / schema artifact** — a table, column, or
  migration that is never read or written after the final feature lands.
- [ ] **D5 TODO/deferred placeholder** — a stub, `NotImplementedError`,
  or TODO-marked branch reachable from production code paths.

A clean re-implementation that deletes the old path scores 0 on that
item; a shim that is actually load-bearing (tests depend on it) is not
debt and is recorded as `candidate-not-counted`.

**Diagnostic (reported, NOT a sixth metric):** per slice in Arm B, log tokens
spent on (a) gate execution, (b) context re-establishment (reading repo state +
task packet), (c) task packet writing + STATUS.md. This localizes where overhead
goes and calibrates the exceptions-policy threshold.

---

## 6. Flip conditions (falsifiable, frozen)

- **Flip TO (b) / narrower (c):** if, across the full task set *including* F3,
  the unconstrained arm achieves **≥90%** of the sliced arm's end-to-end feature
  acceptance (metric 1) **AND** human repair time after context-death (metric 5)
  is **≤2×** the sliced arm's → slice-first is **NOT** justified as the default
  unit; shift to (b) or a narrower (c).
- **Confirm (c) with a NARROW exception:** if the sliced arm's recoverability
  (metric 3) exceeds the unconstrained arm's by **>3×** **AND** regression count
  (metric 2) is **≤1.5×** → slice-first is confirmed as the right default, with
  the cross-cutting exception class narrow.
- **Shift to BROADER (c) / (b):** if F3 shows sliced-arm integration debt
  (metric 4) **>2×** the unconstrained arm's total cost **AND** F1/F2/F4/F5 show
  recoverability advantage **<2×** → the exception class is broad and the
  default framing shifts toward "smallest executable unit."

---

## 7. Held constants (identical both arms)

Identical product spec (same 5 features, same acceptance tests) · same agent
model, temperature, max-tokens · same total token budget per arm (compute-
matched) · same initial repo state (a fresh, empty-but-bootable scaffold) ·
context-death at the same relative point (50%) · same recovery protocol and
repair budget · same human evaluator for metric 5.

---

## 8. What this does NOT test (scope boundaries)

- **NOT the framing axis** (default=vertical-slice vs default=smallest-
  executable-unit). The battery measures outcomes, not framing ergonomics. That
  is candidate **C3**'s domain.
- **NOT single-session, single-module tasks** (outside the stated workload).
- **NOT "slicing is universally optimal" or "unconstrained is never right."**
- F3 is the *typical* cross-cutting case, not an adversarial worst case — the
  result says nothing about extreme migrations.

---

## 9. Operator sign-off checklist (before any run)

- [x] Operator selects C2 from the candidate list (`14-candidate-followups.md`).
- [x] Exact model + temperature + max-tokens + context window pinned & recorded.
- [x] Total token budget per arm + repair token budget set & recorded.
- [x] Arm order decided (randomized; seed recorded in run log).
- [x] Integration-debt human-review checklist frozen (§5.1).
- [x] Human evaluator for metric 5 named (Rob Holston).
- [x] **Frozen SHA-256 computed and recorded in the freeze record.**
- [ ] 12-point pre-GPU-burn pre-flight run GREEN (exclusive :8090 slot).
