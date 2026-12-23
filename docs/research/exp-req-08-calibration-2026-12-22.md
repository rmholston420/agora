# EXP REQ 08 — Calibration prerequisite: measured results (2026-12-22)

Status: **prerequisite run; trigger parameters NOT grounded — re-calibration
required on a deduplicated real-domain evidence set.**

Script: `ops/research/exp_req_08_calibration.py` (read-only against the
dev DB `:5435 agora`; embeddings written beforehand by the sanctioned
`embed_backfill_cli run` with `AGORA_EMBED_BASE_URL=http://127.0.0.1:8095/v1`,
`AGORA_EMBED_MODEL=qwen3-embedding-0.6b` — 8,960 embedded, 0 failed;
embed throughput 57.6 passages/s). The dev env ships
`AGORA_EMBED_BASE_URL` empty (ADR-0036 disabled-by-default) — only 2
passages were embedded before this run.

## Corpus ground truth

- 8,962 passages / 8,198 sources / 1,303 distinct domains.
- URL dedup is clean (8,198 distinct `canonical_url` = 8,198 sources).
- Domain concentration is degenerate: `discovery.example` 3,704,
  `example.org` 2,945, `ex.org` 122 — ~80% of passages are synthetic
  test fixtures. Real domains are ~430 sources (arxiv.org 3, …).

## Leg 1 — pairwise embedding-similarity distribution (200/sample)

- `discovery.example`: **all 19,900 pairs similarity = 1.000** — every
  passage is duplicate text. Any threshold fires immediately.
- `example.org`: bimodal — 28.8% of pairs at 1.000 (duplicate clusters),
  median 0.451.
- Real domains: median 0.553, **35.9% of pairs > 0.92**, 17.7% > 0.95.
- Cross fixture-vs-real: p90 0.413, 0% > 0.92.

## Leg 3 — novelty-exhaustion pilot (25 queries, K=10, 4 rounds)

Query set: reconstruction of the 06 gate's historical library_search
mix (Du-2023 hunt + debate + surface-code strata; the 06 doc reports
37 unique historical queries — this pilot used 25 representative
forms, not the verbatim log, which is not retained).

- **24/25 queries cross max-sim-to-seen > 0.92 at round 2; 1 at round 3.**
  Zero queries reach round 4 without crossing.
- Final-round max-sim-to-seen: mean **1.000** (min 0.994).

## Verdict

The novelty threshold **0.92** measures duplicate-cluster membership,
not exhaustion. On the raw corpus the bounded-controller arms would
stop at round 2 on every query regardless of information gain. The
`effective source < 2` trigger has the same defect: with 3 fixture
domains holding ~80% of passages, "effective sources" is a fixture
artifact, not an evidence property.

Required before any 08 build:

1. Frozen evidence set = **real-domain passages only**, deduplicated
   (pairwise similarity > 0.95 collapsed to one representative).
2. Re-run legs 1 and 3 on that set; re-ground novelty threshold,
   effective-source definition, and N=3 from the new distributions.
3. Only then freeze trigger parameters in the experiment spec.

This confirms the `exp-req-08-audit.md` verdict (ETA ~3–4 days,
calibration first) — the calibration is now done for the raw corpus,
and its result invalidates the parameters as written.
