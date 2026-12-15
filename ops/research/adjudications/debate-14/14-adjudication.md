# Debate 14 — Adjudication (D3, unit-of-work policy)

**Motion:** For long-running agent builds, the default unit of work should be one
testable vertical slice with a completion contract, and a cross-cutting refactor
should be a *named exception* (not a silent absorption).

**Run:** `01a25e5e-427f-77a2-8410-f6e896544648` · room `01a25e5e-4076-7900-8076-af04763be0db`
**Format:** D3 house format (sealed-brief round 1, cross-examination round 2, synthesis round 3)
**Posts:** 27 (23 seat-bearing) · **Seats:** affirmative / opposition / experimental-reviewer / synthesizer
**Seat-ENFORCE:** on (ADR-0083 B′-platform) · **Fired:** 05:12 EST 2026-12-10
**Series position:** 5th numbered D3 motion (after 02/03/05/15/13); **ADR-0083 confirmation draw #12**

---

## Seat telemetry (ADR-0083)

**in_seat 23/23 = 1.000 · crosstalk 0.000 · drift 0.000** (n=23). Driver hook and
independent CLI (`seat_telemetry.py --assign` against the D3 resolved seats) agree.
Fifth clean D3 house-format path. **Streak: 11/11 → 12/12.**

---

## Per-seat score (argument completeness vs D3 protocol steps, 0–1; no fixed rubric)

| Seat | Score | Basis |
|---|---|---|
| **Affirmative** (defender) | 0.95 | Sealed brief w/ self-counterarg + 0.75 confidence. Operational-clarity argument (checklist vs judgment-call under context limits). Full 5-part completion-contract spec. Losing-alternative conditions. Calibration anchor. ADR status rec ("experiment required"). |
| **Opposition** (challenger) | 0.93 | Sealed brief w/ self-counterarg + 0.72. "Smallest executable unit" framing. 15× overhead (conceded as upper bound). Three verified cross-cutting sources (RefactorPlug / tech-audit.org / vexp.dev). Burden-of-proof / failure-mode / operational-test 3-dimension framing-axis analysis. Next task: extract per-slice overhead from workflow logs. |
| **Experimental-reviewer** (evidence-auditor) | 0.96 | The battery is the load-bearing deliverable and it is fully specified: 5 features (Feature 3 cross-cutting, calibrated to arxiv modal types, not adversarial worst case), context-death injection at 50% on both arms, 5 judge metrics with operational definitions, falsifiable flip condition, per-slice token diagnostic, held-constants list. Evidence-audit table. G5 clear. |
| **Synthesizer** | 0.95 | Conditional synthesis w/ all 5 D3 elements + contract + exception policy. Then layered map (observations / interpretations / speculations), disagreement split (resolved / unresolved / terminological), strongest-surviving-alt per seat, 3 candidate follow-up motions. |

---

## Gate result (against pre-committed G1–G5)

