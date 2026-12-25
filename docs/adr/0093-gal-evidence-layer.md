# ADR-0093: GAL evidence governance as a layer on Agora's evidence store (executor correction + INT-EV-01)

- **Status**: Accepted 2026-12-25 (operator approved; §1 amendment applied to
  `AGENTS.md` and `docs/spec/AGORA_SPEC.md`). INT-EV-02 through INT-EV-07
  landed 2026-12-25 (`16d23b9` → `42e3cd4`); full backend validation green
  (3384 passed) — see `docs/handoffs/int-ev-07-validation.md`. P5/PyMC
  remains optional/blocked pending lockfile review (spec: disabled until a
  specific model is implemented and approved). Lockfile review completed
  2026-12-25 (`1d909b6` follow-up): `uv add scipy>=1.14 pymc>=5.20
  arviz>=0.19` resolves cleanly against the current lock — +23 packages,
  0 existing versions changed, numpy already 2.5.5 (no bump). Dependency
  addition reverted; adoption still gated on a reviewed P5 model.
  Launched-DBOS E2E for the `agora-statistics` queue now verified
  (`test_statistics_dbos_e2e.py`): real dispatch, persisted result,
  replay-safe re-enqueue.
- **Date**: 2026-12-25
- **Relates**: ADR-0090 (experiments), ADR-0091 (gathering), ADR-0092
  (watch); spec §§3.8, 6.3, 6.5, 11, 13; GAL Evidence Implementation
  Spec v1.2.0 (`docs/incoming/`); INT-EV-00 audit
  (`docs/research/gal-evidence-int-ev-00-audit.md`).

## Context

The user directed on 2026-12-25 that **Hermes Agent implements; OpenHands
does not** (GAL spec v1.2.0 §B, "Executor correction — authoritative").
Live files contradict this: `AGENTS.md:7` and `docs/spec/AGORA_SPEC.md`
(lines 7, 241, 258, 273, 393) still assign implementation to OpenHands.
Per the spec's authority order, that correction is recorded through this
approved amendment, not by silently editing the contract.

The GAL specification proposes qualitative appraisal (S1–S5/SU,
E1–E4/EU), dependency/circularity governance, and registered
statistical plugins (P1–P4) for genetics/archaeology/linguistics
evidence. INT-EV-00 verified against `a9c0f60` that ~60% of the
substrate already exists (immutable `SourceVersion`, `Passage`
locators, `SourceAccessGrant`, immutable `ClaimVersion`, `EvidenceLink`,
`Assessment`, transactional `MutationService`, DBOS queues, hardened
fetch). A standalone `gal-evidence` application would duplicate it.

## Decision

### 1. Executor correction (amendment text — apply on approval)

**`AGENTS.md`, Roles section**, replace:

> - Hermes supervises, plans, reviews, verifies, and maintains docs/STATUS.md.
> - OpenHands implements exactly one task packet per branch.

with:

> - Hermes plans, implements, reviews, verifies, and maintains docs/STATUS.md.
> - One task packet per branch; Hermes implements the packet, then runs
>   the verification pass (a separate Hermes pass is verification, not
>   independent human review — record that limitation in handoffs).

**`docs/spec/AGORA_SPEC.md`**: line 7 executors line → "Hermes Agent —
planner, implementer, verifier; OpenHands is not a build or runtime
dependency." Delete/retire §3.8 (OpenHands sandbox) and the OpenHands
role/skill-discovery paragraphs (lines ~241, 258, 273, 393), replaced
by a one-line note pointing at this ADR. The `.agents/skills/agora-verify`
and `agora-handoff` skills are retained unchanged (executor-agnostic).
No competing instruction file is created.

### 2. Architecture: GAL as a layer, no new infrastructure

- No new database, queue, frontend, CLI runtime, or MCP embedding.
  Appraisal, dependency, and statistics work extends `backend/src/agora/`
  and `frontend/src/` over the existing application DB (additive
  migrations only; never edit applied migrations).
- All research effects (appraisal proposal/review publication, evidence
  link, statistical-result publication) go through `MutationService`
  with stable effect keys, bound to room/run/actor/activation/control
  epoch/phase generation and target claim version. At-most-once
  committed effects; model/run attempts may retry.
- Workflow bodies stay deterministic; DBOS steps own DB reads, time,
  randomness, and numerical execution, with immutable input/output
  manifests (mirroring `gather_workflow.py`: plain core +
  `@DBOS.workflow()` delegate).
- Local-only inference; no remote fallback. Source text is inert data.

### 3. Schema decisions (INT-EV-02)

- **Appraisal extends `Assessment`** (target_type/version/reviewer/
  verdict/rationale/`superseded_by` already present). Additive: rubric
  version, dimension profile (JSONB, schema-validated), scope claim
  IDs, critical flags, blind-review and adjudication history. Source
  appraisals and evidence appraisals use distinct target types — they
  never share a target.
