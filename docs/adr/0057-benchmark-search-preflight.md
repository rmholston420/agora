# ADR-0057: Benchmark search preflight — abort a round loudly when SearXNG is dead

**Date:** 2026-11-25
**Status:** accepted (procedure + harness hook); endpoint implementation deferred
**Context:** §23 v3 round (2026-11-25, code `6517fd5`)

## Problem

The v3 round silently half-executed: 6 of 9 runs executed while SearXNG's
upstream backends were rate-limiting this host (DuckDuckGo CAPTCHA/403
`suspended_time=180` cycles, Google CSE 429 — 221 error lines in the sidecar
log). Every `web_search` in those runs returned `no_results` (18/18, 26/26,
28/28 tool failures with `machine_reason=no_results`), so the agents gathered
no evidence and "completed" in 2–7 min with ~0.2M tokens — versus the
search-healthy runs at 32–41 min / 1.4–1.6M tokens (which reproduced v2
exactly). One run's synthesis also fell back (`synthesis_fallback`), most
plausibly downstream of the same search death.

The round emitted plausible-looking "fast" numbers for two hours with no
warning. A benchmark whose primary input (retrieval evidence) is dead cannot
measure anything, and the failure mode is invisible in run state
(`synthesis_complete`, HTTP 200 from SearXNG, 0 results).

## Decision

1. **Preflight is mandatory before any §23 round.** Before the first launch,
   probe search with a canary query that must return ≥1 result:
   `docker exec agora-app-worker curl -s "http://127.0.0.1:8080/search?q=machine+learning&format=json"`
   and confirm `"results"` is non-empty. The probe MUST run inside the
   worker's netns (SearXNG is `network_mode: service:worker`, loopback-pinned
   per §12.2 — the host cannot reach it). On `no_results`, **abort the round
   before any launch**; a confounded round must never masquerade as a fast
   one.
2. **The harness hook** (`--search-preflight <shell-cmd>`): `cmd_benchmark`
   runs the operator-supplied probe command before the launch loop and
   SystemExits on non-zero. The canonical packaged-stack probe is
   `ops/benchmarks/section23/preflight_search.sh` (this directory). Keeping
   the probe operator-supplied (not hardcoded docker) keeps the harness
   portable across dev (in-container SearXNG on :8889) and packaged stacks.
3. **Re-check cadence during long rounds:** re-run the canary probe if a run
   takes <5 min (the degraded signature) — v3's clean window lasted ~55 min;
   suspensions come back in 180s cycles.
4. **Deferred (tracked, not required for v4):** an in-API search-check
   endpoint (`POST /api/global/search-check`) that runs a canary through the
   same worker-side search path — the durable fix so preflight works without
   docker access. Until then the docker-exec probe is the procedure.

## Consequences

- v4 (the round of record for per-arm means/variance) launches only with a
  passing preflight, after SearXNG backends recover.
- v3 is retained as evidence of the confound (its clean runs corroborate v2;
  its degraded runs are excluded from any arm comparison — see the analysis).
- The preflight command is one line in the launch invocation; no harness
  behavior changes for non-search benchmarks (flag is opt-in).
