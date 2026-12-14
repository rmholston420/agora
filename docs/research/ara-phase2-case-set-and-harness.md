# M05 ARA — Phase 2 (arm ablation) case set + harness spec

**Date:** 2026-12-14 · **Status:** PROTOCOL-STAGED (built during motion 10's :8090 burn; the
:8090 execution path is fail-closed and waits for the free slot + operator GO)
**Parent:** `ara-routing-ablation-protocol.md` · **Phase 1 (calibration anchor):** COMPLETE
(`ara-phase1-calibration-closeout.md`, `results.jsonl`, n=3/cell).

## Why Phase 2 is staged, not fired, right now
Protocol §7: *"Not runnable while A-3 / ANE-3 / any :8090 debate is in flight."* Motion 10
(risk-tiered autonomy, D3 4-seat) is LIVE on :8090 (run 01a27302). :8090 is `--parallel 1`
(single 192k slot), so the ablation's prefill/decode split would be contaminated by the
debate's activations. The harness below is **dry-run-ready** (read-only corpus assembly, zero
:8090); the fire path is fail-closed on the §6 preconditions.

## Case set (grounded in the real 496-source / 2,407-passage corpus)
The corpus has a genuine **multi-agent-debate (MAD)** paper slice — the perfect case domain,
because it contains a real *contradictory pair* and a *single long static document*.

| Case | Type | Source(s) (real IDs) | Notes |
|---|---|---|---|
| C1 | single-doc, long static | `01a20cc0` JevAgentHarness (194 passages, ~200k chars ≈ 50k tok) | the option-(b)-only win condition |
| C2 | single-doc, medium | `01a20b42` ProtocolBench (107 passages, ~106k chars ≈ 26k tok) | |
| C3 | cross-doc synthesis | `01a21244` Deliberative Illusion + `01a20e15` Why Do MAD Fail + `01a20e14` MAD strategies | 3 sources, must integrate |
| C4 | **contradictory** | `01a20e14` "Should we be going MAD?" (debate helps) ⟷ `01a20d5a` "The Cost of Consensus: Isolated Self-Correction Prevails Over Unguided MAD" (debate harms) | the decisive case for the §5 threshold |
| C5 | cross-doc, multi-hop | `01a20e28` Single-Agent-Outperforms-MAD + `01a20d4f` Talk Isn't Always Cheap + C4 pair | 4 sources, multi-hop |
| C6 | single-doc, short (control) | `01a20e15` Why Do MAD Fail (3 passages, ~2.4k chars) | sub-break-even control |

**Query template per case** (fixed, from the protocol): a 2–4-part synthesis/claim-verification
question whose *grounded* answer requires the named source(s). The per-case gold answer + the
"required sources" list (for omission rate) are authored at fire time and frozen in the case-set
file before any draw (pre-commit, single-variable).

## Arms (single-variable: only the evidence-delivery route varies)
- **A-retrieval (a):** `library_search` (ADR-0036 RRF hybrid) returns top-k passages → answer
  from the retrieved set. k fixed from the Phase 1 curve (retrieval_ms_equiv ≈ 933 ms ⇒
  the k that fills ~2,000 tokens).
- **A-fill (b):** full single-document context fill at the doc's real length (C1 ≈ 50k, C2 ≈ 26k).
- **A-adaptive (c):** gate on (a)↔(b) using the Phase 1 cost curve as the threshold source.

## Per-query metrics (protocol §3 — from /metrics + server log, NOT wall-clock only)
prefill wall-clock + decode tok/s; source-supported accuracy; omission rate; peak KV;
time-to-verified-answer; routing regret (adaptive vs oracle-best-of-{a,b}). Compute-match via
`prompt_tokens`/`completion_tokens` per call. n≥3 draws per cell (§4.4 standing rule).
Bolt (:8092) as 2nd reader on scored cells (parallel-safe).

## Fire path (fail-closed, per §6 + the ≥1h-GPU rule)
1. :8090 slot free — no debate/ANE-3/A-3 in flight, no Hermes-agent inference riding it.
2. 12-point pre-flight GREEN.
3. Case-set file frozen (gold answers + required-source lists) BEFORE any draw.
4. Dry-run (corpus assembly only, zero :8090) GREEN, then the burn.
ETA (when free): ~4 cases × 3 arms × n3 ≈ 2–4 h single-slot.

## Pre-registered finding H1 (from the read-only dry-run, 2026-12-14, ZERO :8090)
`ara_phase2_ablate.py --dry-run` ran the **production RRF hybrid** (FTS leg + vector leg
via :8095, RRF_K=60, pool=100, top-8) as read-only SQL and measured, per case, where the
required source ranks in the fused top-100:

| Case | type | required-source rank (fused top-100) | top-8 covers |
|---|---|---|---|
| C1 | single-doc-long | R1 | ✅ 1.0 |
| C2 | single-doc-medium | R3 | ✅ 1.0 |
| C3 | cross-doc | R18, ABSENT, ABSENT | ❌ 0.0 |
| C4 | contradictory | R86, R62 | ❌ 0.0 |
| C5 | cross-doc-multi-hop | R17, R22, ABSENT, R21 | ❌ 0.0 |
| C6 | single-doc-short | R15 | ❌ 0.0 |

**H1 (pre-registered, testable by the burn):** in this local corpus — which holds ~40
near-duplicate multi-agent-debate papers — **single-shot top-8 retrieval reaches the
required source only for single-document cases (R1/R3) and is starved for
cross-doc / contradictory / multi-hop cases (R15–R86, or ABSENT)**. ABSENT = the source is
abstract-only (3 passages, `01a20e15`) and neither leg surfaces it in top-100.
→ *Prediction:* arm (b) fill (and iterative retrieval) should beat single-shot arm (a)
exactly on C3/C4/C5, while arm (a) is competitive on C1/C2 — a corpus-specific,
decision-relevant split that a generic "RAG vs long-context" paper cannot produce.

**Method caveat (recorded, not corrected away):** this is a **single-shot** retrieval
coverage measurement — a *lower bound* on arm (a). The in-room agent performs **iterative**
retrieval (multiple, query-varied `library_search` calls), which can recover sources a
single top-8 misses. The Phase 2 burn measures the *arm as deployed* (the agent's actual
retrieval behavior), so H1's single-shot number is a floor, not the arm's true ceiling.
Levers the burn may expose: raise top-k, or confirm iterative retrieval closes the gap.

## Next free-window decision
After motion 10 closes: either (i) fire this Phase 2 ablation now (the full ARA verdict —
`--fire` runs the case×arm×draw burn, fail-closed on the Phase 1 exclusive-slot gate), or
(ii) run motion 08/04 first per fire-order. Both are exclusive-:8090; operator picks.
The harness + case set + H1 above make (i) a one-fire action when the slot is free
(ETA ~2–4 h single-slot; `--score` pass for the gold/judge scoring still to be authored).
