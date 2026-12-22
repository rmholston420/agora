# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** bac192f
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
| active_s | 319.297 (311.485–332.548) |  (311.485–332.548) | 311.485, 332.548, 313.857 |
| assess_supported_rate | n/a | n/a | n/a, n/a, n/a |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_partially_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_total | 0.00 | 0–0 | 0, 0, 0 |
| citations_exact | 0.00 | 0–0 | 0, 0, 0 |
| citations_normalized | 0.00 | 0–0 | 0, 0, 0 |
| citations_not_found | 0.00 | 0–0 | 0, 0, 0 |
| citations_total | 0.00 | 0–0 | 0, 0, 0 |
| disagreement_contested_preserved | 0.00 | 0–0 | 0, 0, 0 |
| disagreement_preservation_rate | n/a | n/a | n/a, n/a, n/a |
| domains_unique | 0.00 | 0–0 | 0, 0, 0 |
| finding_unsupported_rate | n/a | n/a | n/a, n/a, n/a |
| findings_contested | 0.00 | 0–0 | 0, 0, 0 |
| findings_supported | 0.00 | 0–0 | 0, 0, 0 |
| findings_supported_with_refs | 0.00 | 0–0 | 0, 0, 0 |
| findings_total | 0.00 | 0–0 | 0, 0, 0 |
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
| invalid_output_rate | 0.117 (0.054–0.163) |  (0.054–0.163) | 0.054, 0.163, 0.133 |
| logical_decisions | 32.33 | 26–36 | 35, 36, 26 |
| model_calls_invalid_output | 4.33 | 2–7 | 2, 7, 4 |
| model_calls_ok | 30.67 | 21–36 | 35, 36, 21 |
| model_calls_total | 36.67 | 30–43 | 37, 43, 30 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 4.33 | 2–7 | 2, 7, 4 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 262501.33 | 184450–330854 | 272200, 330854, 184450 |
| tokens_out | 8861.33 | 6478–10674 | 9432, 10674, 6478 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 271362.67 | 190928–341528 | 281632, 341528, 190928 |
| tool_calls_failed | 0.67 | 0–1 | 1, 1, 0 |
| tool_calls_total | 30.67 | 21–36 | 35, 36, 21 |
| tool_failure_rate | 0.019 (0.000–0.029) |  (0.000–0.029) | 0.029, 0.028, 0.000 |
| uncertain_dimensions | 0.33 | 0–1 | 0, 0, 1 |
| uncertain_max_tokens | 37143.333 (0.000–111430.000) |  (0.000–111430.000) | 0.000, 0.000, 111430.000 |
| unknown_usage_calls | 1.67 | 0–5 | 0, 0, 5 |
| unknown_usage_rate | 0.056 (0.000–0.167) |  (0.000–0.167) | 0.000, 0.000, 0.167 |
| wall_s | 319.297 (311.485–332.548) |  (311.485–332.548) | 311.485, 332.548, 313.857 |

