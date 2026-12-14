# M05 ARA — Phase 1 (local calibration anchor) closeout

**Date:** 2026-12-14 · **Status:** Phase 1 COMPLETE (valid, n=3/cell) · **GPU:** :8090 (qwen3.8-27b-code, 192k, 5090, `--parallel 1`)

## What was measured

The ARA (protocol `ara-routing-ablation-protocol.md`, Motion 05 D3 PASS FULL)
has two parts. **Phase 1 = the local calibration anchor**: the
prefill/decode cost curve on *our* slot — the empirical base the routing
thresholds are set against, and the number cloud papers (Li et al. / LaRA)
cannot give us. This closeout records Phase 1. **Phase 2 = the arm ablation**
(A-retrieval vs A-fill vs A-adaptive across the 4 case types) — the
larger agent-level experiment that *uses* this curve; it is NOT yet executed.

## Method

`ops/research/ara_calibrate.py --draws 3`, lengths [50000, 30000, 15000, 5000]
(descending for prefix-cache safety). Per draw: exact-token filler prompt,
`max_tokens=2048`, temp 1.0/top-p 0.95/top-k 20, `--reasoning` off. Prefill and
decode separated from `/metrics` deltas (`prompt_seconds`, `token_generation`),
not wall-clock. n=3 per cell (protocol §4.4: no threshold converged below n≥3).

**Cache-isolation fix (committed `6f61938`):** the original driver built a
*deterministic* prompt, so draws 2–3 at each length were byte-identical and
llama.cpp's persistent prefix cache served them → the 2% cache guard correctly
REJECTED them (n=1/cell, protocol-invalid). Fix: a per-draw head salt (`S1/S2/S3`)
makes the prefix cache miss, so every draw is a true cold prefill; a
combined-count binary search keeps the token length exact.

## Result (Phase 1 — the cost curve, n=3, converged)

| length | prefill_s (mean) | prefill tok/s (mean) | decode tok/s (mean) | ms / 1k tokens |
|---|---|---|---|---|
| 50,000 | 26.00 | 1923.1 | 46.7 | **520.0** |
| 30,000 | 13.67 | 2197.8 | 35.0 | 455.6 |
| 15,000 | 6.67 | 2309.5 | 6.7 | 444.4 |
| 5,000 | 2.33 | 2222.2 | 46.7 | 466.7 |

`break_even` (driver): length 5000, fill_ms 2330, retrieval_ms_equiv 933
(retrieval injects ~2000 tokens). Raw records: `ara-calibration/results.jsonl`
(12 rows, `prompt_salt` provenance, 0 rejected, cached_tokens=0 on all).

## Reading (calibration anchor → routing thresholds)

1. **Prefill is ~linear in length, ~4.4–4.7 ms/token, with a super-linear
   penalty at 50K** (1923 tok/s at 50K vs ~2300 tok/s at 15–30K). Filling 50K
   costs **~26 s** on this slot.
2. **Fill is more expensive than retrieval across the whole measured range.**
   Even at the smallest fill (5,000 tokens ≈ 2,330 ms) the cost exceeds the
   retrieval route's ~933 ms prefill. Because fill cost grows linearly while
   retrieval cost is ~flat (2,000-token inject), **fill never becomes cheaper**
   as length grows — the break-even is at the bottom of the range.
3. **Routing implication (sets the option-c gate):** retrieval-first (option a)
   is the correct *default*. The adaptive gate (option c) should escalate to
   full-context fill **only when a single retrieval cannot reach the needed
   coverage** — and the operator should expect a ~26 s prefill when filling
   ~50K. The provisional thresholds in the protocol (90/70/25/30/20) are now
   anchored against these measured costs, not the cloud figures.

## Phase 2 (NOT yet executed) — the remaining ARA work

The arm ablation: A-retrieval / A-fill / A-adaptive, 4 case types
(answer-location, cross-document synthesis, contradictory-evidence, no-answer),
single varying lever = evidence-delivery route. This is an **agent-level**
experiment (needs the case set + agent harness + SearXNG), a larger exclusive
:8090 burn than Phase 1. It consumes the Phase-1 curve to set the option-c
threshold and reports source-supported accuracy per arm. **Decision point:**
fire Phase 2 (the full motion close) vs sequence it after the other queued
:8090 burns — all three are mutually exclusive (single slot).

## Harness lessons (this round)

- **Deterministic prompt + persistent slot prefix cache = silent n=1.** The
  driver's 2% cache guard caught it (good), but the *fix* (per-draw salt) is
  the durable one: any multi-draw prefill/latency probe must vary the prompt
  head or the draws collapse to a cached re-read. Same class as the ADR-0079
  "re-sent prompts measure nothing" rule.
- **First fire fail-closed on a busy slot** (`requests_processing=1.0`) — my
  own agent turn was occupying the single :8090 slot. The self-sequencing
  wrapper (wait for a *stable* idle window, then fire) is the pattern for
  PROBE TYPE 2 burns that share a slot with the supervisor agent.
