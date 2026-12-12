# Experiment feasibility triage — the 21 EXPERIMENT REQUIRED motions

> Companion to `cross-series-synthesis.md`. Question answered: **of the 21 motions whose ADR
> status is EXPERIMENT REQUIRED, which experiments can we effectively run on this
> infrastructure, in what order, and which cannot be run here at all?**
>
> Infrastructure facts that drive the classification:
> - **:8090** — one GPU slot (Qwen3.8-27B, single 192k slot). Shared with Hermes agent
>   inference → any experiment needs an *exclusive* window + ≥1h-GPU operator rule.
> - **:8092** — Bolt CPU lane, parallel-safe (second-reader only, not a test subject).
> - **Agora packaged stack** — debate driver, capability tests, SearXNG: working.
> - **Single human operator** — no second human, no user panel, no usability lab.
> - **No access to wet-lab / field data** — no aDNA sequencing, no new archives.

## Class A — run now, zero GPU (lane-safe)

*None.* (The 18 inventory entry previously here was a mislabel — see the
correction below. Nothing in the 21 is genuinely free; the cheapest GPU item is
17.)

## Class B — mechanical agent runs; fire-ready or near, need an exclusive :8090 window

Ranked by cost-effectiveness (GPU-hours ÷ decisive-ness):

| Motion | Experiment | Rough cost | Readiness |
|---|---|---|---|
| **17** | Compute-matched **3-arm migration probe** on one real module | ~3–5h | Reviewer produced the probe; spec the module, fire. **Cheapest decisive B-class.** |
| **18** | **orphan_ratio 30-trial disconnect-injection** on :8090 (t=30% kill; GPU + CPU lanes; pre-declared rule <2% & freq=0 → (b) untracked-primary / >10% or freq>0 → (c) structured-primary / 2–10% → (c)+mechanism battery) | ~30h (30 full-length trials — SHORT-RUN GAP) | **Harness BUILT + trial 1 FIRED (2026-12-12) + STAGED/HELD (operator decision 2026-12-11).** Trial 1: `orphan_ratio=0.125, in_flight=2` → directionally trips the **(c) structured-primary** branch (n=1, directional-valid only). Critical finding: the frozen harness's read path was NULL-unsafe (`ended_at > t` drops still-running rows with NULL ended_at) and recorded a false `in_flight=0`; NULL-safe fix committed `de10e57`, trial-1 row recomputed with audit trail. 29-trial round HELD (29h exclusive :8090; not the 3-5h short-run target — see SHORT-RUN GAP in the protocol). Fire-ready: 12-pt pre-flight + `run-all --ack-full-length`. *Correction: 18 was mislabelled "zero-GPU inventory" — its resolver is a ≥1h GPU burn.* |
| **15** | Independent-verification vs self-declared success (minimum decisive test) | ~half a day | **CLOSED (2026-12-12, single-draw 16/16 + 5-draw 80/80 confirmation).** Frozen flip rule: SELF-CHECK SUFFICIENT on all 4 seed conditions — **CONFIRMED at 5× resolution: A pooled 0/20 accepted-but-wrong across 20 independent judged draws** (the 5% threshold is now a real percentage; 1/20 would trip it). The fuller signal (verified): the self-check gate is conservative, never wrong — A refused to claim done 10/20 (all genuine reds, `vacuous=False`; t4 never completes, pre-existing), 0 false positives at 5× resolution; cost is throughput, not correctness. B (same-model review) false-rejection weakness CONFIRMED + strengthened: pooled rejected-valid t3 3/5, t4 1/5 (4/20, bounces). All B/C/D cells COMPUTE-MATCH FLAGGED (±10%) → no arm promoted. C-arm front-runner directionally intact but its measurement is corrupted by the pre-existing pretest thinking-budget artifact (`ctok=4096` → 0-line gate file; in draw-1's own log too) — follow-up: raise pretest `--max-tokens`/disable thinking for that role. Bolt second opinion: agrees on both single- and 5-draw (refuted dissent each time — misread class). Multi-draw harness: driver `--draw N` + scorer pooled `a_rate` (byte-identical single-draw path; TEST 1+2 PASS pre-fire). |
| **05** | **ARA** routing ablation (retrieval-first vs long-context fill; 3 arms × 4 confound conditions) | ~half day–1 day | **Protocol already staged** (`ara-routing-ablation-protocol.md`). |
| **a-1** | **Tier-2-Existence Test** (4 arms, 12 tasks × 3 seeds, matched budget) | **~15–25h, multi-session** | **Protocol now written** (`tier2-existence-ablation-protocol.md`). Highest *value* of the batch: it settles whether the D1 long-tail's use of debate is cost-justified at all. **A/B/C k-map frozen 2026-12-12** (`tier2-ablation/k_sizing_reference.json`: k 5→57, one-command fire-ready); pre-registered observation: at measured per-draw mean 952 tok, B spends ~32% of D's completion budget — the ±10% token band is not met (structurally cheaper arm); the decision-correctness gate (C vs D) is token-independent. Operator options at fire: (a) accept cheaper-arm [default] / (b) raise k-cap / (c) raise per-draw max_tokens. |
| **06** | 150-query retrieval battery (BGE-M3 default) | mostly CPU; cheap | Embedding + retrieval scoring; LLM-judging optional. **Lowest GPU cost in class B.** |
| **10** | ~35-action battery, sandbox 3-policy comparison | ~half day | Mechanical. |
| **13** | 3 arms (exact/semantic/fused) × 4 confound conditions + 5 judge metrics, named flip | ~1 day | Mechanical, pre-registered flips. |
| **14** | Unit-of-work compute-matched battery (cross-cutting + mid-run context-death, 5 metrics) | ~1 day | Mechanical. |
| **04** | **67-pass protocol** (persona set + evidence axis; Phase 0/1/2) | **~2–4 days** | Fully specified; biggest mechanical batch after a-1. |
| **16** | Spearman's ρ: local-30 vs SWE-bench-500 rankings across 3 configs | **heavy** (500×3 instances; multi-day even with the SWE-bench harness) | We have the harness infra (`swe_bench_pro_eval`); feasible but the most expensive B-class. |
| **20** | Verification-scheme ablation (invariants from 18/19 contracts; generated transition tests; per-fault regression locks) | medium | Design is execution-ready; depends on **18's inventory + 19's contracts** landing first (dependency, not blocker). |
| **02** | MES/SC/CR/DER metric battery with pre-declared flip rule | medium | Two falsifiable designs already merged in the adjudication. |
| **03** | **F6** test (transcript's load-bearing reconciliation role in recovery) | medium | Needs instrumentation of the recovery path in the test stack — a day of harness work before the burn. |
| **08** | 4-arm / 7-stratum compute-matched comparison (autonomy bounding) | **~2–3 days** (28 cells) | Fully specified; large. |
| **07** | Calibration-anchor measurement (the one unmeasured variable that collapses the GraphRAG choice) | small–medium | A measurement, not a full battery. |

## Class C — effectively NOT runnable here (human-dependent)

| Motion | Experiment | Blocker |
|---|---|---|
| **09** | A/B/A/B counterbalanced oversight-task **study** (presentation layer) | Requires human participants over repeated task conditions. One operator = n=1, self-biased; the counterbalance design cannot be satisfied. **Re-scope** to an n=1 signal (recorded as directional, not decisive) or defer. |
| **11** | **CMCU-B usability battery** (summary-first vs stream-first) | Same — human usability. The design question stands; the battery is not runnable. |
| **12** | **3-arm usability battery** (preference-scope UX) | Same. |

**Recommendation for C:** leave the verdicts as-is (they're correctly "EXPERIMENT REQUIRED,
provisional default stands"). Optionally run **n=1 directional pilots** on 09/11/12 when
there is spare CPU time (zero GPU if scripted against the packaged UI) — explicitly labeled
*n=1, directional, not the battery* — so the provisional defaults get *some* signal instead of
none. This respects the pre-committed design without pretending a solo operator is a panel.

## Class D — not runnable in this environment at all (external-world data)

| Motion | Experiment | Blocker |
|---|---|---|
| **ie-3** | Kura-Araxes-site **aDNA sample** showing CLV-related ancestry | New ancient-DNA sequencing — wet-lab, years-scale, external funding. |
| **ie-4** | New data to determine the Indo-Iranian transmission **mechanism** | New aDNA / archaeology datasets as they are published. |

**Recommendation for D:** nothing to do now. Both verdicts are already correctly scoped
("necessary node, mechanism open" / "comparative ranking, asymmetric evidence"). Set a
*data-watch*: the llm-news/research cron surface or a periodic literature check catches new
aDNA papers (e.g. Kura-Araxes site samples, Steppe-Periphery expansions); when one lands, the
pre-registered verdict-update path is to fold it into a short single-motion re-run (the
series' standard "evidence injection" pattern), not to re-debate the whole motion.

## Proposed fire order (when :8090 is free and the operator says GO)

1. **17 migration probe** — cheapest decisive burn; also exercises the pre-flight + watcher
   machinery end-to-end as a warm-up.
2. **06 retrieval battery** — mostly CPU, low contention.
3. **15** then **05 ARA** — both protocols already written; same day or consecutive.
4. **18 orphan_ratio 30-trial** — harness BUILT + trial 1 FIRED (2026-12-12). Trial 1
   (corrected for a NULL-unsafe read-path, commit `de10e57`) gives `orphan_ratio=0.125,
   in_flight=2` → directionally trips the (c) structured-primary branch (n=1). 29-trial
   round STAGED/HELD by operator decision (29h exclusive :8090). Fire-ready:
   12-pt pre-flight + `run-all --ack-full-length`. Unblocks 20.
5. **a-1 Tier-2-Existence Test** — the big one; schedule as a dedicated multi-session window
   (it answers whether tiers 2 exists at all, which re-contextualizes everything else).
6. **04 (67-pass)**, **13**, **14**, **10**, **08**, **02**, **03**, **07** — remaining
   mechanical batches, in whatever order GPU windows allow.
7. **16 (ρ vs SWE-bench-500)** — last; heaviest, and its value (config-selection calibration)
   is only needed once the platform choices above have converged.

**Summary counts:** 0 runnable now (zero-GPU) · 16 runnable with a GPU window (5 already
have written protocols: 15, 05, a-1, 18, and 17's reviewer probe) · 3 human-dependent
(re-scope to n=1 pilots or defer) · 2 external-data (watch, don't run).
