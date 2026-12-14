# Cross-series synthesis — all 41 motions (Agora research-debate)

> **Status:** 41/41 CLOSED (2026-12-11, final commit `4f62e67`).
> **Scope:** Every adjudication across the three dossiers — D3 (20 local-AI platform
> topics, motions 01–20), D2 (ANE/IE archaeogenomics + integration, ane-1/2/3 + i-1/2/3),
> and D1 (comparative/historical + meta: ie-*, a-*, b-*, c-*). 43 adjudication artifacts
> total (41 distinct motions + the ANE-2-B′ and IE-1-rerun single-variable confirmation re-runs).
> This document synthesizes the *verdicts* and the *meta-patterns* — per-motion detail
> lives in `ops/research/adjudications/` and the draw-by-draw table in
> `docs/research/debate-series-index.md`.

---

## 1. The verdict rollup (all 41)

| # | Motion (topic) | Substantive verdict | ADR | Confidence | Bolt |
|---|----------------|--------------------|-----|-----------|------|
| 01 | Agent architecture / config layer | Architecture settled; config settled as **default**, 1 empirical flag open | EXP REQ | — | T |
| 02 | (D3, opening) | D3 protocol PASS | EXP REQ | — | — |
| 03 | State-ownership map | Option (c), Tiers 2–3: store owns status/recovery, transcript = append-only evidence | EXP REQ | — | T |
| 04 | Persona set vs evidence axis | Option (c): 2–3 personas + one diagnostic-dependent structural axis | EXP REQ | — | T |
| 05 | (seat draw #1) | PASS (full); 0/0 seat telemetry | — | — | T |
| 06 | Retrieval architecture | Two-gate provisional default | CLOSED (infeasibility fallback, gate NO-GO; FTS baseline S1 56%/S3 11%) | — | F |
| 07 | (GraphRAG) | Conservative provisional (c), pending calibration anchor | EXP REQ | — | F |
| 08 | Autonomy bounding | Bounded adaptive controller (c), pending 4-arm/7-stratum | EXP REQ | — | F |
| 09 | Oversight-task presentation | Claim-centered spine + non-coercive schema (c), pending A/B/A/B | EXP REQ | — | T |
| 10 | Autonomy mechanism | Risk/reversibility/scope tier + scope tracker (c), 7-pt provisional | EXP REQ | — | F |
| 11 | Run presentation | Layered progressive-disclosure + expert views (c) | EXP REQ | — | T |
| 12 | Preference/scope UX | Preference-scope model + boundary batch + undo (c) | EXP REQ | — | T |
| 13 | (D3) | PASS (full) | — | — | F |
| 14 | Unit-of-work | Option (c): hybrid + explicit exceptions policy | — | — | F |
| 15 | (D3) | CLOSED — A/B/C/D completion-gate ablation (5 draws): self-check sufficient (0% accepted-but-wrong, all subsets; floor note) | — | — | — |
| 16 | (calibration) | PASS (full); ρ decision open | EXP REQ | — | T |
| 17 | Migration rule | CLOSED (probe executed: runtime-primary at data-entry edge + cap-hit cost clause adopted per Bolt refinement) | — | — | T |
| 18 | Workflow classification (default) | Option (c); **PRIMARY default RESOLVED: (c) structured-primary** (orphan-ratio 30-trial, 2026-12-13; ADR-0084) | CLOSED | — | F |
| 19 | Durability contract | Stable op-identity + named delivery mode; at-least-once substrate, exactly-once per-tier | — | — | F |
| 20 | Verification scheme | Invariants from 18/19 contracts; generated transition tests; per-fault regression | EXP REQ (ablation-gated) | — | T |
| ane-1 | ANE origin framing | SUPPORTED as **framing** recommendation (narrow), NOT as empirical claim; "structured family" more honest default | — | narrow | — |
| ane-2 | ANE shared-admixture episode | Science sound; **G1 seat trip** (2/4 wipeout) broke synthesis — the pre-B′ baseline failure | — | — | F |
| ane-2-B′ | ANE (B′-platform re-run) | PASS (**full**) — strongest seat draw in series, 0/0; shared episode retained on parsimony | — | — | T |
| ane-3 | ANE | PASS (full) | — | — | F |
| i-1 | Integration (IE) | PASS (full) | — | — | — |
| i-2 | Integration (IE) | FIELD-TEST PASS (full) | — | — | — |
| i-3 | Integration (IE) | D2 protocol PASS (full) | — | — | F |
| ie-1 | CLV "best" for Anatolian+IE | **PLAUSIBLE, but the "best" superlative UNDEMONSTRATED**; CLV = strongest *current* candidate | — | 0.55–0.65 | F |
| ie-3 | Eastern vs Balkan route | SUPPORTED as **comparative ranking** (not proof); eastern = better-supported primary vector | — | 0.65 | T (A-3 inverse) |
| ie-4 | Steppe necessity | SUPPORTED (refined): steppe = **necessary node**; Narasimhan 2019 insufficient for mechanism | EXP REQ | 0.85 | F (genuine epistemic) |
| ie-5 | Tree vs network | NOT supported as *model* claim; partially as *methodological principle*; backbone + exactly 1 edge | DATA REQ | — | T |
| b-1 | Cross-tradition doctrine | ADOPTED (methodological-scope): core recoverable at formula/structure level, NOT at word level | — | — | T |
| b-2 | One origin of Mahāyāna? | **Pluralism** (no single founding program) better-supported, narrow margin; one-region (Gandhāra) limit | DATA REQ | 0.58–0.62 | T |
| b-3 | Reflexive awareness required? | **NOT SUPPORTED** as stated; Jñānagarbha map refutes the "requires" half | DATA REQ | — | F (genuine internal-consistency) |
| b-4 | Samyé sudden/gradual binary | **AFFIRMED with scope caveat**: narrow (793 showdown) effectively undisputed; broad genuinely open | — | moderate | T |
| a-1 | Should debate be the default? | SUPPORTED as **three-tier escalation** (T0 single-agent / T1 parallel-sampling / T2 adversarial debate); literal two-tier framing **incomplete** | — | 0.69–0.79 | F (conditional-refinement) |
| a-2 | Evidence-diversity value | Workload-qualified causal-pathway hypothesis: diversity → more *conclusion-changing* evidence on distributed workloads | — | 0.68–0.72 | F |
| a-3 | (meta) | PASS (full) | — | — | F |
| a-4 | (meta) | PASS (full) | — | — | — |
| a-5 | Verification-first? | **Regime-conditional** (NOT universal): detectable+high-cost → verification-first; no-oracle/upstream → not | — | 0.80 (high-cost) | F |
| c-1 | Snippet-vs-passage gap | **CONFIRMED + strengthened**: gap is structural in two senses (front-matter returns + PDF unfetchable) | — | — | T |
| c-2 | Norm-design | PASS (protocol); converges on the integration; strongest norm-design artifact in series | — | — | T |

**T/F legend** — Bolt `agrees_with_primary_verdict` (nemotron-bolt-e4b, :8092 CPU lane).
"—" = no Bolt file for that motion (early D3 opens + i-1/i-2/ane-1/a-4).

**Aggregate:** PASS (full or protocol) at the **gate** for all 41. Substantive ADR status is
**EXPERIMENT REQUIRED** for the majority of D3, **DATA REQUIRED** for the narrow-margin
historical/comparative claims (ie-5, b-2, b-3), and **CONFIRMED/ADOPTED** for the
methodological ones (c-1, b-1, i-*, ane-1). Bolt agreed on ~25/36 graded, dissented on
~11 — and every dissent was engaged, not dismissed (see §5).

---

## 2. The seven cross-cutting verdict patterns

These are the patterns that recur *across* dossiers — they are the actual "synthesis,"
distinct from any single topic.

### P1 — The "option (c) provisional + one decisive experiment" reflex
The single most common disposition, dominant across D3 (01–20). Nearly every platform
motion converges on a **conservative third option** as a *provisional default* and then
**refuses to declare the substantive question settled** — instead naming exactly one
pre-registered experiment (compute-matched battery, usability study, calibration anchor,
4-arm ablation, inventory) that would settle it. The debates reliably resolve the
**framing and the architecture** while deliberately leaving the **threshold/parameter** to
measurement. This is the series' signature epistemic discipline: *converge on the design,
defer the number.*

### P2 — Two-layer separation: uncontested observation vs contested interpretation
Universal in the empirical dossiers (ie-*, ane-*, b-*). The rooms split the
**observation layer** (the data/claims all four seats accept) from the **interpretation
layer** (the actual dispute) and attach the verdict to the latter. Verdicts therefore read
"supported **as a comparative ranking / model preference**, NOT as proof" (ie-3, ie-5, b-2,
ane-1). The layering is what keeps the empirical claims honest — the superlative never
rides on the uncontested base.

### P3 — "Currently best" is a time-bounded tournament claim, not a proof claim
Repeated in ie-1, ie-3, ie-4, ie-5. The word *"currently"* does real epistemic work: it
lowers the defender's burden (no need to prove the interpretive bridge) and raises the
challenger's (must show a **specified** competitor wins on a **named** criterion). A model
can be "the best *current* candidate" by the *absence of a specified rival*, and the rooms
state that explicitly rather than dressing absence-of-competitor as affirmative proof
(ie-1 is the cleanest example: 0.65 at the genetic layer, but the superlative as-stated only
~0.55).

### P4 — Narrow margins stated honestly, not inflated
When the evidence genuinely does not discriminate, the room says so. b-2: pluralism wins by
0.58–0.62 and "no evidence dimension cleanly discriminates." ie-3: 0.65 with an explicit
**asymmetric-evidence caveat** (strong on the genetic axis, weak on the linguistic axis).
ie-4: 0.85 but *refined* to a causal-structure claim, not a universal causal claim. No
verdict in the series over-claims its margin.

### P5 — Scope caveats are load-bearing, not decoration
Verdicts are always **scope-bound**, and the scope boundary is the finding, not a footnote:
b-4 (affirmed the **narrow** reading — 793 as binary showdown — while the **broad** reading
remains genuinely open), ie-5 (backbone + **exactly one** justified contact edge; "tree+1 edge"
and "network with a backbone" are empirically equivalent for this case → the dispute is
terminological), a-5 (verification-first is regime-conditional, *not* universal).

### P6 — Refinement beats refutation
Challengers mostly **narrow or condition** a motion rather than overturn it. ie-4: the motion
was refined mid-run ("a precision improvement, not a refutation"). ie-5: not supported *as a
model claim* but partially supported *as a methodological principle*. ie-1: PLAUSIBLE, superlative
UNDEMONSTRATED. b-3: split into two readings and each resolved on its own terms. The
adversarial structure produces *sharper* claims, not just *defeated* ones.

### P7 — The ADR status is the honest output, not the verdict label
The recurring ADR disposition is the real deliverable: **EXPERIMENT REQUIRED** (most common,
~15 motions), **DATA REQUIRED** (the narrow-margin historical claims), **CONFIRMED / ADOPTED**
(methodological). The debate's job is framed as producing a **decision artifact + a decisive
experiment**, not a final answer. This is enforced by the A-3 convention (§5.2).

---

## 3. Meta / method reliability findings

### 3.1 G5 citation integrity: 0 fabricated across all 41
The single most impressive reliability result. Every DOI / arXiv / venue citation in every
motion was live-verified (in-room by the evidence-auditor where tools allowed, and/or by the
operator post-run). The nuances that surfaced were **metadata conflations and in-room
"held-unverified" flags**, none of which rose to fabrication:
- **Kellner (b-3):** DOI `10.1007/s10781-010-9091-y` is real (2010, *J. Indian Phil.* 38(3)),
  but the room cited "2011, 39(4-5):411–426" — the volume/pages/year of a *different* Kellner
  paper (Infinite Regresses, `s10781-011-9139-7`). Minor conflation, not invention. In-room auditor
  caught the year.
- **Salomon 2021 (b-2):** the room's own auditor correctly held it UNVERIFIED in-room
  (no in-room DOI); operator resolved it live post-run (JIABS 44:355–401, `10.2143/JIABS.44.0.3290296`).
- **Mathes JIABS 48 (b-4):** the one citation verified **both** in-room and live to exact
  title/subtitle/volume/pages/DOI/abstract — the series' gold standard.
- **Smit et al. arXiv:2311.17371 (a-1):** verified in-room + live (ICML 2024, PMLR 235); the
  room's best move was *narrowing* the citation (MAD is benchmarked vs parallel-sampling, not a
  raw single-agent) rather than over-claiming it.

