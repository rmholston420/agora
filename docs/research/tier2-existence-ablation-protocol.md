# Tier-2-Existence Test — pre-registered four-arm protocol

> **Provenance:** the decisive next research task named by motion **A-1**
> (`ops/research/adjudications/debate-a-1/a-1-adjudication.md`, draw #32, 41/41 close,
> `4f62e67`). A-1's verdict: multi-agent debate is a **three-tier escalation policy**
> (T0 single-agent → T1 parallel sampling + majority → T2 adversarial debate), and its
> thresholds are *provisional pending the four-arm calibration*. This protocol is that
> calibration.
>
> **Purpose:** decide whether **Tier 2 (adversarial debate) actually exists as a distinct,
> budget-justified escalation tier** — or whether a cheaper single-agent-with-sampling
> pipeline (Tier 1 + a self-critique pass) matches it, in which case the policy **collapses
> to two tiers** and the whole D1 long-tail's use of debate is not cost-justified.
>
> **Status:** FIRE-READY SPEC. Zero GPU to write. **Firing requires an exclusive :8090 slot
> + operator GO (≥1h-GPU operator rule; 12-point pre-flight as a fail-closed dry-run first).**
> Companion to the already-staged ARA protocol (`ara-routing-ablation-protocol.md`, motion 05).

---

## 1. Pre-registered falsification criterion (the single load-bearing number)

> **If Arm C (parallel sampling + majority + self-critique) ≈ Arm D (adversarial debate) on
> the primary outcome, within the non-inferiority band, at matched total inference budget —
> then Tier 2 does not exist as a distinct tier, and the A-1 policy collapses to two tiers.**

Everything below is structured to make that comparison valid: matched budget, matched source
access, the config cost charged to the debate arm, and pre-declared metrics + band so there is
no post-hoc rationalization.

## 2. Arms

| Arm | Tier | Pipeline | Config cost |
|-----|------|----------|-------------|
| **A** | T0 | Single strong agent, one pass, no sampling. | 0 |
| **B** | T1 | **k** independent parallel single-agent draws on the same task + source access; **majority aggregation** (or majority-of-structured-fields) over the k draws. | the k extra generations |
| **C** | T1+ | Arm B **plus a self-critique/verification pass**: the majority answer is re-examined by the agent (find a counterexample / check the load-bearing step) and may be revised once. | +1 critique generation |
| **D** | T2 | **Adversarial debate** as run in this series (4 bound seats, advocate/challenger/evidence-auditor/synthesizer, ADR-0083 seat enforcement), producing a synthesized adjudication. | full debate round-trips **+ per-task config cost** (seat-block construction, driver overhead) — **charged to Arm D**, per A-1 |

**k (sample size for B/C):** fixed at **k = 5** (the series' default majority-aggregation
draw count; 5 is odd, breaking ties, and matches the compute already spent per seat round).
If total budget forces a reduction, k is reduced *identically* across B and C (never to 1).

## 3. Task set (bounded-evidence hypothesis-evaluation)

- **n = 12 tasks**, drawn from the corpus of *already-constructed* D1-style motions but
  **re-specified as single-answer hypothesis-evaluation tasks with a bounded evidence set**
  (each task ships a fixed citation/source pack so all arms see *identical source access*).
  - 6 from the archaeogenomics/comparative arc (IE/ANE-style: a ranked or supported/refuted
    claim), 6 from the local-AI platform arc (a design decision with a named best option).
  - **No task may require a live web search during the run** — the source pack is frozen and
    pre-verified, so G5-style citation fabrication is out of scope here and the arms compete
    on *reasoning over bounded evidence*, which is exactly where T2 is claimed to pay.
- **Task difficulty stratified** (3 easy / 5 medium / 4 hard), pre-assigned, so the "does T2
  help only on hard tasks" sub-question is answerable without a post-hoc split.
- **Selection frozen before launch** (manifest sha256 committed) — no task added/dropped
  mid-run.

## 4. Budget matching (the validity core)

- **Primary accounting = total completion tokens** (not wall-clock, not prompt tokens), read
  from `model_calls.usage.completion_tokens` per arm, summed over all generations the arm made.
