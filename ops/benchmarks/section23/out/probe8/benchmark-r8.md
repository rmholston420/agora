# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** db48850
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
- **Runs:** 1 (unsuccessful runs included)

> A ledger `supported` label is **not** objective truth (§23.2) — supported counts are ledger labels, not ground-truth correctness. Seeding does **not** prove deterministic live inference (§23.3).

## Arm: solo (1 run(s))

| metric | value |
|---|---|
| active_s | 692.389 |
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
| forum_attention_hhi | n/a |
| forum_author_activity_gini | n/a |
| forum_author_count | n/a |
| forum_burst_score | n/a |
| forum_cross_cluster_exposure | n/a |
| forum_disagreement_rate | n/a |
| forum_interaction_density | n/a |
| forum_interaction_edges | n/a |
| forum_lineage_homophily | n/a |
| forum_modularity | n/a |
| forum_neglected_questions | n/a |
| forum_post_count | n/a |
| forum_stance_count | n/a |
| forum_stance_oppose | n/a |
| forum_stance_position_diversity | n/a |
| forum_stance_positions | n/a |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.000 |
| logical_decisions | 21 |
| model_calls_invalid_output | 0 |
| model_calls_ok | 19 |
| model_calls_total | 21 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 0 |
| shared_origin_max_citations | 0 |
| tokens_in | 139424 |
| tokens_out | 8812 |
| tokens_per_supported_finding | n/a |
| tokens_total | 148236 |
| tool_calls_failed | 0 |
| tool_calls_total | 15 |
| tool_failure_rate | 0.000 |
| uncertain_dimensions | 1 |
| uncertain_max_tokens | 46307.000 |
| unknown_usage_calls | 2 |
| unknown_usage_rate | 0.095 |
| wall_s | 692.389 |

## Notes

- Topic version: 1; code revision: db48850.
- A ledger `supported` label is not objective truth (§23.2).
- Seeding does not prove deterministic live inference (§23.3).
- §19.2 GPU telemetry: NOT OBSERVED — the worker recorded zero gpu_samples for every run (NVML unavailable in this runtime — ADR-0049). Thermal monitoring was NOT active for this round; this must not be read as monitoring passing.
