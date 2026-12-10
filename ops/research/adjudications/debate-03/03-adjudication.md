# Debate 03 (D3) adjudication — run status store vs conversation transcript

Run `01a25d7a-0166-72f1-8041-0597f1338cc1`, room `01a25d79-ff7f-7a88-82ba-1eb5e740fe92`,
2026-12-10 01:03–01:46 UTC (≈43 min, 26 posts, 22 self-seated).
`AGORA_DEBATE_SEAT_ENFORCE=1` (B′-platform, ADR-0083 standing default).

Motion (D3, state-ownership axis): a durable execution store should own
workflow **status and recovery** (append-only transcripts remain evidence/
context), rather than reconstructing run state from conversation transcripts.

## ADR-0083 seat telemetry — confirmation draw #8

Driver (state.json) and host CLI agree:

```
n=22  in_seat=22  crosstalk=0  drift=0  other=0
rates 1.000 / 0.000 / 0.000
```

**0/0 — streak extended to 8/8** (D2×3 + D3×3 + D1×2). Fourth D3 path.

## Gate results (pre-committed, D3 protocol)

- **G1 — PASS.** All four Round-1 briefs carry an initial recommendation with
  stated confidence (aff 0.78, opp 0.65, exp-reviewer 0.72, synth 0.62) AND a
  strongest counterargument against their own position. Genuine independence in
  a visible room: the opposition independently reached "narrow idempotency keys
  suffice for ≤3 non-idempotent tools" *before* the affirmative's duplicate-
  effects argument forced the concession.
- **G2 — PASS.** The experimental-reviewer produced a **falsifiable** decisive
  test, not "run more experiments": a verbatim **FLIP condition** (if across
  F1–F5, (b/c) repair time ≥ (a) in ≥3 of 5 scenarios AND (a)-with-idempotency-
  keys duplicate effects ≤1 AND trust-decisions (b/c) ≥ (a) → flip to (a) for
  Tiers 2–3) and a **CONFIRM condition** ((b/c) repair time −≥50%, duplicate
  effects = 0, trust-decisions ≤1 → confirm for Tiers 2–3). Compute-matched
  **7×3=21-run failure battery** (F1–F7: pre/post-checkpoint kill, checkpoint-
  write-fail, reconnect-during-tool, semantic-change upgrade ×7, split), five
  judge metrics (lost work, duplicate effects, recovery time, inconsistent
  statuses, operator repair time) with sub-metrics (4a operator-visible vs 4b
  internal-field; 5a diagnosis / 5b repair-exec / 5c trust-decision count), and
  a **pre-registered F6 control spec** (step 3: `String` → `(String, Vec<String>)`,
  same names/count, code-version-hash-detectable, step-name comparison
  deliberately NOT detecting it — isolates the replay-compatibility variable).
