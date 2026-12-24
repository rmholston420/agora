# §23 v7 quota probe — 2026-12-24 15:09 EST

One deliberate keyed Tavily query from the packaged worker
(`agora-app-worker`, `AGORA_TAVILY_API_KEY` len 58, base
`https://api.tavily.com`), `max_results=1`, `search_depth=basic`:

```
HTTP:432
{"detail":{"error":"This request exceeds your plan's set usage limit.
Please upgrade your plan or contact support@tavily.com"}}
```

**Verdict: quota NOT reset.** The 2026-12-21 halt (HTTP 432, §23 v7
solo r2) still stands. Per ADR-0087 the free plan is 1,000
credits/month resetting on the 1st — the next reset is
**2027-01-01**. §23 v7 re-fire (#16 in the top-20 list) stays
**NOT RUN / gated** — do not re-fire until a probe returns 200.

Root (`GET https://api.tavily.com`) 200 proves nothing; only a
keyed `/search` POST distinguishes quota-exhausted from reachable.
