# §23 v7 waiting-period notes (2026-12-21/22)

Staged while the §23 v7 clean round runs (pin `fa65921`, ADR-0089 merged
primary: SearXNG + Forage). Docs-only; no backend/frontend changes.

## Pre-computed baselines (regenerable, do not hand-edit)

- `analyze_round.py --round-csv ops/benchmarks/section23/out/v2/benchmark-v2.csv`
- `analyze_round.py --round-csv ops/benchmarks/section23/out/v6/benchmark-r6.csv`

v6 headline (Tavily era, n=3 arms): solo quote-verified 0.798 vs panel
0.542 / full 0.657; tokens per supported finding solo 429,630 / full
1,137,855; tool failure rate solo 0.043, panel/full 0.000. v7 closeout
should diff against these and call out the provider change (ADR-0089
comparability caveat) before attributing any movement to the model.

## Aborted v7 Tavily partial (`out/v7/solo-r1.csv`)

Completed (`synthesis_complete`, 24/24 calls ok, 232k tokens, 130s) but
0 citations / 0 findings — evidence-starved, directional only. Do not
bank it as a v7 data point.

## Forage URL-resolution follow-up (ADR-0089)

One query in 30 min returned 6/10 Google results without a URL
("redirect token did not resolve"). Source review (`/srv/forage/app/serp.py`,
`_apply_redirect_resolution`): three-stage resolution — cookie-less
stateless → browser request context → committed navigation — with
`resolve_urls=True` (default), `resolve_timeout=8s`, `resolve_budget=15s`.
All three stages exhausting/throttling for one query is known behaviour,
not a bug; unresolved results are kept with `url_source="unresolved"`
and dropped upstream. No live config change during the round. Candidate
post-round lever: raise `resolve_budget` (e.g. 15→25s) only if the v7
closeout shows URL-less drops depressing Forage-leg yield vs SearXNG.

## CPU benchmark queue (`~/cpubench`, r2 running)

Round-2 manifest includes Nemotron-Labs-Cascade-3-30B-A3B IQ4_XS/Q4_K_M
and other `ok` picks; most earlier picks are `pruned`. Qwen3.6-14B and
Qwen3-8B are NOT in the manifest and NOT present in `~/models/` — staging
them requires downloads, deferred until `cbbench` r2 finishes (avoid
bandwidth/disk contention with the live CPU benchmark).

### Embedder placement verdict (2026-12-21, @research)

Move Qwen3-Embedding-0.6B-Q8_0 from CPU :8095 to GPU — capped at
`-c 8192`, `-ctk q8_0 -ctv q8_0`, parallel 1 (~1.2 GB total at 8K;
KV ≈ 0.115 MB/token f16). A 32K ctx would cost ~2.7–5.5 GB and
endanger mu_d's parallel-2 KV cushion. GPU embedding is 15–75×
faster than CPU. Keep Qwen3 over EmbeddingGemma-2 for text retrieval.
**Apply after §23 v7 closes** (starting a GPU service mid-round is exactly the headroom risk this verdict warns about).

**Applied 2026-12-21 23:10 EST** (after v7 close, commit a133a1d): `llama-embedder-8095.service` converted in place to the CUDA build (`-ngl 99 -ctk q8_0 -ctv q8_0 --parallel 1`, same `:8095` port/model/embedding flags). Verified: health ok, live embedding dim 1024, VRAM +2,857 MiB (27,136→29,993 of 32,607), `mu_d` still healthy, unit `enabled`. The CPU `:8095` service no longer exists — this unit *is* the embedder now. Flips back to
CPU if inputs >8K are needed or parallel ≥3 slots are adopted.

## CPU staging decision (2026-12-21, operator)

Do not stage or test other CPU models until the running `cbbench` r2
round lands — it is the CPU-suitability screen (manifest: 20 rows;
`nemotron-labs-cascade-3-30b-a3b__Q4_K_M@fast` failed its gate at
21:49: composite 0.578, research 0.00; `nemotron-3.5-bolt-e4b__Q4_K_M`
fast eval in progress). Staging on top would contaminate its 12-thread
measurements. The `@research` official-GGUF shortlist (verified top
pick: `Qwen/Qwen3-14B-GGUF` Q4_K_M/Q5_K_M; then Ministral-3-14B,
Gemma-4-12B-it QAT, Phi-4, Qwen3-8B) is queued for after r2 closes.

## Qwen staging verdict (metadata check, 2026-12-21)

- **Qwen3.6-14B**: no official `Qwen/Qwen3.6-14B-GGUF` (404). Only
  community pruned-heretic derivatives (`tvall43/Qwen3.6-14B-A3B-
  FableVibes-GGUF`, `…-VibeForged-GGUF`) — 14B MoE pruned from
  Qwen3.6-35B-A3B, fine-tuned on Claude Fable 5 / Opus reasoning traces.
  Provenance is not clean enough for a benchmark lane; do not stage
  without an explicit operator pick between the two forks.
- **Qwen3-8B**: `Qwen/Qwen3-8B-GGUF` does not list quants via the
  `hf api` file listing (official GGUFs ship via bartowski). Staging
  needs the bartowski repo picked explicitly, then `Q4_K_M` (~5.2 GB).

## Stale-pin sweep

Remaining `4f42873` references are historical only
(`docs/adr/0088…`, `ops/research/post-v7-search-fallbacks-deploy.md`).
Launcher and code pin correctly at `fa65921`. Leave history alone.
