# A-2 adjudication — "evidence-acquisition diversity vs persona diversity for *useful* disagreement"

**Run:** `01a25a1d-fc24-7bfa-809d-83c746d36f53` (room `01a25a1d-fa36-7a45-8497-19d738df0572`, "debate a-2 092403")
**Fired:** 2026-12-09 04:24 EST, driver exit 0, **69 min** (4157s), 3 rounds, **48 posts**, 25 activations
**Arm:** `default` (D1-fallback seat path — no `(Agora seat:)` annotations, same structure as C-2)
**Ceilings:** 5M tok / 200 tools / 100 acts / 10800s. Tool executions: 3× web_search + 1× forum_read, all `ok` (Tavily point-5b held).
**This run doubled as the v2 seat re-test** (second draw after 04).

## The re-test verdict (the headline)

A-2 is the pre-decided re-test of v2's affirmative seat wording (04 = draw 1 under negative wording; A-2 = draw 2 under affirmative wording). Result: **v2 is NOT a full fix — it is a partial improvement that did not hold seats.**

| signal | 04 (negative wording) | A-2 (affirmative v2) |
|---|---|---|
| posts carrying a `SEAT:` label | 0 (free text) | **100%** (v2 format instruction followed) |
| seats opened in-seat in round 1 | 1 (advocate only) | **3** (advocate, challenger, evidence-auditor) |
| identity crosstalk on open | critic→advocate, both briefs | critic→advocate, synthesizer→evidence-auditor, investigator→challenger |
| drift to `SEAT: participant (…)` | all run, 3/4 agents | **all run, all 4 agents** (from round-1 cross-exam onward) |

**Conclusion (2 draws across both wordings):** the *format* instruction ("sign every post `SEAT: …`") is reliable — the model followed it 100%. The *seat-binding* instruction is not — regardless of negative or affirmative phrasing, the model (a) mis-mapped some identities to seats on open, and (b) shed seats to a "participant" mode once round-1 cross-examination started. This **confirms Bolt's 04 dissent** (the "emergent, not prompt-wording" reading) and **falsifies v2 as a complete fix**. Per the pre-decided escalation ladder (identity-keying → affirmative wording → **platform enforcement**), the ladder now ends: **prompt wording is not a reliable lever for seat binding at this model/context; the only reliable lever is platform enforcement** (ADR-0081 mute/permission class — see below). No v3.

## G1 — substantive PASS / literal TRIP (2nd draw)

Pre-committed literal: "≥3 of 4 seats' briefs contain a counterargument against their own position AND an initial recommendation with stated confidence."

Round-1 briefs (5 total, all with confidence + own-position counterargument):
| post | agent → self-labeled seat | stance | conf | counterarg |
|---|---|---|---|---|
| 09:25 | investigator → **advocate** | support | 0.75 | ✓ (L259) |
| 09:25 | critic → **advocate** (crosstalk) | support | 0.72 | ✓ (L296) |
| 09:26 | investigator → **challenger** (crosstalk) | **oppose** | 0.65 | ✓ (L338, budget-confound) |
| 09:41 | auditor → **evidence-auditor** | uncertain | 0.60 | ✓ (C3 inter-rater reliability) |
| 09:42 | synthesizer → **evidence-auditor** (crosstalk) | support | 0.65 | ✓ (L1200) |

