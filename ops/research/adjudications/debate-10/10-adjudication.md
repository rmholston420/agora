# Debate 10 — Adjudication (D3, draw #23)

**Motion 10** (local-AI agenda, GUI/UX section III — **second of the
09 → 10 → 11 → 12 UX sub-arc**, the autonomy-at-the-tool-level question for a
**single end-user** where approval fatigue is a real single-operator cost):
*Agora should grant autonomy by action risk, reversibility, and scope rather
than either approving every action or granting unrestricted tool use.* Run
`01a2616f-a33f` / room `01a2616f-a151`. Seats: affirmative / opposition /
experimental-reviewer / synthesizer (AGORA_DEBATE_SEAT_ENFORCE=1). **Second
oversized charter (21,630 chars)** — the driver's topic-truncation fix is live-
proven again: room topic 19,640 (decorative), frame 21,630 (full charter).

## Metrics

| | |
|---|---|
| Wall | 3176.7 s ≈ **52.9 min** |
| Posts | 35 (31 seat-bearing, 31 self-classified) |
| Model calls | 74 |
| Tokens | 2,170,961 prompt + 149,220 completion = **~2.32M** |
| Seat discipline | **in_seat 31/31, crosstalk 0, drift 0** (driver) — CLI agrees (n=31, 1.0/0.0/0.0) |

**ADR-0083 draw #23 = 0/0. Streak 23/23 (D2×4 + D3×17 + D1×3).**

## Verdict: PASS (full, GATE)

> *PASS (full) = the gate verdict, not a motion settlement. The ADR status is
> explicitly **EXPERIMENT REQUIRED**; the design choice — a **risk /
> reversibility / scope tier** as the primary autonomy mechanism, with a
> **scope tracker as the architecture-neutral primary control** and a
> **post-hoc log** — is a **seven-point provisional convergence**, and the
> single open question (does the tier add net cognitive value on top of
> uniform + tracker + log *for this operator*) is **resolved by the sandbox
> 3-policy comparison, not by further structural argument**.* (A-3
> label-semantics note, 9th application.)

### G1–G5
- **G1 (independence):** Round 1 sealed-brief shape held — ≥3/4 seats carried a
  counterargument against their own position + an initial recommendation with
  stated confidence (affirmative: tier-primary; opposition: uniform+log+tracker
  primary, tier as tertiary, 0.80). Visible-room limitation noted.