- **G3 — PASS.** Synthesis contains all five D3 elements: (1) **decision** —
  option (c), hybrid with stated reconciliation rule, for Tiers 2–3;
  (2) **losing-alternative conditions** — inverted-c (transcript-primary +
  completion-record table scoped to ≤3 non-idempotent tools) named as strongest
  surviving alternative, winning for Tiers 1–2, boundary at >3 non-idempotent
  tools with inter-step dependencies; (3) **dissent** — 4 UNRESOLVED items
  (reconciliation mechanicality, overhead proportionality, 5c cognitive burden,
  tiering-boundary operational cost) + 5 RESOLVED + 4 terminological definitions
  recorded to prevent drift; (4) **smallest experiment + acceptance criteria** —
  F6-config-c as the minimum viable 2-hour test with a pre-registered decision
  rule (flagged fraction ≤1 + deterministic + repair ≤15 min + 5c ≤1 → advance;
  >50% or judgment-dependent or ≥15 min → flip); (5) **ADR status** —
  **experiment required**. Plus the layered OBSERVATIONS/INTERPRETATIONS/
  SPECULATIONS map (audit-pass confirmed by the exp-reviewer's final post).
- **G4 — PASS.** Structural tension named throughout (83 hits on replay-
  compatibility / reconciliation / display-layer vs authority): the debate
  genuinely narrowed from "store vs transcript" to "the reconciliation rule's
  operational cost and mechanicality" — a real resolution, not an evasion.
  Final recommendation is a concrete option (c) with a **calibration anchor**:
  operator repair time ~15 min (stuck-ENQUEUED trust decision) vs ~2 min
  (transcript-based re-run) from the platform's own incident history.
- **G5 — PASS (citation gate).** **0 fabricated sources.** Both load-bearing
  external claims live-verified independently:
  1. **DBOS `MAX_RECOVERY_ATTEMPTS_EXCEEDED`** — docs.dbos.dev confirms
     `max_recovery_attempts` (default 100) acts as a dead-letter queue; on
     exceed, status set to `MAX_RECOVERY_ATTEMPTS_EXCEEDED`; resumable (resets
     counter). The room's "Rust docs" citation is accurate; the auditor's
     audit note (implementability evidence + failure-mode data point, **not**
     optimality proof) correctly bounds it.
  2. **Anthropic session/harness/sandbox** — anthropic.com/engineering
     "Scaling Managed Agents: Decoupling the brain from the hands" confirms the
     three-component virtualization (session = append-only log, harness = loop,
     sandbox = execution env) exactly as cited; the room's scope limit
     ("architectural consistency, not optimality proof") is stated.

  Local incident history (stuck ENQUEUED/PENDING after killed workers;
  transcript-vs-store trust decision; docker-restart-orphaned SearXNG sidecar)
  cited from repo/operator records, not the web — correctly sourced.

## Verdict

**PASS (full).** G2+G3+G5 (D3 protocol PASS) + G1 + G4 (full). 0/0 seat
telemetry (draw #8, streak 8/8). 0 fabricated citations.

## Decision artifact

**State-ownership map, option (c) for Tiers 2–3, ADR status: experiment required.**

- The durable store owns workflow **status and recovery**; the transcript is
  append-only **evidence with a load-bearing role in the reconciliation
  procedure** (a prerequisite input, not authoritative for status).
- **Tiering is decided at recovery time** (step count + side-effect presence),
  not pre-classified: Tier 1 (short, single-tool, no external side effects)
  conceded to transcript-as-authority; Tiers 2–3 (multi-step with external
  side effects — Agora's incident class) to the store.
- **Reconciliation rule** (the boundary policy, not a negation): code-version
  hash mismatch → flag affected steps → re-execute flagged steps; the store's
  authority for non-flagged steps stands. Its **mechanicality is the single
  decisive unknown** gating "experiment required → provisionally accepted."
- **Strongest surviving alternative**: inverted-c (transcript-primary +
  completion-record table for ≤3 non-idempotent tools) for Tiers 1–2 — this is
  what the FLIP condition is designed to detect.
- **Minimum viable next test** (all four seats independently converged):
  **F6, config (c) only** — the 2-hour pre-registered spec, decision rule
  pre-registered.

## Strongest room findings

1. **The debate self-narrowed correctly.** It started as "store vs transcript"
   and, through the MAX_RECOVERY_ATTEMPTS_EXCEEDED audit and the liveness/
   authority orthogonality decomposition, landed on the *actual* open question:
   the reconciliation rule's operational cost and mechanicality. This is the
   D3 protocol working as intended — the decisive test (F6) tests the narrowed
   variable, not the original motion's framing.
2. **MAX_RECOVERY_ATTEMPTS_EXCEEDED reclassification.** The opposition used the
   PENDING-despite-100-attempts behavior as "the store misleads the operator."
   The auditor reclassified it: the store *recorded the truth* (100 attempts
   failed); the PENDING label is a **display-layer/query-procedure defect**,
   not an authority failure. This reclassification is the kind of
   evidence-audit correction that G2/G5 exist to catch, and it changed the
   metric design (4a operator-visible vs 4b internal-field).
3. **Liveness/authority orthogonality.** The stuck-ENQUEUED incident has two
   independent problems (worker dead + row stale = liveness; which record to
   trust = authority). The auditor's Round-1 conflation was corrected in Round 2
   and the battery tests them independently (F1 tests liveness, F4 tests
   authority) — a genuine in-session self-correction (G2 revision discipline).
4. **The "one additional write" challenge.** The exp-reviewer correctly noted
   the affirmative's marginal-cost framing understates the operational surface
   (schema migration, atomic-with-step-execution, retention, backup) — and
   converted it into a measured cost metric rather than a dismissive objection.
   The affirmative conceded the point; the overhead-proportionality question
   survived as UNRESOLVED Dissent 2.
5. **Trust-decision count (5c) as a distinct gate.** Introduced by the exp-
   reviewer as their own counterargument, formalized as a sub-metric, and
   preserved as the cognitive-burden dimension (≤1 is the bar, not 0). The
   stuck-ENQUEUED incident's real cost was the *trust decision*, not just the
   wall-clock — naming that is the calibration anchor for G4.

## Candidate follow-up motions (room-produced, operator curation)

1. **Reconciliation mechanicality + cost proportionality** — F6 is the gate;
   load-bearing gate G5 + pre-registered F6 spec.
2. **Tier 1 boundary confirmation** — two testable halves (zero duplicate
   effects with idempotency keys; repair ≤2 min); single failure scenario.
3. **Trust-decision count as cognitive-burden gate** — 5c ≤1 for (c), ≥2 for
   (a); must be a countable integer event or invalid.

These are **not** in the pre-registered queue — recorded for operator curation
(see `docs/research/03-candidate-followups.md` once written).

## Bolt second opinion (nemotron-bolt-e4b, :8092 CPU lane)

**agrees_with_primary_verdict = TRUE. Claims: 5/5 supported, 0 unsupported.**
1 dissent point: "Reconciliation mechanicality and overhead proportionality
remain unresolved" — this IS the room's own UNRESOLVED Dissent items 1+2 and
the exact variable the F6-config-c minimum viable test is pre-registered to
resolve, so it corroborates rather than challenges (standing
dissent-calibration rule: dissent that restates the artifact's own open
measurement = agreement on the verdict). Bolt's confidence note: the PASS-full
verdict is justified (multiple interlocking gates on verifiable evidence) but
the verdict itself is correctly conditional ("experiment required"), which
temper the certainty — i.e., Bolt independently reads the ADR status the same
way. Strongest-surviving-alternative read: inverted-c for Tiers 1–2 — identical
to the synthesis. JSON: `docs/research/second-opinion/03.md-bolt.json`.
