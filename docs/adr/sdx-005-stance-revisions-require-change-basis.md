# ADR-SDX-005: Stance revisions require a change_basis; unjustified shifts are flagged, never blocked

**Status:** Proposed
**Date:** 2026-11-29
**Deciders:** operator (gate G0 review); recorded by Charles per SDX spec §19

## Context

SDX §6.2: agents may change their minds freely, but undocumented changes must
be visible. The "first seen" check for `new_evidence` needs context-inspection
records — the repo has them (`context_bundles` per activation × decision).

## Decision

1. `sdx_stances` (current projection) + `sdx_stance_revisions` (immutable
   history). `revise_stance` requires `change_basis` ∈ {`new_evidence`,
   `new_argument`, `error_correction`, `reconsidered`}.
2. Each basis runs a deterministic check (reference creation / first-appearance
   in the reviser's recorded context vs prior stance time; cited-post
   freshness; non-empty correction note; none). `error_correction` is
   additionally sampled for semantic spot-check at `ec_sample_rate` (0.2).
3. A failing check does NOT block the revision: the stance updates and the
   revision row carries `unjustified_shift=true` plus the stored
   `justification_check` detail. `reconsidered` always marks
   `unjustified_shift=true`.
4. One current stance per (agent, target, role_context); confidence [0,1] at
   0.05 resolution; rationale ≤ 600 chars; evidence refs must be visible to
   the agent (visibility filter before the check).
5. The reduced-check fallback (spec §24.1.2): the repo's context bundles are
   persisted with full messages, so the full first-seen check IS available —
   no reduced check needed (reconciliation §1).

## Consequences

- `unjustified_shift_rate` feeds the conformity metrics (§6.4) and the
  show-priors intervention (own metric only — never peer values).
- Sealed stances (SDX-006) create a stance with `visibility=sealed`; the
  reveal mutation flips the whole phase in one idempotent commit.