- **Claim confidence stays on `ClaimVersion`** (`low`/`medium`/`high`,
  spec §6.3) — **not** migrated. GAL's finer ladder
  (`high/moderate/low/very_low/unresolved/unassessed`) lives on the
  appraisal profile, scoped to a claim version + evidence snapshot.
  This keeps INV-19 and existing synthesis untouched.
- **`EvidenceRelation` gains additive values** in the INT-EV-02
  migration (`ALTER TYPE … ADD VALUE`): `contradicts`, `nondiagnostic`,
  `mixed`, `unclear`. `challenges` is retained as a legacy value
  (display-mapped to `contradicts`); existing rows are not rewritten.
- **New tables (additive only):** `dependency_edges` (typed directed
  edges keyed to `source_versions`/`claim_versions`/passages, with
  basis locator, verification, assessor), `model_definitions` /
  `model_runs` (immutable manifests, approval status, resource limits,
  diagnostics), `rubric_versions`. All use `core.ids.new_id()`
  (UUIDv7) and room-scoped visibility.
- **Dependency detection:** current content-hash dedup
  (`CoverageLedger`) is *not* derivative detection. INT-EV-04 adds
  typed-edge suggestion + explicit confirmation; unknown dependency is
  never treated as independence.

### 4. Budget / resource accounting decision

`ResourceBudgetScope.ceilings/spent/reserved` are JSONB and
`ReservationAllocation.resource` is free-form `String(32)` — **no
schema migration is needed**. Statistics runs reserve new resource keys
`cpu_seconds` and `memory_mb` alongside existing token/wall accounting;
wall time uses the existing pause-aware `active_wall`. Enforcement
lives in the statistics DBOS step (budget failure = terminal, explicit
state). If isolation proves to need more than accounting, INT-EV-05
stops for a further ADR.

### 5. Statistics registry

Trusted, allowlisted, pure-Python plugins only (no model-supplied code,
no module-path requests — the ADR-0090 executor's stdlib sandbox is
**not** reused for this). P1 finite-discrete-exact, P2 beta-binomial
detection, P3 temporal-order, P4 grouped sensitivity. SciPy/PyMC/ArviZ
(P5 sampler) are **blocked** pending a lockfile compatibility review
(numpy ≥2.0 is present; scipy/PyMC/ArviZ are absent). No p→BF
conversion, no posterior-as-likelihood reuse, no prestige arithmetic;
`not_quantifiable`/`unresolved`/`model_inadequate` are first-class
outcomes. Rubric, hypothesis, model, and prior versions are frozen in
run context.

### 6. Visibility, disable/rollback

- Appraisal and dependency metadata respect independent-investigation
  isolation: visibility filtering happens *before* graph traversal,
  ranking, and pagination; shared-source storage grants nothing.
- Feature flags default **off** (`AGORA_FEATURE_EVIDENCE_APPRAISAL`,
  `AGORA_FEATURE_STATISTICS`, following the existing
  `AGORA_FEATURE_SOCIAL_DYNAMICS` pattern), so INT-EV-02/03 can land
  without behavior change. Rollback = flag off + additive tables only;
  no destructive migration, no data rewrite.

### 7. Tests required (INT-EV-02…07, from GAL spec §F)

Publish-after-pause/epoch-change rejection (zero research effect);
DBOS-replay single committed event; mid-computation phase change blocks
stale publication; no-grant shared source invisible via appraisal/
lineage/manifest/synthesis; independent-investigator no-side-channel;
frozen rubric retained by running room; ordinary tests deny public
network/live models; arbitrary-computation requests denied; social
standing never changes empirical support; mutation atomicity/effect
receipts preserved; source-notice flags stale reports without rewriting
history; existing source/claim APIs backward compatible.

## Consequences

- INT-EV-01 is complete only when §1's edits are applied and this ADR
  is marked Accepted. Until then, no INT-EV-02+ code.
- INT-EV-02's migration adds enum values + three tables; INT-EV-03
  builds the appraisal engine on `Assessment`; INT-EV-05 is gated on
  §4's accounting decision (already made: JSONB keys, no migration).
- Release C (domain joint historical models) remains out of scope and
  visibly disabled.

## INT-EV-08 (2026-12-25) — first reviewed P5 model

`p5-hierarchical-beta-binomial` (PyMC NUTS, non-centered logit-normal
random effects; priors μ ~ N(0, 2.5), τ ~ HalfNormal(1); 4 chains,
1000/1000, target_accept 0.95, manifest seed) ships `unapproved`
with diagnostics gates (R-hat ≤ 1.01, bulk/tail ESS ≥ 400, zero
divergences → else `diagnostic_failure`) and prior/posterior
predictive summaries. The deferred PyMC/scipy/ArviZ lockfile addition
was adopted with it (PyMC 6.5.1 / scipy 1.18.1 / arviz 1.4.0).
Verified: 6 P5 tests + 17-test regression green, ruff/mypy clean;
record `docs/handoffs/int-ev-08-p5-hierarchical-beta-binomial.md`.