- **Match rule:** Arm D's *average per-task* total budget (including the debate's config/seat
  overhead generations) is computed from a **pilot draw of 3 tasks first**; then A/B/C are run
  with k and the critique pass sized so **each of A, B, C lands within ±10% of Arm D's
  per-task total completion tokens**. If B or C cannot be brought within ±10% without changing
  the pipeline (not just k), that is itself a finding (the tiers have different cost
  structure) and is reported, not papered over.
- **Prompt/context budget** is held equal across arms (same frozen source pack, same system
  framing) so only the *number of reasoning generations* differs.
- **The config cost is charged to D** (A-1's explicit rule): D's total = debate generations +
  seat-block/driver overhead, so D is not given a free cost advantage.

## 5. Primary + secondary outcomes (pre-declared)

**Primary (the load-bearing one):** *decision correctness* — for each task a **pre-specified
gold decision** (the adjudicated verdict of the original motion, frozen at spec time) is the
reference; an arm "gets it right" if its final answer matches the gold on the decision field
(supported/refuted/ranked-best/chosen-option). Primary metric = **per-arm correctness rate**
(12 tasks) + **per-difficulty-band correctness** (3/5/4 split).

**Non-inferiority band (pre-declared):** Arm C is declared **equivalent to** Arm D (→ Tier 2
does not exist) if:
- C's overall correctness is within **2/12 (one task)** of D's, **AND**
- C wins or ties D in **≥3 of the 4 hard-band tasks** (where T2 is most plausibly needed), **AND**
- the ±10% budget match held.
Otherwise D's advantage is **real** (Tier 2 exists) and the residual is quantified as the
per-task budget delta that buys the correctness gap (the "price of Tier 2").

**Secondary (reported, not gating):**
- **Cost of correctness:** completion-tokens-per-correct-decision per arm.
- **Self-correction yield:** in Arm C, how often did the critique pass *change* the answer,
  and how often did the change *improve* vs *regress* it (measures whether the self-critique is
  doing real work or is noise).
- **Variance across seeds:** each task is run **3 independent seeds per arm** (so the 12 tasks
  × 3 seeds = 36 runs/arm; the pilot 3-task draw is seed 0 and is *not* averaged into the
  final 36 — it is budget-calibration only). This guards against single-draw luck (the
  "never trust a single-draw A/B" rule).

## 6. Lane + pre-flight (≥1h-GPU operator rule)

- **Exclusive :8090** (single slot; no hindsight/agent-inference contention during the run).
- **12-point pre-flight as a fail-closed dry-run** (`references/pre-gpu-burn-double-check.md`)
  before launch; launcher aborts on any red.
- **10-min status lines** during the run.
- **SearXNG not required** (frozen source packs, no live search) — removes the egress
  sidecar dependency entirely.
- Estimated wall: 4 arms × 36 runs, D's debate runs being the long pole (~40–70 min each on
  the series' observed D1 timing) → **~15–25h of :8090** if run fully sequentially at series
  cadence. **This is a multi-session burn**, not a one-shot; it should be scheduled, not
  interleaved with other GPU work.

## 7. Open items to freeze at launch (spec is complete except these)

1. **The 12-task manifest** (pick the 6 + 6, write the frozen source packs, compute
   sha256). — *lane-safe, zero-GPU; can be done now on GO.*
2. **The gold decisions** per task (copy from the 41 adjudications; freeze). — *zero-GPU.*
3. **k confirmation** (5, or operator override). — *trivial.*
4. **Bolt (:8092) as second reader** on the final per-arm correctness table (parallel-safe). — *optional.*

## 8. Why this is the right experiment (and not ARA)

- **ARA (motion 05)** answers: *is retrieval-first routing better than long-context fill?* —
  a **routing** ablation.
- **This (A-1)** answers: *does adversarial debate buy anything a sampled single-agent
  pipeline doesn't, at matched budget?* — an **escalation-tier existence** ablation.
- They are orthogonal and both fire-ready; ARA is cheaper (3 arms, routing-focused) and a
  good :8090 warm-up, but **only this one settles the A-1 policy** and the D1 long-tail's
  methodological justification.
