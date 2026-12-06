# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** ca890e2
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
| active_s | 5944.984 (4377.305–7528.928) |  (4377.305–7528.928) | 4377.305, 5928.718, 7528.928 |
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
| forum_attention_hhi | 0.316 (0.190–0.556) |  (0.190–0.556) | 0.190, 0.203, 0.556 |
| forum_author_activity_gini | 0.304 (0.278–0.346) |  (0.278–0.346) | 0.346, 0.288, 0.278 |
| forum_author_count | 4.00 | 4–4 | 4, 4, 4 |
| forum_burst_score | 1.120 (1.000–1.250) |  (1.000–1.250) | 1.250, 1.000, 1.111 |
| forum_cross_cluster_exposure | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_disagreement_rate | 0.178 (0.083–0.250) |  (0.083–0.250) | 0.200, 0.250, 0.083 |
| forum_interaction_density | 0.015 (0.011–0.019) |  (0.011–0.019) | 0.015, 0.011, 0.019 |
| forum_interaction_edges | 1.33 | 1–2 | 1, 1, 2 |
| forum_lineage_homophily | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_modularity | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_neglected_questions | 0.333 (0.000–1.000) |  (0.000–1.000) | 0.000, 0.000, 1.000 |
| forum_post_count | 88.67 | 68–106 | 68, 92, 106 |
| forum_stance_count | 8.33 | 5–12 | 5, 8, 12 |
| forum_stance_oppose | 1.33 | 1–2 | 1, 2, 1 |
| forum_stance_position_diversity | 0.369 (0.333–0.400) |  (0.333–0.400) | 0.400, 0.375, 0.333 |
| forum_stance_positions | 3.00 | 2–4 | 2, 3, 4 |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.060 (0.033–0.080) |  (0.033–0.080) | 0.067, 0.080, 0.033 |
| logical_decisions | 101.33 | 84–117 | 84, 103, 117 |
| model_calls_invalid_output | 6.33 | 4–9 | 6, 9, 4 |
| model_calls_ok | 100.67 | 84–115 | 84, 103, 115 |
| model_calls_total | 107.67 | 90–121 | 90, 112, 121 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 6.33 | 4–9 | 6, 9, 4 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 3026959.33 | 2451837–3438029 | 2451837, 3191012, 3438029 |
| tokens_out | 352346.67 | 274595–447012 | 274595, 335433, 447012 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 3379306.00 | 2726432–3885041 | 2726432, 3526445, 3885041 |
| tool_calls_failed | 0.00 | 0–0 | 0, 0, 0 |
| tool_calls_total | 2.00 | 1–3 | 1, 3, 2 |
| tool_failure_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| uncertain_dimensions | 0.00 | 0–0 | 0, 0, 0 |
| uncertain_max_tokens | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| unknown_usage_calls | 0.67 | 0–2 | 0, 0, 2 |
| unknown_usage_rate | 0.006 (0.000–0.017) |  (0.000–0.017) | 0.000, 0.000, 0.017 |
| wall_s | 5944.984 (4377.305–7528.928) |  (4377.305–7528.928) | 4377.305, 5928.718, 7528.928 |

## Arm: panel (1 run(s))

| metric | value |
|---|---|
| active_s | 5422.790 |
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
| forum_attention_hhi | 0.355 |
| forum_author_activity_gini | 0.290 |
| forum_author_count | 4 |
| forum_burst_score | 1.000 |
| forum_cross_cluster_exposure | 0.000 |
| forum_disagreement_rate | 0.000 |
| forum_interaction_density | 0.034 |
| forum_interaction_edges | 3 |
| forum_lineage_homophily | 0.000 |
| forum_modularity | 0.000 |
| forum_neglected_questions | 0.000 |
| forum_post_count | 88 |
| forum_stance_count | 12 |
| forum_stance_oppose | 0 |
| forum_stance_position_diversity | 0.167 |
| forum_stance_positions | 2 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.000 |
| logical_decisions | 98 |
| model_calls_invalid_output | 0 |
| model_calls_ok | 98 |
| model_calls_total | 98 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 0 |
| shared_origin_max_citations | 0 |
| tokens_in | 2291363 |
| tokens_out | 315931 |
| tokens_per_supported_finding | n/a |
| tokens_total | 2607294 |
| tool_calls_failed | 0 |
| tool_calls_total | 54 |
| tool_failure_rate | 0.000 |
| uncertain_dimensions | 0 |
| uncertain_max_tokens | 0.000 |
| unknown_usage_calls | 0 |
| unknown_usage_rate | 0.000 |
| wall_s | 5422.790 |

## Arm: solo (1 run(s))

| metric | value |
|---|---|
| active_s | 2706.367 |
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
| forum_attention_hhi | 0.500 |
| forum_author_activity_gini | 0.347 |
| forum_author_count | 4 |
| forum_burst_score | 1.500 |
| forum_cross_cluster_exposure | 0.000 |
| forum_disagreement_rate | 0.333 |
| forum_interaction_density | 0.028 |
| forum_interaction_edges | 1 |
| forum_lineage_homophily | 0.000 |
| forum_modularity | 0.000 |
| forum_neglected_questions | 0.000 |
| forum_post_count | 36 |
| forum_stance_count | 3 |
| forum_stance_oppose | 1 |
| forum_stance_position_diversity | 0.667 |
| forum_stance_positions | 2 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.024 |
| logical_decisions | 41 |
| model_calls_invalid_output | 1 |
| model_calls_ok | 41 |
| model_calls_total | 42 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 1 |
| shared_origin_max_citations | 0 |
| tokens_in | 1012941 |
| tokens_out | 168309 |
| tokens_per_supported_finding | n/a |
| tokens_total | 1181250 |
| tool_calls_failed | 0 |
| tool_calls_total | 2 |
| tool_failure_rate | 0.000 |
| uncertain_dimensions | 0 |
| uncertain_max_tokens | 0.000 |
| unknown_usage_calls | 0 |
| unknown_usage_rate | 0.000 |
| wall_s | 2706.367 |

## Notes

- §19.2 GPU telemetry: NOT OBSERVED — the worker recorded zero gpu_samples for every run (NVML unavailable in this runtime — ADR-0049). Thermal monitoring was NOT active for this round; this must not be read as monitoring passing.
