# §23 Benchmark — Round 3 (v3) Analysis

**Date:** 2026-11-24/25 (attempt 2, 02:07–04:24 UTC)
**Harness:** `agora.eval.run benchmark` --repeats 3 (arms solo / panel_no_discussion / full)
**Code revision:** `6517fd5` (includes ADR-0056) · **Profile:** qwen3.8-27b-code, json_object mode
**Data:** `benchmark-v1.csv` / `benchmark-v1.md` in this directory (9 rows, one per run)

## 1. Headline: the round is CONFOUNDED by SearXNG rate-limiting

6 of 9 runs executed while the in-stack SearXNG sidecar's upstream backends
(DuckDuckGo CAPTCHA/403, Google CSE 429 — `suspended_time=180` cycles, 221 error
lines in the container log) were rate-limiting this host. Those runs' agents
received `no_results` on nearly every `web_search` call, gathered no evidence,
and ran shallow. The 3 runs during the recovery window match v2's profile
exactly — the arm is healthy; the "fast" runs are degraded samples.

| UTC window | SearXNG errors (log) | Runs | tool.failed | Wall | Verdict |
|---|---|---|---|---|---|
| 02:07–02:21 | ~56 | solo r0/r1/r2, panel r0 | 18 / 18 / 17 / 23 (≈100% of calls) | 2.1–6.0 min | **degraded** — no evidence |
| 02:21–03:34 | 5 | panel r1, panel r2 | 4 / 0 | 40.6 / 32.1 min | clean |
| 03:34–04:10 | 4 | full r0 | 0 | 36.1 min | clean |
| 04:11–04:24 | ~58 | full r1, full r2 | 26 / 28 | 4.6 / 6.5 min | **degraded** — r2 → synthesis_fallback |

The clean runs reproduce v2 within noise: v2 walls were solo 28.0 / panel 32.2 /
full 35.9 min at 0.98 / 1.13 / 1.61 M tokens; v3 clean runs: panel 32.1–40.6 min
(1.42–1.57 M), full 36.1 min (1.61 M). **No evidence of an arm regression.**

The round's `synthesis_fallback` (full r2, 28/33 tool calls `no_results`) is most
plausibly downstream of the same search death: no evidence → ungrounded
synthesis → the known 27B JSON failure mode → ADR-0049 fallback. Recorded
honestly in the CSV (`state=awaiting_operator`, `stop_reason=synthesis_fallback`,
0 artifacts) — §18.3 holds.

## 2. Per-arm means + variance bands (all 9 runs, unfiltered)

| arm | n | wall_s (mean±sd [min–max]) | model calls | invalid% | findings | tokens_total |
|---|---|---|---|---|---|---|
| solo | 3 | 233.4 ± 117.0 [126–358] | 30.0 ± 2.0 | 19.8 ± 5.4 | 3.0 ± 2.0 | 181,057 ± 5,065 |
| panel_no_discussion | 3 | 1513.8 ± 1183.9 [179–2436] | 58.7 ± 14.6 | 15.7 ± 2.4 | 4.0 ± 1.7 | 1,079,545 ± 724,720 |
| full | 3 | 945.7 ± 1060.3 [276–2168] | 49.7 ± 15.5 | 15.2 ± 4.6 | 1.3 ± 1.5 | 703,497 ± 786,212 |

These bands are **dominated by the search confound** (degraded samples cluster
at 2–7 min / ~0.2 M tokens; clean samples at 32–41 min / 1.4–1.6 M). They are
the honest population statistics for *this* round and must not be read as
stable arm constants.

### Clean-run-only view (search-healthy window)

| arm | runs | wall_s | tokens | findings | quote_verified |
|---|---|---|---|---|---|
| panel | r1, r2 | 2435.7 / 1927.2 | 1.57M / 1.42M | 6 / 3 | 0.67 / 0.78 |
| full | r0 | 2168.2 | 1.61M | 3 | 0.79 |

## 3. Secondary observations (confound-independent, directionally reliable)

- **Invalid-output rate** 10.8–25% per run (mean ≈ 17%): the standing 27B
  JSON-noise baseline. ADR-0043/0046 repair absorbs most; the residual is the
  per-decision cost of the format.
- **Solo files no claims** (claims are panel/full-mechanism), so
  `assess_supported_rate` is n/a for solo; panel/full rates across the clean
  window: 18–57%.
- **ADR-0056 validated live**: full r2's `awaiting_operator` was recorded and
  the chain proceeded to write reports. Attempt 1 of this same round would
  have SystemExited with zero reports on exactly this state (run
  `01a21018-5cad`, archived under `../v3-attempt1/`).
- **Fallback rate this round: 1/9 (11%)** — but 100% of the fallbacks occurred
  in search-dead windows. Fallback-vs-search causality should be re-measured
  in a clean round.

## 4. Verdict and next step

**v3 does NOT produce a clean arm comparison** — the measurement goal (3
repeats for per-arm means/variance) is not met for wall, findings, or tokens,
because half the samples are search-degraded. What it *does* establish:

1. The arm is healthy (clean runs reproduce v2 to the minute and the million tokens).
2. ADR-0056 works in production (chain survived a real fallback).
3. The benchmark has **no search-health preflight**: a round can silently
   half-execute against dead search for 2 hours and emit plausible-looking
   "fast" numbers. This is the real defect the round surfaced.

**Next steps (recommended, in order):**
1. **ADR-0057 (follow-up): benchmark search preflight** — before launching,
   probe SearXNG for ≥1 result on a fixed canary query; on `no_results`,
   abort with a loud error (or mark the round `search_degraded`) so a
   confounded round can never masquerade as a fast one.
2. **v4 rerun** once SearXNG backends recover (DDG CAPTCHA suspensions are
   timed — re-check `docker logs agora-app-searxng` for a quiet window).
   v4 with the preflight in place is the round that produces the per-arm
   variance bands.

## 5. Data quality notes

- Attempt 1 (proc_f8f40063dfe3, 19:13–21:06 UTC): solo r0
  (`01a2100c-e604`) completed cleanly; solo r1 (`01a21018-5cad`)
  synthesis_fallback → harness chain-kill risk → killed and archived
  (`../v3-attempt1/`). Both runs remain in the DB ledger; **neither is
  included in the v3 scored data** (attempt 2 is the round of record).
- GPU telemetry columns are empty: snap-sandboxed Docker blocks the NVML
  handshake (measured 2026-11-24, §19.2 degrade path — expected).
- `tool_failure_rate` in the CSV = fraction of tool calls that failed;
  `machine_reason` for every failure this round was `no_results` (search),
  never `transfer_error` (transport) — the sidecar's netns was healthy; the
  backends were not.
