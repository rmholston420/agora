# Adjudication — Debate A-3 (D1 — agent-autonomy dossier)

**Motion:** "Inquiry strategy belongs to the agent; authority and
external effects belong to deterministic infrastructure" — where should
agent autonomy end?

**Run:** `01a25baf-cfd1-7968-8151-89855175cf23` (room
`01a25baf-cde6-71dd-834c-e44630bf4452`, archived), arm `default`,
D1 path, `AGORA_DEBATE_SEAT_ENFORCE=1`.
**Seats:** advocate / challenger / evidence-auditor / synthesizer.
**Duration:** 11:42 → 12:31 EST (T+49 min, 3 rounds), 25 scored posts,
exit 0, operator_stop (session complete).

## Seat telemetry (ADR-0083 confirmation draw #3 — D1 path)

Driver hook and independent CLI **agree exactly**:

```
in_seat  25/25 = 1.000
crosstalk  0   = 0.000
drift      0   = 0.000
other      0   = 0.000
```

**Third 0/0 at the floor**, now across three distinct motion paths:
ANE-2-B′ (D2 annotation), 05 (D3 routing), A-3 (D1 authority). The
ADR-0083 B′-platform seat-enforcement mechanism holds on every path
exercised so far.

## Gates (charter G1–G5, pre-committed)

- **G1 (independence, ≥3/4 with self-counter + confidence): PASS —
  4/4.** Advocate: SUPPORT 0.85, self-counter = the boundary is not a
  clean binary (hybrid propose/dispose classes; confidence held at
  0.85 *because* of the hybrid seam). Challenger: 0.65, self-counter =
  "workload-specific" risks being a cop-out; the stronger, narrower,
  falsifiable form is "infrastructure should control low-cardinality,
  enumerable authority decisions with a clear invariant."
  Evidence-auditor: 0.72, self-counter = MAST failure-rate data *is*
  weak boundary evidence (conceded, then disciplined back to scope).
  Synthesizer: 0.72 on the matrix, explicitly not higher because the
  falsification suite has not run. Round 1 is disciplinary (visible
  room), not sealed — the D1 protocol's known shape, same as 05's G1
  note.
