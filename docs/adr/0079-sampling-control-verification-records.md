# ADR-0079 — Sampling-control verification records (evidence-write surface)

Status: IMPLEMENTED (companion to ADR-0078; migration `sdx_0013`).

Implementation: `model_control_verifications` table (sdx_0013);
`ModelControlVerification` model; `sampling.lane_matches` / `model_matches` /
`record_opens_gate` / `verified_controls_from_records` (the single tested
source of the transfer rule); `_profile_sampling_gate` in `workflow.py` now
consults the stored records; `POST /{profile_id}/verify-control` +
`GET /{profile_id}/verifications` on the profile router.

## Context

ADR-0078 shipped the sampling lattice (7 nullable `ModelProfileVersion`
columns), the honest 4-way control taxonomy
(`verified` / `forwarded` / `unverified` / `unsupported`), and the
fail-closed dispatch gate: a profile declaring
`required_verified_controls` blocks (`sampling_control_unverified`) unless
**every** required control is classified `verified`. The default verified-set
is empty, so a declared requirement blocks until verification evidence is
recorded — but ADR-0078 deliberately shipped **no write path** for that
evidence. Today an operator can only hand-edit the
`model_profile_versions` row. That is a gap with a concrete consequence: the
gate is fail-closed but has no first-class way to open.

The decisive A0 finding that makes this surface necessary: the live llama.cpp
lane (`:8090`) **accepts** the non-standard sampling fields (`top_k`, `min_p`,
`repeat_penalty`, `presence_penalty`, `frequency_penalty`, `seed`,
`chat_template_kwargs`) with HTTP 200 even when they may not take effect.
Spec v2 §8: "accepting a key does not establish that it affects the model."
So verification must be **behavioral**, not acceptance-based, and the record
must capture the A/B evidence that establishes effect.

The staged harness `ops/capability/verify_sampling_controls.py` already
produces exactly this evidence: a per-control A/B (same prompt, model, seed,
base settings; only the control under test differs), a fail-closed verdict
(`verified` only on a clear behavioral difference; any error or ambiguous
gap → `not_verified`), a byte-identical sanity control that voids the whole
run if the endpoint is non-deterministic, and a JSON payload per run. ADR-0079
gives that payload a durable home and a gate-readable effect.

## Decision

Add a **verification-record** surface, additive and fail-closed, in
`api/model_profiles.py` (new `verification_records` sub-router, mirroring
`capability_reports`):

1. **Record model** — `model_control_verifications` (new table, new
   `sdx_0013` migration), one row per (profile_version, control, run):
   `id`, `profile_version_id`, `control` (lattice field name),
   `verdict` (`verified` / `not_verified`), `reason`, `evidence` (JSON — the
   harness's per-control draw + metric payload), `lane` (base_url),
   `model` (model name as served), `run_utc`, `created_at`. Index on
   `(profile_version_id, control)`.
2. **POST `/api/model-profiles/{profile_id}/verify-control`** — persists a
   verification record from the harness's JSON shape (one control, or a batch
   from one run). Requires `Idempotency-Key` (house rule). **Only a `verified`
   verdict is eligible to open the gate** — a `not_verified` record is stored
   (it is the audit trail of what does NOT work) but never contributes to the
   verified-set.
3. **Verified-set population** — `required_verified_controls` on the version
   opens (allows dispatch) for a control **iff** a `verified` record exists for
   that (profile_version, control) with a `lane` + `model` matching the
   profile's dispatch target. A verification measured on a different lane or
   model does not transfer (effect is a property of the served endpoint +
   model, not of the field name).
4. **Gate wiring** — ADR-0078's `resolve_dispatch` reads the verified-set.
   Extend it (and the `_profile_sampling_gate` helper in `workflow.py`) to
   consult the records table (via the profile version) instead of a static
   in-memory set. No change to the fail-closed default: with no records, a
   required control still blocks.
5. **Read surface** — `GET /api/model-profiles/{profile_id}/verifications`
   lists records; `ModelCall.effective_settings` (already recorded by
   ADR-0078) is the per-call side of the same story.

## Consequences

- The gate becomes openable **without** hand-editing a row, and every opening
  is backed by stored A/B evidence (audit-friendly, matches the house's
  provenance discipline).
- Fail-closed is preserved at every layer: default empty set blocks;
  `not_verified` never opens; cross-lane/cross-model evidence never transfers;
  a voided run (sanity control failed) writes nothing.
- The harness payload is the single source of truth for `evidence`, so the
  endpoint and the probe can't drift.

## Open questions (resolved at implementation)

- **TTL / re-verification on fingerprint change?** No TTL or explicit
  invalidation is needed. `ModelProfileVersion` rows are immutable — a
  profile PATCH mints a NEW version row (new fingerprint). A new version has
  no `model_control_verifications` rows (they key on `profile_version_id` and
  cascade from it), so the gate re-blocks any required control until that
  version is re-verified. Fingerprint drift is handled by construction, not
  by a TTL sweep or a stored "verified fingerprint."
- **Router location for `GET .../verifications`?** Placed on the existing
  `model_profiles` router (not a standalone `capability_reports`-style
  sub-router). Rationale: it is scoped to a single profile (`/{profile_id}/...`),
  exactly like `capability-test` and `lineage` already are on that router; a
  profile-scoped resource does not need its own namespace, and it keeps the
  `model-profiles` tag as the single home for all profile-scoped reads/writes.

## Self-verification plan

- Unit: record CRUD, verdict filtering (only `verified` opens),
  lane/model-match transfer rule, gate consults records (blocks with none,
  allows with a matching `verified`), voided-run writes nothing.
- Live (lane must be FREE, post-round): run the harness against `:8090`,
  POST a `verified` record, confirm `resolve_dispatch` flips
  blocked→allowed for that control, then delete the record and confirm it
  blocks again.
- Migration `sdx_0013` applied to dev DB; head assertion updated.

## References

- ADR-0078 (sampling lattice + behavioral gate)
- spec v2 §8 (acceptance ≠ effect), §30 (behavioral gate)
- `ops/capability/verify_sampling_controls.py` (staged harness, DRY-RUN only
  while attempt-11 is burning `:8090`)
