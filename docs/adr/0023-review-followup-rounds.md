# ADR-0023: Review/follow-up rounds — §14.6 new-information criterion live, version-bound review assignments, own-claim audit denial

Date: 2026-11-21
Status: accepted
Task: T6.2 (spec §14.3, §14.6, §13.3, T6.2 row 1728)

## Context

T3.7 shipped the pure round machinery — the `RoundSnapshot` /
`classify_round` classifier, the `justified_followup` / `cap_reached` /
`rounds_exhausted` FOLLOWUP edges in the transition table, the `run.round`
bump on FOLLOWUP → CROSS_EXAM, and `transition()` accepting a classified
snapshot. But the production driver never fed the classifier real state:
`runtime/phase_exit.py` hardcoded `phase_complete` for every FOLLOWUP, so a
round that added genuine new information could **never repeat**, and the §14.6
new-information criterion — the core T6.2 behavior — was dead code.

Two more §14.6 obligations had no referent:

1. **Review assignments were not version-bound.** §14.6: "Review
   assignments bind claim versions so stale reviews cannot satisfy
   new-version obligations." `PhaseAssignment.ref_scope` existed (T3.7) but
   was never populated, so a CROSS_EXAM/FOLLOWUP assignment carried no
   claim-version baseline.
2. **Self-assessment was possible.** §13.3: "An auditor cannot assess its
   own authored claim — self-assertion is not audit." The controller's
   `_check_references` only checked that the claim existed in the run.

## Decision

### The §14.6 criterion runs on authoritative state, not step output

`ProtocolCoordinator.classify_round_for(room_id, run_id)` builds the round
snapshot from the DOMAIN TABLES and applies the transition:

- **Anchor**: the most recent `phase.transitioned` event with
  `payload.to_phase == CROSS_EXAM` for this run (the entry into the completed
  round), taken by `room_seq DESC`.
- **Qualifying evidence**: `EvidenceLink` rows on the run's claims with
  `created_at > anchor` AND `verification.verified == true` (quote-verified
  — a plain fetch or unverified link does not qualify).
- **New claim version**: `ClaimVersion` rows on the run's claims after the
  anchor.
- **Materially changed assessment**: `Assessment` rows on the run's claims
  after the anchor.
- **Cap**: `run.round + 1 >= MAX_CROSS_EXAM_ROUNDS` (2) dominates, per the
  existing `classify_round` ordering.

Notes, comments, and agreement set none of the three flags — a no-information
FOLLOWUP exits to SYNTHESIS on `phase_complete`. `phase_exit._advance` now
calls this for FOLLOWUP (all other phases keep their existing reasons).
Classification of a non-FOLLOWUP run is a validation error, not a transition.

### Review assignments bind the round's claim versions

In `_apply_transition`, when the target is CROSS_EXAM or FOLLOWUP, each
member's `PhaseAssignment` carries
`ref_scope = json.dumps({"round": run.round, "claim_versions":
{claim_id: current_version, …}}, sort_keys=True)` — the run's claim versions
at transition time (taken before the round bump, so the baseline is the
completed round's). `phase_assignments.ref_scope` is widened VARCHAR(256) →
TEXT (migration `h6c3e5f7a9b1`) so a round with many claims fits.

### An auditor cannot assess its own authored claim

`_check_references` (Assess, target_type=claim) now rejects with
`ownership_denied` ("not the owner of this claim") when
`claim.author == agent_id`, recorded as the usual stable-machine-reason
rejection (zero domain rows, no Assessment written).

## Consequences

- A qualifying FOLLOWUP round repeats (FOLLOWUP → CROSS_EXAM, `run.round`
  bumped) until the round cap dominates — §14.3's "cap reached" exit is
  reachable in production for the first time.
- The live worker logs the criterion in action (`phase-exit: considered=N
  advanced=N` with FOLLOWUP repeats), bounded by `MAX_CROSS_EXAM_ROUNDS = 2`.
- `ref_scope` is the durable stale-review guard: a later reader can compare a
  review's bound baseline against the claim's current version.
- One-line ADR note on an ambiguity: the spec does not state how the
  production anchor is chosen; we use the **entry into the most recent
  CROSS_EXAM round** (the completed round's boundary), measured from
  authoritative tables rather than step-produced counters.
- The T6.1 live matrix's `assess` cells seed a peer-authored claim (the
  self-authored target would now hit the §13.3 denial, not the policy
  verdict the matrix checks).
