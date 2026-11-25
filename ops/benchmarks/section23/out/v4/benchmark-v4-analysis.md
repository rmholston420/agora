# §23 Benchmark v4 Analysis — CONFOUNDED (junk-search failure mode)

**Status: CONFOUNDED, not a clean round.** Same data-quality class as v3, new failure mode.
Retained as: (a) evidence of the *second* dead-search mode, (b) the run-start race
incident record, (c) fallback-rate-under-working-tools (but not working-search) data.

## Why v4 is confounded

The ADR-0057 preflight passed at launch ("search OK, 33 results") — on **result
count only**. SearXNG's **bing scraper was serving query-irrelevant junk**:

| query | bing results served |
|---|---|
| "large language model agents reliability benchmark" | merriam-webster/dictionary defs of "LARGE" |
| "Societies of Minds multi-agent LLM" | "Grandy Glaze" — a college wrestler — ×6 |
| "Eiffel Tower built 1889 Paris" | microsoft.com sign-in / Outlook / Windows pages |

The network path is fine — **bing DIRECT from the worker** (bypassing SearXNG)
returns correct results ("Eiffel Tower 1889" → 22 "Eiffel" hits). The defect is in
SearXNG's bing result *parsing* in the pinned image (2026.11.23-a7163d091).
All other key-free engines returned 0 (DDG/Google suspended as in v3, brave/
startpage/mojeek/qwant/lite 0).

**Ground truth in the ledger:** 243 of v4's 246 `tool.completed` web_search events
carried `refs=null` — the worker ingested **zero usable sources**. Every run:
**0 claims, 0 citations, 0 claim assessments, 0 supported findings.** Compare v2
(healthy DDG search): 7–13 assessed claims, 19–25 citations, supported findings.

Consequence: v4's walls (solo 6.9m / panel 9.7m / full 5.5m) are **not** arm
measurements — they are "27B doing a research task with 20–33 junk searches per
run" measurements. The 4–7× speedup vs v2 is the confound, not a code win
(same frozen image 077ea7f ran both).

## Per-run data (9 runs, code b7e715e, json_object mode, :8090)

| arm | rep | stop_reason | wall (min) | calls | invalid% | tok(M) | findings | supported | citations |
|---|---|---|---|---|---|---|---|---|---|
| solo | r0 | synthesis_complete | 10.1 | 31 | 23 | 0.22 | 4 | 0 | 0 |
| solo | r1 | synthesis_fallback | 6.8 | 27 | 22 | 0.19 | 0 | 0 | 0 |
| solo | r2 | synthesis_complete | 3.9 | 31 | 26 | 0.21 | 0 | 0 | 0 |
| panel | r0 | synthesis_fallback | 5.5 | 38 | 16 | 0.26 | 0 | 0 | 0 |
| panel | r1 | synthesis_complete | 4.1 | 39 | 15 | 0.26 | 3 | 0 | 0 |
| panel | r2 | synthesis_complete | 19.4 | 36 | 8 | 0.23 | 0 | 0 | 0 |
| full | r0 | synthesis_complete | 5.2 | 46 | 22 | 0.31 | 3 | 0 | 0 |
| full | r1 | synthesis_complete | 5.5 | 40 | 10 | 0.27 | 6 | 0 | 0 |
| full | r2 | synthesis_fallback | 6.0 | 40 | 20 | 0.27 | 0 | 0 | 0 |

Per-arm means (wall min): solo 6.9 (sd 3.1), panel 9.7 (sd 8.5), full 5.5 (sd 0.4).
**Do not compare these against v1/v2 — different evidence availability.**

## Secondary findings (still valid)

1. **Run-start race (product bug, research-mode only).** For a pre-framed research
   run, BOTH the run-start route (`rooms.py:803`) and the async phase-exit driver
   (`phase_exit.py:233`) fire `TransitionReason.frame_accepted`. Panel r2: the
   driver's tick won, then the route's own transition hit an INDEPENDENT room →
   422 → harness `SystemExit` (run.py:271) killed the chain at 6/9. The "failed"
   run was actually alive and valid (app-started) — recovered by
   `recover_v4.sh` (wait-for-terminal + full-arm relaunch). Debate arm is immune
   (chair frames → `has_frame=False` at start). Fix (post-round): make the route's
   `frame_accepted` fault-tolerant when the room already advanced (mirrors the
   replay-500 no-op pattern at rooms.py:741-762) + harness hardening (one
   run-start failure should log+continue, not abort the chain).
2. **`synthesis_fallback` rate under working tools: 3/9** (1/3 per arm) — with
   searches *executing* (18–33 tool completions/run) but ingesting 0 usable
   sources. Fallbacks = 27B `submit_synthesis` JSON unreliability
   (6–10 invalid outputs in the 27–38-call run before the synthesizer dies).
   Cannot yet be separated from the evidence-starvation factor — needs v5.
3. **Panel r2 §18.3 flag:** closed `synthesis_complete` with 0 claims, 0
   artifacts, 0 findings (the "green state, no work" pattern, ADR-0043 class).
   Root cause here is evidence starvation, not a synthesis gate — but the
   *symptom* (terminal-green with zero work) is the same monitorable signature.
4. **Preflight defect (ADR-0057 v1):** count-only canary passed a fully junk
   search. Fixed: relevance-aware canary (must see a distinctive canary keyword
   in ≥1 result) — verified to fail rc=1 on today's junk and pass on simulated
   healthy results.
5. **tee masks harness exit** (third occurrence): `| tee` returned 0 while the
   harness SystemExited. Benchmark chains must check the log / use pipefail.

## What v5 (the actual round of record) needs

1. Working relevant search: fix SearXNG bing scraper (newer/different image or
   engine config) — bing direct-from-worker is verified working, so the
   backend is reachable and the defect is client-side parsing.
2. Relevance-aware preflight (done, committed).
3. Race fix committed (dev code; packaged image rebuild if we want it in-stack).
4. Same arms/repeats → per-arm means + variance bands, comparable to v2.

## Ops notes

- Chain proc_cc7f8334a4c6 died at panel r2 (6/9) on the race; recovery
  proc_91c9aecd5d10 completed the full arm (exit 0) and wrote
  `out/v4-full/benchmark-r4.csv`.
- The 6 uncollected runs were collected via read-only `evaluate` (packaged DB
  via `AGORA_DATABASE_URL` + `AGORA_TRUSTED_LOCAL_HOSTS=172.25.0.2`) →
  `out/v4-solo-panel/eval-01a2110e-7865.csv`.
- Data files: `v4-full/benchmark-r4.{csv,md}` (full arm, harness-written),
  `v4-solo-panel/eval-01a2110e-7865.{csv,md}` (solo+panel), `recover.log`.
