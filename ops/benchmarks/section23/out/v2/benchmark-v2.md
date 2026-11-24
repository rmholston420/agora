# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** 077ea7f
- **Model(s):** qwen3.8-27b-code
- **Server fingerprint(s):** llama.cpp
- **Capability suite version(s):** t7.1/5
- **Mode(s):** research
- **Runs:** 3 (unsuccessful runs included)

> A ledger `supported` label is **not** objective truth (§23.2) — supported counts are ledger labels, not ground-truth correctness. Seeding does **not** prove deterministic live inference (§23.3).

## Arm: full (1 run(s))

| metric | value |
|---|---|
| active_s | 2151.658 |
| assess_supported_rate | 0.462 |
| assessments_claims_not_supported | 4 |
| assessments_claims_partially_supported | 3 |
| assessments_claims_supported | 6 |
| assessments_claims_total | 13 |
| citations_exact | 0 |
| citations_normalized | 0 |
| citations_not_found | 0 |
| citations_total | 0 |
| disagreement_contested_preserved | 5 |
| disagreement_preservation_rate | 0.833 |
| domains_unique | 0 |
| finding_unsupported_rate | 0.000 |
| findings_contested | 5 |
| findings_supported | 1 |
| findings_supported_with_refs | 1 |
| findings_total | 6 |
| findings_unsupported | 0 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.130 |
| logical_decisions | 60 |
| model_calls_invalid_output | 9 |
| model_calls_ok | 60 |
| model_calls_total | 69 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 9 |
| shared_origin_max_citations | 0 |
| tokens_in | 1428922 |
| tokens_out | 178540 |
| tokens_per_supported_finding | 1607462.000 |
| tokens_total | 1607462 |
| tool_calls_failed | 0 |
| tool_calls_total | 24 |
| tool_failure_rate | 0.000 |
| unknown_usage_calls | 0 |
| unknown_usage_rate | 0.000 |
| wall_s | 2151.658 |

## Arm: panel_no_discussion (1 run(s))

| metric | value |
|---|---|
| active_s | 1933.768 |
| assess_supported_rate | 0.571 |
| assessments_claims_not_supported | 0 |
| assessments_claims_partially_supported | 3 |
| assessments_claims_supported | 4 |
| assessments_claims_total | 7 |
| citations_exact | 0 |
| citations_normalized | 0 |
| citations_not_found | 0 |
| citations_total | 0 |
| disagreement_contested_preserved | 2 |
| disagreement_preservation_rate | 0.500 |
| domains_unique | 0 |
| finding_unsupported_rate | 0.000 |
| findings_contested | 2 |
| findings_supported | 2 |
| findings_supported_with_refs | 2 |
| findings_total | 4 |
| findings_unsupported | 0 |
| gpu_max_power_w | n/a |
| gpu_max_temp_c | n/a |
| gpu_max_vram | n/a |
| gpu_sample_coverage | n/a |
| gpu_samples | 0 |
| gpu_thermal_holds | 0 |
| invalid_output_rate | 0.091 |
| logical_decisions | 60 |
| model_calls_invalid_output | 6 |
| model_calls_ok | 60 |
| model_calls_total | 66 |
| paused_s | 0.000 |
| quote_exact_rate | n/a |
| quote_normalized_rate | n/a |
| quote_verified_rate | n/a |
| repairs | 6 |
| shared_origin_max_citations | 0 |
| tokens_in | 946747 |
| tokens_out | 183970 |
| tokens_per_supported_finding | 565358.500 |
| tokens_total | 1130717 |
| tool_calls_failed | 0 |
| tool_calls_total | 26 |
| tool_failure_rate | 0.000 |
| unknown_usage_calls | 0 |
| unknown_usage_rate | 0.000 |
| wall_s | 1933.768 |

## Arm: solo (1 run(s))

| metric | value |
|---|---|
| active_s | 1681.663 |
| assess_supported_rate | 0.333 |
| assessments_claims_not_supported | 0 |
| assessments_claims_partially_supported | 6 |
| assessments_claims_supported | 3 |
| assessments_claims_total | 9 |
| citations_exact | 9 |
| citations_normalized | 1 |
| citations_not_found | 0 |
| citations_total | 10 |
| disagreement_contested_preserved | 1 |
| disagreement_preservation_rate | 0.333 |
| domains_unique | 2 |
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
| invalid_output_rate | 0.149 |
| logical_decisions | 40 |
| model_calls_invalid_output | 7 |
| model_calls_ok | 40 |
| model_calls_total | 47 |
| paused_s | 0.000 |
| quote_exact_rate | 0.900 |
| quote_normalized_rate | 0.100 |
| quote_verified_rate | 1.000 |
| repairs | 7 |
| shared_origin_max_citations | 8 |
| tokens_in | 848635 |
| tokens_out | 133298 |
| tokens_per_supported_finding | 490966.500 |
| tokens_total | 981933 |
| tool_calls_failed | 2 |
| tool_calls_total | 15 |
| tool_failure_rate | 0.133 |
| unknown_usage_calls | 0 |
| unknown_usage_rate | 0.000 |
| wall_s | 1681.663 |

## Notes

- Topic version: 1; code revision: 077ea7f.
- A ledger `supported` label is not objective truth (§23.2).
- Seeding does not prove deterministic live inference (§23.3).
