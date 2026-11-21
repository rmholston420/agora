# ADR-0019: Library tools — access-filtered FTS + bounded reads

Date: 2026-11-21
Status: accepted
Task: T5.4 (spec §12.1, §12.5)

## Context

§12.1 requires `library_search` (bounded query, limit 1–20) and
`read_passages` (1–10 passage IDs) as agent tools. §12.5 pins the
semantics: `websearch_to_tsquery` + `ts_rank_cd`, deterministic tie-breaks,
and the visibility filter applied **before** ranking; every direct passage
read rechecks access; cache keys carry the isolation generation so cache
reuse cannot cross boundaries.

T1.5 already shipped `visibility.library_search` (basic `plainto_tsquery`,
no ranking) and the grant machinery. T5.4 replaces the ranked half with a
dedicated service (`services/library.py`) that is the ACCESS-FILTERED
component; authorization composition arrives in T5.5.

## Decision

1. **Visibility set per phase, computed before the query (§6.6/§12.5).**
   - INDEPENDENT agents: the independent set (own discoveries + explicitly
     shared operator evidence). An own discovery has NO grant row yet
     (grants appear at publication), so the set is the independent set
     itself — NOT grant∩independent (the intersection would be empty and
     hide the agent's own work).
   - Agents in publication phases: the applicable-grant set.
   - Operators: the room's evidence pool (sources fetched by this room's
     activations or granted into this room). Never the global physical set
     (§6.6: "global logical access is not").
2. **Ranking** = `ts_rank_cd(passage.tsv, websearch_to_tsquery('english', q))`
   DESC with a deterministic tie-break (passage ID), so identical scores
   never produce order-dependent output.
3. **`read_passages`** validates the 1–10 bound on the RAW input (before
   de-dup — a caller cannot probe with 11 IDs), then rechecks EVERY id via
   `visibility.assert_passage_readable`. Any unknown/denied id raises the
   unified `not_found` for the whole call (§8.4: no per-ID existence leak).
   Results return in first-occurrence order with full passage metadata.
4. **Cache key** (`library_cache_key`) = sha256 over
   role|agent|run|phase|activation|normalized-query|clamped-limit. One
   dimension change flips the key; a grant change in a new phase misses
   every old entry by construction.
5. **`visibility` refactor**: extracted `independent_version_ids_subquery`
   (shared set builder) and added `assert_passage_readable` (per-read
   recheck). `independent_passages` now consumes the shared subquery —
   identical semantics, T-CTX-2 suite unchanged (5/5).

## Consequences

- `services/library.py` is pure read-side access filtering; it composes
  with T5.5's authorization (budget/deadline/tool policy) at the tool
  layer.
- INDEPENDENT visibility is grant-independent for own discoveries —
  consistent with `independent_passages` (T1.5) and the spec.
- Operator search is room-scoped; the shared dev database (1,500+ rooms)
  can no longer pollute operator results.
