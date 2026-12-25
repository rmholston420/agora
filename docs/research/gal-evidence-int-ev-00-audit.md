# INT-EV-00: Current-state and overlap audit — GAL Evidence spec v1.2

- **Target commit:** `a9c0f60` (2026-12-25), branch `main`, working tree clean
  at audit time (verified `git status --short`).
- **Source document:** `docs/incoming/Agora_GAL_Evidence_Implementation_Spec_v1_2_Hermes.md`
  (v1.2.0, saved durably from the user upload 2026-12-25; the retained
  standalone spec is v1.0.0). No implementation was started; this packet
  is read-only analysis, per the spec's own §G.
- **Gates recorded honestly:** `make check` = `ruff check` + `ruff format --check`
  + `mypy` + full `pytest` (backend/Makefile); `test-fault` and `e2e` targets
  exist. The full suite was **not** re-run for this audit — recent verified
  baselines are the per-slice runs recorded in ADRs 0090–0092 (18–189 tests
  each). `docs/STATUS.md` is stale (2026-12-24 evening; predates the
  ADR-0090/0091/0092 landings).

## 1. Executor mismatch — CONFIRMED, blocks INT-EV-01 (not silently fixable)

The spec's §B correction is accurate against live files:

| Location | Current wording |
|---|---|
| `AGENTS.md:7` | "OpenHands implements exactly one task packet per branch." |
| `docs/spec/AGORA_SPEC.md:7` | Executors: Hermes supervisor/planner/verifier; **OpenHands — implementation worker** |
| `docs/spec/AGORA_SPEC.md:241, 258, 273, 393` | OpenHands role, skill-discovery, sandbox sections |

The skills the spec names exist (`.agents/skills/agora-verify`,
`.agents/skills/agora-handoff`). Nothing was edited: the canonical spec
may only change through an approved amendment (SPEC authority order,
INT-EV-01). **INT-EV-01 is therefore the gating packet**, before any
code. Hermes implements; OpenHands is removed as a runtime/build
dependency; the one-packet-per-branch + handoff discipline is kept.

## 2. Overlap map: requested capability → existing symbol → missing semantics

### Already present — extend, do not duplicate

| GAL capability | Existing Agora symbol | Missing / extension |
|---|---|---|
| Immutable source versions, content dedup | `Source` / `SourceVersion` (`uq_source_version` on source + normalized_hash + normalization_version), `tools/extract.py` (`normalize_text`, `hash_normalized`, `segment`) | Publication-type, scrutiny, integrity-notice (correction/retraction) semantics; no `Study` entity (source ≠ independent unit) |
| Exact locators | `Passage` (offsets into normalized text, assertion `normalized_text[start:end] == passage.text`, §12.4) | Page/printed-page distinction (PDF), table-cell locators; OCR uncertainty flag |
| Deduplicated assets + explicit grants | `SourceAccessGrant`, visibility-before-ranking in search, grant-checked passage reads | Grant scoping for appraisal/lineage views (must not leak peer discovery) |
| Immutable claim revisions | `Claim` / `ClaimVersion` (unique claim+version, immutable content); `EvidenceLink` composite FK to claim/version + passage, `verification` JSONB | GAL `supports/contradicts/nondiagnostic/mixed/unclear` vs current `supports/challenges/context`; claim-confidence ladder (see §3) |
| Appraisal / review records | `Assessment` (target_type ∈ claim/evidence/synthesis/objection, target_version, reviewer, verdict, rationale, `superseded_by`) | Rubric version, dimension profiles (S/E), scope, critical flags, blind-review, adjudication history — all additive columns/JSONB, no new store needed for v1 |
| Transactional effects, at-most-once | `services/mutations.py: MutationService`, stable effect keys (`core/ids.py`), `EffectReceipt` / `Outbox` / `Event` | Appraisal/result-publication events must route through this; phase-generation / control-epoch fencing already exists in the activation lifecycle |
| Durable execution | DBOS worker (`runtime/worker.py`), queues `agora-activations`, `agora-gather`, `agora-experiments`, `agora-experiments-gpu`; `runtime/gather_workflow.py`, `experiment_workflow.py` | A statistics queue/step pattern can mirror `gather_workflow.py` (plain-core + `@DBOS.workflow()` delegate) |
| Pre-registered, sandboxed code execution | `core/experiments.py` + `runtime/experiment_executor.py` (stdlib-only `python -I -S`, argv params/seed, last-line JSON metrics), frozen plan_hash, `ExperimentProposal`/`ExperimentRun` | Stats plugins are **not** the same contract: they need numpy (present) / scipy (absent); the stdlib sandbox cannot run them — see §4 |
| Hardened fetch / extraction | `tools/transport.py`, `tools/ssrf.py`, `tools/search.py`, `tools/pdf_extract.py`, `tools/doc_extract.py` | No date-distribution or spatial entities; no sample/dataset/calibration lineage |
| Budgets / fencing | `core/budgets.py`, `services/budgets.py` (token/wall/deadline ceilings, JSONB `ceilings`/`spent`/`reserved`, pause-aware active wall), `ResourceBudgetScope` / `ReservationAllocation` | **No CPU / memory resource accounting** (grep: zero hits) — INT-EV-05 needs an ADR decision before additive schema |
| IDs / types | `core/ids.py: new_id()` (UUIDv7), Python pinned `>=3.12,<3.13`, mypy gate (pyright mentions in the base spec are stale — Makefile uses mypy) | — |
| Frontend | React/TypeScript/Vite, `openapi-typescript` typegen, `ClaimLedger`, `RoomDetail` | No dedicated source/claim dossier, dependency inspector, blind-appraisal, or run-detail screens yet |

