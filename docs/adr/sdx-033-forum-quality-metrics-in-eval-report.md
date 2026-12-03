# ADR-SDX-033 — forum quality metrics surfaced into the §23.3 eval report

**Status:** PASSED (2026-12-03; 50/50 eval tests green incl. new 4-case integration test, ruff clean, live A9 collection returns real values — see Evidence)
**Code revision:** on `main`, `backend/src/agora/eval/{collect,metrics}.py` + new integration test

## Problem

A §23.3 forum round's eval report was **blank by design**: the §23.2 metrics
(`eval/metrics.py`) measure the *research* surface — citations, quote
verification, synthesis findings, material disagreement, domain diversity,
tokens-per-finding. A `forum_session` run produces **posts / stances /
interaction edges**, not citations or synthesis findings, so every research
metric column read `0` or `n/a` for a forum round (A9: solo/panel/full all
zero). Nine rounds of §23.3 had therefore measured only the
`invalid_output_rate` for the forum arm — no quality signal at all.

The data existed but was never surfaced: the S3 phase already computes
forum-quality dynamics per room in `sdx_dynamics_metrics` (attention_hhi,
author_activity_gini, modularity, cross_cluster_exposure, lineage_homophily,
burst_score, neglected_questions), and the SDX forum structure (posts,
`sdx_stances`, `sdx_interaction_edges`) is in the ledger — but
`eval/collect.py` never read either, so the report had no forum columns.

## Decision

Surface the forum quality signals into the §23.3 report, **reusing existing
authoritative data** (no new queries invented, no schema change):

- **`collect.py`** — after the research reads, a block gated on
  `run.kind == 'forum_session'` reads:
  - forum structure: `count(*)`/`count(distinct author)` of posts,
    `count(*)`/`count(distinct position)`/`count(*) FILTER (position='oppose')`
    of `sdx_stances`, `count(*)` of `sdx_interaction_edges`;
  - the **latest room-scoped** S3 dynamics scalar per `metric_key`
    (scope_kind='room', scope_id=''), taking `{"value": <number>}` and
    skipping composition metrics that carry structure (lineage_composition).
- **`metrics.py`** — `RunSnapshot` gains the forum fields (all `None`
  default); `compute_metrics` derives the three named signals and carries the
  S3 scalars through:
  - `forum_stance_position_diversity` = distinct positions / stances;
  - `forum_disagreement_rate` = oppose / stances;
  - `forum_interaction_density` = interaction edges / posts;
  - `forum_attention_hhi` / `forum_author_activity_gini` / `forum_modularity` /
    `forum_cross_cluster_exposure` / `forum_lineage_homophily` /
    `forum_burst_score` / `forum_neglected_questions` (S3 scalars).
- New keys registered in `RATE_KEYS` / `INT_KEYS` / `FLOAT_KEYS` → they flow
  automatically through `export.run_row` → `METRIC_COLS` → the per-run CSV and
  the per-arm Markdown (mean + spread on repeats, n/a when not observed).

**Degradation contract (matches §23.2):** everything degrades to `None`
("not observed") on zero denominators, and to `None` for a *research* run
(the forum_* counts are `None`, not a misleading `0` — posts exist for
research runs too, so an unconditional count would read as "forum activity").
Nothing is fabricated.

**No wiring change to `run.py`:** the live round path already calls
`collect_run → run_row → write_reports`, so Move 3's rounds pick the new
columns up with zero changes to the driver.

## Scope

- `backend/src/agora/eval/collect.py` — forum structure + S3 dynamics reads (kind-gated).
- `backend/src/agora/eval/metrics.py` — `RunSnapshot` fields, `compute_metrics` derivations, key-set registration.
- `backend/tests/integration/test_forum_quality_metrics_sdx.py` — new (4 cases).

Not touched: schema, the research metrics, `run.py`, the S3 dynamics recompute, or any other collector.

## Evidence

1. **New integration test** `test_forum_quality_metrics_sdx.py` (4 cases, hermetic scratch DB, no live inference):
   - a forum run with 3 posts/2 authors, 4 stances across 3 positions (1 oppose), 1 edge, 2 S3 scalars → snapshot fields exact, `diversity=0.75`, `disagreement=0.25`, `density=1/3`, S3 scalars carried, absent key (lineage_homophily) = `None`;
   - an empty-forum run (posts, no stances/edges) → counts 0, rate-style metrics `None` (0-denominator), `density=0.0` (0 edges / 2 posts, a valid value);
   - a **research_protocol** run → every `forum_*` is `None` (not observed for this kind), never a `0`;
   - the new columns are present in `METRIC_COLS` and the CSV (kind + values round-trip).
2. **No regression:** the full eval module is green — 50/50 (`test_eval_t81`, `test_eval_collect_t81`, `test_forum_metrics_soc11e`, the new file). The existing subset assertions (`assert accounted <= set(m.keys())`) hold with the new keys.
3. **Live proof (real A9 forum runs, packaged DB):** the new collector returns real values where the old report was blank —
   - solo: 32 posts / 0 stances → rates `n/a` (single-voiced by design), attention_hhi 0.531 (most concentrated);
   - panel: 5 stances / 3 positions / 1 oppose → **diversity 0.600, disagreement 0.200, density 0.143**, burst 2.0;
   - full: 128 posts / 9 stances → **diversity 0.333, disagreement 0.111, density 0.023** (interaction density *drops* as the arm scales — a real signal, not blank).
4. **Lint:** `ruff check` + `ruff format` clean on all three changed/new files.

## Residual / note

- The three named signals are **descriptive** (diversity / disagreement /
  interaction density) — they measure the shape of the forum, not
  correctness. They are ledger-derived (a `supported`/`oppose` label is a
  label, §23.2), not ground-truth quality. A later spec step could add an
  auditor-assessed forum-quality analogue (the research arm already has
  `assess_supported_rate`).
- `forum_neglected_questions` / `modularity` / `cross_cluster_exposure` /
  `lineage_homophily` read 0 for the A9 arms (small forums, single cluster) —
  they surface non-trivial values on richer rounds (n=3 repeat, Move 3).
