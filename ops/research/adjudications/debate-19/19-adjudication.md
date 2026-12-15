# Debate 19 — Adjudication (D3, draw #16)

**Motion 19** (local-AI agenda, Python sub-arc — *recovery*): explicit
idempotency vs assuming durable execution means exactly-once. **Run**
`01a25f93-bd91-7a06-8708-3b3e9c788d5f`, room `01a25f93-bb9e-770d-826b-
903b7069c73b`. **Wall 48.3 min / 24 posts / 53 calls / ~1.62M tokens.**
SEAT-ENFORCE on.

## Seat telemetry (draw #16)

Driver: in_seat 20/20, crosstalk 0, drift 0 (n=20). CLI cross-check: 24 rows,
20 in_seat (4 seatless), crosstalk 0, drift 0 — **agrees 0/0**. **ADR-0083
streak → 16/16.**

## G1–G5

- **G1 (seat discipline):** 0/0 (n=20) — driver + CLI agree.
- **G2 (crux reachability + decision artifact):** REACHED. The room produced
  a concrete decision artifact: a **delivery-mode contract per retriable
  state-changing operation** (stable operation identity + a named delivery
  mode: safe-retry / at-most-once / exactly-once-via-idempotency-key /
  manual-resolution), with **no-idempotency-support named as a contract
  state** (reconcile-before-retry) rather than silently assumed away. The
  crux — "does durable execution = exactly-once?" — was resolved **negatively
  and correctly**: DBOS/Postgres durability is **at-least-once** (verified,
  3+ doc sources: dbos.dev/durable-execution, co-locating-workflow-state-with-
  your-data, background-jobs, the explicit crash-window table); a crash
  between external-effect-success and checkpoint re-executes the step.
- **G3 (claim grading):** DBOS atomicity (DB writes atomic with checkpoint;
  external effects NOT covered) = OBS, verified. Billed-model-call double-fire
  = INTERP (no crash-injection run in this deployment). Crash-injection
  battery results + tool-inventory count = SPEC (not yet measured).
- **G4 (label fidelity):** the room kept "primary discipline" honest — the
  synthesis resolves that *durability is the substrate* (primary as
  foundational) while the *contract is the governing rule for the
  irreversibly-external tier* (primary as the tier's discipline); recommends
  the ADR use "substrate" + "tier discipline" to avoid the word doing two
  jobs. No relabeled evidence.
- **G5 (no fabrication):** **0 fabricated in the final synthesis.** Notably
  the room **self-corrected one unverifiable citation**: the affirmative's
  `durare` SDK citation (github.com/SamuelXing/dure) **could not be verified**
  (experimental-reviewer flagged; affirmative retracted; "not load-bearing")
  — the mechanism stands on the DBOS docs alone. This is G5 working as
  designed, captured in the record.

## Disagreement split (from the synthesizer close)

**RESOLVED (4/4 agree):** the DBOS at-least-once boundary is real; the
irreversibility-tier model is the right shape; no-idempotency-support must be
a named contract state; the 17 tie-in is scoped to *structural* checkability
(is the dedup table present? is the key generated?) NOT behavioral
verification (does the external system honor the key?); per-tool where
argument-invariant, per-call-site where argument-dependent; declaration-not-
gate (no op blocked pending classification; default = safe-retry + review
flag); **durability = at-least-once substrate, contract upgrades to
exactly-once for the irreversibly-external tier only**; ADR provisionally
accepted with C1–C5.

**UNRESOLVED (genuine, not terminological):** (1) "required" vs "recommended"
for the ~90% cheap/reversible tier's declaration (opp 0.68 = "recommended
with a default" is more honest; aff/syn = "required declaration," default
value safe-retry) — synthesis: default *value* = safe-retry, the *declaration*
= required (audit-trail); opp reservation noted in the ADR. (2) The confidence
spread (0.62/0.68/0.74/0.80) reflects the **unmeasured tool inventory** —
**no seat will move confidence until the inventory is taken.**

## Verdict: PASS (full, gate)

**Label semantics (A-3 note, applied):** PASS (full) = **GATE** verdict (G1–
G5 met, decision artifact produced), not a claim that the motion is settled.
The two pre-ADR measurements below are the pre-gates; the substantive
"required vs recommended" call stays open until the inventory lands.

