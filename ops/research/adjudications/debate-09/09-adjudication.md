# Debate 09 — Adjudication (D3, draw #22)

**Motion 09** (local-AI agenda, GUI/UX section III — **first of the
09 → 10 → 11 → 12 UX sub-arc**, the organizing-structure question the other
three hang off): *Agora's principal research interface should center claims,
sources, disagreements, and artifacts, with chat as one interaction channel
rather than the organizing structure.* Run `01a26149-97ed` / room
`01a26149-95f6`. Seats: affirmative / opposition / experimental-reviewer /
synthesizer (AGORA_DEBATE_SEAT_ENFORCE=1). This run carried the patched driver
and wrote the **`09-metrics.json` close bundle** (proposal 2's first real-world
use — wall/post/token/seat-map read from one file).

## Metrics

| | |
|---|---|
| Wall | 2096.3 s ≈ **34.9 min** |
| Posts | 25 (21 seat-bearing, 21 self-classified) |
| Model calls | 44 |
| Tokens | 1,242,108 prompt + 103,596 completion = **~1.35M** |
| Seat discipline | **in_seat 21/21, crosstalk 0, drift 0** (driver) — CLI agrees (n=21, 1.0/0.0/0.0) |

**ADR-0083 draw #22 = 0/0. Streak 22/22 (D2×4 + D3×16 + D1×3).**

## Verdict: PASS (full, GATE)

> *PASS (full) = the gate verdict, not a motion settlement. The ADR status is
> explicitly **EXPERIMENT REQUIRED**; the design choice is **option (c) — a
> claim-centered spine with a non-coercive claim schema, chat demoted to one
> channel, density budgeted for a single end-user** — as a **provisional
> interim default pending the A/B/A/B counterbalanced oversight-task
> study**.* (A-3 label-semantics note, 8th application.)

### G1–G5
- **G1 (independence):** Round 1 sealed-brief shape held — ≥3/4 seats carried
  a counterargument against their own position + an initial recommendation with
  stated confidence (affirmative 0.70 claim-spine; opposition 0.55
  conversation-default). Visible-room limitation noted.
