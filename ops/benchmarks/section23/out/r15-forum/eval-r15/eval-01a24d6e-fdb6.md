# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** c644c1f
- **Workflow version:** 1.0.0
- **Migrations (alembic head):** sdx_0013
- **Model mode (fake):** False
- **Search provider:** tavily
- **Global inference slots:** 1
- **Global tool slots:** 2
- **Library search mode:** fts
- **Model endpoint:** http://host.docker.internal:8090/v1
- **Model(s):** qwen3.8-27b-code
- **Server fingerprint(s):** llama.cpp
- **Capability suite version(s):** t7.1/7
- **Mode(s):** open_forum
- **Runs:** 5 (unsuccessful runs included)

> A ledger `supported` label is **not** objective truth (§23.2) — supported counts are ledger labels, not ground-truth correctness. Seeding does **not** prove deterministic live inference (§23.3).

## Arm: full (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 7353.783 (6743.363–8149.219) |  (6743.363–8149.219) | 7168.767, 6743.363, 8149.219 |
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
| forum_attention_hhi | 0.235 (0.039–0.418) |  (0.039–0.418) | 0.418, 0.247, 0.039 |
| forum_author_activity_gini | 0.355 (0.324–0.393) |  (0.324–0.393) | 0.393, 0.324, 0.347 |
| forum_author_count | 4.00 | 4–4 | 4, 4, 4 |
| forum_burst_score | 1.293 (1.200–1.429) |  (1.200–1.429) | 1.200, 1.429, 1.250 |
| forum_cross_cluster_exposure | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_disagreement_rate | 0.030 (0.000–0.091) |  (0.000–0.091) | 0.000, 0.091, 0.000 |
| forum_interaction_density | 0.026 (0.010–0.037) |  (0.010–0.037) | 0.032, 0.037, 0.010 |
| forum_interaction_edges | 1.67 | 1–2 | 2, 2, 1 |
| forum_lineage_homophily | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_modularity | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_neglected_questions | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_post_count | 73.33 | 54–103 | 63, 54, 103 |
| forum_stance_count | 7.00 | 4–11 | 6, 11, 4 |
| forum_stance_oppose | 0.33 | 0–1 | 0, 1, 0 |
| forum_stance_position_diversity | 0.455 (0.364–0.500) |  (0.364–0.500) | 0.500, 0.364, 0.500 |
| forum_stance_positions | 3.00 | 2–4 | 3, 4, 2 |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.014 (0.000–0.029) |  (0.000–0.029) | 0.012, 0.029, 0.000 |
| logical_decisions | 93.33 | 67–133 | 80, 67, 133 |
| model_calls_invalid_output | 1.00 | 0–2 | 1, 2, 0 |
| model_calls_ok | 90.00 | 61–133 | 76, 61, 133 |
| model_calls_total | 94.33 | 69–133 | 81, 69, 133 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 1.00 | 0–2 | 1, 2, 0 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 2376618.00 | 1778490–3212445 | 2138919, 1778490, 3212445 |
| tokens_out | 311994.33 | 256963–363189 | 315831, 256963, 363189 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 2688612.33 | 2035453–3575634 | 2454750, 2035453, 3575634 |
| tool_calls_failed | 0.00 | 0–0 | 0, 0, 0 |
| tool_calls_total | 9.67 | 4–18 | 7, 4, 18 |
| tool_failure_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| uncertain_dimensions | 0.00 | 0–0 | 0, 0, 0 |
| uncertain_max_tokens | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| unknown_usage_calls | 3.33 | 0–6 | 4, 6, 0 |
| unknown_usage_rate | 0.045 (0.000–0.087) |  (0.000–0.087) | 0.049, 0.087, 0.000 |
| wall_s | 7353.783 (6743.363–8149.219) |  (6743.363–8149.219) | 7168.767, 6743.363, 8149.219 |

## Arm: panel (1 run(s))

