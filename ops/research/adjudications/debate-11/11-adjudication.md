# Debate 11 — Adjudication (D3, draw #24)

**Motion 11** (local-AI agenda, GUI/UX section III — **third of the
09 → 10 → 11 → 12 UX sub-arc**; the information-density / progressive-disclosure
question — refines 09 (what the interface is organized AROUND) by asking what is
SHOWN BY DEFAULT vs on drill-down): *Agora should show concise run summaries with
drill-down evidence and operational traces, rather than streaming every internal
event into the main interface.* Run `01a261a8-fa26` / room `01a261a8-f835`.
Seats: affirmative / opposition / experimental-reviewer / synthesizer
(AGORA_DEBATE_SEAT_ENFORCE=1). 19,479 chars — under cap, no truncation needed.

## Metrics

| | |
|---|---|
| Wall | 3036.7 s ≈ **50.6 min** |
| Posts | 32 (28 seat-bearing, 28 self-classified) |
| Model calls | 62 |
| Tokens | 2,003,339 prompt + 150,538 completion = **~2.15M** |
| Seat discipline | **in_seat 28/28, crosstalk 0, drift 0** (driver) — CLI agrees (n=28, 1.0/0.0/0.0) |

**ADR-0083 draw #24 = 0/0. Streak 24/24 (D2×4 + D3×18 + D1×3).**

## Verdict: PASS (full, GATE)

> *PASS (full) = the gate verdict, not a motion settlement. The ADR status is
> explicitly **EXPERIMENT REQUIRED**; the design choice — a **layered
> progressive-disclosure run presentation with user-selectable expert views
> (option c)** — is a **convergence**, and the single open question (is the
> default layer **summary-first** or **stream-first**) is **resolved by the
> CMCU-B usability battery, not by further structural argument**.* (A-3
> label-semantics note, 11th application.)

### G1–G5
- **G1 (independence):** Round 1 sealed-brief shape held — each seat carried a
  counterargument against its own position + an initial recommendation with
  stated confidence (affirmative: summary-first V3, 0.73; opposition:
  stream-first V1, 0.73). Visible-room limitation noted.
- **G2 (seat discipline):** 28/28, 0/0 — driver + CLI agree exactly. PASS.
- **G3 (round structure + decision artifact):** 3 rounds + synthesizer closing.
  The artifact is a **run presentation policy** (event taxonomy + default layer
  + drill-down path + user-selectable expert views), not a "make the console
  prettier" decree or a general information-design survey. ADR status
  EXPERIMENT REQUIRED present. PASS.
- **G4 (structural tension + concrete recommendation):** the tension (summary-
  first drowns the operator's signal-to-noise on dense multi-tool runs vs
  stream-first loses the "anomaly is one drill-down away" auditability) is named
  across all four seats. Final recommendation is the concrete option (c) design
  + the CMCU-B decision instrument — not a bare yes/no. PASS.
- **G5 (citations):** **0 fabricated net — and a textbook ADR-0080
  citation-integrity event.** (a) The affirmative cited **Amershi et al., CHI
  2019** (the 18-guidelines paper) with a **mistyped DOI**
  (`10.1145/3290605.3300442`); the opposition AND the experimental-reviewer
  independently caught it via live search (correct: `10.1145/3290605.3300233`,
  verified real in 10), and the affirmative **self-corrected in R2** before
  synthesis. **Citation error, not fabrication** — the paper is real, the DOI
  suffix was wrong, caught + fixed in-round: the G5 gate working exactly as
  designed. (b) The opposition's **Motadata (2024)** citation is **unverified
  AND directionally misaligned** (it supports filtering, not the opposition's
  anti-filtering argument) — correctly flagged by the synthesizer and *not*
  adopted. 16 self-correction / unverif markers, all healthy ADR-0080
  discipline. **0 fabricated net.**

## Decision artifact

**Convergence (all four seats):** **option (c) — layered progressive disclosure
with user-selectable expert views.** The debate is *not* about whether the layers
exist; it is about which layer is default.

**Non-negotiables (accepted regardless of the default-layer outcome):**
- **R1 — Drill-down integrity:** the full tool record is always reachable, never
  destroyed; an anomaly is one drill-down away.
