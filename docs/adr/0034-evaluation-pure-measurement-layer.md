# ADR-0034 — Evaluation harness: pure measurement layer, DB snapshot boundary

Status: accepted (2026-11-22)
Task: T8.1 (P8 evaluation harness)
Spec: §23 (evaluation), §24 (no live inference in the measurement layer)

## Context

§23 requires a repeatable evaluation harness for the protocol: a set of
operator-curated topics, three §23.1 comparison arms (`solo`,
`panel_no_discussion`, `full` for research; `full` for debate), and a §23.2
metric set (quote rates, finding support, disagreement preservation, invalid
output, tool failure, GPU coverage, unknown usage, auditor-assessed support)
exported as CSV + Markdown.

The harness must be runnable **without live inference** (§24): the metrics
themselves are a pure function over an in-memory snapshot, so they can be
unit-tested with fixtures and audited without touching the model.

## Decision

Split the harness into a **pure core** and a single **DB-bound layer**:

- `topics.py` — operator-curated YAML schema (`Topic`, `load_topics`),
  versioned. No DB, no inference.
- `baselines.py` — the three §23.1 arms as typed `Arm` records
  (`arms_for(mode)`). Pure.
- `metrics.py` — `RunSnapshot` (a frozen dataclass of exactly the quantities
  the metric set reads) + `compute_metrics(snapshot) -> dict[str, float|int]`.
  **Pure**: zero-denominator-safe rates, no I/O. This is the auditable unit.
- `export.py` — `run_row`, `write_csv`, `write_markdown` (§23.3), carrying the
  reproducibility metadata (code revision, topic version, profile + server
  fingerprints, suite version). Pure.
- `collect.py` — the ONLY layer that touches the DB. `collect_run` reads the
  authoritative ledger (runs, model/tool calls, citations, synthesis artifact,
  source diversity, GPU window, assessments) into a `RunSnapshot`.
- `run.py` — CLI orchestrator (`evaluate` = collect + compute + export over
  terminal runs; `benchmark` = launch arms, wait terminal, then evaluate).

### Why a snapshot dataclass is the boundary

`compute_metrics` cannot take a live DB handle or it is untestable without a
model and unauditable without a schema migration. The `RunSnapshot` dataclass
is the **contract** between the DB and the metric math: every metric traces to
a named snapshot field, and every snapshot field traces to a ledger row. A
schema change touches only `collect.py`; a metric change touches only
`metrics.py`.

## Consequences

- The metric set is 46 columns; the pure core is fully unit-tested with
  synthetic snapshots (no DB, no model), and the collector is integration-tested
  against a seeded, self-consistent run in the real ledger.
- `collect.py` is the only place SQL lives; its bugs surface as snapshot
  fidelity gaps, not as silent metric drift. (Writing the integration test
  surfaced three real collector defects: a nonexistent `gpu_started` column —
  the readings-present signal is the `available` flag, §19.2; a `varchar =
  uuid` join on `assessments.target_id`; and asyncpg returning `uuid` objects
  for `room_id` / `profile_version_id` that the snapshot stores as `str`.)
- The harness is **measurement-only**: it never re-invokes the model, so a
  run's recorded outcomes are the source of truth and re-evaluation is
  deterministic over the ledger.