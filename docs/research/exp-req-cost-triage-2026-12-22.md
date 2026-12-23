# EXP REQ cost triage — remaining 13 open rows (2026-12-22)

Fresh cost ranking for the 15 open Appendix A rows minus the 2
closed post-series in this pass's scope (03, 05, a-1) and the 4
fallback-closed (06, 15, 17, 18) — the original
`experiment-feasibility-triage.md` is a dated Dec 12–13 record;
its Class B table still lists closed rows as pending. This
addendum re-classifies only what remains open, using ground
truth verified this session where available; triage-era costs are
marked as such and must be re-verified before any fire.

## Open rows, ranked by cost-effectiveness (cheapest decisive first)

| Row | Experiment | Cost | Readiness (ground truth, 2026-12-22) |
|---|---|---|---|
| **01** | audit-cost A/B (thin vs full second opinion) | **2–4 h, CPU-only (:8092)** | **Design pre-registered** (`exp-req-01-design.md`); timing wrapper landed; only CPU gate (retry4) pending. |
| **07** | calibration-anchor measurement (collapses GraphRAG choice) | small–medium (triage-era) | A measurement, not a battery. Re-verify the anchor variable definition before scoping further. |
| **14** | unit-of-work compute-matched battery (cross-cutting + context-death, 5 metrics) | ~1 day (triage-era) | Mechanical per triage; no artifact audit done this session — re-verify. |
| **13** | 3 arms (exact/semantic/fused) × 4 confound conditions + 5 judge metrics | ~1 day (triage-era) | Mechanical, pre-registered flips per triage; no artifact audit done — re-verify. |
| **20** | verification-scheme ablation (invariants from 18/19 contracts) | medium (triage-era) | Dependency **cleared**: 18 and 19 are closed. Design execution-ready per triage; no artifact audit done. |
| **02** | MES/SC/CR/DER 4-arm ablation | medium (triage-era) | **Scoped** (`exp-req-02-scope.md`): design present, metric definitions unoperationalized, sealed arm needs platform change. |
| **10** | sandbox 3-policy (~35 actions) | ~half day burn (triage-era) | **Scoped** (`exp-req-10-01-scope.md`): no policy definitions, no scope-tracker model, no sandbox mechanism — design-first. |
| **04** | 67-pass protocol | **build ~1 day + burn 2–5 days** | **Scoped** (`exp-req-04-scope.md`): triage's "fully specified" is overstated — no task set, harness, rubric, or frozen cache exists. Phase 1.5 (~4 min) is the cheapest disambiguation. |
| **08** | 4-arm / 7-stratum compute-matched comparison (28 cells) | ~2–3 days (triage-era) | Triage claims "fully specified" — **unverified this session**; audit the adjudication before believing the ETA. |
| **16** | Spearman's ρ: local-30 vs SWE-bench-500 × 3 configs | **heaviest, multi-day** | Value (config-selection calibration) only needed once platform choices converge. Last. |
| **09** | A/B/A/B oversight-task study | human panel | Human-dependent (Class C). n=1 directional pilot only. |
| **11** | CMCU-B usability battery | human panel | Human-dependent (Class C). n=1 directional pilot only. |
| **12** | 3-arm preference-scope UX battery | human panel | Human-dependent (Class C). n=1 directional pilot only. |
| **ie-3** | Kura-Araxes aDNA sample (CLV ancestry) | external wet-lab | Data-watch only; years-scale. |
| **ie-4** | Indo-Iranian transmission mechanism data | external datasets | Data-watch only; as papers land. |

## Fire order implication

01 (when CPU frees) → 07/13/14/20 (verify-then-fire, ~1 day each)
→ 02 (after metric operationalization) → 10 (after design) → 04
(Phase 1.5 first) → 08 → 16 last. Human rows stay n=1 pilots;
ie-3/ie-4 stay on the data-watch.
