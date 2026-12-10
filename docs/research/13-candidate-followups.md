# Motion 13 — Candidate follow-up motions

Source: synthesis posts 01a25e4e / closing (D3, run `01a25e27-b975`).
Status: **CANDIDATES for operator curation** — recorded, not scheduled. The
synthesis explicitly frames these as "candidates for the operator to curate —
not a request to run them."

The motion's decision artifact is a **repository-evidence contract** (source-of-
truth precedence + revision-bound retrieval), not a shipped tool. All three
candidates are measurement tasks that parameterize the pre-registered battery
v3 or test the contract as a convention — none require a new debate to even
start, and none should be argued past their scope boundaries.

## F1 — Re-anchoring failure rate (experimental-reviewer Gap 2)

- **Proposed motion (two testable halves):** "The re-anchoring step in fused
  navigation has a measurable failure rate below 2% under C2-deep verification,
  AND this rate is the binding constraint on the routing rule for the
  unknown-identifier subset."
- **WHY (triggered by):** experimental-reviewer post 01a25e3b (Gap 2) — "the
  single most important unknown the battery resolves"; affirmative 01a25e49 and
  opposition 01a25e4a both name the calibration anchor as the pre-battery
  measurement that turns arbitrary thresholds (≥95%, ≥40%) into calibrated ones.
- **Scope boundary:** must NOT be argued into "re-anchoring eliminates all
  stale-evidence risk" (it relocates the failure to the verification step, does
  not eliminate it), nor into "the precedence rule is empirical" (it is
  definitional; this motion tests the routing rule only).
- **Load-bearing gate:** calibration anchor X% measured from platform navigation
  logs (codebase-audit + mcl-lab) BEFORE the battery; N ≥ 30 navigation steps
  with identifiable stale events, else conservative default ≤2%.

## F2 — Unknown-identifier task fraction (stratification input)

- **Proposed motion:** "In the stated workload (bug-fix on an evolving repo),
  the unknown-identifier task fraction is ≥40%, making the routing rule's cost
  differential material for the default policy."
- **WHY (triggered by):** affirmative 01a25e49 and opposition 01a25e4a both
  identify F as the stratification input that determines whether the routing
  rule matters (F < 20% ⇒ (a)'s blindness bounded; F ≥ 40% ⇒ (c)'s routing
  advantage material). Currently a 20–40% speculation from both sides; the
  battery cannot stratify tasks without the number.
- **Scope boundary:** must NOT be argued into "the routing rule is settled" (F
  is a stratification input, not a verdict on (a) vs (c)), nor into redefining
  the stated workload (fixed by the motion's framing).
- **Load-bearing gate:** per-step identifier-availability classification (known /
  partially-known / unknown) from platform logs, N ≥ 30, classification scheme
  pre-registered before extraction.

## F3 — Repository-evidence contract as implementable convention

- **Proposed motion (two halves):** "The repository-evidence contract (precedence
  rule + revision-bound retrieval rule) is implementable as a platform convention
  without the battery, AND its implementation reduces stale-evidence incidents by
  ≥50% relative to the pre-convention baseline."
- **WHY (triggered by):** synthesis 01a25e42 — the contract is "draftable now for
  both halves" (half 1 final, half 2 necessary); the platform has a documented
  stale-evidence incident history; implementing the convention is testable
  independently of the routing-rule question (both affirmative 01a25e45 and
  opposition 01a25e44 accept the contract's two halves).
- **Scope boundary:** must NOT be argued into "the routing rule is settled" (the
  contract is compatible with both (a) and (c)), nor "the contract eliminates all
  stale-evidence risk" (re-anchoring can fail; the contract makes the failure
  *detectable*, not impossible), nor "the battery is unnecessary" (contract and
  battery address different questions).
- **Load-bearing gate:** pre-convention baseline (stale-evidence incident rate)
  measured from platform history; ≥50% reduction threshold pre-registered;
  measurement window ≥ 30 post-convention navigation steps with identifiable
  stale events; if the baseline is below 5% the motion is not worth running
  (the contract's value is detectability, not reducing an already-low rate).
