# ADR-0091: Exhaustive evidence gathering at scale

- **Status**: Accepted — pure core + gather driver + DBOS workflow landed 2026-12-24/25 (mechanical frontier, hash dedup, saturation-measured reports, sync operator API capped at 300s/5000 sources, `async_mode` DBOS path uncapped to 24h on a single-concurrency queue, replay-safe by job report).
- **Date**: 2026-12-24
- **Relates**: ADR-0090 (experiments); spec §12 (research tools), §15 (evidence)

## Context

Operator requirement (2026-12-24): "if a debate requires additional
evidence, Agora must be able to exhaustively gather that additional
evidence, and potentially support thousands of sources."

Today gathering is model-driven and structurally capped: `web_search`
returns at most 10 results per call, `library_search` at most 20,
`fetch_url` fetches one URL at a time, and every step is a model
decision inside a budget. A debate needing hundreds or thousands of
sources cannot be served by construction — it stalls, and the model
starts asserting instead of gathering.

## Decision

1. **Mechanical frontier driver.** A gather run is a DBOS workflow,
   not a model loop. Seed queries expand into a frontier; batches of
   URLs are fetched mechanically (hardened transport, existing
   evidence service: normalize → hash → dedup → passages → grant).
   The model judges *batches* (relevance, gap queries), never
   individual sources. `core/evidence_gathering.py` owns the pure
   logic: frontier, batching, dedup, saturation, coverage report.

2. **Dedup by content, not URL.** Reuse the
   `(source, normalized_hash, normalization_version)` identity of
   `SourceVersion`. A URL that yields known content is a duplicate,
   counted and dropped — never refetched, never re-judged.

3. **Saturation stopping rule (pre-registered).** Stop when the
   new-unique-source rate falls below a threshold for k consecutive
   batches, or when `max_sources` / wall-time / budget is hit. The
   run reports `stopped_reason` explicitly — "exhaustive" is a
   measured claim (rate + k), not an assertion. Never stop silently.

4. **Scale bounds are explicit.** `max_sources` (default 5,000),
   `batch_size` (default 50 fetches), per-domain cap (default 200)
   against one site drowning the corpus, and a budget envelope
   charged only for model judgment batches, not fetches.

5. **Coverage is evidence too.** Every gather run emits a coverage
   report (seen / fetched / unique / duplicates / rejected-by-reason
   / saturated). The auditor sees what was *not* gathered and why;
   gaps are challengeable like any other claim.

## Invariants carried over

Hardened transport only (INV-9); at-most-once logical effects;
evidence grants transactional with the fetch; quote verification
unchanged; fail-closed pre-flight for ≥1h gathers.

## Phasing (estimates)

1. ADR + pure core (`core/evidence_gathering.py`) — this commit, ~1 h.
2. Gather workflow + batched fetch driver — ~2 days, GO-gated
   (transport scale + new workflow surface).
3. Batch-judgment prompts + coverage report API — ~1 day.
4. Live pilot (1 claim, 1,000-source target) — ~1 day.

## Consequences

Debates stop stalling on evidence scarcity; the auditor can
challenge coverage, not just citations. Fetch scale is now a
platform property (bounded, deduplicated, saturation-measured),
not a model-ability artifact.
