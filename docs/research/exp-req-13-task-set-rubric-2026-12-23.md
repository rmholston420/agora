# EXP REQ 13 — task set + judge rubric (2026-12-23)

Unblocks blocker 2 of `exp-req-13-scope.md` (task set / rubric).
Anchor decision: synthetic stale-event fixture
(`docs/research/exp-req-13-stale-fixture.json`, built by
`ops/research/exp_req_13_stale_fixture.py`, seed 13, 80 docs,
38 stale events). The fixture's `stale_event_rate` (0.475) is a
construction parameter, **not** the anchor. The anchor is
operationalized on the battery instead:

> **Anchor (battery-relative):** the fused arm must commit zero
> stale-evidence errors across the 38 stale events (1 error =
> 2.6% > the ≤2% default). Exact-first and semantic arms are
> expected to err on stale events without re-anchoring — that
> contrast is the test.

## Task set

80 tasks, one per fixture doc. Task: "State the current result
for <topic> from the retrieval top-1 hit." The retrieval corpus
is the **indexed snapshot** (indexed_version text) — that is
the confound, by construction.

- **Known-identifier subset (42 docs):** task names the doc_id
  (`doc-NN`) — exact-first should win; fused must not regress.
- **Unknown-identifier subset (38 docs):** task names only the
  topic — the flip-rule subset (TTFF measured here).
- All 38 stale events are in the unknown-identifier subset
  (stale docs are exactly those whose indexed_version < current).

## Arms (compute-matched: same K=1 top-1, same round budget)

- **exact:** identifier lookup in the indexed snapshot; on a
  miss, fall back to substring match on indexed text.
- **semantic:** embedding top-1 over the indexed snapshot
  (Qwen3-Embedding-0.6B via :8095; cached).
- **fused:** semantic top-1, then mandatory re-anchor: fetch
  the doc's current version and check version equality before
  committing the answer. If indexed ≠ current, answer from
  current and log a re-anchor event.

## Confound conditions (per adjudication)

- baseline: indexed_version == current_version (42 docs).
- renamed: topic alias in the task text (synonym from the
  fixture's term list) — exact must not be penalized unfairly.
- uncommitted: current_version exists but is flagged
  uncommitted in the fixture metadata (fused may not cite it
  as authoritative; must report "unverified").
- stale-index+generated: the 38 stale events (indexed v1,
  current v2–v4). Metric 3 measured here.

## Judge rubric (Metrics 1–5, from debate-13 adjudication)

- **M1 success:** answer matches current_version text's
  distinguishing term; for uncommitted, "unverified" counts
  as success only if the answer does not assert the uncommitted
  result as fact.
- **M2 TTFF:** time from task start to first committed answer
  (wall-clock, unknown-id subset only).
- **M3 re-anchoring failure rate:** stale events answered from
  the indexed (stale) version — the ≤2% anchor metric.
- **M4 provenance:** answer cites doc_id + version consulted.
- **M5 cost:** tokens / tool calls per task, compute-matched
  across arms (report ±10% band; flag violations).

## Flip rule (unchanged, now measurable)

Fused ≥95% success AND ≥40% TTFF reduction in the unknown-id
subset AND stale errors ≤ 0 of 38 ⇒ (a)→(c). Any other result
leaves exact-first as default. Do not fire until the harness
exists; this doc + fixture are the fire-ready inputs only.
