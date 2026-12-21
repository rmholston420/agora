# ADR-0087: SearXNG primary, Tavily exception-only

- **Status**: Accepted
- **Date**: 2026-12-21
- **Supersedes**: ADR-0058 primary/fallback order (Tavily primary, SearXNG fallback)

## Context

Operator direction (2026-12-21): use SearXNG primarily (or some other free
and local search engine) and only use Tavily when necessary.

ADR-0058 made Tavily primary because the internal SearXNG, sourced from this
datacenter IP, degraded to ~70% junk on paraphrased topical queries (v5).
That finding stands and is not re-litigated here: the distribution-level
search gate (ADR-0057/ADR-0060, `preflight_search.sh`) is the control that
measures junk on the actual provider, not a paper-shaped canary.

What changed the trade-off:

- §23 v7 (2026-12-21) passed its round-start gate 9/10 on Tavily, then the
  provider hit its plan limit (HTTP 432 — "exceeds your plan's set usage
  limit") mid-round. Free-plan Tavily is 1,000 credits/month, resetting on
  the 1st; the v6 search monitor alone fired 84 gate probes (~840 credits).
  A keyed primary is a quota wall waiting to happen for any ≥1h round.
- SearXNG is local, free, already deployed in the packaged stack
  (`agora-app-searxng`, loopback pin `AGORA_SEARXNG_URL`), and was healthy
  throughout the v7 halt (canary HTTP 200).

## Decision

1. **SearXNG is the primary search provider** for the packaged stack:
   `AGORA_SEARCH_PROVIDER=searxng` inline in `deploy/compose.app.yaml` for
   both API and worker (inline values shadow `env_file`, so this is
   recreate-proof), and in `.env.local` for consistency.
2. **Tavily is retained as the exception-only fallback**: its key and base
   URL stay wired. Flip `AGORA_SEARCH_PROVIDER` to `tavily` (both services,
   then recreate) only when (a) the SearXNG distribution gate fails, (b)
   local engines are broadly suspended from this IP, or (c) a specific
   round needs keyed quality and Tavily quota is available. Record the flip
   and the reason in STATUS; flip back when the exception clears.
3. **The gate, not the provider name, decides.** Every round still runs
   `preflight_search.sh` against the *actual* configured provider before
   firing, fail-closed. A SearXNG-primary round that fails the gate is
   held — the provider is not silently swapped mid-round.
4. **§23 constancy note**: rounds v4–v6 were Tavily. A SearXNG-primary v7
   is a declared provider change (comparability caveat), recorded as such
   in the round log; the halted Tavily solo r0/r1 remain valid Tavily data.

## Verification (2026-12-21)

- Stack recreated with SearXNG primary; worker env confirms
  `AGORA_SEARCH_PROVIDER=searxng`; in-worker SearXNG canary HTTP 200.
- `preflight_search.sh` run against the live SearXNG provider: recorded in
  the commit that lands this ADR (pass/fail reported honestly — if the
  gate fails, this ADR's fallback rule applies and Tavily is used only
  under §2).
