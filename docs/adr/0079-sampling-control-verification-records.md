# ADR-0079 — Sampling-control verification records (evidence-write surface)

Status: IMPLEMENTED (companion to ADR-0078; migration `sdx_0013`); **LIVE VERIFICATION COMPLETE (2026-12-07) — battery 7/7 on :8090/qwen3.8-27b-code + gate round-trip PASS (blocked→verified→allowed→delete→blocked).**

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
- ~~Live (lane must be FREE, post-round): run the harness against `:8090`,
  POST a `verified` record, confirm `resolve_dispatch` flips
  blocked→allowed for that control, then delete the record and confirm it
  blocks again.~~ **DONE 2026-12-07** — see "## Live verification record".
- Migration `sdx_0013` applied to dev DB; head assertion updated.

## Live verification record (2026-12-07)

- **Behavioral battery** (`ops/capability/verify_sampling_controls.py`,
  :8090/qwen3.8-27b-code, lane free, 0 active runs): **7/7 VERIFIED**
  (seed, top_k, min_p, repeat_penalty 0.134→0.000, frequency_penalty
  0.134→0.014, presence_penalty, enable_thinking toggle). Evidence:
  `ops/capability/out/sampling-controls-20261207T064800Z.json`.
  Harness fixes required (recorded in the file): (1) :8090 is a THINKING
  model — probe budgets 128/256 were burned by reasoning_content → empty
  content → false "no observable effect" (P9-1 output-limit artifact
  class); (2) the repetition cases loop in reasoning on open-ended
  prompts (2,980–5,208 chars, content='') — bounded prompt +
  `enable_thinking:false` so the repeat-rate metric measures real prose.
- **Gate round-trip** (`ops/capability/adr0079_roundtrip.py --battery <json>`,
  :18400): **PASS, exit 0, steps 0–8** — scratch profile (required=seed) →
  probe A BLOCKED (fail-closed default, CFG-005) → POST verify-control
  (battery evidence, Idempotency-Key) → idempotent replay byte-identical →
  GET /verifications lists it → probe B ALLOWED (gate opened from the
  stored record) → record delete → probe C BLOCKED again → scratch rows
  removed (0 left). Round-trip script fixes: Idempotency-Key on the
  profile-create mutation; FK-ordered cleanup (null `current_version` →
  versions → profile) in both step 8 and the belt-and-braces finally.
- Durable: the round-trip must run under the backend uv env (`uv run
  python` from `backend/` — asyncpg); the packaged API requires
  Idempotency-Key on every mutation endpoint; scratch-profile cleanup
  must null `model_profiles.current_version` before deleting the version
  row (the FK is `current_version`, not a `_id` column).
- **Re-verification (2026-12-12):** battery re-run on the CURRENT :8090
  binary (post the 2026-12-04 unit repoint to `llama.cpp/build-cuda`, which
  is now what a service restart loads — the 2026-12-07 battery predated the
  binary-identity tripwire finding): **7/7 VERIFIED, run_valid=true**
  (`ops/capability/out/sampling-controls-20261212T115619Z.json`), followed by
  a full gate round-trip **PASS** (control=`seed`, steps 0–8, scratch rows
  purged). No regression since 2026-12-07 on the live lane.
- **Post-run metric calibration (quality review, 2026-12-07):** the
  5 `diverges` cases + `enable_thinking` were re-checked against the raw
  A/B text in the battery JSON — all coherent, on-topic, and genuinely
  different (not garbage-vs-garbage); `enable_thinking` unambiguous
  (reasoning 0 vs 376 chars). The 2 `repeat_rate` cases did NOT persist
  raw text (only the metric), and the word-level repeat rate is a
  confounded type-token proxy: a healthy single-topic 100-word paragraph
  scores ~0.39 — *above* draw A's 0.134 — so the 0.134→0.000 gap is
  directionally sound (the penalty reduced token reuse; no
  false-positive risk, which is the gate's actual requirement) but the
  absolute number does not indicate the A arm was pathological. Fix:
  `_bigram_rate` (n-gram, healthy ~0.06 vs pathological ~0.49) now
  recorded alongside `repeat_rate` in the evidence for all future runs;
  the legacy word-level metric kept for continuity, both documented in
  `verify_sampling_controls.py`.

## References

- ADR-0078 (sampling lattice + behavioral gate)
- spec v2 §8 (acceptance ≠ effect), §30 (behavioral gate)
- `ops/capability/verify_sampling_controls.py` (staged harness, DRY-RUN only
  while attempt-11 is burning `:8090`)
