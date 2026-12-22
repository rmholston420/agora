# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** ad17202
- **Workflow version:** 1.0.0
- **Migrations (alembic head):** f6cons
- **Model mode (fake):** True
- **Search provider:** searxng
- **Global inference slots:** 1
- **Global tool slots:** 2
- **Library search mode:** fts
- **Model endpoint:** http://127.0.0.1:8090/v1
- **Model(s):** mu_d
- **Server fingerprint(s):** llama.cpp
- **Capability suite version(s):** t7.1/7
- **Mode(s):** research
- **Runs:** 9 (unsuccessful runs included)

> A ledger `supported` label is **not** objective truth (§23.2) — supported counts are ledger labels, not ground-truth correctness. Seeding does **not** prove deterministic live inference (§23.3).

## Arm: full (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 1009.211 (921.795–1094.788) |  (921.795–1094.788) | 1011.048, 921.795, 1094.788 |
| assess_supported_rate | 0.605 (0.400–0.932) |  (0.400–0.932) | 0.485, 0.932, 0.400 |
| assessments_claims_not_supported | 3.00 | 0–8 | 0, 1, 8 |
| assessments_claims_partially_supported | 13.33 | 4–19 | 17, 4, 19 |
| assessments_claims_supported | 34.00 | 16–68 | 16, 68, 18 |
| assessments_claims_total | 50.33 | 33–73 | 33, 73, 45 |
| citations_exact | 21.33 | 20–24 | 20, 20, 24 |
| citations_normalized | 0.00 | 0–0 | 0, 0, 0 |
| citations_not_found | 0.00 | 0–0 | 0, 0, 0 |
| citations_total | 21.33 | 20–24 | 20, 20, 24 |
| disagreement_contested_preserved | 2.00 | 2–2 | 2, 2, 2 |
| disagreement_preservation_rate | 0.667 (0.667–0.667) |  (0.667–0.667) | 0.667, 0.667, 0.667 |
| domains_unique | 1.00 | 1–1 | 1, 1, 1 |
| finding_unsupported_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| findings_contested | 2.00 | 2–2 | 2, 2, 2 |
| findings_supported | 1.00 | 1–1 | 1, 1, 1 |
| findings_supported_with_refs | 1.00 | 1–1 | 1, 1, 1 |
| findings_total | 3.00 | 3–3 | 3, 3, 3 |
| findings_unsupported | 0.00 | 0–0 | 0, 0, 0 |
| forum_attention_hhi | n/a | n/a | n/a, n/a, n/a |
| forum_author_activity_gini | n/a | n/a | n/a, n/a, n/a |
| forum_author_count | n/a | n/a | n/a, n/a, n/a |
| forum_burst_score | n/a | n/a | n/a, n/a, n/a |
| forum_cross_cluster_exposure | n/a | n/a | n/a, n/a, n/a |
| forum_disagreement_rate | n/a | n/a | n/a, n/a, n/a |
| forum_interaction_density | n/a | n/a | n/a, n/a, n/a |
| forum_interaction_edges | n/a | n/a | n/a, n/a, n/a |
| forum_lineage_homophily | n/a | n/a | n/a, n/a, n/a |
| forum_modularity | n/a | n/a | n/a, n/a, n/a |
| forum_neglected_questions | n/a | n/a | n/a, n/a, n/a |
| forum_post_count | n/a | n/a | n/a, n/a, n/a |
| forum_stance_count | n/a | n/a | n/a, n/a, n/a |
| forum_stance_oppose | n/a | n/a | n/a, n/a, n/a |
| forum_stance_position_diversity | n/a | n/a | n/a, n/a, n/a |
| forum_stance_positions | n/a | n/a | n/a, n/a, n/a |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.080 (0.066–0.093) |  (0.066–0.093) | 0.066, 0.093, 0.080 |
| logical_decisions | 81.33 | 78–85 | 85, 78, 81 |
| model_calls_invalid_output | 7.00 | 6–8 | 6, 8, 7 |
| model_calls_ok | 81.33 | 78–85 | 85, 78, 81 |
| model_calls_total | 88.33 | 86–91 | 91, 86, 88 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | 1.000 (1.000–1.000) |  (1.000–1.000) | 1.000, 1.000, 1.000 |
| quote_normalized_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_verified_rate | 1.000 (1.000–1.000) |  (1.000–1.000) | 1.000, 1.000, 1.000 |
| repairs | 7.00 | 6–8 | 6, 8, 7 |
| shared_origin_max_citations | 18.00 | 16–20 | 20, 16, 18 |
| tokens_in | 822396.33 | 786478–842535 | 842535, 786478, 838176 |
| tokens_out | 88729.00 | 82434–99051 | 99051, 84702, 82434 |
| tokens_per_supported_finding | 911125.333 (871180.000–941586.000) |  (871180.000–941586.000) | 941586.000, 871180.000, 920610.000 |
| tokens_total | 911125.33 | 871180–941586 | 941586, 871180, 920610 |
| tool_calls_failed | 1.67 | 0–4 | 1, 0, 4 |
| tool_calls_total | 36.00 | 23–43 | 23, 43, 42 |
| tool_failure_rate | 0.046 (0.000–0.095) |  (0.000–0.095) | 0.043, 0.000, 0.095 |
| uncertain_dimensions | 0.00 | 0–0 | 0, 0, 0 |
| uncertain_max_tokens | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| wall_s | 1009.211 (921.795–1094.788) |  (921.795–1094.788) | 1011.048, 921.795, 1094.788 |