### 3.2 The A-3 convention (applied 14+ times): "PASS (full) = gate verdict, not motion settlement"
The discipline that keeps the whole series honest. Every adjudication states **two separate
verdicts**: (1) the **gate verdict** (G1–G5 met, a decision artifact was produced) and (2) the
**substantive verdict** (what the evidence actually supports). "PASS (full)" attaches only to
(1). This forces the honest case — e.g. motion 18's PRIMARY default "remains unresolved" even
though the gate PASSED (full) — to be written out rather than hidden behind a green gate.
(That honest residue was later settled by the 30-trial orphan-ratio ablation → (c)
structured-primary, ADR-0084, 2026-12-13 — the convention preserved the claim in a testable
state in the meantime.)

### 3.3 Bolt second-opinion: 3 genuine FALSE classes + wording refinements
Bolt (a 4B-class CPU model) was used as an independent second reader on every roster
motion (56 draws / 55 unique motions after post-series adds — the authoritative
re-count is `docs/research/bolt-calibration-log.md`: 30 T / 26 F, 261/294 claims
supported, 88.8%; the original 41-series rollup was 36 draws, ~25 agree / ~11
dissent). The dissents fell into **three genuinely useful classes** (not
noise), all engaged honestly:
1. **Genuine epistemic refinement** — ie-4 (argument-from-absence: the "necessary node" rests
   partly on absence of a specified competitor, which is weaker than it reads).
