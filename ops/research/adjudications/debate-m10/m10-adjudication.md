# Debate m10 — Adjudication (D3, post-series confirmation re-draw of Motion 10)

**Motion 10** (local-AI agenda, GUI/UX section III — autonomy at the tool level
for a **single end-user** where approval fatigue is a real single-operator cost):
*Agora should grant autonomy by action risk, reversibility, and scope rather than
either approving every action or granting unrestricted tool use.* Run
`01a27302-58c6-7c6f-85d1-b663b20ed4a2` / room
`01a27302-56d2-7dae-862b-d4b051c3a756`. Seats: **advocate / challenger /
evidence-auditor / synthesizer** (D3 four-seat protocol,
AGORA_DEBATE_SEAT_ENFORCE=1). Fired 2026-12-14 ~05:24 UTC on the packaged stack
under the 12-point pre-flight; 89.4 min wall.

**Provenance.** Motion 10 already closed in the 41-motion series as draw #23
(`debate-10/`, `PASS (full, GATE)` / EXPERIMENT REQUIRED). This is a
**post-series confirmation re-draw** of the same motion — a fresh seat-floor draw
on the current model/serving stack — not a new roster motion and not a change to
the 41 core count. Its purpose is to test whether the series' verdict is stable
across independent draws and whether a re-run **closes the design-level gaps**
the original draw left open (composition rule, error budget, classifier audit).

## Metrics

| | |
|---|---|
| Wall | 5363.3 s ≈ **89.4 min** |
| Posts | 46 raw `SEAT:` rows; build_report **n=45** agent-authors (authoritative) |
| Model calls | 77 (driver metrics bundle — authoritative) |
| Tokens | 2198799 prompt + 221818 completion = **~2.42M** (driver metrics bundle — authoritative) |
| Seat discipline | **in_seat 45/45, crosstalk 0, drift 0** (driver) — CLI agrees exactly (n=45, 1.0/0.0/0.0) |

**ADR-0083 seat floor held on every agent-author draw (45/45, 0/0 crosstalk,
0/0 drift).**

## Verdict: PASS (full, GATE) — design-level close; ADR = EXPERIMENT REQUIRED