## Arm: panel_no_discussion (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 1711.001 (1281.163–2552.622) |  (1281.163–2552.622) | 1281.163, 2552.622, 1299.219 |
| assess_supported_rate | 0.681 (0.521–0.780) |  (0.521–0.780) | 0.780, 0.521, 0.742 |
| assessments_claims_not_supported | 5.00 | 2–7 | 6, 2, 7 |
| assessments_claims_partially_supported | 11.33 | 3–21 | 3, 21, 10 |
| assessments_claims_supported | 35.33 | 25–49 | 32, 25, 49 |
| assessments_claims_total | 51.67 | 41–66 | 41, 48, 66 |
| citations_exact | 26.33 | 19–30 | 30, 19, 30 |
| citations_normalized | 0.33 | 0–1 | 0, 0, 1 |
| citations_not_found | 0.67 | 0–1 | 1, 0, 1 |
| citations_total | 27.33 | 19–32 | 31, 19, 32 |
| disagreement_contested_preserved | 1.67 | 1–3 | 3, 1, 1 |
| disagreement_preservation_rate | 0.528 (0.333–0.750) |  (0.333–0.750) | 0.750, 0.500, 0.333 |
| domains_unique | 1.00 | 1–1 | 1, 1, 1 |
| finding_unsupported_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| findings_contested | 1.67 | 1–3 | 3, 1, 1 |
| findings_supported | 1.33 | 1–2 | 1, 1, 2 |
| findings_supported_with_refs | 1.33 | 1–2 | 1, 1, 2 |
| findings_total | 3.00 | 2–4 | 4, 2, 3 |
| findings_unsupported | 0.00 | 0–0 | 0, 0, 0 |
| forum_attention_hhi | n/a | n/a | n/a, n/a, n/a |
| forum_author_activity_gini | n/a | n/a | n/a, n/a, n/a |
| forum_author_count | n/a | n/a | n/a, n/a, n/a |
| forum_burst_score | n/a | n/a | n/a, n/a, n/a |
| forum_cross_cluster_exposure | n/a | n/a | n/a, n/a, n/a |
| forum_disagreement_rate | n/a | n/a | n/a, n/a, n/a |
| forum_interaction_density | n/a | n/a | n/a, n/a, n/a |
| forum_interaction_edges | n/a | n/a | n/a, n/a, n/a |
| forum_lineage_homophily | n/a | n/a | n/a, n/a, n/a |
| forum_modularity | n/a | n/a | n/a, n/a, n/a |
| forum_neglected_questions | n/a | n/a | n/a, n/a, n/a |
| forum_post_count | n/a | n/a | n/a, n/a, n/a |
| forum_stance_count | n/a | n/a | n/a, n/a, n/a |
| forum_stance_oppose | n/a | n/a | n/a, n/a, n/a |
| forum_stance_position_diversity | n/a | n/a | n/a, n/a, n/a |
| forum_stance_positions | n/a | n/a | n/a, n/a, n/a |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.073 (0.060–0.082) |  (0.060–0.082) | 0.060, 0.082, 0.078 |
| logical_decisions | 80.00 | 78–83 | 79, 78, 83 |
| model_calls_invalid_output | 6.33 | 5–7 | 5, 7, 7 |
| model_calls_ok | 79.67 | 77–83 | 79, 77, 83 |
| model_calls_total | 86.33 | 84–90 | 84, 85, 90 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | 0.968 (0.938–1.000) |  (0.938–1.000) | 0.968, 1.000, 0.938 |
| quote_normalized_rate | 0.010 (0.000–0.031) |  (0.000–0.031) | 0.000, 0.000, 0.031 |
| quote_verified_rate | 0.979 (0.968–1.000) |  (0.968–1.000) | 0.968, 1.000, 0.969 |
| repairs | 6.33 | 5–7 | 5, 7, 7 |
| shared_origin_max_citations | 20.00 | 19–21 | 20, 19, 21 |
| tokens_in | 807065.67 | 759135–876891 | 785171, 759135, 876891 |
| tokens_out | 89098.33 | 73030–119925 | 73030, 74340, 119925 |
| tokens_per_supported_finding | 730028.000 (498408.000–858201.000) |  (498408.000–858201.000) | 858201.000, 833475.000, 498408.000 |
| tokens_total | 896164.00 | 833475–996816 | 858201, 833475, 996816 |
| tool_calls_failed | 1.67 | 0–3 | 3, 2, 0 |
| tool_calls_total | 38.00 | 36–40 | 36, 38, 40 |
| tool_failure_rate | 0.045 (0.000–0.083) |  (0.000–0.083) | 0.083, 0.053, 0.000 |
| uncertain_dimensions | 0.33 | 0–1 | 0, 1, 0 |
| uncertain_max_tokens | 9862.667 (0.000–29588.000) |  (0.000–29588.000) | 0.000, 29588.000, 0.000 |
| unknown_usage_calls | 0.33 | 0–1 | 0, 1, 0 |
| unknown_usage_rate | 0.004 (0.000–0.012) |  (0.000–0.012) | 0.000, 0.012, 0.000 |
| wall_s | 1711.001 (1281.163–2552.622) |  (1281.163–2552.622) | 1281.163, 2552.622, 1299.219 |

