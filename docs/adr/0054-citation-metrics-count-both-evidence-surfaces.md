# ADR-0054 — §23 citation metrics count both evidence surfaces

**Date:** 2026-11-25
**Status:** Accepted

## Context

The §23 collector (`eval/collect.py`) computed `citations_*`, `domains_unique`
and `shared_origin_max_citations` from **`post_citations` only** — the
`publish_post` path. But arms express evidence on two surfaces:

- **Solo runs** cite via `publish_post` → `post_citations`.
- **Multi-member runs** (panel, full) pool work via **claims**, and each claim
  carries verified evidence links: `evidence_links` (claim/version → passage,
  with the same `exact_match` / `normalized_match` / `not_found` verification
  vocabulary, stored in `verification->>'mode'`).

Counting only posts made panel/full read as **0 citations** even when their
claims carried 15+ verified evidence links. Measured on the real runs:

| run | post_citations (old metric) | evidence_links (unseen) |
|---|---|---|
| v1 full | 0 | 15 (10 verified) |
| v2 panel | 0 | 18 (15 verified) |
| v2 full | 0 | 20 (15 verified) |

The v1→v2 "citation delta" in the first v2 analysis was therefore measuring
only the solo arm's post path; ADR-0050's citation discipline was working on
panel/full but invisible to the metric.

## Decision

The collector counts **both surfaces**, with `evidence_links` constrained to
the claim's **current version** on **non-withdrawn** claims (links accumulate
across claim versions — 150 total vs 107 at current version across the DB — so
unconstrained counting over-counts stale/retracted evidence):

```sql
SELECT pc.verification_mode FROM post_citations pc
  JOIN posts p ON p.id = pc.post_id WHERE p.run_id = :r
UNION ALL
SELECT el.verification->>'mode' FROM evidence_links el
  JOIN claims cm ON cm.id = el.claim_id
  WHERE cm.run_id = :r AND cm.withdrawn = false
    AND el.claim_version = cm.current_version
```

`domains_unique` and `shared_origin_max_citations` use the same combined
passage set, so the metrics stay internally consistent (citations and
source-divergence measure the same surface).

## Consequences

- v1/v2 reports **re-collected** (collection is a pure read of the ledger); the
  corrected delta: citations_total solo 0→25, panel 0→19, full 8→20;
  quote_verified_rate full 0.625→0.75.
- Regression test: `test_eval_collect_t81.py` seeds a current-version claim
  with evidence links **plus** a link on a withdrawn claim and a link on a
  stale claim version, asserting both exclusions.
- No schema change; `evidence_links.verification` was already written by the
  controller at claim-evidence time (§13.1 verifier).
- n=1 caveat unchanged: corrected levels, same single-repeat variance limit.
