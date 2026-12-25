# ADR-0092: Weekly evidence watch on existing debates

- **Status**: Accepted — core + worker pass + operator API landed 2026-12-24.
- **Date**: 2026-12-24
- **Relates**: ADR-0091 (gather driver), ADR-0090 (experiments); spec §12 (research tools), §15 (evidence)

## Context

Debates close on the evidence available at the time. New papers are
published continuously, so a verdict can go stale without anyone
noticing. The ADR-0091 gather driver can exhaustively collect evidence
for a claim on demand, but nothing re-runs it periodically, and a
re-run would re-ingest everything it already found.

## Decision

1. **Watchlist, not magic.** An operator registers a room for watching
   with explicit seed queries (auditable; no fuzzy auto-derivation from
   frame text). Default interval: 7 days, per watch.
2. **Newness is measured, not dated.** Search providers here expose no
   reliable publication-date filter, so "new" = content whose hash has
   never been seen in that room. The gather driver accepts a
   `seen_hashes` set (all `source_versions.normalized_hash` for the
   room); pre-seeded hashes count as duplicates and are not re-ingested.
    The gather driver dedups on the same normalized hash (extracted text
   for text classes, raw-body SHA-256 only for binary/document classes),
   so a `seen_hashes` entry can actually match.
  - **Revisions are new versions, not overwrites.** If a source's content
    changes, its normalized hash changes, the scan ingests it as a new
    `SourceVersion`, and the prior version is retained (the evidence store
    is append-only). A revision counts in the alert's `new_unique`.
  - **Cadence is per-watch and field-dependent.** `interval_days` is set
    per watch (1–90, default 7) because fields move at very different
    rates: fast-moving fields (e.g. agentic AI) scan daily, genetics
    weekly, and slow fields (e.g. Zhangzhung studies) monthly or
    quarterly. There is no global scan interval.
   A scan's `new_unique` is the honest claim; nothing infers novelty
   from absence of a date.
3. **Worker periodic pass.** The existing worker tick runs a watch
   pass after the scheduler pass: one due watch per tick (oldest
   `last_scan_at` first), using production adapters. Zero watches =
   zero work. `AGORA_EVIDENCE_WATCH_ENABLED` (default true) can disable
   the pass.
4. **Alerts, not auto-reopening.** Each scan persists an
   `evidence_watch_alert` (job id, new_unique, total unique,
   stopped_reason, acknowledged flag). The watch never reopens a
   room, revises a claim, or touches a verdict — the operator decides
   whether new evidence warrants a follow-up run. `POST
   /api/evidence-watch/{id}/scan` runs a scan on demand.

## Consequences

- A watch is only as good as its seed queries; stale query sets are
  the operator's responsibility, surfaced by `new_unique == 0`
  scans over several intervals.
- The driver gains one optional parameter (`seen_hashes`); existing
  callers are unaffected.
