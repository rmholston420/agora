# Debate 01 — Adjudication (D3, draw #18)

**Motion 01** (local-AI agenda, agentic-architecture section I.1, *first
of the remaining letters*): a single shared substrate with per-mode
configuration ("one substrate, per-mode configuration") vs. two named
architectures; thin (agent-loop default) vs. thick (gated replan, the D3
debate format) for exploratory research modes. **Run** `01a26008-e273` /
room `01a26008-e075`. Seats: affirmative / opposition /
experimental-reviewer / synthesizer (AGORA_DEBATE_SEAT_ENFORCE=1).

## Metrics

| | |
|---|---|
| Wall | 3336.8 s ≈ **55.6 min** |
| Posts | 30 (27 seat-bearing; 26 self-classified) |
| Model calls | 56 |
| Tokens | 1,767,849 prompt + 154,077 completion = **~1.92M** |
| Seat discipline | **in_seat 26/26, crosstalk 0, drift 0** (driver) — CLI agrees (n=26, 1.0/0.0/0.0) |

**ADR-0083 draw #18 = 0/0. Streak 18/18 (D2×4 + D3×12 + D1×3).**

## Verdict: PASS (full, GATE)

> *PASS (full) = the gate verdict, not a motion settlement. The
> architecture question is settled; the configuration question is settled
> as a **default** with a single pre-registered empirical flag left
> open.* (A-3 label-semantics note, 4th application — see 18/19/20.)

### G1–G5
- **G1 (motion string):** verbatim vs dossier (audit `86e7f75`).
- **G2 (seat discipline):** 26/26, 0/0 — both driver + CLI agree. PASS.
- **G3 (round structure):** 3 rounds + synthesizer closing, per D3 house format.
- **G4 (convergence accounting):** all 3 substantive seats converged on
  the architecture; the residual is a single measurable quantity, not a
  dispute (synthesizer "OBSERVATION", 01a26023/01a26026/01a2602a).
- **G5 (citations):** **0 fabricated.** The sole cited external source —
  Anthropic, *Building effective agents* (workflow/agent taxonomy) — was
  verified in-run by the experimental-reviewer ("the Anthropic source is
  real, the taxonomy is correctly characterized, and the confounds are
  acknowledged… closes the citation-integrity gate (G5) for the primary
  source without fabrication"). Multiple seats independently recorded
  "No fabricated citations." The Anthropic "prescriptive workflows
  constrained autonomous researchers" claim carries its confound noted
  (single provider, not a local-stack ablation) — honest attribution.

## Decision artifact

**Settled (all seats):** the codebase is **one substrate, per-mode
configuration** — not two architectures and not a binary thick/thin
choice. The "configuration" axis is a *dial* (how much structure the
code imposes on the plan); the ADR states the substrate + the dial and
gives the operator an operational rule:

- **Default for exploratory research modes = thin** (structured
  termination event + fire-and-forget replan log with category tag).
- **Thick (gated replan) = opt-in for structured meta-tasks** (the D3
  debate format sits at the thick end).
- **Completion predicate at thin** is a log statement in the termination
  handler, **not** a separate architectural layer (affirmative concession
  01a2602a; opposition 01a26027).
- Naming: the reference point is the **substrate**, not "the hybrid."
- The ADR specifies thin as the default **unconditionally**, with the
  audit-cost experiment recorded as a *note* (future work), **not a
  gate** — the affirmative revised its "conditional" framing to
  "unconditional + note" (01a2602a) because, for a single operator, the
  conditionality creates a decision dependency with the same operational
  outcome.

**One open empirical question (pre-registered, not run):** does the thin
configuration's operational surface reduce operator audit cost by a
measurable, sustainable margin vs. the untagged transcript? Four
conditions, pre-registered **before** the first run:
1. per-run audit delta (C-thin vs B-pure) measured, not inferred;
2. saving is sustainable across ≥5 days (not a one-day artifact);
3. thick's step-count overhead, if any, quantified;
4. **absolute ceiling: ≤30 min daily audit for 10 runs** (opposition
   01a26027, accepted by all).

Tractability: the experimental-reviewer's prior is a 1–3 min/run delta →
"confirmed as sufficient" or "convenience, not necessity" range. The
experiment is a one-week A/B with no new infrastructure.

**Candidate follow-up motions** (synthesizer, ordered by tractability):
1. **Audit-cost A/B** — one week, no new infra (the load-bearing gate is
   pre-registering the 4 conditions + absolute ceiling before run 1).
2. **Volume-dependence threshold** — 20+ runs/day scaling; least
   tractable (needs sustained high volume).
3. **New-mode cost metric** — add a 4th task family, count the lines
   (≤50 + self-contained = "one substrate" empirically confirmed); a
   one-afternoon code change.

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/01.md-bolt.json`:

- **agrees_with_primary_verdict: TRUE**
- Claims graded: **5/5 supported.**
- Dissent (non-blocking, label-semantics, A-3 class): "PASS (full)'s gate framing minimizes the substantive settlement on the architecture, which the ADR explicitly concludes is settled."
- Adopted: the architecture settlement (one substrate, per-mode configuration) is recorded as **settled** in the Decision artifact; the "PASS (full, GATE)" label is the *gate* verdict, not a claim that the configuration question is closed (the audit-cost A/B is left open). The adjudication already states both.


## Note for the operator

The architecture question for the research substrate is **settled** and
the ADR is **actionable today** (thin default, unconditional). The single
open item is a one-week, zero-infra A/B. Of the three candidate motions,
**Candidate 3 (new-mode cost metric)** is the cheapest — a single
afternoon's code change that *empirically* tests the "one substrate"
claim by counting the lines a 4th mode costs. If the "one substrate"
framing is to be promoted from convention to measurement, Candidate 3 is
the cheapest way to do it (same class as the 18 orphan_ratio pre-gate:
the pre-declared rule is already in this ADR; execution is an operator
choice when the slot is free).
