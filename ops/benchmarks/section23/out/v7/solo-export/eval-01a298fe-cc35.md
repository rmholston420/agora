# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** unknown
- **Workflow version:** 1.0.0
- **Migrations (alembic head):** f6cons
- **Model mode (fake):** False
- **Search provider:** tavily
- **Global inference slots:** 1
- **Global tool slots:** 2
- **Library search mode:** fts
- **Model endpoint:** http://host.docker.internal:8090/v1
- **Model(s):** mu_d
- **Server fingerprint(s):** llama.cpp
- **Capability suite version(s):** t7.1/7
- **Mode(s):** research
- **Runs:** 2 (unsuccessful runs included)

> A ledger `supported` label is **not** objective truth (§23.2) — supported counts are ledger labels, not ground-truth correctness. Seeding does **not** prove deterministic live inference (§23.3).

## Arm: solo (2 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 161.370 (130.590–192.149) |  (130.590–192.149) | 192.149, 130.590 |
| assess_supported_rate | n/a | n/a | n/a, n/a |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0 |
| assessments_claims_partially_supported | 0.00 | 0–0 | 0, 0 |
| assessments_claims_supported | 0.00 | 0–0 | 0, 0 |
| assessments_claims_total | 0.00 | 0–0 | 0, 0 |
| citations_exact | 0.00 | 0–0 | 0, 0 |
| citations_normalized | 0.00 | 0–0 | 0, 0 |
| citations_not_found | 0.00 | 0–0 | 0, 0 |
| citations_total | 0.00 | 0–0 | 0, 0 |
| disagreement_contested_preserved | 0.00 | 0–0 | 0, 0 |
| disagreement_preservation_rate | n/a | n/a | n/a, n/a |
| domains_unique | 0.00 | 0–0 | 0, 0 |
| finding_unsupported_rate | n/a | n/a | n/a, n/a |
| findings_contested | 0.00 | 0–0 | 0, 0 |
| findings_supported | 0.00 | 0–0 | 0, 0 |
| findings_supported_with_refs | 0.00 | 0–0 | 0, 0 |
| findings_total | 0.00 | 0–0 | 0, 0 |
| findings_unsupported | 0.00 | 0–0 | 0, 0 |
| forum_attention_hhi | n/a | n/a | n/a, n/a |
| forum_author_activity_gini | n/a | n/a | n/a, n/a |
| forum_author_count | n/a | n/a | n/a, n/a |
| forum_burst_score | n/a | n/a | n/a, n/a |
| forum_cross_cluster_exposure | n/a | n/a | n/a, n/a |
| forum_disagreement_rate | n/a | n/a | n/a, n/a |
| forum_interaction_density | n/a | n/a | n/a, n/a |
| forum_interaction_edges | n/a | n/a | n/a, n/a |
| forum_lineage_homophily | n/a | n/a | n/a, n/a |
| forum_modularity | n/a | n/a | n/a, n/a |
| forum_neglected_questions | n/a | n/a | n/a, n/a |
| forum_post_count | n/a | n/a | n/a, n/a |
| forum_stance_count | n/a | n/a | n/a, n/a |
| forum_stance_oppose | n/a | n/a | n/a, n/a |
| forum_stance_position_diversity | n/a | n/a | n/a, n/a |
| forum_stance_positions | n/a | n/a | n/a, n/a |
| gpu_max_power_w | n/a | n/a | n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0 |
| invalid_output_rate | 0.038 (0.000–0.077) |  (0.000–0.077) | 0.077, 0.000 |
| logical_decisions | 24.00 | 24–24 | 24, 24 |
| model_calls_invalid_output | 1.00 | 0–2 | 2, 0 |
| model_calls_ok | 24.00 | 24–24 | 24, 24 |
| model_calls_total | 25.00 | 24–26 | 26, 24 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a |
| repairs | 1.00 | 0–2 | 2, 0 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0 |
| tokens_in | 264178.50 | 226140–302217 | 302217, 226140 |
| tokens_out | 6568.00 | 6283–6853 | 6853, 6283 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a |
| tokens_total | 270746.50 | 232423–309070 | 309070, 232423 |
| tool_calls_failed | 7.50 | 0–15 | 0, 15 |
| tool_calls_total | 24.00 | 24–24 | 24, 24 |
| tool_failure_rate | 0.312 (0.000–0.625) |  (0.000–0.625) | 0.000, 0.625 |
| uncertain_dimensions | 0.00 | 0–0 | 0, 0 |
| uncertain_max_tokens | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000 |
| wall_s | 161.370 (130.590–192.149) |  (130.590–192.149) | 192.149, 130.590 |

## Notes

- §19.2 GPU telemetry: NOT OBSERVED — the worker recorded zero gpu_samples for every run (NVML unavailable in this runtime — ADR-0049). Thermal monitoring was NOT active for this round; this must not be read as monitoring passing.