## Arm: solo (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 972.394 (925.448–1044.875) |  (925.448–1044.875) | 1044.875, 925.448, 946.860 |
| assess_supported_rate | 0.838 (0.727–1.000) |  (0.727–1.000) | 1.000, 0.727, 0.786 |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_partially_supported | 3.00 | 0–6 | 0, 6, 3 |
| assessments_claims_supported | 14.00 | 11–16 | 15, 16, 11 |
| assessments_claims_total | 17.00 | 14–22 | 15, 22, 14 |
| citations_exact | 8.00 | 7–9 | 7, 8, 9 |
| citations_normalized | 0.33 | 0–1 | 0, 1, 0 |
| citations_not_found | 0.00 | 0–0 | 0, 0, 0 |
| citations_total | 8.33 | 7–9 | 7, 9, 9 |
| disagreement_contested_preserved | 2.00 | 2–2 | 2, 2, 2 |
| disagreement_preservation_rate | 0.667 (0.667–0.667) |  (0.667–0.667) | 0.667, 0.667, 0.667 |
| domains_unique | 1.00 | 1–1 | 1, 1, 1 |
| finding_unsupported_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| findings_contested | 2.00 | 2–2 | 2, 2, 2 |
| findings_supported | 1.00 | 1–1 | 1, 1, 1 |
| findings_supported_with_refs | 1.00 | 1–1 | 1, 1, 1 |
| findings_total | 3.00 | 3–3 | 3, 3, 3 |
| findings_unsupported | 0.00 | 0–0 | 0, 0, 0 |
| forum_attention_hhi | n/a | n/a | n/a, n/a, n/a |
| forum_author_activity_gini | n/a | n/a | n/a, n/a, n/a |
| forum_author_count | n/a | n/a | n/a, n/a, n/a |
| forum_burst_score | n/a | n/a | n/a, n/a, n/a |
| forum_cross_cluster_exposure | n/a | n/a | n/a, n/a, n/a |
| forum_disagreement_rate | n/a | n/a | n/a, n/a, n/a |
| forum_interaction_density | n/a | n/a | n/a, n/a, n/a |
| forum_interaction_edges | n/a | n/a | n/a, n/a, n/a |
| forum_lineage_homophily | n/a | n/a | n/a, n/a, n/a |
| forum_modularity | n/a | n/a | n/a, n/a, n/a |
| forum_neglected_questions | n/a | n/a | n/a, n/a, n/a |
| forum_post_count | n/a | n/a | n/a, n/a, n/a |
| forum_stance_count | n/a | n/a | n/a, n/a, n/a |
| forum_stance_oppose | n/a | n/a | n/a, n/a, n/a |
| forum_stance_position_diversity | n/a | n/a | n/a, n/a, n/a |
| forum_stance_positions | n/a | n/a | n/a, n/a, n/a |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.108 (0.102–0.117) |  (0.102–0.117) | 0.104, 0.117, 0.102 |
| logical_decisions | 46.67 | 43–53 | 43, 53, 44 |
| model_calls_invalid_output | 5.67 | 5–7 | 5, 7, 5 |
| model_calls_ok | 46.67 | 43–53 | 43, 53, 44 |
| model_calls_total | 52.33 | 48–60 | 48, 60, 49 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | 0.963 (0.889–1.000) |  (0.889–1.000) | 1.000, 0.889, 1.000 |
| quote_normalized_rate | 0.037 (0.000–0.111) |  (0.000–0.111) | 0.000, 0.111, 0.000 |
| quote_verified_rate | 1.000 (1.000–1.000) |  (1.000–1.000) | 1.000, 1.000, 1.000 |
| repairs | 5.67 | 5–7 | 5, 7, 5 |
| shared_origin_max_citations | 7.33 | 5–9 | 5, 8, 9 |
| tokens_in | 433047.00 | 413671–466705 | 418765, 466705, 413671 |
| tokens_out | 51895.33 | 43754–61102 | 50830, 61102, 43754 |
| tokens_per_supported_finding | 484942.333 (457425.000–527807.000) |  (457425.000–527807.000) | 469595.000, 527807.000, 457425.000 |
| tokens_total | 484942.33 | 457425–527807 | 469595, 527807, 457425 |
| tool_calls_failed | 1.33 | 0–2 | 0, 2, 2 |
| tool_calls_total | 21.33 | 21–22 | 21, 22, 21 |
| tool_failure_rate | 0.062 (0.000–0.095) |  (0.000–0.095) | 0.000, 0.091, 0.095 |
| uncertain_dimensions | 0.00 | 0–0 | 0, 0, 0 |
| uncertain_max_tokens | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| wall_s | 972.394 (925.448–1044.875) |  (925.448–1044.875) | 1044.875, 925.448, 946.860 |

## Notes

- Topic version: 1; code revision: ad17202.
- A ledger `supported` label is not objective truth (§23.2).
- Seeding does not prove deterministic live inference (§23.3).
- §19.2 GPU telemetry: NOT OBSERVED — the worker recorded zero gpu_samples for every run (NVML unavailable in this runtime — ADR-0049). Thermal monitoring was NOT active for this round; this must not be read as monitoring passing.