- **G1 (independence, ≥3/4 sealed-brief shape): PASS (3/4).** defender 0.75, challenger 0.72, reviewer 0.72 — each brief carries a counterargument against its own position + an initial recommendation + stated confidence. Synthesizer opened in round 3 (as its role dictates).
- **G2 (falsifiable decisive test + compute-matched battery + cross-cutting req + mid-run context-death + 5 metrics): PASS.** Named flip condition (unconstrained ≥90% feature-acceptance AND repair ≤2× → slice-first NOT justified; sliced recoverability >3× AND regression ≤1.5× → confirmed; Feature 3 integration-debt >2× AND majority recoverability <2× → exception broadens). Battery is compute-matched (identical spec × {unconstrained, sliced}), **includes a genuine cross-cutting requirement (Feature 3) so the sliced arm is not favored by construction**, and injects a mid-run context-death on BOTH arms. All five judge metrics have operational definitions.
- **G3 (5 D3 elements + slice-completion contract + exceptions policy, both halves): PASS.** decision / losing-alternative / dissent / smallest-experiment + acceptance-criteria / ADR-status all present. Contract (code + live tests + gates + task packet + STATUS.md + commit) applies to ALL units; the named exception class (cross-cutting refactor: rename of core abstraction, data-model shape change >5 modules, persistence schema migration) carries the *same* contract with operator sign-off. Both halves named.
- **G4 (structural tension ≥2 posts + concrete option + calibration anchor): PASS.** Tension (slicing buys recoverability by construction; the cross-cutting class is where slicing can be strictly worse and must be an explicit exception; a harness case study is not a controlled comparison) is named in the framing post + defender + challenger + synthesis. Recommendation = **option (c)** (hybrid with explicit exceptions policy), anchored to a *local* measurement: platform context-death incident history (30–90 min operator repair per event, n=several, operator-attested) as the severity floor vs the per-slice overhead (≈5–10% of session time, mcl-slice-development workflow records) as the premium. Not a bare yes/no.
- **G5 (citation gate, 0 fabricated; scope limits acknowledged): PASS.**
  - **arxiv:2511.04824** (load-bearing — Feature-3 calibration rests on it) — **VERIFIED REAL**: "Agentic Refactoring: An Empirical Study of AI Coding Agents" (Horikawa et al.), 51,412 refactoring instances / 12,256 PRs / 14,998 commits (AIDev). The modal types the run used — **Rename Variable (7.6%) + Change Variable Type (6.8%)** — match the paper exactly ("rename + data-model shape changes"). Cited with its scope limit (supports *existence* of the cross-cutting class; does **not** test the unit-of-work policy question). No fabrication.
  - **Anthropic long-running-agent work** (initializer + incremental progress + explicit artifacts) — cited with its scope limit: **harness case study, not a controlled slice-vs-unconstrained comparison; no control arm; no context-death injection; task-selection bias.** Acknowledged by every seat citing it as proof.
  - **Planner/generator/evaluator role-structure work** — cited with its scope limit: **tests role separation, NOT slice size; variable conflation if cited for slice policy.** Acknowledged.
  - **RefactorPlug / tech-audit.org / vexp.dev** — verified live by the experimental-reviewer in round 2 (all "verified, real"; confirm the cross-cutting failure mechanism, do not measure cost magnitude).
  - Platform incident history + mcl-slice-development workflow records — local, operator-attested, correctly labeled as local severity/premium evidence.
  - **No citation-integrity gate trips. 0 fabricated sources.**

**Gate tally: G1 ✓ G2 ✓ G3 ✓ G4 ✓ G5 ✓ → PASS (full).**

---

## Decision artifact: unit-of-work recommendation

**Option (c) — hybrid with an explicit exceptions policy.**

The run's key analytical move: **all four seats converge on the *effective policy
content* (option (c)); the residual disagreement is purely the *framing axis*** —
which side of the default/exception boundary the cross-cutting class sits on.

- **Default unit:** one testable vertical slice (feature boundary: backend + frontend + persistence + tests for one feature, committed as a unit).
- **Named exception class:** cross-cutting refactor (rename of core abstraction, data-model shape change propagating through >5 modules, persistence schema migration) — permits a larger bounded unit with the *same* completion contract; operator sign-off required to invoke. The exception is "the unit is larger, the contract is identical" — NOT "skip the contract."
- **Completion contract (all units):** (a) code touching all layers for the unit's scope, (b) live tests (new + all pre-existing pass), (c) lint/type/test gates green, (d) task packet (what was done, what is pending, current system state, migration strategy, transitional invariants), (e) commit + STATUS.md update.

### ADR status: **EXPERIMENT REQUIRED** (unanimous — all four seats)

Not "provisionally accepted." The local incident history supplies the severity
anchor (30–90 min per context-death) but not (a) the failure frequency in
unconstrained runs on the same tasks, (b) the proportionality of per-slice overhead
on the non-failing majority, or (c) the cross-cutting arm's integration-debt cost
magnitude. The compute-matched battery is the smallest useful experiment that
resolves all three. The exceptions policy's *width* depends on that measurement.

### Unresolved dissent (preserved, not dissolved)

**The framing axis:** "default = vertical slice, exception = cross-cutting"
(affirmative, 0.75) vs "default = smallest executable unit, exception =
decomposition of an executable unit" (opposition, 0.74). Completion contract
identical; policy behavior on the majority workload identical. The difference is
(a) which side of the default/exception axis the cross-cutting class sits on,
(b) burden-of-proof allocation, (c) checklist (affirmative) vs local-executability
judgment (opposition), (d) which failure mode the policy treats as primary risk
(context-death vs integration-debt). **The battery measures outcomes, not framing
ergonomics — it cannot adjudicate this axis.** Assigned to operator / team-culture
judgment. The opposition's closing post explicitly warns this is NOT merely
"operational culture": the framing determines burden-of-proof and primary-risk.