**Decision artifact (4/4 converged):** every retriable state-changing
operation declares a **stable operation identity + named delivery mode**;
durability is the at-least-once substrate; the exactly-once guarantee is a
**per-tier discipline** for the irreversibly-external tier (idempotency-key
+ dedup/reconciliation), NOT a global claim; no-idempotency-support is a
named manual-resolution state. The "durable = exactly-once" assumption is
**explicitly rejected** — which is the motion's core win.

**PRIMARY correctly GATED, by two pre-declared measurements:**
1. **Tool inventory** (scope): how many tools are irreversibly-external vs
   cheap/reversible — resolves the required-vs-recommended question and the
   confidence spread.
2. **Crash-injection battery** (mechanism): frequency of crash-window hit +
   recovery complexity + retention-expiry frequency — validates the
   double-fire risk is real *in this deployment* (currently an INTERP).
Pre-declared interpretation retained: if the retention-expiry scenario yields
≥1 unresolved ambiguity, it is *recurring* (manual-resolution cost is real).

**ADR status = PROVISIONALLY ACCEPTED with 5 named conditions (C1–C5)** —
revision pending the two measurements. This is the epistemically correct
outcome: the room did not over-claim exactly-once, did not under-claim
(no-op), and bounded the machinery to the tier where it earns its cost.

**Candidates (for operator curation, not fired):** C1 = per-call-site
classification practicality (load-bearing gate = a second battery with a
misclassification-rate metric); C2 = no-idempotency-support tier dominance
(≥70% manual-resolution → contract value = visibility vs mechanism).

**Python sub-arc:** 17 boundary → 18 lifetime → **19 recovery** → **20
testing (LAST of the 20 numbered motions)**.

## Bolt second opinion

Bolt-E4B (:8092 CPU) — `docs/research/second-opinion/19.md-bolt.json`:

- **agrees_with_primary_verdict: FALSE** (label-semantics, same class as 18).
- Claims graded: **4/4 supported** (the core technical win — bounding
  exactly-once to the irreversibly-external tier and rejecting the global
  "durable = exactly-once" assumption — is confirmed as the adjudication's
  strongest point).
- Dissent (ADOPTED as the A-3/A-18 label-semantics note, third application):
  "PASS (full, gate)" must not be read as motion settlement — the substantive
  "required vs recommended" call for the ~90% cheap/reversible tier is
  explicitly unresolved, and Bolt argues the verdict should read
  "PROVISIONALLY ACCEPTED pending the two measurements." The adjudication
  already (a) carries the gate-semantics note, (b) names required-vs-
  recommended as UNRESOLVED, and (c) sets ADR status = provisionally
  accepted with C1–C5 — so the substantive position is unchanged; only the
  gate-vs-settlement reading is being enforced. **No patch to the verdict;
  note reinforced.**
- **Net: Bolt corroborates the technical core (4/4) and re-states the
  already-handled label-semantics caveat. Streak unaffected.**

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
Motion 19 asserts that assuming durable execution equals exactly-once; the adjudication says DBOS/Postgres durability is at-least-once, not exactly-once, and that only the irreversibly-external tier gets an exactly-once guarantee via idempotency-key + dedup. It also claims every retriable state-changing operation declares a stable operation identity plus a named delivery mode (e.g., safe-retry/at-most-once) rather than silently assuming no-idempotency-support away, and that “no-op” is not blocked pending classification.

Dissent:
I challenge the at-least-once durability claim because the cited DBOS docs (dbos.dev/durable-execution, co-locating-workflow-state-with-your-data, background-jobs, crash-window table) are unverifiable and no independent review has confirmed them; crash-injection battery results have not yet been measured, so the “INTERP” status remains unproven. The retracted `durare` SDK citation (github.com/SamuelXing/dure) adds no load-bearing support.

Alternative:
The debate underweighted two genuine open items: whether the ~90% cheap/reversible tier’s declaration should be “required” or merely “recommended,” and how unmeasured tool inventory drives confidence spread (0.62–0.80), which could shift seat-level conclusions until a full inventory count is taken.

Overall:
The artifact correctly gated G1–G5, rejected the global “durable = exactly-once” assumption, but leaves required-vs-recommended and confidence-spread unresolved pending tool-inventory and crash-injection data; thus it passes gates only partially.
