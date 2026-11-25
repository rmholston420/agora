# ADR-0060: §23 distribution-level search gate (probe the worker's real provider)

## Status

Accepted (2026-11-25). Follow-up to ADR-0057 (v3/v4/v5) and ADR-0058 (Tavily).

## Context

ADR-0057 (v3/v4/v5) established, across three contaminated rounds, that a
**single paper-shaped canary** is structurally blind to the agent paraphrase
*distribution*. The v4 round is the definitive case: the canary passed at
launch ("search OK, 33 results") on a **result-count** basis, while the model's
long topical queries were served query-irrelevant junk (dictionary definitions
of the first word, "Multi — one task" product pages). A launched round
therefore ingested 0 usable sources (243/246 searches returned `refs=null` →
0 claims / 0 citations / 0 supported findings). A single-point canary — even
relevance-aware — cannot represent the query *cloud* the model actually
generates; it tests one shaped query and extrapolates.

A second, independent defect surfaced after ADR-0058 switched the packaged
worker to **Tavily** (`AGORA_SEARCH_PROVIDER=tavily`): the preflight still
`curl`'d **SearXNG** directly. The gate was testing the *wrong provider* — the
surface the run no longer used. A gate that does not probe the same surface the
agents call can only ever be a guess.

## Decision

Replace the single canary with a **distribution-level** gate with two
independent requirements:

1. **Probe the worker's ACTUAL search provider.** The probe
   (`src/agora/eval/search_gate_probe.py`) runs *inside* the worker container
   and builds the provider via `build_search_provider(load_settings())` — the
   exact composition the agents call at runtime (Tavily + operator key +
   hardened fetcher, or SearXNG, or fake). It tests the same surface the run
   uses, so the gate cannot go stale when the provider changes.

2. **Require a MAJORITY of a representative paraphrase set to be topical.**
   The gate runs N agent-style paraphrase queries (the §23
   agent-debate-value topic's real r0/r1 query classes — long topical queries,
   the exact shape that got junk on bing) and passes only when at least a
   strict majority (`floor(N/2) + 1`) return a topical result. A single canary
   passing 1/1 cannot satisfy a 7/10 distribution where 6 are junk.

The scoring/verdict is a **pure, DB-free, transport-free** layer
(`src/agora/eval/search_gate.py`) so the full gate surface is unit-testable
against a fake provider (no network). A query is RELEVANT when its results
contain an academic/primary-source domain (arXiv, Semantic Scholar, OpenReview,
ACL, ACM, DOI, …); JUNK when it has results but none topical AND a known junk
signature is present (the v4 fingerprint: dictionary/thesaurus/product pages);
DEAD on a provider transport failure (counted separately from JUNK — a dead
provider has no topical evidence, but it is not a junk *result*).

Ops seam:
- `ops/benchmarks/section23/preflight_search.sh` — the **full distribution**
  (default 10 queries), the launch gate (non-zero exit aborts the round).
- `ops/benchmarks/section23/monitor_search.sh` — a **cheap 5-query subset**
  (strict majority = 3 topical) re-run every 5 min, the mid-run regression
  detector. The subset bounds Tavily call volume on the 5-min cadence.

## Consequences

- The gate tests the same provider surface the run uses, so it cannot go stale
  on a provider switch (the Tavily/SearXNG defect is eliminated by
  construction).
- A distribution majority is required — the v4 single-canary blind spot is
  closed. The load-bearing unit test asserts the ADR-0057 lesson directly: 1
  canary passing 100% must NOT gate-pass a 6/10 junk majority.
- Relevance is topical (domain-based), not exact-keyword — a topical *domain*
  is a strong on-topic signal and the v4 junk never lives there. Topic-specific
  retargeting is one `--queries` JSON file (no rebuild).
- The preflight consumes N real provider calls at launch (default 10) and the
  monitor consumes a 5-query subset per tick; both are negligible against the
  round's LLM budget.
- A fully-dead provider fails the gate (rc=2) rather than passing — no topical
  evidence is never a green light.

## References

- `src/agora/eval/search_gate.py` — pure scoring + majority verdict.
- `src/agora/eval/search_gate_probe.py` — worker-internal live probe.
- `ops/benchmarks/section23/preflight_search.sh` — launch gate (full distribution).
- `ops/benchmarks/section23/monitor_search.sh` — mid-run detector (cheap subset).
- `tests/unit/test_search_gate.py` — 14 unit tests (offline, fake provider).
- ADR-0057 (v3/v4/v5 contamination + the single-canary blind spot).
- ADR-0058 (Tavily keyed provider — the surface the gate now probes).