| metric | value |
|---|---|
| active_s | 3007.000 |
| assess_supported_rate | n/a |
| assessments_claims_not_supported | 0 |
| assessments_claims_partially_supported | 0 |
| assessments_claims_supported | 0 |
| assessments_claims_total | 0 |
| citations_exact | 0 |
| citations_normalized | 0 |
| citations_not_found | 0 |
| citations_total | 0 |
| disagreement_contested_preserved | 0 |
| disagreement_preservation_rate | n/a |
| domains_unique | 0 |
| finding_unsupported_rate | n/a |
| findings_contested | 0 |
| findings_supported | 0 |
| findings_supported_with_refs | 0 |
| findings_total | 0 |
| findings_unsupported | 0 |
| forum_attention_hhi | 0.250 |
| forum_author_activity_gini | 0.250 |
| forum_author_count | 4 |
| forum_burst_score | 1.000 |
| forum_cross_cluster_exposure | 0.000 |
| forum_disagreement_rate | 0.000 |
| forum_interaction_density | 0.086 |
| forum_interaction_edges | 3 |
| forum_lineage_homophily | 0.000 |
| forum_modularity | 0.000 |
| forum_neglected_questions | 0.000 |
| forum_post_count | 35 |
| forum_stance_count | 12 |
| forum_stance_oppose | 0 |
| forum_stance_position_diversity | 0.250 |
| forum_stance_positions | 3 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.025 |
| logical_decisions | 39 |
| model_calls_invalid_output | 1 |
| model_calls_ok | 39 |
| model_calls_total | 40 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 1 |
| shared_origin_max_citations | 0 |
| tokens_in | 936359 |
| tokens_out | 143445 |
| tokens_per_supported_finding | n/a |
| tokens_total | 1079804 |
| tool_calls_failed | 0 |
| tool_calls_total | 6 |
| tool_failure_rate | 0.000 |
| uncertain_dimensions | 0 |
| uncertain_max_tokens | 0.000 |
| unknown_usage_calls | 0 |
| unknown_usage_rate | 0.000 |
| wall_s | 3007.000 |

## Arm: solo (1 run(s))

| metric | value |
|---|---|
| active_s | 2706.358 |
| assess_supported_rate | n/a |
| assessments_claims_not_supported | 0 |
| assessments_claims_partially_supported | 0 |
| assessments_claims_supported | 0 |
| assessments_claims_total | 0 |
| citations_exact | 0 |
| citations_normalized | 0 |
| citations_not_found | 0 |
| citations_total | 0 |
| disagreement_contested_preserved | 0 |
| disagreement_preservation_rate | n/a |
| domains_unique | 0 |
| finding_unsupported_rate | n/a |
| findings_contested | 0 |
| findings_supported | 0 |
| findings_supported_with_refs | 0 |
| findings_total | 0 |
| findings_unsupported | 0 |
| forum_attention_hhi | 0.396 |
| forum_author_activity_gini | 0.327 |
| forum_author_count | 4 |
| forum_burst_score | 1.429 |
| forum_cross_cluster_exposure | 0.000 |
| forum_disagreement_rate | 0.000 |
| forum_interaction_density | 0.026 |
| forum_interaction_edges | 1 |
| forum_lineage_homophily | 0.000 |
| forum_modularity | 0.000 |
| forum_neglected_questions | 0.000 |
| forum_post_count | 39 |
| forum_stance_count | 5 |
| forum_stance_oppose | 0 |
| forum_stance_position_diversity | 0.600 |
| forum_stance_positions | 3 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.024 |
| logical_decisions | 41 |
| model_calls_invalid_output | 1 |
| model_calls_ok | 40 |
| model_calls_total | 42 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 1 |
| shared_origin_max_citations | 0 |
| tokens_in | 1011020 |
| tokens_out | 156062 |
| tokens_per_supported_finding | n/a |
| tokens_total | 1167082 |
| tool_calls_failed | 0 |
| tool_calls_total | 1 |
| tool_failure_rate | 0.000 |
| uncertain_dimensions | 0 |
| uncertain_max_tokens | 0.000 |
| unknown_usage_calls | 1 |
| unknown_usage_rate | 0.024 |
| wall_s | 2706.358 |

## Notes

- §19.2 GPU telemetry: NOT OBSERVED — the worker recorded zero gpu_samples for every run (NVML unavailable in this runtime — ADR-0049). Thermal monitoring was NOT active for this round; this must not be read as monitoring passing.
