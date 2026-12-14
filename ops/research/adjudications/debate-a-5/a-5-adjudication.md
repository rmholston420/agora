# Debate A-5 (D1) adjudication — verification vs additional planning/discussion effort

Run `01a25daf-5cb1-77d4-82a8-7420f78bee31`, room `01a25daf-553b-7fe0-80f8-c70951a50a6c`,
2026-12-10 02:01–03:03 UTC (≈61 min, 38 posts, 34 self-seated).
`AGORA_DEBATE_SEAT_ENFORCE=1` (B′-platform, ADR-0083 standing default).

Motion (D1, allocation axis): **Verification should receive more engineering
effort than additional planning or discussion agents** — i.e. for a *fixed
marginal* budget, an independent verifier (source checks, executable tests,
reproducible queries) buys more reduction in the failure rate that *actually
ships* than another planner / discussion round.

## ADR-0083 seat telemetry — confirmation draw #9

Driver (state.json) and host CLI agree:

```
n=34  in_seat=34  crosstalk=0  drift=0  other=0
rates 1.000 / 0.000 / 0.000
```

**0/0 — streak extended to 9/9** (D2×3 + D3×3 + D1×3). Third D1 path.

## Gate results (pre-committed, D1 protocol)

- **G1 — PASS.** All four Round-1 briefs carry a stated confidence AND a
  strongest counterargument against their own position. Confidences tracked
  across rounds with itemized moves: advocate 0.70→0.72→0.74→0.73, challenger
  0.68→0.70, evidence-auditor 0.78, synthesizer 0.80. The challenger's opening
  concedes the motion's own scope limit *up front* ("it holds in the
  detectable + high-cost regime, and I do NOT claim it holds universally").
- **G2 — PASS (scope precondition honored).** Seats argue the **marginal-budget
  allocation** question throughout; **0 posts reframe A-5 as A-2** (independent-
  evidence vs persona diversity) — the only A-2 mentions are the charter's own
  "do not reframe" guardrail. The matched-budget comparison (not absolute cost)
  is maintained as the operative framing.
- **G3 — PASS (all five decisive tests worked).** Test #1 (matched budget:
  the 0.33 vs 0.55 calculation), Test #2 (detectable-vs-upstream partition),
  Test #3 (error-cost × detectability), Test #4 (infrastructure as a third
  party) each receive at least one substantive cross-examination post — not
  name-drops. Test #5 (the controlled A/B/C/D comparison design) is confirmed
  sound in the disagreement split.
- **G4 — PASS (the partition holds).** Every failure-mode citation is
  classified before use. Post-audit classification: **3 clearly detectable, 4
  partially detectable, 7 upstream** (was 4/3/7; FM-2.6 moved per the advocate's
  press — the auditor reclassified it as "partially detectable" because the
  NL-to-action mapping is a second LLM reasoning pass, not a deterministic
  rule). The motion is scoped to the regime where verification actually pays
  (detectable + high-cost: code with tests, citation-heavy research,
  reproducible-query pipelines).
- **G5 — PASS (citation gate). 0 fabricated sources.** Both load-bearing
  external claims live-verified independently:
  1. **MAST (arXiv:2503.13657, "Why Do Multi-Agent LLM Systems Fail?")** —
     FC1 = **41.77%** (v2 headline, exact match). FC3 sub-modes
     **6.2 + 8.2 + 9.1 = 23.5%** (this is the **v3**, 26 Oct 2025, figure —
     FM-3.1 6.20 / FM-3.2 8.20 / FM-3.3 9.10). The room's corrected
     "23.5% not 21.3%" is **accurate to v3**; the v2 headline is 21.30%
     (7.82+6.82+6.66). Provenance nuance, not fabrication.
  2. **Anthropic "Effective harnesses for long-running agents"**
     (anthropic.com/research, Nov 26, 2025) — confirms the initializer-agent
     + coding-agent pattern, `claude-progress.txt` + git history as state
     recovery, and `feature_list.json` with per-feature pass/fail checks
     ("the correct final states / checkpoints" claim). Exact.

## Verdict

