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

| Motion | Experiment | Why it runs now |
|---|---|---|
| **18** | Workflow **inventory** (classify existing workflows; settle the PRIMARY default for a new unclassified workflow) | Pure classification of the existing workflow corpus + the 19 contract. No model calls needed to *enumerate*; at most cheap classification passes. **The cheapest open item in the whole series and it closes a named unresolved question (motion 18's PRIMARY default).** |

## Class B — mechanical agent runs; fire-ready or near, need an exclusive :8090 window

Ranked by cost-effectiveness (GPU-hours ÷ decisive-ness):

| Motion | Experiment | Rough cost | Readiness |
|---|---|---|---|
| **17** | Compute-matched **3-arm migration probe** on one real module | ~3–5h | Reviewer produced the probe; spec the module, fire. **Cheapest decisive B-class.** |
| **15** | Independent-verification vs self-declared success (minimum decisive test) | ~half a day | **Protocol already written** (`motion15-completion-gate-ablation-protocol.md`). |
| **05** | **ARA** routing ablation (retrieval-first vs long-context fill; 3 arms × 4 confound conditions) | ~half day–1 day | **Protocol already staged** (`ara-routing-ablation-protocol.md`). |
| **a-1** | **Tier-2-Existence Test** (4 arms, 12 tasks × 3 seeds, matched budget) | **~15–25h, multi-session** | **Protocol now written** (`tier2-existence-ablation-protocol.md`). Highest *value* of the batch: it settles whether the D1 long-tail's use of debate is cost-justified at all. |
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

1. **18 inventory** — now, zero GPU (closes its own question + unblocks 20).
2. **17 migration probe** — cheapest decisive burn; also exercises the pre-flight + watcher
   machinery end-to-end as a warm-up.
3. **06 retrieval battery** — mostly CPU, low contention.
4. **15** then **05 ARA** — both protocols already written; same day or consecutive.
5. **a-1 Tier-2-Existence Test** — the big one; schedule as a dedicated multi-session window
   (it answers whether tiers 2 exists at all, which re-contextualizes everything else).
6. **04 (67-pass)**, **13**, **14**, **10**, **08**, **02**, **03**, **07** — remaining
   mechanical batches, in whatever order GPU windows allow.
7. **16 (ρ vs SWE-bench-500)** — last; heaviest, and its value (config-selection calibration)
   is only needed once the platform choices above have converged.

**Summary counts:** 1 runnable now (zero-GPU) · 15 runnable with a GPU window (4 already
have written protocols: 15, 05, a-1, and 18's spec pending) · 3 human-dependent (re-scope to
n=1 pilots or defer) · 2 external-data (watch, don't run).
