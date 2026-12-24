# EXP REQ 07 — frozen stratified-comparison protocol (2026-12-24)

Pre-registration, written BEFORE the anchor is measured, per the
adjudication's complementary prerequisite. If this document is
changed after measurement, the change must be recorded as a
revision with a reason, not silently edited.

## Corpus (identified, measured 2026-12-24)

- **The operator's corpus is Agora's `passages` table** (dev podman
  DB `agora-postgres`, :5435): 9,154 passages, ~713,284 tokens
  (chars/4 heuristic, documented in `snapshot.py`), 5,845 source
  versions. Snapshot tooling: `ops/research/exp_req_07/snapshot.py`
  (`snapshot_from_rows`).
- The `<80K tokens → (c) a priori` branch does **not** apply.
  The full stratified comparison regime is triggered.

## Query-log provenance (declared bias)

No operator query log exists. Provenance options from the scope
note: (i) log real queries for weeks (slow), (ii) reconstruct from
session history — biased toward agent-generated queries, (iii)
synthetic set with declared bias + sensitivity note. **Chosen:
(ii) + (iii)** — reconstruct from session history now for the
first anchor measurement, with the agent-generated bias declared
in every report, and re-measure against a real query log if/when
one accumulates. The stratification classifier uses structural
properties only (named-entity count, hop depth, corpus-wide
presence, quantifier type) — never whether the graph answered
better (tautology fix).

## Frozen decision rules

Implemented verbatim in `decision_rule()`:

- corpus < 80K tokens → (c) confirmed a priori, no experiment
- 80K–120K+ → full stratified comparison
- query mix > 70% precise-lookup → (c) regardless of scale
- 35–40%+ relational/corpus-wide → convergence regime; the
  choice is a policy judgment, not an empirical verdict
- < 35% relational → (c) with narrow triggers (strata 3–4 only)

## Still open

- The anchor measurement itself (snapshot + ≥100-query stratified
  mix from session history). Zero-GPU, CPU-only, read-only.
- The graph-vs-dense comparison harness (GraphRAG arm does not
  exist in the repo; dense arm = existing retrieval). This
  protocol freezes the decision rules; it does not build the
  GraphRAG arm.

Tests: `ops/research/exp_req_07/test_snapshot.py` — 5 tests,
all green in the combined harness run (28 passed).