2. **Genuine internal-consistency catch** — b-3 (the draft over-anchored its verdict on the
   unresolved P3/Q1 reading, while the load-bearing Jñānagarbha counterexample is Q1-independent).
3. **Conditional-verdict refinement** — a-1 (the "supported" label attaches to the *corrected*
   three-tier policy, not the *literal* two-tier motion, which was technically flawed).
Plus several **wording-precision** dissents (b-2 "0 fabricated" phrasing; b-4 "uncontested" →
"effectively undisputed"). **None were gate trips**; all three substantive classes were
accepted and the adjudication wording fixed. (Two dissents were honestly *rejected* as
misreads — a-1's "overstates finality" cited the artifact's own "provisionally thresholded"
language back against it.)

### 3.4 ADR-0083 seat enforcement: 33/33 confirmation draws, all 0/0
The B′-platform fix (seat on `RoomMember.seat` → frozen into `forum_participation` as the
agent's in-room identity, gated by `AGORA_DEBATE_SEAT_ENFORCE`) was confirmed across **33
draws, every one 0/0** crosstalk/drift (driver hook and independent CLI agree) — 32 through
series close + the post-series motion 21 (see `docs/research/debate-series-index.md`). This
is the post-mortem of the original ANE-2 failure, where a 2-of-4 seat wipeout *broke the
synthesis deliverable* (the pre-B′ baseline). The identity-binding held for the entire
post-fix series — the process-side result that most directly validates the method under
scrutiny in a-1. The post-series origin-debates deep arm (5 debates, paper Appendix C) held
the same 1.000/0.000/0.000 floor on every draw (n=66/72/44/70/57), extending the streak.

### 3.5 The meta-result (a-1) is self-consistent
The final motion evaluated the *method itself*: should multi-agent debate be the default?
Verdict: **no — it should be optional escalation** (Tier 0 single-agent default → Tier 1
parallel sampling + majority → Tier 2 adversarial debate, triggered by *adversarial
uncertainty*, not mere difficulty). And the series already operated exactly that way: every one
of the 41 motions was **operator-curated and fired individually** against a **pre-committed
gate**, not run as an unattended default. The method's self-critique and the method's actual
operation agree.

---

## 4. Theme-level verdict synthesis

### 4.1 Local-AI platform (D3, 01–20) — "converge on design, defer the number"
Twenty independent platform decisions, and the pattern is remarkably uniform: a **conservative
third option (option c)** becomes the provisional default; the *architecture* is settled; the
*threshold* is handed to a pre-registered experiment. The durable architectural spines that
emerged (each gated, not declared final):
- **State ownership:** durable store owns status/recovery; transcript is append-only *evidence*
  with a load-bearing reconciliation role (03).
- **Autonomy:** risk/reversibility/**scope** tier as the primary mechanism + a scope tracker as
  the architecture-neutral control + a post-hoc log (08, 10).
- **Durability:** at-least-once substrate, exactly-once as a *per-tier discipline* for
  irreversible ops; stable operation identity + named delivery mode (19).
- **Verification:** invariants derived from the 18/19 contracts (fidelity-checked), generated
  transition tests for pause/restart/retry/cancel interleavings, every found fault locked as a
  deterministic regression (20).
- **Presentation:** layered progressive disclosure + user-selectable expert views (11);
  claim-centered spine with chat demoted to one channel (09).
The former honest residue — motion 18's **default classification for a new,
unclassified workflow** — is **RESOLVED** by the 30-trial orphan-ratio
ablation (2026-12-13): verdict **(c) structured-primary** (pooled orphan
ratio 0.2813; graceful-stop orphans +3.2pp vs hard-kill, so the leak is the
absence of a cancellable parent lifetime, not the kill mechanism) →
**ADR-0084** (client disconnect cancels the run), implemented in
`launch_debate.sh` (`b16f57e`).

### 4.2 Archaeogenomics (ANE, IE) — "observation settled, interpretation is a tournament"
The empirical dossiers are the cleanest demonstrations of P2/P3/P4/P5. The observation layers
are uncontested (e.g. ~4/5 CLV-related ancestry in Yamnaya, ie-1); the disputes live entirely in
the interpretation layer and are resolved as **rankings with calibrated confidence and explicit
scope**, never as proofs:
- **CLV (ie-1):** strongest *current* candidate (~0.65 genetic layer), superlative UNDEMONSTRATED
  as-stated (~0.55) — the comparison framework was never specified.
- **Eastern vs Balkan (ie-3):** eastern = better-supported *primary* vector (0.65), asymmetric
  across axes.
- **Steppe necessity (ie-4):** a steppe-related demographic presence is a **necessary node** in
  the causal structure (0.85), but the Narasimhan 2019 ancestry data are **epistemically
  insufficient** for the transmission mechanism → EXP REQ.
- **Tree vs network (ie-5):** standard branching backbone (mandatory) + **exactly one** justified
  directed contact edge; the "tree + 1 edge" vs "network with a backbone" dispute is
  **terminological**, not empirical.

### 4.3 Comparative religion / Buddhist studies (b-arc, ane) — "pluralism, narrow margins, scope-bounded"
- **Mahāyāna origin (b-2):** **pluralism** (no single founding program) is the
  better-supported model by a *narrow* margin (0.58–0.62); the central feature of the evidence is
  its **one-region (Gandhāra) limitation**, and **no evidence dimension cleanly discriminates**
  between the models. DATA REQ.
- **Reflexive awareness (b-3):** **not required** as the motion states it — the Jñānagarbha
  argument map (a specified thinker, specified text, internally coherent, using *no* reflexive
  term) refutes the "requires" half.
- **Samyé binary (b-4):** **affirmed with scope caveat** — the narrow reading (the binary fixing
  793 as a doctrinal showdown) is effectively undisputed; the broad reading is genuinely closer
  and turns on an unverified default-usage datum (asymmetric impasse).
- **Cross-tradition doctrine (b-1):** ADOPTED as a methodological-scope statement — a doctrinal
  core is recoverable at **formula/structure** level (two run-constructed probes as positive
  evidence) but *not* at the **word** level.

### 4.4 Meta / method (a-1, c-1, a-3, a-5) — "the method audits itself"
- **a-1:** debate = optional **escalation**, not default (three tiers).
- **c-1:** the snippet-vs-passage citation gap is **structural in two senses** — search engines
  return front matter, not interior passages, for book-length sources, *and* the tooling cannot
  fetch the dominant book format (PDF). No in-room policy closes the PDF gap until a
  `pdf_extract`-class tool exists. (This finding directly motivated the ADR-0082 fetch_url
  PDF/EPUB/DOCX extension.)
- **a-5:** verification-first is **regime-conditional** — high-value in the detectable+high-cost
  regime (code with tests, citation-heavy research), not the no-oracle/upstream regime (novel
  hypothesis, architectural design).

---

## 5. What the 41 collectively say

Strip the topics away and the series is one repeated experiment in **calibrated,
scope-bounded, adversarially-refined inference under a single local model**. The consistent
results:

1. **Gate ≠ settlement.** 41/41 cleared their gates; the *substantive* questions were settled
   only where the evidence actually discriminated, and marked EXPERIMENT/DATA REQUIRED where it
   did not. The series never let a green gate masquerade as a proven claim (A-3 convention).
2. **Adversarial debate sharpens rather than merely refines-or-destroys.** P6: challengers
   refined (ie-4), split (b-3), scope-bounded (b-4), or confirmed-and-strengthened (c-1). The
   net effect on the corpus was *higher precision*, not more "wins."
3. **The method is self-consistent about its own cost.** a-1 concluded debate should be
   escalation, not default — and the operator ran it exactly that way. The 41 motions are
   themselves the evidence for the three-tier policy (every one was a Tier-2 draw fired on
   adversarial-uncertainty, not difficulty).
4. **Reliability held end-to-end.** 0 fabricated citations in 41 motions; 33/33 zero seat
   crosstalk post-ADR-0083 (32 through series close + motion 21; the origin-debates deep arm
   held the same floor on all 5); an independent 4B reader caught 3 genuine internal-consistency /
   epistemic issues that the primary adjudicator then fixed.

**Open items handed forward** (the deliberate "defer the number" residue): ie-4's transmission
mechanism (new data), ie-5 / b-2 / b-3's DATA-REQ specifics, and the A-1 four-arm
matched-budget Tier-2-Existence test (the decisive experiment for the escalation policy
itself). Motion 18's default-workflow classification is no longer open — it closed
2026-12-13 (30-trial orphan-ratio burn, ADR-0084: (c) structured-primary wins).

---

## 6. Post-series extensions (2026-12-11 → 2026-12-14)

Extensions fired after the 41-motion close, on the same governed-debate class. They do not
change the 41-motion core results; they extend them (paper Appendices C/D):

- **Motion 21 (flagship, post-series)** — multi-model routing policy, closed 2026-12-11;
  seat floor held (33/33 streak).
- **Origin-debates deep arm (5 debates, closed 2026-12-13)** — Uralic / Yeniseian / Ket /
  Altaian / Ashina, 6 bound seats × 6-nudge protocol, 11.4 h wall, 344 posts, 730 calls,
  24.5M tokens. Verdicts: SUPPORTED / NEITHER-neg-SUPPORTED / PARTIAL / PARTIAL / SUPPORTED;
  0 fabricated citations across all 5. The live judges diverged from the gold standard only
  on the verdict *label* (more agnostic), not substance — and Ashina (a scope-of-evidence,
  meta-scientific motion) is the clean two-level convergence. Bolt produced the arm's first
  `agrees=False` (Altaian, all claims supported, rationale dissent) — a fourth dissent class,
  dispositioned as an adjudication-rationale repair (rubric gap demoted to corroborating).
- **Motion 05 ARA (Phase 1 + Phase 2, closed 2026-12-14)** — the routing question
  (retrieval-first vs long-context fill) settled by measurement on the actual :8090 slot.
  Phase 1: local cost-curve calibration anchor (retrieval-first is the cheap default).
  Phase 2: valid salted n=3 3-arm ablation — **H1 CONFIRMED**: single-shot top-8 retrieval
  is provably coverage-starved on the cross-doc / contradictory / multi-hop cases
  (omission_rate 1.0 on C3/C4/C5) while fill recovers them; retrieval wins the single-doc
  case (C1) at 1/59 the fill prefill cost. Verdict: option (c) adaptive, with a
  **coverage-based** escalation gate (not length-based). The first unsalted burn was
  42/54 cache-poisoned and the harness's `cached>2%` guard correctly voided it — the
  measurement machinery catching its own validity threat, the series' canonical pattern.
- **Motion 10 re-draw (post-series confirmation, closed 2026-12-14)** — re-fired the
  already-closed motion 10 (risk/reversibility/scope tiering, EXPERIMENT REQUIRED) to
  confirm; same verdict (PASS full GATE / EXPERIMENT REQUIRED), closing the 3 design gaps
  draw #23 left open. Bolt: A-3 label-semantics FALSE (consistent with draw #23).
