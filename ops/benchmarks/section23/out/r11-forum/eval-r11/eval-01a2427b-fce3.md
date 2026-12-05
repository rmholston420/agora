# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** d26050a
- **Workflow version:** 1.0.0
- **Migrations (alembic head):** sdx_0012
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
| active_s | 6248.460 (5497.727–7293.982) |  (5497.727–7293.982) | 5497.727, 5953.672, 7293.982 |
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
| forum_attention_hhi | 0.153 (0.100–0.256) |  (0.100–0.256) | 0.256, 0.100, 0.104 |
| forum_author_activity_gini | 0.303 (0.293–0.315) |  (0.293–0.315) | 0.293, 0.300, 0.315 |
| forum_author_count | 4.00 | 4–4 | 4, 4, 4 |
| forum_burst_score | 1.179 (1.143–1.250) |  (1.143–1.250) | 1.143, 1.143, 1.250 |
| forum_cross_cluster_exposure | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_disagreement_rate | 0.044 (0.000–0.133) |  (0.000–0.133) | 0.000, 0.000, 0.133 |
| forum_interaction_density | 0.026 (0.011–0.054) |  (0.011–0.054) | 0.014, 0.011, 0.054 |
| forum_interaction_edges | 2.33 | 1–5 | 1, 1, 5 |
| forum_lineage_homophily | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_modularity | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_neglected_questions | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| forum_post_count | 84.00 | 69–93 | 69, 90, 93 |
| forum_stance_count | 7.00 | 1–15 | 1, 5, 15 |
| forum_stance_oppose | 0.67 | 0–2 | 0, 0, 2 |
| forum_stance_position_diversity | 0.533 (0.200–1.000) |  (0.200–1.000) | 1.000, 0.400, 0.200 |
| forum_stance_positions | 2.00 | 1–3 | 1, 2, 3 |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.162 (0.080–0.265) |  (0.080–0.265) | 0.080, 0.140, 0.265 |
| logical_decisions | 94.00 | 92–97 | 93, 92, 97 |
| model_calls_invalid_output | 19.33 | 8–35 | 8, 15, 35 |
| model_calls_ok | 93.67 | 92–97 | 92, 92, 97 |
| model_calls_total | 113.00 | 100–132 | 100, 107, 132 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 19.00 | 7–35 | 7, 15, 35 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 3292030.33 | 2156504–4268841 | 2156504, 3450746, 4268841 |
| tokens_out | 435447.33 | 304883–565433 | 304883, 436026, 565433 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 3727477.67 | 2461387–4834274 | 2461387, 3886772, 4834274 |
| tool_calls_failed | 0.00 | 0–0 | 0, 0, 0 |
| tool_calls_total | 6.33 | 2–12 | 12, 5, 2 |
| tool_failure_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| uncertain_dimensions | 0.00 | 0–0 | 0, 0, 0 |
| uncertain_max_tokens | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| wall_s | 6248.460 (5497.727–7293.982) |  (5497.727–7293.982) | 5497.727, 5953.672, 7293.982 |

## Arm: panel (1 run(s))

| metric | value |
|---|---|
| active_s | 5452.670 |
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
| forum_attention_hhi | 0.531 |
| forum_author_activity_gini | 0.288 |
| forum_author_count | 4 |
| forum_burst_score | 1.333 |
| forum_cross_cluster_exposure | 0.000 |
| forum_disagreement_rate | 0.000 |
| forum_interaction_density | 0.038 |
| forum_interaction_edges | 2 |
| forum_lineage_homophily | 0.000 |
| forum_modularity | 0.000 |
| forum_neglected_questions | 0.000 |
| forum_post_count | 53 |
| forum_stance_count | 11 |
| forum_stance_oppose | 0 |
| forum_stance_position_diversity | 0.273 |
| forum_stance_positions | 3 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.123 |
| logical_decisions | 64 |
| model_calls_invalid_output | 9 |
| model_calls_ok | 64 |
| model_calls_total | 73 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 9 |
| shared_origin_max_citations | 0 |
| tokens_in | 2042911 |
| tokens_out | 326733 |
| tokens_per_supported_finding | n/a |
| tokens_total | 2369644 |
| tool_calls_failed | 0 |
| tool_calls_total | 16 |
| tool_failure_rate | 0.000 |
| uncertain_dimensions | 0 |
| uncertain_max_tokens | 0.000 |
| unknown_usage_calls | 0 |
| unknown_usage_rate | 0.000 |
| wall_s | 5452.670 |

## Arm: solo (1 run(s))

| metric | value |
|---|---|
| active_s | 2706.329 |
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
| forum_author_activity_gini | 0.346 |
| forum_author_count | 4 |
| forum_burst_score | 1.500 |
| forum_cross_cluster_exposure | 0.000 |
| forum_disagreement_rate | 0.500 |
| forum_interaction_density | 0.038 |
| forum_interaction_edges | 1 |
| forum_lineage_homophily | 0.000 |
| forum_modularity | 0.000 |
| forum_neglected_questions | 0.000 |
| forum_post_count | 26 |
| forum_stance_count | 2 |
| forum_stance_oppose | 1 |
| forum_stance_position_diversity | 1.000 |
| forum_stance_positions | 2 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.097 |
| logical_decisions | 28 |
| model_calls_invalid_output | 3 |
| model_calls_ok | 27 |
| model_calls_total | 31 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 3 |
| shared_origin_max_citations | 0 |
| tokens_in | 761522 |
| tokens_out | 112998 |
| tokens_per_supported_finding | n/a |
| tokens_total | 874520 |
| tool_calls_failed | 0 |
| tool_calls_total | 0 |
| tool_failure_rate | n/a |
| uncertain_dimensions | 0 |
| uncertain_max_tokens | 0.000 |
| unknown_usage_calls | 1 |
| unknown_usage_rate | 0.032 |
| wall_s | 2706.329 |

## Notes

- §19.2 GPU telemetry: NOT OBSERVED — the worker recorded zero gpu_samples for every run (NVML unavailable in this runtime — ADR-0049). Thermal monitoring was NOT active for this round; this must not be read as monitoring passing.