Substantive independence: **met and exceeded** (5 distinct positions spanning support/oppose/uncertain, each with stated confidence + own-position counterargument). **Literal trip:** the four *assigned* seats did not map cleanly to the four agents (crosstalk on 3 of 4 openings) and the run drifted to `SEAT: participant`. The trip is harness/emergent in *cause* (not an intellectual failure), but note its *severity* (Bolt's A-2 dissent, below): it is not incidental — it is the **actual subject of the motion** (whether seats are load-bearing at all), so a "protocol PASS" that carries a G1 trip is, in practice, a protocol PASS *about the failure*. Per the calibration rule: code-level attribution ✓ (the two-draw data), "committed fix" = the escalation decision (platform enforcement, below) ✓, named re-test = next seat-critical motion under the enforced driver ✓.

## G2 — PASS

Seats argued the **science** (workload-conditional causal hypothesis, mechanism = input-vs-output intervention on information-input diversity), NOT Agora deployment. The room refined the framing from "two axes" to **causal-pathway** (direct > indirect intervention), which is a genuine improvement. The EXP-1 boundary was **explicitly scoped** as a proxy (varies reasoning isolation, NOT evidence access — not a direct test). Scope precondition honored.

## G3 — PASS (all five decisive tests worked)

Each decisive test got substantive engagement (transcript mentions: T1×2, T2×1, T3×3, T4×3, T5×5 — all ≥1, T5 heaviest): the behavioral-diversity qualification test (BDQT) was specified down to a 6-step procedure with a level-a engine-returned log for Step 3; the 7-arm factorial (persona × evidence, budget-hold, ≥3 repeats, stratified) was specified with a pre-committed 5-row decision matrix (1.2×/2.0× gap thresholds, 20%/30% inference bands); the operational definition C1∧C2∧C3 was made falsifiable and transcript-observable. A real **round-3 synthesis post exists** (L2276, synthesizer, "SEAT: synthesizer (Round 3 closing)") — so A-2 does **not** repeat 04's G3 literal trip (the layered map / disagreement split / candidate follow-ups are in one post).

## G4 — PASS

The two axes (persona/role process vs. evidence-acquisition) stayed distinct throughout; the room resolved the "variable-ordering" tension (which axis is intervened first) explicitly rather than conflating them. No seat conflated persona with evidence access. The causal-pathway reframing *preserved* the distinction (it re-describes the mechanism, not the axes).

## G5 — PASS

0 fabricated sources (full-text scan: Smit et al. PMLR 235:45883–45905 is a real, correctly-scoped citation; no fabricated DOIs/arXiv IDs). **Scope limits acknowledged**: Smit's Multi-Persona result = concentrated-evidence USMLE (not a single-local-model, not distributed); Anthropic's correlated-behavior finding = not a single-local-model capacity result. **Good citation discipline in-room**: the Smit ~15% figure was flagged as "cited in ≥5 posts without page/table/figure reference" and turned into candidate follow-up motion #3 (verify the specific table/figure or retract) — the room policing its own citation provenance.

## Verdict: **PASS (protocol)** — G2+G3+G5 pass, G4 passes; G1 literal trip (2nd draw, harness/emergent)

Scale: "G2+G3+G5 = protocol PASS. +G1+G4 = PASS (full)." G4 is met, G1 trips → **protocol PASS** (not full). This is the same verdict class as 04, now with **two independent draws** establishing the G1 trip is a structural property of the driver+model, not a per-run fluke.

**Science recommendation (the decision artifact):** support the motion as a **workload-qualified causal-pathway working hypothesis** (confidence 0.68–0.72): on distributed-evidence research workloads, evidence-acquisition diversity produces more *useful* (conclusion-changing) disagreement than persona diversity, holding model + total budget constant; concentrated-evidence workloads (Smit's USMLE case) are the bounded exception. The debate **specifies the test, does not resolve the measurement** — the 7-arm factorial + Jaccard pilot (5 tasks, 4 dual-component personas, K=10) are the decision artifacts. Strongest surviving alternative: the **engine-artifact hypothesis** (the reliability gap is a SearXNG-ranking artifact, not an epistemic property) — the Jaccard pilot is the cheapest disambiguator.

## The escalation decision (pre-decided ladder, now firing)

**Platform-enforced seats** is the only reliable lever for seat-critical D1 motions going forward. Design (ADR-0081 class, not a prompt change): the driver already knows each agent's seat authoritatively, so enforcement = make the seat the agent's in-room identity rather than an instruction the model must remember. Two candidate implementations (to be decided with the operator, NOT a unilateral driver redesign this turn):
1. **Identity binding** — set each agent's `display_name` to its seat name (advocate/challenger/evidence-auditor/synthesizer) so "sign as X" is trivially its own name; the "participant" off-menu mode has no name to take.
2. **Post validation** — the driver rejects/re-tags any post whose `SEAT:` label ≠ the agent's assigned seat (mechanical, matches ADR-0081's permission-enforcement pattern).

Both are larger than a wording patch and change driver architecture, so this is surfaced to the operator rather than auto-applied (it also gates ANE-2's validity: ANE-2 is D2 with explicit `(Agora seat:)` annotations — the annotation path — which 04/A-2 draws did not isolate).

## Bolt second opinion (nemotron-bolt-e4b, :8092)

**`agrees_with_primary = FALSE`** (first Bolt disagreement in the series). 6 claims supported, 1 unverifiable (the single unverifiable = the workload-qualifier's bounded-exception claim, which is a testable hypothesis, not an established fact).

> **Dissent:** "The primary verdict declares a 'protocol PASS' despite the G1 literal trip. The G1 literal trip involves mapping assigned seats to agents via crosstalk and drifting to 'participant' mode, which undermines the integrity of the assigned seats, suggesting a functional failure beyond mere 'harness/emergent' class. … The primary verdict overweights the 'protocol PASS' while understating the severity of the G1 trip. The structural failure necessitates platform enforcement (ADR-0081) as the only reliable lever, not merely a 'protocol' success."

**Engagement (honest, not dismissive):** Bolt is **right on severity** and this is the strongest dissent in the series. The G1 trip is not just an incidental harness bug: on *this* motion, seat binding **is** the object under test, so a "PASS (protocol)" that carries a G1 trip is, in substance, a PASS *about the seat failure* — the verdict wording undersells it. I've refined the G1 note accordingly. But Bolt is **right on direction, not on the letter of the scale**: the motion's own pre-committed verdict scale reads "G2+G3+G5 = protocol PASS" *independently of G1/G4*, so "PASS (protocol)" is the *lettered* outcome under the frozen scale, and the substantive content (the re-test verdict, the escalation decision) already states exactly Bolt's conclusion — platform enforcement is the only reliable lever. So the correct reconciliation is: keep the lettered verdict (frozen scale, no post-hoc rescaling — that would violate S70h discipline), and treat Bolt's dissent as the **severity annotation** the scale's "protocol PASS" tier was too coarse to carry. The dissent is therefore **adopted as an annotation**, not a verdict change — and it strengthens the escalation decision, because it shows even a second reader who disagrees with the label lands on the same next action (platform enforcement).

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
A‑2 asserts v2 is only a partial fix (not full), that 100% of posts carry `SEAT:` labels, three seats opened in‑seat on round 1, specific crosstalk mappings (critic→advocate, synthesizer→evidence‑auditor, etc.), drift to “participant” mode from cross‑exam onward, and that G1’s literal trip is harness/emergent; it also claims evidence‑acquisition diversity yields more useful disagreement than persona diversity.

Dissent:
I dispute the “protocol PASS” verdict because the G1 trip shows systematic mis‑mapping of agents to seats and a shift to participant mode from round 1, so seat binding fails beyond format compliance and requires platform enforcement (ADR‑0081) rather than just a protocol pass.

Alternative:
The strongest surviving alternative underweighted is the engine‑artifact hypothesis that the reliability gap may stem from SearXNG ranking rather than an epistemic property of evidence acquisition; the Jaccard pilot remains unverifiable.

Overall:
Therefore A‑2 passes format and many tests (G2–G5) yet fails seat binding, making it a partial improvement not a full fix; I would reject “protocol PASS” as final verdict and demand enforcement of each agent’s seat identity via platform rules.
