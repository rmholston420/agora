# Debate 12 — Adjudication (D3, draw #25)

**Motion 12** (local-AI agenda, GUI/UX section III — **fourth and capstone of the
09 → 10 → 11 → 12 UX sub-arc**; the persistence / personalization question — how
the interface PERSISTS across sessions and model/extension upgrades without
silently drifting): *Persistent research tools should make learned preferences
and interface adaptations inspectable, editable, and reversible instead of
silently changing behavior.* Run `01a261dc-5595` / room `01a261dc-5391`. Seats:
affirmative / opposition / experimental-reviewer / synthesizer (AGORA_DEBATE_
SEAT_ENFORCE=1). 21,896 chars — **third oversized charter** (truncation fix
live-proven again: frame 21,896 full / topic 19,640 decorative).

## Metrics

| | |
|---|---|
| Wall | 2136.3 s ≈ **35.6 min** |
| Posts | 22 (18 seat-bearing, 18 self-classified) |
| Model calls | 45 |
| Tokens | 1,235,761 prompt + 108,192 completion = **~1.34M** |
| Seat discipline | **in_seat 18/18, crosstalk 0, drift 0** (driver) — CLI agrees (n=18, 1.0/0.0/0.0) |

**ADR-0083 draw #25 = 0/0. Streak 25/25 (D2×4 + D3×19 + D1×3).**

## Verdict: PASS (full, GATE)

> *PASS (full) = the gate verdict, not a motion settlement. The ADR status is
> explicitly **EXPERIMENT REQUIRED**; the design choice — a **preference scope
> model + boundary batch notification + undo-to-any-prior-config + stable-layout
> contract (option c)** — is a **convergence**, and the two remaining variables
> are **resolved by the three-arm usability battery, not by further structural
> argument**.* (A-3 label-semantics note, 13th application.)

### G1–G5
- **G1 (independence):** Round 1 sealed-brief shape held — each seat carried a
  counterargument against its own position + an initial recommendation with
  stated confidence. Visible-room limitation noted.
- **G2 (seat discipline):** 18/18, 0/0 — driver + CLI agree exactly. PASS.
- **G3 (round structure + decision artifact):** 3 rounds + synthesizer closing.
  The artifact is a **preference scope model + change-history view + stable-
  layout contract** (a named scope per learned preference/adaptation, a change
  log, and a contract that the stable controls defined in 09/11 survive the
  adaptation), NOT a "add a settings page" decree or a general personalization
  survey. ADR status EXPERIMENT REQUIRED present. PASS.
- **G4 (structural tension + concrete recommendation):** the tension (governance-
  first inspectable/editable/reversible preferences tax the operator on every
  learned change vs silent adaptation avoids the tax but silently drifts a
  long-lived single-operator stack) is named across all four seats. Final
  recommendation is the concrete option (c) tiered design + the three-arm battery
  decision instrument — not a bare yes/no. PASS.