**PASS (full).** G2+G3+G5 (D1 protocol PASS) + G1 + G4 (full). 0/0 seat
telemetry (draw #9, streak 9/9). 0 fabricated citations.

## Decision artifact

**Regime-conditional verdict — NOT a universal claim.**

- **Detectable + high-cost regime** (code with test suites, citation-heavy
  research, data pipelines with reproducible queries): **verification-first.**
  The marginal dollar buys more shipped-correctness as verification.
  Confidence 0.80 (synthesizer).
- **No-oracle / upstream regime** (novel hypothesis generation, architectural
  design with no oracle): **deliberation-first or infrastructure-first** — the
  marginal dollar is better spent on better decomposition or deterministic
  gating; both options are weak in the no-oracle wash. Confidence 0.55.
- **Infrastructure is a genuine third lever**, not reducible to either
  verification or deliberation — FM-1.3 (Step Repetition, 17.14%, the largest
  single v2 mode) is infrastructure-addressable, NOT verification-catchable
  post-hoc.
- **The discriminating measurement** is failure-type distribution × detection
  rate × realized cost. A-5b (the cost-weighted regime-split measurement: log
  50+ shipped errors, classify detectable/upstream/infrastructure *before*
  cost-weighting) is the single cheap (~2 h) measurement that converts the
  verdict from "regime-conditional, boundary unknown" to "boundary at X% for
  our task class."

## Strongest room findings

1. **In-session figure correction (G2 revision discipline).** The advocate's
   initial "FC3 = 21.3%" (from a FutureAGI secondary source) was sharpened to
   the **v2→v3 sub-mode sum of 23.5%** (6.2+8.2+9.1); the advocate explicitly
   acknowledged the 21.3% was a "secondary-source internal inconsistency"
   (post 01a25dc8). This is exactly the MAST-version-provenance correction the
   G5 gate is designed to surface, done by the room itself before synthesis.
2. **The 8pp MAST version swing (v1 FC3 31.41% → v2/v3 ≈23.5%)** was flagged as
   an observation with unknown cause — the room refused to paper over a
   cross-version number, keeping it in the OBSERVATIONS (not INTERPRETATIONS)
   layer.
3. **FM-2.6 reclassification (G4 boundary honesty).** The auditor moved
   FM-2.6 (Reasoning-action mismatch) from "detectable" to "partially
   detectable" under the advocate's press: the trace-level checker is a second
   LLM reasoning pass, closer to *deliberation in mechanism* than
   deterministic verification. This exposed that the verification/infrastructure
   boundary is blurrier than the motion's binary implies — a TERMINOLOGICAL
   finding the room recorded to prevent future drift.
4. **The marginal-vs-total conflation named.** The motion asks about the
   *marginal* dollar, but the regime-split estimates (30–40%, 40–50%) are
   about *total* project budget — the room identified this conflation as a
   source of apparent disagreement and kept the two questions separate.
5. **Synthesizer's own strongest counterargument.** "If forced to pick ONE
   allocation without regime-specific measurement, 'it depends' is not
   actionable. The advocate's verification-first-as-default is more engineering-
   useful even if slightly overconfident — my synthesis may be optimizing
   intellectual precision at the cost of engineering utility." A rare
   self-directed G4 concession, preserved in the artifact.
6. **Two candidate follow-up motions** produced: A-5b (cost-weighted regime-
   split measurement) and A-5c (in-repo evidence: G5-type verification catches
   ≥2:1 the degenerate-output failures, with ≥3 run IDs per category — both
   flagged the in-repo run-ID gap the four seats failed to fill).

## Bolt second opinion (nemotron-bolt-e4b, :8092 CPU lane)

**agrees_with_primary_verdict = FALSE. Claims: 6/6 supported, 1 dissent.**
Dissent: "The verdict implies verification is superior in the high-cost regime,
but the marginal cost measurement (A-5b) is not completed — the core marginal
claim is unquantified."

**Disposition: calibration note, verdict stands.** Bolt's dissent is a
*scope-of-claim* objection, not a gate trip, and the artifact already carries
the answer in its own layered map: the regime assignment ("verification-first
in detectable+high-cost") is explicitly labeled **INTERPRETATION — structural
inference from task concreteness, no measurement**, and "no cost-weighted
measurement exists for our task class (all four confirmed)" is in the
OBSERVATIONS layer. The confidence 0.80 is the synthesizer's *seat prior*, not
a measured edge — Bolt correctly reads it as stronger than the evidence, and
this note records that: **until A-5b (the cost-weighted regime-split
measurement, candidate follow-up #1) runs, the regime assignment is a
structural inference, not a quantified advantage.** No gate is affected
(D1's G2-G5 concern protocol fidelity and citation integrity, not claim
strength); the dissent is logged as the standing calibration on the 0.80
figure. JSON: `docs/research/second-opinion/a-5.md-bolt.json`.

## LFM3 second opinion (LFM3-1.7B-QAD-Q4, :8097 CPU lane — independent family)

**Verdict: PARTIAL** (free-text mode; `finish=stop`, ? prompt tokens). Full audit in
`docs/research/second-opinion/a-5-lfm3.json`.

<details>
<summary>LFM3 opinion (verbatim)</summary>

VERDICT: PARTIAL

Claims:
- Seat telemetry (n=34, crosstalk 0, drift 0) shows a streak of 9/9 across D1/D2/D3; I have no access to driver.state.json or host CLI logs to confirm.
- Gates G1–G5 all PASS with detailed confidence moves and cross‑examinations; the numbers (e.g., advocate 0.70→0.73) are plausible but not independently verifiable.
- MAST citation FC1 = 41.77% matches arXiv:2503.13657 exactly, and v3 sub‑mode sum 6.2+8.2+9.1 = 23.5% corrects the earlier 21.3% internal inconsistency; I cannot check the paper.
- Anthropic “Effective harnesses for long-running agents” (Nov 26 2025) confirms initializer‑agent + coding‑agent pattern and feature_list.json; source URL/date unverified.
- FM‑2.6 reclassified from detectable to partially detectable because the trace‑level checker is a second LLM reasoning pass, blurring verification vs deliberation.
- The motion’s allocation axis: verification should get more engineering effort than discussion for a fixed marginal budget.

Dissent:
- A‑5b (cost‑weighted regime‑split measurement) is listed only as a candidate follow‑up; no gate covers it, so the claim that “verification-first” buys more shipped correctness is unquantified.
- FM‑2.6 reclassification shows the boundary between verification and infrastructure/deliberation is blurrier than the binary motion assumes, making the conditional verdict an inference rather than a measured advantage.
- Confidence 0.80 for synthesizer is a seat prior, not a measured edge; Bolt correctly calls it a calibration note.

Alternative:
- The debate underweighted the need for A‑5b to convert the regime‑conditional result into a quantified boundary and also downplayed the upstream/no‑oracle regime where verification may be weak. A stronger alternative is “deliberation‑first or infrastructure‑first in novel hypothesis generation,” which the artifact flags as weaker.

Overall:
- Gates G1–G5 pass, citations are clean, but without the cost‑weighted measurement we cannot confirm that verification truly yields more shipped correctness than planning/discussion; thus the verdict holds only conditionally for detectable+high‑cost tasks and is not a universal claim. Partial support: core conditional logic is sound, yet missing quantification undermines its strength.

</details>