## Arm: panel_no_discussion (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 459.357 (387.597–597.071) |  (387.597–597.071) | 393.404, 597.071, 387.597 |
| assess_supported_rate | n/a | n/a | n/a, n/a, n/a |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_partially_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_total | 0.00 | 0–0 | 0, 0, 0 |
| citations_exact | 0.00 | 0–0 | 0, 0, 0 |
| citations_normalized | 0.00 | 0–0 | 0, 0, 0 |
| citations_not_found | 0.00 | 0–0 | 0, 0, 0 |
| citations_total | 0.00 | 0–0 | 0, 0, 0 |
| disagreement_contested_preserved | 0.00 | 0–0 | 0, 0, 0 |
| disagreement_preservation_rate | n/a | n/a | n/a, n/a, n/a |
| domains_unique | 0.00 | 0–0 | 0, 0, 0 |
| finding_unsupported_rate | n/a | n/a | n/a, n/a, n/a |
| findings_contested | 0.00 | 0–0 | 0, 0, 0 |
| findings_supported | 0.00 | 0–0 | 0, 0, 0 |
| findings_supported_with_refs | 0.00 | 0–0 | 0, 0, 0 |
| findings_total | 0.00 | 0–0 | 0, 0, 0 |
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
| invalid_output_rate | 0.174 (0.143–0.217) |  (0.143–0.217) | 0.217, 0.163, 0.143 |
| logical_decisions | 36.00 | 36–36 | 36, 36, 36 |
| model_calls_invalid_output | 7.67 | 6–10 | 10, 7, 6 |
| model_calls_ok | 36.00 | 36–36 | 36, 36, 36 |
| model_calls_total | 43.67 | 42–46 | 46, 43, 42 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 7.67 | 6–10 | 10, 7, 6 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 333556.33 | 317249–352483 | 352483, 330937, 317249 |
| tokens_out | 38121.00 | 27373–44169 | 44169, 42821, 27373 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 371677.33 | 344622–396652 | 396652, 373758, 344622 |
| tool_calls_failed | 0.67 | 0–1 | 1, 0, 1 |
| tool_calls_total | 35.67 | 35–36 | 35, 36, 36 |
| tool_failure_rate | 0.019 (0.000–0.029) |  (0.000–0.029) | 0.029, 0.000, 0.028 |
| uncertain_dimensions | 0.00 | 0–0 | 0, 0, 0 |
| uncertain_max_tokens | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| wall_s | 459.357 (387.597–597.071) |  (387.597–597.071) | 393.404, 597.071, 387.597 |

## Arm: solo (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 350.458 (310.668–395.175) |  (310.668–395.175) | 345.531, 310.668, 395.175 |
| assess_supported_rate | n/a | n/a | n/a, n/a, n/a |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_partially_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_total | 0.00 | 0–0 | 0, 0, 0 |
| citations_exact | 0.00 | 0–0 | 0, 0, 0 |
| citations_normalized | 0.00 | 0–0 | 0, 0, 0 |
| citations_not_found | 0.00 | 0–0 | 0, 0, 0 |
| citations_total | 0.00 | 0–0 | 0, 0, 0 |
| disagreement_contested_preserved | 0.33 | 0–1 | 0, 0, 1 |
| disagreement_preservation_rate | 1.000 |  | n/a, n/a, 1.000 |
| domains_unique | 0.00 | 0–0 | 0, 0, 0 |
| finding_unsupported_rate | n/a | n/a | n/a, n/a, n/a |
| findings_contested | 0.33 | 0–1 | 0, 0, 1 |
| findings_supported | 0.00 | 0–0 | 0, 0, 0 |
| findings_supported_with_refs | 0.00 | 0–0 | 0, 0, 0 |
| findings_total | 0.33 | 0–1 | 0, 0, 1 |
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
| invalid_output_rate | 0.109 (0.043–0.172) |  (0.043–0.172) | 0.172, 0.043, 0.111 |
| logical_decisions | 23.33 | 22–24 | 24, 22, 24 |
| model_calls_invalid_output | 3.00 | 1–5 | 5, 1, 3 |
| model_calls_ok | 23.33 | 22–24 | 24, 22, 24 |
| model_calls_total | 26.33 | 23–29 | 29, 23, 27 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 3.00 | 1–5 | 5, 1, 3 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 196158.67 | 164737–226805 | 226805, 164737, 196934 |
| tokens_out | 34221.00 | 22919–39876 | 39876, 22919, 39868 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 230379.67 | 187656–266681 | 266681, 187656, 236802 |
| tool_calls_failed | 0.00 | 0–0 | 0, 0, 0 |
| tool_calls_total | 23.00 | 22–24 | 24, 22, 23 |
| tool_failure_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| uncertain_dimensions | 0.00 | 0–0 | 0, 0, 0 |
| uncertain_max_tokens | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| wall_s | 350.458 (310.668–395.175) |  (310.668–395.175) | 345.531, 310.668, 395.175 |

## Notes

- §19.2 GPU telemetry: NOT OBSERVED — the worker recorded zero gpu_samples for every run (NVML unavailable in this runtime — ADR-0049). Thermal monitoring was NOT active for this round; this must not be read as monitoring passing.