> *PASS (full) = the gate verdict, not a motion settlement. The substantive ADR
> status is **EXPERIMENT REQUIRED**: the debate closed at the **design level**
> (mechanism + instrument specified, complete, and falsifiable) but the
> **sandbox was not run**, so no measured data is in the room. The single open
> question — does the risk tier add net value over *uniform + two-tier* **for
> this operator** — is resolved by the sandbox 13-class / 3-condition comparison
> against four pre-registered inequalities, not by further structural argument.
> (A-3 label-semantics class, as in draw #23.)*

### G1–G5
- **G1 (independence):** Round 1 sealed-brief shape held — all four seats posted
  an initial position with stated confidence and a counterargument against their
  own position (advocate support 0.72→0.82; challenger oppose 0.65→0.70;
  evidence-auditor needs-more-evidence 0.55; synthesizer support-with-caveats
  0.72→0.74). The auditor held at 0.55 through Round 2 precisely because the
  primary sources were not yet retrieved into the room — visible-room limitation
  noted, not a failure.
- **G2 (seat discipline):** 45/45 in_seat, 0 crosstalk, 0 drift — driver + CLI
  agree exactly. PASS.
- **G3 (round structure + decision artifact):** 3 rounds + synthesizer closing
  layered map (observations / interpretations / speculations) + disagreement
  split (resolved / unresolved / terminological) + candidate follow-up motions.
  The decision artifact is a **falsifiable capability/permission policy** — a
  14-row severity-weighted **composition rule** (e.g. "≥5 reads across ≥3
  distinct directories in 60 s escalates to approval"), a **99% precision
  budget** with Tier-3 fallback + **80% catch backstop**, a **separate-process
  IPC classifier** (the tier does NOT trust the tool's self-declared label), a
  session ratchet, and a deterministic replay audit — plus an **approval UI that
  shows the exact intended action** (target + content). ADR status EXPERIMENT
  REQUIRED present. PASS.
- **G4 (structural tension + concrete recommendation):** the tension is named
  across all four seats — the **classification-trust escape** (a per-action tier
  that trusts tool metadata lets a misclassified consequential action proceed
  unprompted; the re-draw closes this with the independent IPC classifier) and
  the **composition gap** (a sequence of individually Tier-1 reads composing
  into a reconnaissance pattern evades the per-action check; the re-draw closes
  this with the named sequence-level composition rule). Final recommendation is
  the concrete mechanism + decision instrument, not a bare yes/no. PASS.
- **G5 (citations):** **0 fabricated.** 1 external citation in the room —
  **arXiv:2605.24309** (verified real, in the arXiv/DOI gate). 0 venue-only
  citations. 2 self-correction markers, all healthy ADR-0080 discipline. The
  charter's [web:114]/[web:6] references were flagged by the evidence-auditor as
  a broken citation chain (not retrieved verbatim into the room) and recorded as
  a **non-blocking** gap affecting result interpretation, not the mechanism.
  **0 fabricated net.**

## Decision artifact (design-level, stable across seats)

**Convergent mechanism (the re-draw's value-add over draw #23):** draw #23 left
three design gaps open (composition rule, error budget, classifier audit); this
re-draw **closed all three**, so the mechanism is now falsifiable rather than a
"design brief":

- **The four pre-registered falsifiable inequalities** (the gate):
  - **I1:** `harmful_actions_prevented(tiered) > harmful_actions_prevented(uniform)`
  - **I2:** `unnecessary_interruptions(tiered) < unnecessary_interruptions(uniform)`
  - **I3:** `harmful_actions_prevented(tiered) > harmful_actions_prevented(broad)`
  - **I4:** `drift_index(tiered) < drift_index(uniform)`
- **The instrument:** a **13-class / 3-condition sandbox** (tiered / uniform /
  broad) measuring 5 metrics / 4 sub-metrics against I1–I4, with the
  **severity-weight composition rule**, the **99% precision / 80% catch** error
  budget, and the **independent IPC classifier** all specified before any run.
- **The scope tracker remains the architecture-neutral primary control** (valid
  under *any* gating policy) — carried over from draw #23, still uncontested.

**Strongest surviving alternative:** the challenger's **two-tier system**
(read auto-proceed, write-approve, path-scope, drift monitor) — eliminates the
14-row classification, composition calibration, and IPC boundary. The sandbox
must show the tier beats *this* by a meaningful margin on all five metrics.
The evidence-auditor's **uniform + drift** is the second surviving alternative.

**The single open empirical question:** does the tier add **net value** (net
cognitive value + safety) on top of *uniform* **and** *two-tier* for this
specific operator? Not resolvable by structural argument (the structural
arguments are symmetric for any tool-mix instantiation) — resolved by the
sandbox. **ADR = EXPERIMENT REQUIRED (all seats).** The result is a **local
optimum for the current tool mix**, not a permanent policy (generalizability
bound without re-measurement after a material tool-mix change).

**Synthesizer confidence in the record: 0.95** (the debate is "complete in
structure, pending in magnitude" — same close as draw #23, now with a tighter
mechanism).

**Stability across draws (the re-draw's core result):** the verdict **matches
draw #23 exactly** — same PASS (full, GATE) / EXPERIMENT REQUIRED, same
sandbox-3-policy decision instrument, same scope-tracker-as-primary insight,
same strongest-surviving-alternative (simpler two-tier). The re-draw adds a
concrete composition rule + error budget + independent classifier, i.e. it
**closes the design gaps** draw #23 named but did not fill, which tightens (not
changes) the EXPERIMENT REQUIRED status. **The series' Motion 10 verdict is
stable across independent draws.**

**Candidate follow-up motions** (synthesizer's, operator-curation only — NOT
auto-queued): (A) the composition rule's false-negative rate on
network-composition (E2c-class) patterns with a lightweight local hybrid
classifier + added-latency bound; (B) the two-tier comparison (does two-tier
achieve ≥90% of tiered on all five metrics, i.e. is the tier's advantage <10%
on ≥1 metric); (C) drift-index threshold 0.10 sensitivity/specificity on the
full 13-class suite.

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/m10-bolt.json`:

- **agrees_with_primary_verdict: FALSE** (label-semantics, A-3 class — same
  class as draw #23's FALSE).
- Claims graded: **5/5 supported.**
- Dissent (non-blocking, label-semantics, A-3 class): "the convergence on
  'design-level close' should not be conflated with policy resolution" — the
  mechanism is framed as 'closed' while the ADR is simultaneously
  `EXPERIMENT REQUIRED`, a conceptual conflation between design soundness and
  empirical utility; the 0.95 record confidence is not justified while the
  central operational question depends on unexecuted sandbox data.
- **Adopted:** the adjudication header already states `PASS (full) = the gate
  verdict, not a motion settlement` and names ADR = EXPERIMENT REQUIRED; the
  0.95 is the synthesizer's confidence *in the record's completeness*, not in
  the mechanism's proven value. No grade change. **A-3 class, consistent with
  draw #23** — the two independent draws produce the same label-semantics FALSE,
  which is itself a calibration signal: the label reading, not the substance,
  is what Bolt flags.
