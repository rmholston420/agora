# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** f14d630
- **Model(s):** qwen3.8-27b-code
- **Server fingerprint(s):** llama.cpp
- **Capability suite version(s):** t7.1/5
- **Mode(s):** research
- **Runs:** 3 (unsuccessful runs included)

> A ledger `supported` label is **not** objective truth (§23.2) — supported counts are ledger labels, not ground-truth correctness. Seeding does **not** prove deterministic live inference (§23.3).

## Arm: full (1 run(s))

| metric | value |
|---|---|
| active_s | 1674.583 |
| assess_supported_rate | 0.111 |
| assessments_claims_not_supported | 0 |
| assessments_claims_partially_supported | 8 |
| assessments_claims_supported | 1 |
| assessments_claims_total | 9 |
| citations_exact | 0 |
| citations_normalized | 0 |
| citations_not_found | 0 |
| citations_total | 0 |
| disagreement_contested_preserved | 1 |
| disagreement_preservation_rate | 0.333 |
| domains_unique | 0 |
| finding_unsupported_rate | 0.000 |
| findings_contested | 1 |
| findings_supported | 2 |
| findings_supported_with_refs | 2 |
| findings_total | 3 |
| findings_unsupported | 0 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.194 |
| logical_decisions | 55 |
| model_calls_invalid_output | 13 |
| model_calls_ok | 54 |
| model_calls_total | 67 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 12 |
| shared_origin_max_citations | 0 |
| tokens_in | 652142 |
| tokens_out | 92423 |
| tokens_per_supported_finding | 372282.500 |
| tokens_total | 744565 |
| tool_calls_failed | 9 |
| tool_calls_total | 39 |
| tool_failure_rate | 0.231 |
| unknown_usage_calls | 0 |
| unknown_usage_rate | 0.000 |
| wall_s | 1674.583 |

## Arm: panel_no_discussion (1 run(s))

| metric | value |
|---|---|
| active_s | 1032.847 |
| assess_supported_rate | n/a |
| assessments_claims_not_supported | 0 |
| assessments_claims_partially_supported | 0 |
| assessments_claims_supported | 0 |
| assessments_claims_total | 0 |
| citations_exact | 0 |
| citations_normalized | 0 |
| citations_not_found | 0 |
| citations_total | 0 |
| disagreement_contested_preserved | 4 |
| disagreement_preservation_rate | 1.000 |
| domains_unique | 0 |
| finding_unsupported_rate | n/a |
| findings_contested | 4 |
| findings_supported | 0 |
| findings_supported_with_refs | 0 |
| findings_total | 4 |
| findings_unsupported | 0 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.143 |
| logical_decisions | 36 |
| model_calls_invalid_output | 6 |
| model_calls_ok | 36 |
| model_calls_total | 42 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 6 |
| shared_origin_max_citations | 0 |
| tokens_in | 267413 |
| tokens_out | 39479 |
| tokens_per_supported_finding | n/a |
| tokens_total | 306892 |
| tool_calls_failed | 13 |
| tool_calls_total | 30 |
| tool_failure_rate | 0.433 |
| unknown_usage_calls | 0 |
| unknown_usage_rate | 0.000 |
| wall_s | 1032.847 |

## Arm: solo (1 run(s))

| metric | value |
|---|---|
| active_s | 954.019 |
| assess_supported_rate | 0.667 |
| assessments_claims_not_supported | 0 |
| assessments_claims_partially_supported | 3 |
| assessments_claims_supported | 6 |
| assessments_claims_total | 9 |
| citations_exact | 0 |
| citations_normalized | 0 |
| citations_not_found | 0 |
| citations_total | 0 |
| disagreement_contested_preserved | 1 |
| disagreement_preservation_rate | 1.000 |
| domains_unique | 0 |
| finding_unsupported_rate | n/a |
| findings_contested | 1 |
| findings_supported | 0 |
| findings_supported_with_refs | 0 |
| findings_total | 1 |
| findings_unsupported | 0 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.111 |
| logical_decisions | 40 |
| model_calls_invalid_output | 5 |
| model_calls_ok | 40 |
| model_calls_total | 45 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 5 |
| shared_origin_max_citations | 0 |
| tokens_in | 322227 |
| tokens_out | 82581 |
| tokens_per_supported_finding | n/a |
| tokens_total | 404808 |
| tool_calls_failed | 1 |
| tool_calls_total | 16 |
| tool_failure_rate | 0.062 |
| unknown_usage_calls | 0 |
| unknown_usage_rate | 0.000 |
| wall_s | 954.019 |

## Notes

- Topic version: 1; code revision: f14d630.
- Serial arms on a single :8090 slot (no cross-arm queue time in wall).
- A ledger `supported` label is not objective truth (section 23.2).
- Seeding does not prove deterministic live inference (section 23.3).
- GPU telemetry unavailable in this deployment (ADR-0049 gap 2): gpu_* are 'not observed'; the report states missing coverage per 19.2.
