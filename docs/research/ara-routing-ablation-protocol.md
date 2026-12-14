# ARA — Agora Routing Ablation (protocol spec)

**Provenance:** Motion 05 (D3, 2026-12-09, PASS FULL) decision artifact
(`ops/research/adjudications/debate-05/05-adjudication.md`). The forum
concluded the routing question (retrieval-first vs long-context fill)
cannot be settled from cloud evidence — it must be measured against the
*local* 192k :8090 slot. The ARA is that measurement. **Status: Phase 1 (local calibration anchor) COMPLETE 2026-12-14**
(`docs/research/ara-phase1-calibration-closeout.md`; results in
`ops/research/ara-calibration/results.jsonl`, n=3/cell, salted prompts per
`6f61938`). **Phase 2 (arm ablation) COMPLETE 2026-12-14 — H1 CONFIRMED**
(valid salted n=3, 54/54 cold draws, 0 cached; close-out
`docs/research/ara-phase2-closeout.md`, results
`ops/research/ara-ablation/results.jsonl` + `scores.jsonl`). Verdict:
retrieval-first is the cheap default (wins C1 at 1/59 the fill cost); escalation
to fill is necessary + justified on the cross-doc / contradictory / multi-hop
cases (C3–C5) where single-shot retrieval is provably starved (omission_rate
1.0); the adaptive gate should be **coverage-based** (did top-8 surface the
required sources?), not length-based.

## 1. Question (single, falsifiable)

> On the *local* slot (qwen3.8-27b-code, 192k, 5090, single-parallel),
> does retrieval-first routing (option a) match full-context fill
> (option b) on answer quality at materially lower prefill cost, such
> that a *conditional* adaptive router (option c) is the correct
> default — and if so, at what coverage/answerability threshold should
> it escalate?

This is NOT "RAG vs long-context is better" (the cloud question, which
Li et al. / LaRA already show has no universal answer). It is: "given
our slot's measured prefill wall-clock under load, what is the
break-even at which filling 192k beats retrieving."

## 2. Design (smallest evidence set that breaks the tie)

**Arms (identical answer model = :8090 qwen3.8-27b, temp 1.0 / top-p
0.95 / top-k 20, `--reasoning` off):**

- **A-retrieval:** targeted `web_search` → `inject-evidence` → answer.
  Long context only what the retrieved snippets fill.
- **A-fill:** full document(s) loaded into the 192k slot → answer.
- **A-adaptive:** coverage/answerability gate decides per-query whether
  to retrieve or fill (the option-c policy being calibrated).

**Case types (from the 05 dossier, 4):**
1. answer-location (single source, known span)
2. cross-document synthesis (answer spans ≥2 sources)
3. contradictory-evidence (sources disagree)
4. no-answer (question unanswerable from provided corpus)

**Variables held constant:** answer model, prompt framing, corpus,
case set, token budget per query. **The single varying lever is the
evidence-delivery route (retrieve vs fill vs adaptive).**

## 3. Measures (prefill/decode SEPARATED — the crux)

Per query, record from `/metrics` + server log (NOT wall-clock only):
- **prefill wall-clock** (prompt eval ms) and **decode tok/s**
- **source-supported accuracy** (% of answer claims each traceable to a
  supplied source)
- **omission rate** (cross-doc: % of required sources missed)
- **peak memory** (KV at the fill length)
- **time-to-verified-answer** (end-to-end, prefill + decode + verify)
- **routing regret** (adaptive vs oracle-best-of-{a,b} per query)

**Compute-match:** every arm draws from the same slot; record
`prompt_tokens`/`completion_tokens` per call so cost comparisons are
on *real* tokens, not the renderer's 0.82× undercount.

## 4. Local calibration anchor (the thing cloud papers can't give us)

Before the ablation, measure the prefill/decode cost split at
**5k / 15k / 30k / 50k prompt tokens** on the 5090 (single slot,
no contention — the standing rule: no other big CPU job, and the slot
not shared with the Hermes agent's own inference). This curve is the
empirical base the routing thresholds are set against — the break-even
length at which fill's marginal prefill cost exceeds retrieval's
re-fetch cost.

## 5. Pre-committed acceptance criteria (from the 05 synthesis)

Option (a) retrieval-only becomes the *correct* default — and option
(c) de-generates to "always retrieve" — **iff ALL** hold:
- retrieval-only achieves **≥90%** source-supported accuracy on
  cross-document synthesis AND contradictory cases;
- within **5pp** of full-context fill on every case type;
- the marginal prefill cost of full-context fill causes **>25%**
  queueing delay on the shared slot under **4-agent concurrent** load.

If (a) fails those, the adaptive gate (c) threshold is set from the
calibration curve at the first length where fill's accuracy gain
outweighs its prefill cost. **Option (b) fixed-fill wins only** for
single-source long-static documents (named losing-alternative
condition, not a general default).

Thresholds 90 / 70 / 25 / 30 / 20 are marked **PROVISIONAL** pending
operator ratification (the 05 synthesis' standing caveat).

## 6. Execution preconditions (fail-closed, per the ≥1 h-GPU rule)

1. :8090 slot free — **no** Hermes-agent inference riding it (the slot
   is 1-parallel; contention corrupts the prefill/decode split, which
   is the whole point).
2. 12-point pre-flight GREEN.
3. Single-variable discipline: only the evidence-delivery route varies.
4. n ≥ 3 draws per cell before any threshold is declared converged
   (standing rule — single-draw A/B is not evidence).
5. Bolt (:8092) as 2nd reader on the scored cells (parallel-safe).

## 7. What it is NOT

- Not an in-room debate task (it is a research-program harness; the 05
  forum *designed* it, it does not *run* it).
- Not a re-litigation of the cloud RAG-vs-long-context question.
- Not runnable while A-3 / ANE-3 / any :8090 debate is in flight.
