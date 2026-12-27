# EXP REQ 08 — replication completion plan (queries 8–24)

Status: **plan only, unfired.** The completion fire is GPU queue #12
(`:8090`, serialized, ≥1 h pre-flight). This doc freezes exactly what
that fire runs, so it needs no design decisions at launch time.

## What is missing

The 2026-12-25 fire (`ops/research/exp_req_08/runs/replication-2026-12-25.json`)
covered the **prefix only**: 72 records = 8 queries (global indices
0–7) × 3 draws (0–2) × 3 arms (`independent_panel`, `private_revision`,
`selective_debate`), `gate_pass: true`
(`replication-2026-12-25-report.json`).

The frozen corpus has 25 queries. Indices **8–24 (17 queries)** were
never fired. Until this batch, `replication_fire.py` could not select
them: `main()` sliced `queries[: args.max_queries]` — a prefix only.

## Mechanism added (this batch)

`ops/research/exp_req_08/replication_fire.py` now accepts a query
window instead of a prefix:

- `--query-offset N` (default 0) — start at global query index N.
- `--query-count M` (default: `--max-queries` minus `--query-offset`,
  preserving the old prefix behaviour exactly when offset is 0).
- Out-of-range windows (`offset < 0`, `count < 0`, `offset + count >
  len(queries)`) raise `SystemExit` before any model call.
- Retrieval indexes `qvecs[qi + query_offset]` (global index), and
  `run_replication(..., query_offset=...)` stamps each record with
  `query_index = qi + query_offset`, so completion records sort and
  join with the 2026-12-25 records by global index, not 0..n-1.

Test: `test_run_replication_query_offset_stamps_global_index` — window
`[8, 10)` yields 6 records (2 queries × 3 arms × 1 draw) with
`query_index ∈ {8, 9}`. Full `exp_req_08/` suite: **86 passed**.

## The completion fire (exact command)

Run from `~/dev/agora/ops/research` (sibling imports), after the
pre-flight below, with the tree clean and no other `:8090` fire live:

```bash
cd ~/dev/agora/ops/research
python3 -m exp_req_08.replication_fire --live \
    --draws 3 --draw-offset 0 \
    --query-offset 8 --query-count 17 \
    --probe-result exp_req_08/runs/sv-probe-2026-12-25.json \
    --out exp_req_08/runs/replication-completion-20261227.json
```

Expected output: **153 records** = 17 queries × 3 draws × 3 arms,
`query_index` 8–24, `draw` 0–2, disjoint from the 2026-12-25 set
(0–7). Combined with the prefix fire: 25 queries × 3 draws × 3 arms
= 225 records.

## Pre-flight (read-only, re-verified 2026-12-27)

`python3 -m exp_req_08.replication_preflight --max-queries 25` — 5/5
GREEN: corpus loads (477 passages), gold materializes (10 entries),
query prefix available (25 ≤ 25), retrieval resolves evidence for all
25 queries, probe gate pass (`sv-probe-2026-12-25.json`,
`gate_pass: true`). The probe gate stays fail-closed in
`replication_fire.py`: missing file or `gate_pass != true` degrades
`selective_debate` to panel-only, never debates.

## Scoring on landing

Score the completion file with the same scorer used for the
2026-12-25 report (`ops/research/exp_req_08/test_score_replication.py`
harness / report builder), then pool prefix + completion records by
global `query_index` for the full 25-query verdict. Do not re-fire
queries 0–7: the prefix set is frozen and already scored.

## Out of scope

Leg 2 and the polarity-conflict corpus are separate gates
(≥25 dual-labeled human polarity labels; the frozen corpus has 0
same-paper conflicts — see `polarity_conflict.py`). This completion
fire is the replication arms only.
