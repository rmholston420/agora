# ADR 0017: Evidence pipeline split — pure extraction vs. transactional persistence

**Date:** 2026-11-21
**Status:** Accepted
**Deciders:** hermes (no invariant/permission change; §12.4 implementation)

## Context
T5.2 (spec §12.4: trafilatura comments-excluded/tables-included/precision,
versioned NFKC normalization, hash of the FINAL normalized text, 800–1,200
char segments with `normalized_text[start:end] == passage.text` offset
identity, version reuse only on (source, hash, normalization-version)
match, transactional visibility grants; acceptance: corpus snapshots,
offset identity, empty/duplicate/oversize outcomes) sits between T5.1's
typed `FetchResult` and T5.4's library/cache reads. Two risks shape the
split: (1) the normalization version and segmentation contract are the
durable evidence identity — they must be deterministic and testable without
a database; (2) the version + passages + grant must stand or fall in ONE
transaction or visibility leaks (T-ROOM-1 class).

## Decision
1. **Pure layer `tools/extract.py` (no I/O).** `extract_document`
   (trafilatura: `include_comments=False, include_tables=True,
   favor_precision=True`; returns `None` = the typed `empty` input),
   `normalize_text` (v1: NFKC → CRLF/CR→LF → Zs→space → drop Cc≠LF and all
   Cf → collapse spaces → trim line edges → collapse 3+ newlines → trim;
   idempotent; the version number is part of the source-version unique key),
   `hash_normalized` (SHA-256 of the FINAL normalized text), `segment`
   (paragraph-first, sentence/hard-split for over-long lines, then a
   merge pass that absorbs any sub-800 passage into a fitting neighbor —
   left preferred — so every passage except the honest tail is ≥800 and
   ≤1,200 chars).
2. **Service `services/evidence.py::record_fetch_result`.** Maps non-OK
   `FetchResult.outcome` to §12.4 typed visible outcomes with NO version
   row: `PAYLOAD_TOO_LARGE`→`oversize`, `UNSUPPORTED_CONTENT_TYPE`→
   `unsupported`, `DENIED/TIMEOUT/HTTP_ERROR/TLS_ERROR/TRANSFER_ERROR`→
   `fetch_failed` (transport code preserved). On OK: extract → normalize →
   hash → upsert `Source` (unique `canonical_url`) → dedup on
   `(source_id, normalized_hash, normalization_version)` (the existing
   `uq_source_version` constraint is the same triple — reuse returns the
   existing version id, creates no row) → insert `SourceVersion` (snapshot:
   `extracted_text` = normalized corpus, `original_length`/
   `normalized_length`, `raw_body_hash` over the raw bytes) → insert
   `Passage` rows with `char_start`/`char_end` offsets into the normalized
   text → server-side `tsv = to_tsvector('english', text)` (a client-side
   cast would use the simple config) → `make_grant` in the same session.
3. **The service never commits.** It participates in the caller's
   transaction (the mutation service / activation worker owns the commit),
   which is what makes the grant transactional: rollback drops the
   version, passages, AND grant together.
4. **`tsv` is a server-side UPDATE after flush**, matching the T-visibility
   seed pattern; the ORM row carries a `""` placeholder (TSVECTOR insert
   via the simple cast is what the spec's search quality forbids).

## Requirement amendments
| Original requirement | Replacement | Rationale |
|---|---|---|
| — (no amendment) | — | §12.4 implemented as written. |

## Migration implications
None (no schema change: `sources`/`source_versions`/`passages`/
`source_access_grants` already exist from T1.1; new runtime dependency
`trafilatura>=2.3.1`).

## Acceptance tests
- `tests/unit/test_evidence_extract.py` (17): trafilatura flags (comment
  excluded, table cells included, empty→None, title), NFKC folding,
  zero-width/control drop, deterministic whitespace + idempotence,
  unknown-version rejection, hash-of-final-normalized, and the
  segmentation contract (single-passage exact, window bounds, all-but-tail
  ≥800, over-long-line split lossless, empty input, param validation,
  offsets index the NORMALIZED text).
- `tests/integration/test_evidence_t52.py` (5, live Postgres): corpus
  snapshot (stored text == normalized fetch, lengths, raw hash, marker) +
  offset identity row-by-row (`extracted_text[s:e] == text`, ordered,
  non-overlapping) + english tsvector searchable; duplicate (same triple →
  one version row, grant re-granted); empty (no version row);
  oversize/unsupported/denied/timeout/http_error typed with no rows;
  transactional grant (rollback drops all, commit persists).

## Operator approval
Not required (no invariant or permission change; §12.4 as written).