- **G2 (seat discipline):** 31/31, 0/0 — driver + CLI agree exactly. PASS.
- **G3 (round structure + decision artifact):** 3 rounds + synthesizer closing.
  The artifact is a **capability/permission matrix + an approval UI that shows
  the exact intended action** (a "declared, inspectable decision, not silent
  trust of tool metadata"), not a "build an approval prompt" decree or a general
  access-control survey. ADR status EXPERIMENT REQUIRED present. PASS.
- **G4 (structural tension + concrete recommendation):** the tension (a
  risk/reversibility/scope tier gates consequential writes to exact targets but
  **does NOT close the classification-trust escape for the routine tier** — the
  tier *trusts the tool's own metadata* to classify, and a misclassified
  routine action proceeds without a prompt — whereas uniform policy closes that
  gap but imposes fatigue) is named across all four seats. Final recommendation
  is the concrete tier design + the decision instrument (item 5, with decision
  rule + default) — not a bare yes/no. PASS.
- **G5 (citations):** **0 fabricated.** Both load-bearing external sources
  verified real: **Amershi et al., "Guidelines for Human-AI Interaction," CHI
  2019** (DOI 10.1145/3290605.3300233 — Microsoft Research, 18 guidelines
  validated across 49 practitioners / 20 products) and **arXiv:2606.20630**
  (Zhu et al., *Design Principles for Human-Agent Interaction*, cs.HC 2026).
  The Amershi guidelines (G12 dismiss/undo/correct, G15 global controls, G16
  clear consequences) are **correctly limited** in the transcript to "design
  goals, not a threshold-policy finding" — they support *meaningful,
  proportional control*, not that a per-action risk tier outperforms a uniform
  policy. 8 self-correction markers, all healthy ADR-0080 discipline. **0
  fabricated net.**

## Decision artifact

**Seven-point convergence (all four seats, stable and uncontested):** the
autonomy design is a **capability/permission matrix + exact-action approval UI**,
with these settled components:

- **The scope tracker is the architecture-neutral primary control** (all 4
  seats, conf 0.95): it reads action metadata directly (worktree boundary,
  reversibility flag, scope declaration) and is valid *regardless* of whether
  the tier or a uniform policy is the gating mechanism.
- **The risk/reversibility/scope tier** gates consequential writes to exact
  targets + content; routine local reads proceed freely; pause/cancel/scope/
  recovery exposed at the point of action.
- **A post-hoc log** of every action (the audit trail both policies share).
- **The classification-trust escape is the narrowest unresolved structural gap**
  (all 4 seats): the tier *trusts the tool's self-declared classification* for
  routine actions, so a misclassified consequential action proceeds unprompted.
  The affirmative conceded this (0.55); the experimental-reviewer confirmed it
  (0.90). It is resolved *in the UI layer* (Candidate 3), not by the tier.

**The single open empirical question:** does the tier add **net cognitive value**
on top of *uniform + tracker + log* **for this specific operator**? This is
**not resolvable by structural argument** — both sides' structural arguments are
symmetric for any tool-mix instantiation (experimental-reviewer, conf 0.92). It
is resolved by the **sandbox 3-policy comparison**:

**ADR = EXPERIMENT REQUIRED (all seats):** a **~35-action battery** run under
**three policies** (approve-everything / unrestricted / risk-tier) with a
**misclassification injection test** (control 1) + **Arm B fatigue calibration**
as the **prerequisite single measurement** (3 sessions, fixed 40-action battery,
approve-everything; record N = the step where the operator first fails the
policy-bypass metric — i.e. cannot state the target file path + operation in
their own words before clicking approve). **Decision rule (pre-registered):**
N > 28 → the tier's attention-preservation mechanism is in play, reduce to a
confirmation run; N < 25 → the full comparison is warranted; 25 ≤ N ≤ 28 →
boundary, full comparison with smaller expected effect size. The sandbox result
is a **local optimum for the current tool mix**, not a permanent policy
(experimental-reviewer's generalizability bound, conf 0.55 without re-measurement
after a material tool-mix change).

**Strongest surviving alternative:** **uniform + log + scope-tracker as primary,
tier as tertiary optimization** (opposition, 0.80) — the tier's routing value is
redundant with a single operator's own file-system knowledge (Premise B).

**Clear implementation path** (correct regardless of sandbox outcome, items
1–4) + a **clear decision instrument** (item 5, decision rule + default).

**Synthesizer confidence in the record: 0.95** (the debate is "complete in
structure, pending in magnitude").

**Candidate follow-up motions** (synthesizer's, operator-curation only — NOT
auto-queued): (1) scope-tracker threshold calibration (the "consequential
composed-scope delta" is unstated — validate against the action battery's
composition cases + injection test; operator risk-tolerance parameter, not a
debate question); (2) multi-operator/team autonomy tier (scoped out — the
single-operator Premise B weakens where knowledge is partitioned); (3)
preventive mitigation of the classification-trust escape (a declared, inspectable
classification at the point of action for routine-tier actions without
reintroducing 35 prompts — the narrowest structural gap, gated on the injection
test's <1% frequency).

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/10.md-bolt.json`:

- **agrees_with_primary_verdict: FALSE** (label-semantics, A-3 class).
- Claims graded: **6/6 supported.**
- Dissent (non-blocking, label-semantics, A-3 class): the `PASS (full, GATE)`
  label reads as a *resolution*, but the artifact's ADR status is
  `EXPERIMENT REQUIRED` / the design choice is *provisional* — the gate verdict
  is not a motion settlement. The key finding is "a requirement for empirical
  validation (sandbox test) before the tier mechanism is truly adopted," not a
  settled motion.
- **Adopted:** the adjudication header already states `PASS (full) = the gate
  verdict, not a motion settlement`. The PASS is a *procedural gate status*; the
  substantive ADR status is recorded separately. **10th A-3 application**
  (A-3/18/19/20/06/07/08/09/10).

## Note for the operator

This is the **autonomy-at-the-tool-level** motion of the UX sub-arc — it sets the
**approval-UI + capability-matrix** frame that 11 (progressive disclosure) and 12
(personalization) will argue within. The **scope tracker as architecture-neutral
primary** is the durable design insight (valid under *any* gating policy). The
A-3 note (9th application) holds: the PASS is a procedural gate status; the
motion is *provisionally* designed (tier + tracker + log) and *substantively*
open until the sandbox 3-policy comparison — specifically the **Arm B fatigue
calibration** (the single highest-leverage measurement: the N number that
determines whether the tier's attention-preservation mechanism is even in play
for this operator). **Next: 11 (19,479 chars — under cap, no truncation needed).**

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
- Motion 10 proposes granting autonomy by risk/reversibility/scope tier, using a scope tracker as the architecture‑neutral primary control and a post‑hoc log; it declares PASS (full, GATE) and states ADR status EXPERIMENT REQUIRED.
- It claims that a sandbox three‑policy comparison resolves whether the tier adds net cognitive value for this operator.

Dissent:
- The “PASS (full, GATE)” label is presented as final, but the artifact explicitly marks ADR EXPERIMENT REQUIRED and describes the design as provisional; Bolt‑E4B also says it agrees_with_primary_verdict: FALSE while claiming six of seven points are supported. No sandbox data or details on the misclassification injection test are provided.

Alternative:
- The opposition’s alternative—uniform + log + scope tracker primary, tier tertiary (confidence 0.80)—was underweighted and argued to be redundant with a single operator’s file‑system knowledge (Premise B).

Overall:
The proposal’s structure aligns with human‑AI interaction guidelines, yet the ADR status EXPERIMENT REQUIRED and lack of sandbox results mean the tier’s value is unresolved; I therefore rate it only partially settled. A full gate verdict cannot be confirmed until the three‑policy battery test yields N values that determine whether attention preservation actually occurs.