### Calibration anchor (G4)

Platform incident history (30–90 min operator repair per context-death,
n=several, operator-attested) = severity floor on recoverability cost. Per-slice
overhead (gate + packet + commit) ≈ 5–10% of session time (mcl-slice-development
workflow records) = insurance premium. The premium-vs-payout ratio is the current
calibration; the battery's flip condition is the upper-bound test that would
revise it.

### Candidate follow-up motions (CANDIDATES for operator curation — not queued)

→ `docs/research/14-candidate-followups.md`. Three candidates surfaced by the
synthesis: (C1) per-slice overhead proportionality on the majority (<20%? data
extraction from workflow logs); (C2) the compute-matched battery as spec'd (the
ADR's prerequisite); (C3) the framing-axis operational protocol (a one-page
decision procedure converting the preserved disagreement into an operational
rule). Recorded, not scheduled.

---

## Bolt second opinion (:8092 CPU, independent)

**agrees_with_primary = FALSE** (4 supported, 1 unsupported; 2 dissents).

- **Dissent 1:** "The primary verdict implies the framing axis is irrelevant to
  the policy outcome." Bolt: the framing determines **burden-of-proof allocation
  and which failure mode (context-death vs integration-debt) the policy treats as
  primary risk** — "not merely 'ergonomics' and warrants operational protocol
  (C3) rather than simple deferral."
- **Dissent 2:** "The 'named exception' is functionally identical to a 'larger
  bounded unit' under the same contract." Bolt: if the completion contract is
  identical, the default/exception distinction is **purely procedural/cultural
  (framing), not technical necessity** — reinforcing that the split is an
  operator decision, not a measured one.
- **Overall:** "The adjudication correctly identifies Option (c) as the policy
  convergence but overstates the resolution of the framing axis. The primary
  verdict should not treat the framing dispute as purely terminological, as it
  dictates risk allocation and required proof, necessitating a defined
  operational protocol (C3) rather than simple deference."

**Calibration (verdict stands, no gate affected).** The independent second reader
converges on the *same* point the opposition made in its closing post and that
this adjudication already preserved: the framing axis has real operational
consequences (burden-of-proof, primary-risk), is **not merely terminological**,
and the correct next step is **C3 (the framing-axis operational protocol)**, not
a bare "operator decides" deferral. The one "unsupported" grade targets the
synthesis's "team-culture / battery-cannot-adjudicate" framing — which this
adjudication already flagged the opposition explicitly objecting to, and which
C3 is the candidate built to resolve. Net: Bolt **strengthens** the preserved
dissent and the case for prioritizing C3; it does not refute any gate (G1–G5 all
hold) and does not move the option-(c) convergence. Matches the A-5/I-3/13
"FALSE → calibration note" pattern (Bolt is a second reader converging on the
record's own preserved minority finding).

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
The adjudication holds that long‑running agent builds should default to one testable vertical slice with a completion contract and treat cross‑cutting refactors as a named exception (Option (c) hybrid); all five gates G1–G5 are reported passed, ADR status is “experiment required”, and the decision artifact specifies identical contracts for every unit plus an explicit exceptions policy.

Dissent:
I dispute three factual claims. First, I claim the compute‑matched battery cannot adjudicate the framing axis because it only measures outcomes – Bolt’s second opinion argues this ignores how cross‑cutting requirements and context‑death injection affect burden‑of‑proof and primary risk. Second, the 5–10 % per‑slice overhead estimate comes from “mcl‑slice‑development workflow records” without showing the underlying log extraction, so it may be unverified. Third, I claim a cross‑cutting refactor is functionally identical to a larger bounded unit under the same contract – Bolt treats integration‑debt >2× and recoverability <2× as substantive, not merely procedural.

Alternative:
The debate underweighted the “smallest executable unit” framing (opposition’s view: default = smallest executable unit, exception = decomposition of an executable unit) and missed presenting cross‑cutting refactors as a distinct named exception class rather than just decomposing an existing feature. This omission leaves burden‑of‑proof allocation and primary‑risk choice unresolved.

Overall:
Option (c) and the need for experiment are well‑supported by the gates and Bolt’s convergence, but the artifact overstates resolution of the unresolved framing axis – it does not define operational protocol C3 to allocate burden‑of‑proof or primary risk. Hence the verdict is partial: correct on policy content yet incomplete on the critical ergonomics question.
