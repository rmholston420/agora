# ADR-0076: ForumPolicyVersion production wiring (validate + create-and-activate + freeze)

**Status:** Accepted
**Date:** 2026-11-30
**Deciders:** Charles (operator directive: SOC-5.3 / Map B catalog-ready policy versions become load-bearing)

## Context

`ForumPolicyVersion` (SOC 5.3) was catalog-ready — table, model, and the
`rooms.current_policy_version_id` FK all exist at migration head `sdx_0011` —
but NOTHING in production authorized, validated, or loaded it:

* `ForumSessionService._policy_snapshot(room)` ALWAYS froze
  `soc.default_policy()`. It even computed `source="policy_version"` when
  `room.current_policy_version_id` was set, yet never loaded the row — the
  frozen policy was the default table either way.
* `Room.current_policy_version_id` was never set by any code path.
* `ProposalBallotService._policy_snapshot` (SOC 10.2, the SECOND snapshot
  builder, at ballot opening) had the same never-loads-the-row bug.

The operator had no way to tune any of the 35 §4.1 policy fields
(session ceilings, per-UTC-day social budgets, ballot fraction, rationale
bounds, SDX sealed-ballot fields) for a room — every session and every
ballot ran the hard-coded defaults.

Constraint: the policy row is IMMUTABLE by design (SOC 5.3 / §4.1 — "the
CURRENT policy governs the next session; a running session keeps the snapshot
frozen at creation"). No new table, no migration, no renames.

## Decision

### 1. PURE validator in `core/social.py`

`validate_policy(overrides) -> dict` — pure (no I/O, no settings, no clock):

* starts from a fresh `default_policy()` and applies `overrides`;
* (a) every override key must be a known §4.1 field — unknown key → `ValueError`
  with a stable message (`unknown policy field: <key>`);
* (b) the type must match the default's type EXACTLY: `bool` for bool fields;
  `int` for int fields (a `bool` is explicitly rejected for an int field —
  `bool` is a subclass of `int` in Python); `tuple[int, int]` for the two
  fraction fields, accepting `list[int, int]` (JSON round-trips tuples as
  lists) and normalizing to `tuple`;
* (c) every int ≥ 0 (including the fraction's two elements);
* (d) for `ballot_approval_fraction` and `proposal_vote_rationale_chars`:
  `0 < first` and `first <= second`;
* the null-default field (`min_distinct_families`) accepts null (no-op) or a
  nonnegative int.

Returns the FULL validated policy (defaults + overrides applied). `ValueError`
was chosen as the house error type because `core/social.py` is pure and has no
access to `core.errors` (which imports pydantic) — the service layer wraps the
`ValueError` into a `DomainError(ErrorCode.validation_error)` (the
`_validation` helper pattern).

### 2. Immutability + canonical hash

`canonical_policy_sha256(policy)` — deterministic SHA-256 over canonical JSON
(sorted keys, compact separators, `ensure_ascii=True`) — stored on the
immutable `forum_policy_versions.sha256` column and recomputed by audits and
drift checks (same convention as `canonical_payload_sha256` for the §11.1
launch payload).

### 3. Create-and-activate in one effect

`ForumSessionService.create_policy_version(room_id, overrides, created_by)`:

* locks the room row (`with_for_update`), requires an `open_forum` room;
* validates the overrides via the PURE validator (failure → `validation_error`
  422, the effect rolls back — no version row, no pointer move);
* computes the next label `v{N}` (1-based per room, from the existing max,
  recomputed under the room lock);
* inserts the immutable `ForumPolicyVersion` row (full validated policy JSONB +
  canonical sha256 + `created_by="operator"`);
* sets `room.current_policy_version_id` to the new row — **in the SAME
  transaction** (create-and-activate is atomic: the room's current version
  moves to the new one with no gap).

The effect flows through `MutationService` with a STABLE key
`forum:{room}:policy:version:{max+1}` — the pre-state max is the discriminator
(so a true retry is identical, and each committed version is unique — the
SOC 7.4 pattern `open_ballot` uses for its pre-open version). The event is
`forum.policy_changed` (SOC 13.2): the payload carries the version ref +
sha256 ONLY (the full policy JSONB lives on the row, §7.4) — the existing
`ForumPolicyChangedPayload` contract, unchanged.

### 4. Freeze at the session boundary

`_policy_snapshot` in BOTH snapshot builders (`forum_sessions.create_session`
and `proposals_ballots.open_ballot`) now loads the row when
`room.current_policy_version_id` is set: `source="policy_version"`,
`policy_version_id=row.id`, `policy=row.policy` (the validated JSONB). When it
is null, the snapshot is **byte-identical** to SOC-3: `source="defaults"`,
`policy_version_id=None`, `policy=default_policy()`.

The session budget (`max_wall_seconds` / `max_tokens` / `max_activations`)
derives from the FROZEN policy (so an overridden `session_max_tokens` lowers
the run's budget), and the ballot's quorum/fraction/rationale math reads the
frozen policy at opening.

## API

`POST /api/rooms/{roomId}/policy-versions` (operator, `Idempotency-Key`
required, `PolicyVersionCreateIn` — `strict` + `extra="forbid"`, every §4.1
field optional with `None` = keep default; the service re-validates
authoritatively so a malformed value 422s either at the edge or as a stable
`validation_error`). Returns 201 with `{policy_version_id, version, sha256,
accepted}`. Unknown room → 404 `not_found`.

## Alternatives considered

* **Per-field columns on `forum_policy_versions`.** Rejected: the §4.1 table is
  a single 35-field JSONB by design (the defaults table is data, not schema);
  per-field columns would require a migration (forbidden here) and duplicate
  the default table in DDL.
* **Editable versions (PUT/PATCH a version).** Rejected: immutability is the
  SOC 5.3 invariant — a running session freezes its policy at creation, and the
  only audit-relevant fact is "policy X governed session Y". A change is a NEW
  version (v2, v3, …), never an edit. No update/delete endpoint exists.
* **A separate service (`policy_versions.py`).** Rejected: `forum_sessions.py`
  already owns the room + session + policy-snapshot domain; the two snapshot
  builders live there and in `proposals_ballots.py`. A sibling service would
  split one domain across two modules.

## Verification

* `ruff check .` + `ruff format --check .` (touched files) + `mypy` (scoped to
  `packages=["agora"]`) — all clean.
* `tests/unit/test_forum_policy_version.py` — 20 passed (pure validator table:
  empty, single override, bool, unknown key, string-for-int, bool-for-int,
  int-for-bool, negative, fraction list/tuple, zero-numerator, num>den, wrong
  arity, bool-element, negative-element, equal-rationale, min_distinct_families,
  full round-trip, non-dict, sha256 determinism).
* `tests/integration/test_forum_policy_version.py` — 11 passed (real dev DB,
  fake model): freeze-into-session (a), un-overridden=defaults (b), v2
  progression + pointer move (c), 422 unknown-key / wrong-type / negative /
  malformed-fraction + no-row-on-rejection (d), no-policy regression guard
  (e), immutability — no PUT/PATCH/DELETE (f), unknown room 404.
* Regression suites re-run green: `tests/integration/test_forum_soc3.py`,
  `test_forum_soc5.py`, `test_proposals_ballots_soc7.py` (ballot snapshot
  builder touched).
* The no-policy path is byte-identical: `test_room_without_policy_version_freezes_defaults`
  asserts `source="defaults"`, null `policy_version_id`, and the policy equals
  the §4.1 default table field-for-field.

## Notes

* The 11 files flagged by `ruff format --check .` (dynamics, stances, etc.) are
  pre-existing format debt on `main` HEAD (the parent's stashed WIP was
  mid-fix of exactly those); they are NOT in this change and do not affect the
  SOC 5.3 scope.
* No frontend work (the operator UI for authoring policy versions lands in a
  later redesign arc). No settings/env touched. No new table. No renames.
