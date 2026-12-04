# ADR 0078: The inference-profile sampling lattice + the honest runtime-capability gate

**Date:** 2026-12-04
**Status:** Accepted
**Deciders:** operator (behavioral-diversity spec v2 — new config surface, no invariant/permission change)

## Context

`docs/specs/agora-behavioral-diversity-eval-spec-v2.md` (A0 mapping) found that ~80% of the
behavioral-diversity record the spec wants **already exists** (per-attempt `ModelCall` rows with
`raw_response` + `request_settings`, `ContextBundle` request settings, the §21.5 capability gate).
The load-bearing **delta** is §7 (the sampling lattice), §8/§16 (recording the *effective*
per-attempt settings), and §30 (a behavioral gate).

The decisive live finding (A0): the `:8090`/`:8092` llama.cpp servers **silently accept** the
non-standard sampling fields (`top_k`, `min_p`, `repeat_penalty`, `presence_penalty`,
`frequency_penalty`, `seed`, `chat_template_kwargs`) with HTTP 200 even when they do not honor
them. Acceptance is therefore **not evidence of effect** — a gate that trusted "the server
accepted the field" would be a silent no-op that the operator cannot distinguish from a control
that actually took. The gate MUST be **behavioral**: it blocks dispatch on a control the operator
declared *required* unless that control has *behavioral* verification evidence on record.

The integration seam is `model_settings_for` (runtime/context_loader.py), the **single**
profile→request mapper, and the `ModelProfileVersion` row (the fingerprinted config unit that the
§21.5 capability gate and CFG-006 rely on).

## Decision

Four binding decisions:

1. **§7 lattice — additive, all-NULLABLE columns on `ModelProfileVersion`** (`top_k`, `min_p`,
   `repeat_penalty`, `presence_penalty`, `frequency_penalty`, `seed`, `chat_template_kwargs`
   JSON) + `required_verified_controls` (JSON list of control names the operator declares
   dispatch-blocking). NULL = "not set". `model_settings_for` emits a lattice field **only when it
   is set**, so a NULL-lattice profile maps to the **exact** pre-lattice 4-key wire payload —
   **byte-identical** for every existing profile (CFG-002/003, §3.9).

2. **CFG-006 — the fingerprint is lattice-aware but NULL-skipping.** `_fingerprint` includes the
   new fields (so a lattice *change* changes the fingerprint, keeping §21.5 capability reports
   pinned to the exact config) but **skips None** values, so an existing all-NULL profile keeps
   its **byte-identical** fingerprint. Proven against real dev-DB data (57/57 real profiles
   reproduce exactly; the only non-matches are the `ffffffffffffffff` test-seed sentinel on fixture
   rows, which were never produced by `_fingerprint`).

3. **CFG-001 — the effective per-attempt settings are recorded.** `ModelCall` gains
   `effective_settings` (JSON, NULL = not recorded) carrying the **exact outbound** settings for
   the attempt. `AttemptRunner.run` threads `current.settings` (the resolved request settings)
   into the recorder on both the replay and new-record paths. This makes CFG-001 verifiable
   directly from the DB.

4. **§30 — the honest fail-closed behavioral gate** (`llm/sampling.py`, pure). Every requested
   control is classified `verified` / `forwarded` / `unverified` / `unsupported`. Native sampler
   fields are `forwarded` by default (the server accepts them; the effect is **un**verified);
   `chat_template_kwargs`-style template controls are `unverified` (never claimed forwarded);
   `output_mode` is an internal key, not a sampler. **`resolve_dispatch` allows dispatch only if
   every control in `required_verified_controls` is classified `verified`.** With the default
   empty verified-set, a declared requirement **always blocks** (CFG-005) — a required control can
   never be a silent pass. A profile with an empty requirement (all existing profiles, NULL)
   always passes → the gate is a **no-op** for them (CFG-004). The gate is wired into
   `run_model_step` (`_profile_sampling_gate`) and finalizes the activation with the visible
   machine reason `sampling_control_unverified` (mirrors the `rejected_endpoint` path) — no
   inference is dispatched.

## Requirement amendments

| Original requirement | Replacement | Rationale |
|---|---|---|
| CFG-002/003 (mapper emits only requested settings) | extended to the §7 lattice (emit-only-when-set) | the lattice fields are now requestable settings |
| CFG-006 (fingerprint pins the config) | fingerprint is lattice-aware, NULL-skipping | a lattice change re-pins capability reports; an unset lattice stays byte-identical |
| CFG-001 (record the effective settings) | recorded verbatim on `ModelCall.effective_settings` | makes the outbound settings verifiable from the DB |
| §30 (behavioral gate) | fail-closed `resolve_dispatch` on `required_verified_controls` | acceptance ≠ effect; a required control blocks until behaviorally verified |

## Migration implications

Additive migration `sdx_0012` (head): **all-NULLABLE** columns on
`agora.model_profile_versions` + `agora.model_calls.effective_settings`. Guarded on column
existence (idempotent), dispose-style downgrade. Existing rows are untouched (NULL = not set), so
no data migration and no behavior change for existing profiles. Ran cleanly to head in the
hermetic scratch DB (full chain) and on the real dev DB (`agora` on `:5435`, `sdx_0011` →
`sdx_0012`).

## Acceptance tests

`tests/unit/test_sampling_lattice_a078.py` (21 tests):
- **CFG-002/003**: NULL-lattice profile → exactly the 4 legacy wire keys (byte-identical); each
  lattice field emitted only when set.
- **CFG-006**: `_fingerprint` byte-identical for a NULL lattice vs the pre-lattice field set;
  changes when a lattice field is set; NULL lattice never contributes a key.
- **CFG-004/005 + §30**: `resolve_dispatch` no-ops on empty/NULL requirement; blocks an unverified
  required control; allows a verified one; never allows a `forwarded`-only (effect-unverified)
  required control; `chat_template_kwargs` classified `unverified`, `output_mode` not claimed
  forwarded.
- **CFG-001**: `effective_settings` recording is threaded (replay + new-record paths).

Two pre-existing "hardcoded migration head" assertions (`test_schema.test_make_migrate_idempotent`,
`test_forum_metrics_soc11e.test_reproducibility_envelope_in_report`) updated from `sdx_0011` to
the new head `sdx_0012` (assertion-class change, not a behavioral regression).

## Operator approval

2026-12-04 — operator ("Proceed") directed the A2 slice build; no invariant/permission change,
config surface only. Self-verified against the spec's §7/§8/§16/§30 acceptance (byte-identical
mapper, lattice-aware fingerprint, effective-settings recording, fail-closed behavioral gate),
ruff + format clean, full unit suite 3034 passed, migration applied to the real dev DB, live
round-trip probe (lattice → wire, NULL-lattice → 4-key, gate blocked/allowed/no-op) all PASS with
probes cleaned up.