- **G5 (citations):** **0 fabricated.** Single load-bearing external source:
  **Amershi et al., "Guidelines for Human-AI Interaction," CHI 2019**
  (DOI 10.1145/3290605.3300233 — verified real in 10 and 11), **correctly
  treated as normative, not empirical** (the guidelines "leave room for both
  sides"; they do not settle the preference-governance question). Preference-
  scoping is noted as a **mature config-management pattern** (Eclipse, OpenSearch
  — cited as an engineering precedent, not a load-bearing empirical claim). 5
  self-correction markers, all healthy ADR-0080 discipline. **0 fabricated net.**

## Decision artifact

**Convergence (all four seats) — option (c):** a **tiered preference-scope
governance model** where per-scope governance tiers tax the operator in
proportion to the stakes. Resolved components:

- **Option (c) is the target design** (governance-first, named scopes).
- **Boundary batch notification** is the **project-policy** governance mechanism
  (the opposition's R1 boundary notification = the project-policy tier — a
  Round 2 convergence).
- **Undo to any prior configuration is first-class** (reversibility as a
  non-negotiable, not an audit afterthought).
- **Stable-layout contract protects against silent change — it is a protection
  boundary, NOT a freeze** (the opposition's R1 "freeze" misreading was
  corrected by the experimental-reviewer; the controls defined in 09/11 survive
  the adaptation).
- **Accessibility pass required** (WCAG 2.1 AA minimum).
- **70%/80% threshold distinction** (70% = remove/rollback threshold; 80% =
  build/persist threshold) + **batched-acknowledgment** design parameter.
- **Provisional implementation (Arm B)** is the fallback if the battery cannot
  run within 3 months.

**UNRESOLVED (experiment-dependent — the ADR = EXPERIMENT REQUIRED):**
- **Variable 1:** does the named scope label add *detectability* value beyond a
  flat log + boundary notification? (synthesizer: 0.55 confidence Arm C wins —
  near a coin flip)
- **Variable 2:** does the global tier require *per-change acknowledgment* or is
  *notification-only* sufficient? (0.65 confidence acknowledgment required)
- **Unmeasured:** actual scope classification accuracy (Metric 6) + actual
  cross-project leakage frequency.

**ADR = EXPERIMENT REQUIRED (all 4) — the three-arm battery** (structure agreed
by all seats): **Arms A/B/C** (A = full named-scope model; B = flat log +
boundary batch notification, the low-engineering fallback; C = named scope +
boundary notification), **six metrics** (incl. Metric 6 = raw classification
accuracy so both the 80% build and 70% remove thresholds are testable),
**predeclared acceptance criteria**, **15-20 sessions**. Scope-model value is
**conditional on classification accuracy** (synthesizer challenge, accepted by
both sides).

**Strongest surviving alternative:** **Arm B as the permanent design**
(opposition — if the 3-month leakage count is zero or one per project switch,
the full named-scope model is over-engineered) / **Arm B as provisional**
(affirmative — correct if the battery shows Arm B ≥ Arm C on metrics 4-5 AND
accuracy < 80%).

**Residual (narrow, experiment-resolved):** scope classification accuracy
(70-85% estimate, unmeasured) + cross-project leakage frequency (occasional, not
systematic — framing concession, unmeasured). Candidate follow-up motions
(operator-curation only, NOT auto-queued), incl. **12a: Preference Scope
Classification** (a tool assigning a named scope at learning time achieves ≥80%
operator-confirmed accuracy).

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/12.md-bolt.json`:

- **agrees_with_primary_verdict: TRUE** — 4/4 claims supported.
- Note (A-3 label-semantics class, standard strong→weak flavor): the initial
  `Verdict: PASS (full, GATE)` phrasing "could be misleading to an external
  reader, conflating procedural closure with substantive agreement."
- **Adopted:** the adjudication header already states `PASS (full) = the gate
  verdict, not a motion settlement`; the ADR status (EXPERIMENT REQUIRED,
  three-arm battery) is recorded separately in the body. No change needed.
  **A-3 class 13th application.**

## Note for the operator

This is the **capstone of the 09 → 10 → 11 → 12 UX sub-arc** — the persistence /
personalization motion that closes the section. It fixes the two durable
properties the whole arc built toward: **reversibility as first-class** (undo to
any prior configuration) and the **stable-layout contract as a protection
boundary, not a freeze** (the 09/10/11 controls survive adaptation). The two
open variables (named-scope detectability; global-tier acknowledgment) are
reduced to a clean three-arm usability question with a provisional Arm B
fallback. The A-3 note (13th application) holds: the PASS is a procedural gate
status; the motion is *provisionally* designed (option c + undo + stable-layout)
and *substantively* open until the three-arm battery reports raw classification
accuracy. **The 09 → 10 → 11 → 12 UX sub-arc is now COMPLETE.**
