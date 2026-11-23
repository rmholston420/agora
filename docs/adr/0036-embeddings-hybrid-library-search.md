# ADR-0036: Embeddings + hybrid library search (P9.1)

**Status:** ACCEPTED (operator pre-approval for P9, 2026-11-22)
**Date:** 2026-11-22
**Extends spec §12.1/§12.5 (library tools), §2.1 (pgvector MAY be installed;
embeddings disabled until an approved extension), §10.3 (visibility before
ranking), §10.6 (local endpoint policy), §6.5 (passage store). Lifts the
§25 "embeddings/hybrid search" deferred-extension boundary — approved P9
tasks may extend these boundaries (§1.4 non-goals).**

## Context

§12.5 ships keyword-only search: `websearch_to_tsquery('english', q)` +
`ts_rank_cd` over the `passages.tsv` GIN index. Keyword FTS is exact-match
in spirit — a query for "memory leak" never matches a passage that only
says "heap exhaustion". §2.1 anticipates this: `pgvector` is installed at
bootstrap (verified live: extension `vector 0.8.7` present in the dev
database) but "embeddings and vector ranking remain disabled until an
approved extension".

Probing the local endpoint (2026-11-22): `:8090` (`qwen3.8-27b-code`,
llama.cpp) reports `capabilities: ["completion"]` only and answers
`POST /v1/embeddings` with **501 Not Implemented**. §10.6 forbids cloud
inference fallback "including … future embeddings". Consequence: the
embedding model MUST be a **separate, explicitly configured, local-only
endpoint** — the decision model and the embedding model are distinct
endpoints, both local, both operator-supplied.

## Decision

### 1. Embedder seam (`src/agora/llm/embedder.py`)

A pure `Embedder` protocol + `OpenAICompatEmbedder`, mirroring
`OpenAICompatGateway`'s transport contract:

- Settings: `AGORA_EMBED_BASE_URL` (default `""` = **disabled**),
  `AGORA_EMBED_MODEL` (operator-supplied live ID, required when enabled —
  same discipline as §10.6's `AGORA_MODEL_ID` requirement),
  `AGORA_EMBED_API_KEY` (default `"EMPTY"`), `AGORA_EMBED_DIM` (default
  0 = take the dimension from the first live response and validate every
  subsequent vector against it).
- Transport: httpx, `http`/`https` only, loopback/private destinations
  allowed (it is a local endpoint, exactly like `AGORA_MODEL_BASE_URL`),
  **redirects disabled, proxy inheritance disabled**, same 30 s deadline
  class as the gateway. No cloud destination can be reached silently
  because the URL is operator-pinned and startup validation rejects
  non-loopback hosts in packaged/prod mode (reusing the T8.2
  trust-domain check, ADR-0035).
- Failure contract: the embedder **never raises** on a failed call — it
  returns `EmbedderResult(outcome=ok|http_error|timeout, vectors=...,
  dim=...)`. The search layer treats any non-`ok` outcome as
  *embedding-disabled for this call* and degrades to FTS-only (see §4).
  Embedding is a ranking enhancement, not a dependency: a dead embedding
  endpoint must never break `library_search`.
- **Disabled by default.** `AGORA_EMBED_BASE_URL=""` (the default) means
  no embedder is constructed at all — identical posture to the LLM
  gateway's `AGORA_LIVE_DISPATCH=False`: nothing is sent anywhere until
  the operator configures + authorizes.

### 2. Schema (alembic `p91emb`, revises `k1f5a6b7c8d9`)

- `CREATE EXTENSION IF NOT EXISTS vector;` (idempotent; already present).
- `passages.embedding vector(<DIM>)` — nullable, added via raw SQL with
  the configured dimension (dimension is operator config, not schema
  policy; the column is added without a default so unembedded rows stay
  NULL and are invisible to vector ranking).
- HNSW index `ix_passages_embedding` on `passages.embedding`
  (`vector_cosine_ops`, `m=16`, `ef_construction=64`) — HNSW (not IVFFlat)
  for the small-to-medium corpus with continuous inserts.
- Backfill: a **re-embed pass** `services/embed_backfill.py` (worker-
  dispatchable, operator-triggerable via the existing capability-job
  pattern or a plain CLI verb) walks `passages` with NULL embedding in
  stable `(source_version_id, ordinal)` order, batches ≤ 64, and writes
  vectors. Rows that fail re-embed stay NULL (FTS still covers them).
  The backfill is idempotent and re-runnable; it is NOT run at migration
  time (migrations must not call the model endpoint).

### 3. Search path (`services/library.py`)

`library_search` gains a `mode` parameter with three values:

| mode | behavior |
|---|---|
| `fts` (default) | Today's behavior, unchanged. No embed call, no vector column read. |
| `hybrid` | FTS leg + vector leg, fused with **Reciprocal Rank Fusion** (`score = Σ 1/(k + rank)`, `k = 60`) over the **same** visibility-filtered candidate set; deterministic tie-break on passage ID. Requires an embedder; if the embed call fails or fewer than 1 vector exists in the visible set, silently falls back to `fts` and tags the result `mode: "fts_fallback"`. |
| `vector` | Vector leg only (cosine distance over visible passages), same tie-break. Same fallback rule as `hybrid`. |

**Visibility stays first (§10.3):** both legs apply
`_principal_visible_version_ids(principal)` as a `WHERE` filter *before*
any ranking — the vector leg cannot rank what the FTS leg cannot see, and
the fusion cannot resurrect a hidden passage. The INDEPENDENT principal's
independent-set subquery is used verbatim for the vector leg.

**Cache key:** `library_cache_key` gains a mode component + embedder
fingerprint (base URL host + model ID + dim), so `fts` and `hybrid`
results never share an entry, and an embedder config change invalidates
every vector-mode cache entry. Isolation dimensions unchanged.

**Tool surface (§12.1):** no new tool and no new tool argument. The
*effective* mode is chosen by operator configuration
(`AGORA_LIBRARY_SEARCH_MODE`, default `fts`) at `ToolDeps` construction —
agents always call `library_search` with the same arguments. This keeps
the frozen action schema (§12.1 discriminated types, at-most-one-tool
semantics) untouched and means a disabled embedder can never leave an
agent holding a mode it cannot get results from.

### 4. Degradation contract

- Embedder disabled → `library_search` behaves exactly as today (mode
  `fts`), zero behavioral change to any existing test.
- Embedder configured but the endpoint is down/misbehaving → per-call
  FTS fallback, result tagged `mode: "fts_fallback"`. Logged at
  warning; never an error to the agent (research must continue on
  keyword evidence).
- Partial backfill (some rows NULL) → vector leg simply cannot return
  the unembedded rows; FTS leg covers them in `hybrid` mode.

## Threat model

| Threat | Mitigation |
|---|---|
| Embedding endpoint egresses to a cloud host (exfiltrating query terms / passage text) | URL operator-pinned; packaged/prod startup rejects non-loopback embed hosts (ADR-0035 trust-domain check extended to the embed URL); redirects + proxy inheritance disabled. |
| Embedding endpoint is untrusted and returns malformed/hostile vectors | `AGORA_EMBED_DIM` validated on every response (dim mismatch → call treated as failed → FTS fallback); vectors are only ever *consumed* by Postgres cosine distance — never deserialized as code, never echoed to other agents. |
| Vector ranking leaks invisible passages | Visibility WHERE-clause applied to the vector leg before ranking (§10.3); the INDEPENDENT principal's subquery is the same object the FTS leg uses — one code path, no drift. |
| Embedding model sees cross-room content | Embedding input is per-passage normalized text; passages belong to a room's evidence pool; the backfill embeds in stable order but sends only passage text (no grants, no peer metadata, no run context) — the embedding endpoint never receives isolation metadata. |
| A query embed call changes agent-visible behavior non-deterministically | Deterministic RRF over ranked integer positions; tie-break on passage ID; cache key carries embedder fingerprint so config changes are visible cache misses, not silent re-ranks. |
| DoS via huge query → huge embed payload | Query is already bounded to 200 chars (`MAX_LIBRARY_QUERY_CHARS`); the embed call embeds the *query string only*, never passage batches, per search. |

## Permission changes

None to agent permissions. The four §12.1 tools and their authorization
matrix (investigator/critic/auditor: all four; moderator/synthesizer:
library+read) are unchanged. The only new surface is an operator-configured
local endpoint that the *system* (not any agent) talks to; agents never
address it. No new role, no new capability report dimension, no new grant
type.

## Migration plan

1. Alembic `p91emb`: `CREATE EXTENSION IF NOT EXISTS vector`,
   `ALTER TABLE passages ADD COLUMN embedding vector` (raw SQL with the
   configured dim, guarded to no-op when dim unset = disabled), HNSW
   index. `downgrade()` drops index + column + extension guard (no-op if
   absent). Re-assert head-revision pins in tests.
2. `uv add pgvector` (driver) in `backend/pyproject.toml`.
3. Code: `llm/embedder.py` (pure + httpx), `services/embed_backfill.py`,
   `services/library.py` mode + RRF + cache-key component,
   `settings.py` fields, `tool_exec.py` ToolDeps wiring (embedder + mode
   from settings).
4. Tests (integration, live dev DB :5435):
   - schema: column + HNSW index present after upgrade; downgrade removes.
   - disabled default: with `AGORA_EMBED_BASE_URL=""`, `library_search`
     returns identical results pre/post (mode fts), no embed call made
     (assert on a counting fake).
   - hybrid correctness (fake embedder, deterministic vectors): a
     semantic-but-not-lexical query surfaces a passage FTS alone misses;
     fusion order is deterministic across two runs; visibility: a passage
     granted to room A never appears for an INDEPENDENT agent of room B
     even when its vector is the nearest neighbor.
   - fallback: embedder returning `http_error` → mode `fts_fallback`,
     FTS results intact.
   - cache key: `fts` vs `hybrid` differ; embed model change differs.
   - backfill: N unembedded rows → backfill batch embeds → vectors
     non-NULL; a failing row stays NULL and later rows still embed.
5. `make check` (ruff/mypy) + targeted pytest. Task packet
   `docs/tasks/P9.1.md` + handoff + STATUS.md row.

## Consequences

- `library_search` output shape is unchanged except an added `mode` field
  in `hybrid`/`vector` mode — forward-compatible.
- An operator who wants hybrid search runs: point `AGORA_EMBED_BASE_URL`
  at a local embedding llama.cpp server, set `AGORA_EMBED_MODEL`, run the
  backfill, set `AGORA_LIBRARY_SEARCH_MODE=hybrid`, restart worker.
- The decision model stays exactly as-is; P9.1 touches no prompt, no
  action schema, no workflow step.