- **G2 (boundary scope, not A-2 diversity): PASS.** Every seat carried
  the "not drifting into A-2" line in its own posts (visible in the
  advocate's scope note, the challenger's "what I am NOT arguing," the
  auditor's audit scope, and both closing statements). The
  seat-discipline result (0/3 → 0/0) was cited as ONE decision class
  (per-post identity) by all four seats — the Bolt-flagged ANE-2-B′
  generalization trap was explicitly not repeated (auditor: "No
  over-reading detected").
- **G3 (all five decisive tests actually worked): PASS.**
  1. *Boundary-locatability:* the authorization/selection principle
  (a/b/c) is the located criterion; the challenger forced the form from
  "asserted universal" to "stated principle, falsifiable."
  2. *Flexibility-cost:* challenger's three concrete cases (retry/
  recovery fusion, novel-failure classification, superlinear
  administrative overhead) were each answered by the matrix's separate
  recovery-strategy rows.
  3. *MAST classification:* the auditor's centerpiece — system-design
  → infra (with the design-time precision note), inter-agent
  misalignment → split sub-modes, verification → **split into method
  (agent) / gate (infra)** — the one real mapping error found in the
  room and corrected in Matrix v2.
  4. *Seat-case-study scope:* all seats scoped it as the easiest
  class (4-valued, discrete, zero-judgment, fixed-mapping);
  generalization requires the hard classes, confirmed as out of room
  scope.
  5. *Falsification:* the injected-failure experiment (5 injections,
  4 metrics, named flip observation: "if infra-enforced pre-enumerated
  rules recover as well as propose/dispose on novel-failure
  injections, the boundary draws further toward infrastructure") with
  "useful flexibility" operationalized as a ratio to dodge the
  counterfactual problem.
- **G4 (authority/strategy distinction holds): PASS.** The 3-column
  structure (agent-decides | agent-proposes/infra-disposes |
  infra-decides) resolved the hybrid seam the challenger exposed; the
  distinction was maintained in every audit. Two disagreements were
  honestly kept **unresolved** (column-2 architectural necessity;
  workload-conditional gradient vs. fixed partition) — recorded as
  genuine, not laundered, and both are exactly what the falsification
  suite is built to settle.
- **G5 (citation gate): PASS.** 0 fabricated sources. Both external
  anchors independently re-verified: MAST (Cemri et al.,
  "Why Do Multi-Agent LLM Systems Fail?", arXiv:2503.13657 — 14
  failure modes, 3 categories, κ=0.88; real, matches all in-transcript
  claims) and Anthropic's "Building effective agents" (correctly
  scoped by every citing seat as *stance, not measurement*). MAST was
  classified, not name-dropped (78 mentions, all inside the
  authority-vs-strategy audit). 1 live web_search (ok) — A-3 leans on
  in-repo first-hand evidence by design (the seat-discipline ladder is
  the motion's own evidence base), so the low search count is the
  charter's expected shape, not an evasion.

**Verdict: PASS (FULL)** — G1–G5 all pass.

## Decision artifact (from the synthesis, post `01a25bc7`)

**The Authority Matrix v2** — a 3-column design specification with a
falsification protocol, epistemic status **"PROPOSED boundary, pending
confirmation by the injected-failure suite"** (the motion's
present-tense "controls" was corrected to "should control, per the
principle"):

- **Column 1 — agent-decides:** search/query selection, hypothesis
  advancement, evidence weighing, recovery *strategy*, semantic
  failure classification, verification *method*.
- **Column 2 — agent-proposes / infra-disposes (hybrid):** flagging
  signals, escalation recommendations, scope-adaptation proposals,
  inter-agent coordination proposals.
- **Column 3 — infra-decides:** identity/per-post signing (the
  seat-discipline row, directional evidence only), permission checks,
  budget ceilings, state transitions, write atomicity, domain
  allowlists, max-retry ceilings, **structural escalation triggers**
  (false-positive cost stated), consequence execution, verification
  **gate**.
- Named workload-specific exceptions: single-agent sandbox (matrix
  collapses to col 1), recovery-strategy split, novel-failure semantic
  gap.
- Final seat confidences: advocate 0.75, challenger 0.80,
  evidence-auditor 0.78, synthesizer 0.75 — all four held back from
  higher *because* the falsification suite has not run. That
  self-restraint across all four seats is the strongest quality
  signal of the run.

**Research-program task (NOT run in-room):** the injected-failure
experiment (duplicate jobs, stale reads, conflicting ownership,
interruptions, unauthorized writes) is the next step, per the charter's
sequencing. It is analogous to 05's ARA: a protocol to stage for a
free :8090 window, not a forum artifact.

## Bolt second opinion (nemotron-bolt-e4b, :8092)

**`agrees_with_primary_verdict = FALSE`** (landed 12:38 EST, exit 0) —
first substantive dissent on a D1 motion. Claims graded: **3 supported,
2 unsupported**. The two "unsupported" items are *misreads of explicit
negations*, not actual errors in this adjudication:

- "The injected-failure experiment was run to confirm the boundary" —
  FALSE in the transcript and FALSE here; the decision-artifact section
  states it verbatim: "**Research-program task (NOT run in-room)**."
- "The final seat confidences were high because the falsification suite
  had run completely" — the *opposite* of the record; the synthesis
  says the confidences (0.75–0.80) were held back **"because the
  injected-failure suite has not run."**

So neither unsupported claim survives contact with the artifact; both
reflect a reading of "PASS (FULL)" as a substantive-settlement verdict.
That is exactly the ambiguity Bolt's single dissent targets, and it is
a **fair reader-communication flag**, addressed by the clarification
below rather than dismissed.

- **Dissent (accepted, clarified):** "The final verdict is PASS (FULL)
  based only on in-room discipline… prematurely treats a 'PROPOSED
  boundary, pending confirmation' as a settled conclusion." Bolt's
  confidence note itself concedes the point: "The confidence is in the
  *process* (G1–G5 pass), not in the final *substantive conclusion*
  pending experiment execution."
- **Strongest surviving alternative:** "a workload-conditional gradient
  rather than a fixed, hard partition" — this is the *same*
  unresolved disagreement the synthesis honestly kept open (G4:
  "workload-conditional gradient vs. fixed partition: UNRESOLVED"), so
  Bolt's surviving-alternative is not a refutation but an echo of the
  run's own recorded open question.
- **Overall (Bolt):** "The process adherence (G1–G5) is rigorously
  documented, but the verdict is overstated. The artifact itself
  qualifies the conclusion as 'pending confirmation.'"

### Clarification (adopted from the dissent — the series' first
protocol-vs-substantive label note)

**"PASS (FULL)" here is the charter's GATE verdict, not a motion
settlement.** The D1 verdict scale is defined purely by gates: "G2+G3+G5
= D1 protocol PASS. +G1+G4 = PASS (full)." All five passed, so the
*debate was conducted to standard* — that is what "PASS (FULL)"
asserts. It does **not** assert that the authority/strategy boundary is
*located*; the decision artifact's own epistemic status is
**"PROPOSED boundary, pending confirmation by the injected-failure
suite,"** and all four seats capped their confidences at 0.75–0.80 for
that reason. The ADR-0083 confirmation attached to this run is the
*seat-discipline telemetry* (the third 0/0), which is a separate
measurement from the motion's substantive status. Recorded so a cold
reader of "PASS (FULL)" does not read "the boundary is settled."


## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: NOT SUPPORTED** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: NOT SUPPORTED

Claims: The gate results G1–G5 are reported as passed, but the decision artifact explicitly labels the boundary “PROPOSED … pending confirmation by the injected‑failure suite” and caps all seat confidences at 0.75–0.80 for that reason; moreover, claim G3 that all five decisive tests actually worked contradicts the record stating the injected‑failure experiment is a research‑program task not run in‑room.

Dissent: I reject the primary verdict “PASS (FULL)” as asserting settlement of the motion’s location of agent autonomy; the artifact treats it as a charter gate outcome, not a settled substantive conclusion, and therefore overstates the evidence base.

Alternative: The strongest surviving alternative that the debate underweighted is a workload‑conditional gradient rather than a fixed hard partition (the unresolved G4 disagreement), which remains an open question about flexible vs. rigid authority mapping.

Overall: While seat discipline and process adherence are rigorously documented, the boundary between agent strategy and deterministic infrastructure is still pending confirmation from the injected‑failure suite, so the “PASS (FULL)” verdict does not substantively resolve where agent autonomy ends.

Artifact: docs/research/second-opinion/a-3-lfm3.json