### Genuinely missing (the real build)

1. **Appraisal semantics** (S1–S5/SU, E1–E4/EU, rubric versions, dimension
   profiles, blind review, adjudication) — as extensions of `Assessment`.
2. **Dependency graph** — typed edges (uses_sample, uses_calibration,
   assumes_claim, reanalyses, …), circularity detection, quantitative
   admission checks. Current dedup is content-hash only (`CoverageLedger`
   in `core/evidence_gathering.py`); there is **no derivative-source
   detection** with guarantees (spec §E INT-EV-04 correctly flags this
   as "candidate mechanism until inspected" — inspection confirms: none
   beyond duplicate-hash). `SdxModelLineage` is model-profile lineage,
   not sample/calibration lineage.
3. **Statistical plugin registry** — P1 finite-exact, P2 beta-binomial
   detection, P3 temporal-order, P4 grouped sensitivity (pure-Python
   feasible); P5 sampler (PyMC/ArviZ) **not** feasible without a
   dependency + compatibility review. No PyMC/ArviZ/scipy in lockfile;
   numpy ≥2.0 is present (pulled by networkx).
4. **Temporal/spatial semantics** — date distributions with roles
   (likelihood/prior/posterior), astronomical-year/BP conventions,
   CRS-tagged extents. Nothing exists.
5. **Synthesis/report integration** — `core/synthesis.py` validates
   citations; appraisal-aware structured synthesis (rubric version,
   dependence, stale flags) is new.
6. **Update propagation** — ADR-0092 watches detect new/changed
   content as new `SourceVersion`s; downstream appraisal/report
   invalidation (stale flags, re-review queue) is new.

## 3. Contract conflicts to resolve in INT-EV-01 (not by fiat)

- **Claim confidence:** spec §6.4 `high/moderate/low/very_low/unresolved/
  unassessed` vs live `Confidence` enum `low/medium/high`. Mapping or
  extension requires an approved ADR (INV-19 binds assessments to claim
  versions either way).
- **Evidence direction:** spec `supports/contradicts/nondiagnostic/
  mixed/unclear` vs live `EvidenceRelation` `supports/challenges/context`.
  `challenges` ≈ contradicts but nondiagnostic/mixed have no analogue.
- **API namespace:** retained spec §12.1 wants `/api/v1`; Agora routes
  live under `/api/...` (spec §C already rules: integrate with current
  routes, no conflicting namespace).
- **Queue:** retained spec's leased job queue is superseded by DBOS
  (spec §C); no parallel queue.
- **Frontend:** Jinja/HTMX superseded by React/Vite (spec §C).

## 4. Integration decision

**Do not build the standalone `gal-evidence` application.** The spec's
§E packets are correct in structure; the audit confirms ~60% of the
Release A substrate already exists in Agora (versions, locators,
grants, claim versions, assessments, mutation effects, DBOS, hardened
fetch). GAL integrates as a **domain-evidence layer over Agora's
existing evidence store**:

- Appraisal = `Assessment` extension (rubric-versioned, scoped,
  superseding) + new `Appraisal`-profile tables only where dimensions
  need relational queries.
- Dependency graph = new additive tables keyed to `SourceVersion` /
  `ClaimVersion` / passage IDs; visibility filtering *before* traversal.
- Statistics = new pure-Python plugin registry (`core/statistics.py`
  style, mirroring `core/experiments.py` purity), executed in DBOS
  steps with immutable manifests and fencing; P1–P3 first (no new
  dependencies), scipy/PyMC only after a lockfile compatibility review.
  **Not** the ADR-0090 experiment executor: that sandbox is
  stdlib-only by design, and agent-supplied code is forbidden here —
  only trusted allowlisted plugins.
- Reporting = extend `core/synthesis.py` validation; reports reference
  exact claim/evidence/appraisal/model-result versions before rendering.
- Executor amendment (INT-EV-01) precedes all code. Suggested ADR
  number: next free after 0092 → **ADR-0093**.

## 5. Recommended order (INT-EV packets, re-sequenced)

1. **INT-EV-01** — Hermes-only executor amendment + ADR-0093 (schema,
   budget-accounting decision, confidence/relation mapping, rollback).
   Operator approval required; no code until approved.
2. **INT-EV-02** — additive schema: appraisal profiles/rubric versions,
   dependency edges, result profiles, model manifests. Migration +
   upgrade tests.
3. **INT-EV-03** — qualitative appraisal engine over `Assessment`
   (S/E proposals, blind views, affiliation-swap invariance tests).
4. **INT-EV-04** — dependency/circularity propagation + stale flags.
5. **INT-EV-05** — P1–P3 statistics registry + DBOS steps + fencing
   (budget-accounting ADR decision from INT-EV-01 gates CPU/memory).
6. **INT-EV-06** — observer/synthesis/API integration + frontend
   inspectors.
7. **INT-EV-07** — validation/release gate (`make check`, `test-fault`,
   `e2e`, synthetic walkthrough, handoffs).

Release C (domain-specific joint historical models, PyMC samplers) is
out of scope for this integration and stays visibly disabled until
domain review approves a specific model and intended use.

## 6. Non-goals confirmed

No new database, queue, frontend, CLI runtime, or instruction file.
No OpenHands worker. No live-model/public-network work in ordinary
tests. No prestige arithmetic, p→BF conversion, or posterior-as-
likelihood reuse — these are spec invariants, not implementation
choices.