- **R2 — Observed/generated split:** tool records are **facts** (observed
  events — what the agent *did*); model rationales are **labeled
  interpretations** (generated explanations — a plausible-but-not-guaranteed
  account of *why*). A misleading self-report must **not** pass through the
  summary as "evidence." This is the load-bearing honesty discipline of the
  whole sub-arc.

**Scope narrowing (opposition's R1+R2 concession):** the debate collapses to a
**single decision variable** — within option (c), is the **default layer
summary-first (V3)** or **stream-first (V1)**?

**The single open variable (equal confidence = empirically undetermined):**

| Seat | Position | Confidence |
|------|----------|------------|
| Affirmative | Summary-first (V3) | 0.73 |
| Opposition | Stream-first (V1) | 0.73 |
| Experimental-reviewer | Conditional lean summary-first | 0.68 |

**ADR = EXPERIMENT REQUIRED (all 4) — the CMCU-B** (compute-matched
counterbalanced usability battery), **design-complete** by the experimental-
reviewer: **3 variants** (V1 stream-first / V2 middle / V3 summary-first),
**5 injected anomalies (A1–A5)** with A5 timing locked (T+0s warning, T+90s
failure, 60s detection window), **mode-conditioned A5 detection** (monitoring vs
active), **switch-decision log** as the primary behavioral instrument, **A4
cross-check** for the observed/generated split, baseline measurement (per-run
event count, line count, observed/generated proportion), and **predeclared
acceptance criteria** for all three outcomes + mixed. The opposition's A5-
invisibility spec (the deprecation warning must NOT trigger any of the five alert
categories) and the reviewer's sliding-window spec are both incorporated.

**Pre-specified design fixes** (parameter adjustments within the winning
variant, NOT variant eliminations): ticker salience (larger font, amber, warnings
badge); pinned warnings window (low-severity events accumulate in "warnings
since last acknowledgment"); causal-chain view at Level 1 (drill on a failure
auto-surfaces the preceding low-level warnings); A4 cross-check prompt ("Model
states X. Tool record shows Y. [Match / Mismatch]"); color-coded amber
"INTERPRETATION" badge for generated explanations.

**Strongest surviving alternative:** stream-first (V1) as default, with the
summary as an opt-in overlay (opposition, 0.73) — the auditability / "anomaly is
one drill-down away" argument.

**Residual (narrow, study-resolved):** the operator's real per-run event counts
remain unposted, so the readability argument's *scale* parameter is an
[INTERPRETATION] pending that data (named, non-load-bearing). 3 candidate
follow-up motions (operator-curation only, NOT auto-queued).

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/11.md-bolt.json`:

- **agrees_with_primary_verdict: TRUE** — 5/5 claims supported.
- Note (A-3 label-semantics class, **inverse flavor** — first of this type):
  Bolt argues the `PASS (full, GATE)` label *under*-states the result — "the
  convergence on Option (c) and non-negotiables (R1/R2) suggests a high degree of
  structural agreement beyond a mere procedural check." I.e. the usual A-3 note
  runs *strong→weak* (PASS overstates); here it runs *weak→strong* (PASS
  understates). Either way the label is a **gate status, not a settlement**.
- **Adopted:** the adjudication already separates the gate verdict (PASS full)
  from the substantive ADR status (EXPERIMENT REQUIRED, CMCU-B) and records the
  genuine option-c + R1/R2 convergence *above* the single open default-layer
  variable — so the inverse reading is already honored in the body. No change
  needed. **A-3 class 12th application (first inverse-flavor).**

## Note for the operator

This is the **information-density / progressive-disclosure** motion of the UX
sub-arc — it fixes the **observed-events vs generated-explanations split (R2)**
and the **drill-down integrity guarantee (R1)**, the two honest-by-construction
properties 12 (personalization) will build on. The **single open variable**
(summary-first vs stream-first default) is cleanly reduced to an
empirically-undetermined question (both sides 0.73) and handed to the CMCU-B.
The A-3 note (11th application) holds: the PASS is a procedural gate status; the
motion is *provisionally* designed (option c + R1/R2) and *substantively* open
until the CMCU-B's switch-decision log decides the default layer. The G5 event
(mistyped Amershi DOI caught + corrected in-round; Motadata unverified + flagged)
is a clean demonstration of the citation-integrity gate. **Next: 12 (21,896
chars — oversized, safe under the truncation fix; LAST of the pre-registered
09→10→11→12 sequence).**