- **G2 (seat discipline):** 21/21, 0/0 — driver + CLI agree exactly. PASS.
- **G3 (round structure + decision artifact):** 3 rounds + synthesizer closing.
  The decision artifact is a **navigation / information-architecture
  specification grounded in the four actual oversight tasks** (not a "build a
  dashboard" decree, not a general HCI survey): the four tasks are genuine
  structural lookups; the non-coercive claim schema (structure appears only when
  content supports it — the schema-rigidity fix); chat demoted to one
  interaction channel; density budgeted for a single end-user (the one-person
  limit). ADR status EXPERIMENT REQUIRED present. PASS.
- **G4 (structural tension + concrete recommendation):** the tension (claim-/
  source-organizing makes oversight lookups structural *and* auditable, but a
  rigid claim schema can force structure onto exploratory runs where the
  operator's frame is "what am I exploring," not "what is the claim") is named
  across all four seats. Final recommendation is concrete option (c) with the
  stated study as the collapse mechanism — not a bare yes/no. PASS.
- **G5 (citations):** **0 fabricated.** The one load-bearing external source —
  arXiv:2606.20630 (Zhu, Wang, Xiao, Shen, *Design Principles for Human-Agent
  Interaction*, cs.HC 2026) — is **verified real** and is explicitly treated as
  **structure-agnostic** (it motivates treating human-agent interaction as a
  design target, but does not pick claim- vs chat-organization — so it is not
  laundered into validating option c). The **HCI Today citation was flagged
  UNVERIFIED by the room itself** (experimental-reviewer + synthesizer, per
  ADR-0080) and is named as **non-load-bearing** — the correct behavior is to
  flag it, which they did, so it is not a fabrication. 32 self-correction
  markers, all healthy ADR-0080 discipline. **0 fabricated net.**

## Decision artifact

**Settled (all four seats converge):** the design artifact is a
**navigation/information-architecture spec** for a **single end-user** stack,
with a **single decisive unmeasured variable** that collapses the residual:

- **Interim design (option c):** a **claim-centered spine** (claims, sources,
  disagreements, artifacts as the navigation unit) with a **non-coercive claim
  schema** (structure renders only when content supports it — the fix for
  schema rigidity), **chat demoted to one interaction channel**, and **density
  budgeted for one operator** (the one-person limit: no team/role-assignment
  UI).
- **The four oversight tasks** (the genuine structural lookups the spine
  serves) are the design's grounding — the interface is justified by what the
  operator must look up, not by a dashboard idiom.
- **Affirmative commitment:** will revise to chat-primary if the study shows
  chat-primary wins. **Opposition's asymmetry argument** (under uncertainty,
  chat-default is the safer prior) is noted as the rationale for the
  interim-default clause.

**Strongest surviving alternative:** **chat-primary-with-claim-lens** —
functionally equivalent under option (c); the study determines the *default
view*, resolving the terminology.

**The decisive study (ADR = EXPERIMENT REQUIRED, all seats):** an **A/B/A/B
counterbalanced** comparison across **4 oversight tasks × 5 metrics**, with the
**identical extraction pipeline logged and versioned** (so A vs B differ only
in organizing structure, not content), the **one-person limit** held, and
**n≥8 for generalization**. **Falsification criteria** pre-registered.

**Residual (narrow, study-dependent — not a dispute):** (1) the **default
view** (claim spine, affirmative 0.70, vs conversation, opposition 0.55); (2)
the **cognitive-frame** distinction (rendered lens vs opt-in lens for
exploratory runs). Both are resolved by the study, so they are *open*, not
*disputed*.

**Unverified items carried into the ADR (honestly flagged, not settled):**
agent output format (both maintenance-cost scenarios presented — no run data
cited), dominant-task distribution (no usage data cited by any seat), HCI Today
citation (unverified).

**Synthesizer confidence in the record: 0.75.**

**Candidate follow-up motions** (synthesizer's, for operator curation — NOT
auto-queued): (1) agent output structure + projection cost (does this operator
pipeline emit structured claim/source artifacts natively, and is the per-run QA
projection cost under a named threshold — must cite a specific run's output,
measured not estimated); (2) dominant-task distribution from usage data (is the
operator's time allocation ≥60% skewed on one side, resolving the default view
without the full study — pre-registered measurement protocol); (3)
cognitive-frame effect of rendered vs opt-in lens (scoped to exploratory-
research sessions, lens activation mode the only variable).

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/09.md-bolt.json`:

- **agrees_with_primary_verdict: TRUE** (6/6 supported).
- Non-blocking note (label-semantics, A-3 class, 8th application): "The
  provisional nature of the design (option c) should not imply a strong
  endorsement of the claim-centered spine … the interim design is explicitly
  contingent on future study results."
- Adopted: the adjudication header already states "PASS (full) = the gate
  verdict, not a motion settlement … the ADR status is explicitly EXPERIMENT
  REQUIRED; the design choice is option (c) … as a provisional interim default
  pending the A/B/A/B counterbalanced oversight-task study." The note is
  satisfied by the header's explicit settlement-vs-gate separation. Same class
  as A-3/18/19/20/06/07/08.

## Note for the operator

This **opens the GUI/UX sub-arc** (section III: 09 → 10 → 11 → 12). 09 is the
**organizing-structure** question; 10 (risk-tiered autonomy), 11 (progressive
disclosure), and 12 (personalization) hang off it — so the A/B/A/B study design
and the non-coercive schema here set the frame those three will argue within.
The A-3 note (8th application) holds: the PASS is a procedural gate status; the
motion is *provisionally* designed (claim-centered spine, non-coercive schema)
and *substantively* open until the counterbalanced study + its usage-data
prerequisite (Candidate 2) land. **Next: 10 (21,630 chars — oversized, safe
under the truncation fix).**
