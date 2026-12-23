# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** fa65921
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
| active_s | 640.455 (432.012–745.179) |  (432.012–745.179) | 745.179, 744.173, 432.012 |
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
| invalid_output_rate | 0.147 (0.103–0.182) |  (0.103–0.182) | 0.158, 0.182, 0.103 |
| logical_decisions | 34.33 | 32–36 | 32, 36, 35 |
| model_calls_invalid_output | 6.00 | 4–8 | 6, 8, 4 |
| model_calls_ok | 34.00 | 31–36 | 31, 36, 35 |
| model_calls_total | 40.33 | 38–44 | 38, 44, 39 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 6.00 | 4–8 | 6, 8, 4 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 312069.33 | 283833–337833 | 283833, 337833, 314542 |
| tokens_out | 36623.33 | 25894–42621 | 41355, 42621, 25894 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 348692.67 | 325188–380454 | 325188, 380454, 340436 |
| tool_calls_failed | 0.00 | 0–0 | 0, 0, 0 |
| tool_calls_total | 34.00 | 31–36 | 31, 36, 35 |
| tool_failure_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| uncertain_dimensions | 0.33 | 0–1 | 1, 0, 0 |
| uncertain_max_tokens | 7224.667 (0.000–21674.000) |  (0.000–21674.000) | 21674.000, 0.000, 0.000 |
| unknown_usage_calls | 0.33 | 0–1 | 1, 0, 0 |
| unknown_usage_rate | 0.009 (0.000–0.026) |  (0.000–0.026) | 0.026, 0.000, 0.000 |
| wall_s | 640.455 (432.012–745.179) |  (432.012–745.179) | 745.179, 744.173, 432.012 |

## Arm: panel_no_discussion (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 1330.840 (448.629–2003.206) |  (448.629–2003.206) | 448.629, 1540.683, 2003.206 |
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
| invalid_output_rate | 0.151 (0.132–0.175) |  (0.132–0.175) | 0.146, 0.175, 0.132 |
| logical_decisions | 33.67 | 33–35 | 35, 33, 33 |
| model_calls_invalid_output | 6.00 | 5–7 | 6, 7, 5 |
| model_calls_ok | 33.00 | 32–35 | 35, 32, 32 |
| model_calls_total | 39.67 | 38–41 | 41, 40, 38 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 6.00 | 5–7 | 6, 7, 5 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 298653.00 | 285970–320158 | 320158, 289831, 285970 |
| tokens_out | 31112.00 | 9578–72641 | 11117, 72641, 9578 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 329765.00 | 295548–362472 | 331275, 362472, 295548 |
| tool_calls_failed | 0.33 | 0–1 | 1, 0, 0 |
| tool_calls_total | 32.67 | 32–34 | 34, 32, 32 |
| tool_failure_rate | 0.010 (0.000–0.029) |  (0.000–0.029) | 0.029, 0.000, 0.000 |
| uncertain_dimensions | 0.67 | 0–1 | 0, 1, 1 |
| uncertain_max_tokens | 14654.667 (0.000–23243.000) |  (0.000–23243.000) | 0.000, 23243.000, 20721.000 |
| unknown_usage_calls | 0.67 | 0–1 | 0, 1, 1 |
| unknown_usage_rate | 0.017 (0.000–0.026) |  (0.000–0.026) | 0.000, 0.025, 0.026 |
| wall_s | 1330.840 (448.629–2003.206) |  (448.629–2003.206) | 448.629, 1540.683, 2003.206 |

**Non-clean outcomes (1):**
- `01a29b9d-f898-7dee-856d-cb4c1be475af` (repeat 3): state=failed stop=detached_room invalid_rate=0.132

## Arm: solo (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 607.164 (479.889–782.208) |  (479.889–782.208) | 559.394, 782.208, 479.889 |
| assess_supported_rate | n/a | n/a | n/a, n/a, n/a |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_partially_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_total | 0.00 | 0–0 | 0, 0, 0 |
| citations_exact | 0.00 | 0–0 | 0, 0, 0 |
| citations_normalized | 0.00 | 0–0 | 0, 0, 0 |
| citations_not_found | 0.00 | 0–0 | 0, 0, 0 |
| citations_total | 0.00 | 0–0 | 0, 0, 0 |
| disagreement_contested_preserved | 1.00 | 0–3 | 0, 3, 0 |
| disagreement_preservation_rate | 1.000 |  | n/a, 1.000, n/a |
| domains_unique | 0.00 | 0–0 | 0, 0, 0 |
| finding_unsupported_rate | n/a | n/a | n/a, n/a, n/a |
| findings_contested | 1.00 | 0–3 | 0, 3, 0 |
| findings_supported | 0.00 | 0–0 | 0, 0, 0 |
| findings_supported_with_refs | 0.00 | 0–0 | 0, 0, 0 |
| findings_total | 1.00 | 0–3 | 0, 3, 0 |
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
| invalid_output_rate | 0.074 (0.000–0.111) |  (0.000–0.111) | 0.111, 0.000, 0.111 |
| logical_decisions | 23.67 | 23–24 | 24, 23, 24 |
| model_calls_invalid_output | 2.00 | 0–3 | 3, 0, 3 |
| model_calls_ok | 23.33 | 22–24 | 24, 22, 24 |
| model_calls_total | 25.67 | 23–27 | 27, 23, 27 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 2.00 | 0–3 | 3, 0, 3 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 184122.00 | 155335–199872 | 199872, 155335, 197159 |
| tokens_out | 22876.67 | 6701–39015 | 39015, 6701, 22914 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 206998.67 | 162036–238887 | 238887, 162036, 220073 |
| tool_calls_failed | 0.00 | 0–0 | 0, 0, 0 |
| tool_calls_total | 23.00 | 21–24 | 24, 21, 24 |
| tool_failure_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| uncertain_dimensions | 0.33 | 0–1 | 0, 1, 0 |
| uncertain_max_tokens | 8059.667 (0.000–24179.000) |  (0.000–24179.000) | 0.000, 24179.000, 0.000 |
| unknown_usage_calls | 0.33 | 0–1 | 0, 1, 0 |
| unknown_usage_rate | 0.014 (0.000–0.043) |  (0.000–0.043) | 0.000, 0.043, 0.000 |
| wall_s | 607.164 (479.889–782.208) |  (479.889–782.208) | 559.394, 782.208, 479.889 |

## Notes

- Topic version: 1; code revision: fa65921.
- A ledger `supported` label is not objective truth (§23.2).
- Seeding does not prove deterministic live inference (§23.3).
- §19.2 GPU telemetry: NOT OBSERVED — the worker recorded zero gpu_samples for every run (NVML unavailable in this runtime — ADR-0049). Thermal monitoring was NOT active for this round; this must not be read as monitoring passing.
