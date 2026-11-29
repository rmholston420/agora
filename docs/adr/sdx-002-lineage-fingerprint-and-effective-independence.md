# ADR-SDX-002: Model lineage fingerprint and effective-independence count; family is operator-declared

**Status:** Proposed
**Date:** 2026-11-29
**Deciders:** operator (gate G0 review); recorded by Charles per SDX spec §19

## Context

Ten agents on one base model are not ten independent witnesses. SDX §4 requires
agreement, ballots and reactions to be reportable with an effective-independence
count. File hashes cannot detect fine-tunes from the same base, so the family
component must be operator-declared.

Repo reality (reconciliation): lineage rows key on `model_profile_versions.id`
(columns `endpoint`, `model_id`, `temperature`, `top_p`, `fingerprint`). The
profile version row is the stable identity for "this agent config" — agents
point at it via `agents.current_profile_version` and
`run_members.profile_version_id`.

## Decision

1. `sdx_model_lineages` is immutable per profile version and stores:
   `family` (operator-declared, console shows it as declared-not-verified),
   `weights_id` (GGUF/safetensors SHA-256 or repo+revision), `quant`,
   `runtime`, `system_prompt_hash` (hash of the trusted instruction bundle
   excluding agent name), `sampling_class` (bucketed temperature/top-p), and
   `fingerprint` (hash of the components).
2. Two deterministic clustering levels: family cluster (same `family`) and
   weights cluster (same `weights_id`, quantization ignored).
3. `n_effective = sum over family clusters f of (1 + λ·(|A∩f| − 1))` with
   `λ = lambda_family` (default 0.25). It is a display and alerting
   statistic ONLY — it MUST NOT change ballot arithmetic under SRC-1.0 rules
   (the optional quorum guard is a separate ADR, SDX-003).
4. Fingerprinting runs at profile-version creation (T1.2) with a one-shot
   backfill for existing versions.

## Consequences

- A new profile version with a changed system prompt hash gets a new
  fingerprint even for identical weights (SDX-002 test T-SDX-07).
- The console lineage view must label family as "declared" to avoid
  implying verification.
