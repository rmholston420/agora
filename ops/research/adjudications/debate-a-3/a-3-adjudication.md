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

*[pending — appended after the Bolt run completes]*
