# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** 6517fd5
- **Model(s):** qwen3.8-27b-code
- **Server fingerprint(s):** llama.cpp
- **Capability suite version(s):** t7.1/5
- **Mode(s):** research
- **Runs:** 9 (unsuccessful runs included)

> A ledger `supported` label is **not** objective truth (§23.2) — supported counts are ledger labels, not ground-truth correctness. Seeding does **not** prove deterministic live inference (§23.3).

## Arm: full (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 945.706 (276.015–2168.208) |  (276.015–2168.208) | 2168.208, 276.015, 392.895 |
| assess_supported_rate | 0.571 |  | 0.571, n/a, n/a |
| assessments_claims_not_supported | 1.00 | 0–3 | 3, 0, 0 |
| assessments_claims_partially_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_supported | 1.33 | 0–4 | 4, 0, 0 |
| assessments_claims_total | 2.33 | 0–7 | 7, 0, 0 |
| citations_exact | 3.33 | 0–10 | 10, 0, 0 |
| citations_normalized | 0.33 | 0–1 | 1, 0, 0 |
| citations_not_found | 1.00 | 0–3 | 3, 0, 0 |
| citations_total | 4.67 | 0–14 | 14, 0, 0 |
| disagreement_contested_preserved | 1.00 | 0–2 | 2, 1, 0 |
| disagreement_preservation_rate | 0.833 (0.667–1.000) |  (0.667–1.000) | 0.667, 1.000, n/a |
| domains_unique | 1.00 | 0–3 | 3, 0, 0 |
| finding_unsupported_rate | 0.000 |  | 0.000, n/a, n/a |
| findings_contested | 1.00 | 0–2 | 2, 1, 0 |
| findings_supported | 0.33 | 0–1 | 1, 0, 0 |
| findings_supported_with_refs | 0.33 | 0–1 | 1, 0, 0 |
| findings_total | 1.33 | 0–3 | 3, 1, 0 |
| findings_unsupported | 0.00 | 0–0 | 0, 0, 0 |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.152 (0.108–0.200) |  (0.108–0.200) | 0.149, 0.200, 0.108 |
| logical_decisions | 42.33 | 34–57 | 57, 36, 34 |
| model_calls_invalid_output | 7.67 | 4–10 | 10, 9, 4 |
| model_calls_ok | 42.00 | 33–57 | 57, 36, 33 |
| model_calls_total | 49.67 | 37–67 | 67, 45, 37 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | 0.714 |  | 0.714, n/a, n/a |
| quote_normalized_rate | 0.071 |  | 0.071, n/a, n/a |
| quote_verified_rate | 0.786 |  | 0.786, n/a, n/a |
| repairs | 7.33 | 3–10 | 10, 9, 3 |
| shared_origin_max_citations | 2.67 | 0–8 | 8, 0, 0 |
| tokens_in | 638988.67 | 201656–1463770 | 1463770, 251540, 201656 |
| tokens_out | 64508.67 | 16699–146834 | 146834, 29993, 16699 |
| tokens_per_supported_finding | 1610604.000 |  | 1610604.000, n/a, n/a |
| tokens_total | 703497.33 | 218355–1610604 | 1610604, 281533, 218355 |
| tool_calls_failed | 18.00 | 0–28 | 0, 26, 28 |
| tool_calls_total | 27.33 | 16–33 | 16, 33, 33 |
| tool_failure_rate | 0.545 (0.000–0.848) |  (0.000–0.848) | 0.000, 0.788, 0.848 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| wall_s | 945.706 (276.015–2168.208) |  (276.015–2168.208) | 2168.208, 276.015, 392.895 |

**Non-clean outcomes (1):**
- `01a210ea-ca2b-7d98-817e-692e0cfa0b82` (repeat 3): state=awaiting_operator stop=synthesis_fallback invalid_rate=0.108

## Arm: panel_no_discussion (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 1513.848 (178.662–2435.724) |  (178.662–2435.724) | 178.662, 2435.724, 1927.156 |
| assess_supported_rate | 0.341 (0.182–0.500) |  (0.182–0.500) | n/a, 0.182, 0.500 |
| assessments_claims_not_supported | 2.67 | 0–6 | 0, 6, 2 |
| assessments_claims_partially_supported | 1.33 | 0–3 | 0, 3, 1 |
| assessments_claims_supported | 1.67 | 0–3 | 0, 2, 3 |
| assessments_claims_total | 5.67 | 0–11 | 0, 11, 6 |
| citations_exact | 9.33 | 0–21 | 0, 21, 7 |
| citations_normalized | 0.33 | 0–1 | 0, 1, 0 |
| citations_not_found | 4.33 | 0–11 | 0, 11, 2 |
| citations_total | 14.00 | 0–33 | 0, 33, 9 |
| disagreement_contested_preserved | 2.00 | 1–3 | 3, 2, 1 |
| disagreement_preservation_rate | 0.556 (0.333–1.000) |  (0.333–1.000) | 1.000, 0.333, 0.333 |
| domains_unique | 1.33 | 0–3 | 0, 3, 1 |
| finding_unsupported_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | n/a, 0.000, 0.000 |
| findings_contested | 2.00 | 1–3 | 3, 2, 1 |
| findings_supported | 2.00 | 0–4 | 0, 4, 2 |
| findings_supported_with_refs | 2.00 | 0–4 | 0, 4, 2 |
| findings_total | 4.00 | 3–6 | 3, 6, 3 |
| findings_unsupported | 0.00 | 0–0 | 0, 0, 0 |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.157 (0.143–0.185) |  (0.143–0.185) | 0.143, 0.145, 0.185 |
| logical_decisions | 49.67 | 36–59 | 36, 59, 54 |
| model_calls_invalid_output | 9.33 | 6–12 | 6, 10, 12 |
| model_calls_ok | 49.33 | 36–59 | 36, 59, 53 |
| model_calls_total | 58.67 | 42–69 | 42, 69, 65 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | 0.707 (0.636–0.778) |  (0.636–0.778) | n/a, 0.636, 0.778 |
| quote_normalized_rate | 0.015 (0.000–0.030) |  (0.000–0.030) | n/a, 0.030, 0.000 |
| quote_verified_rate | 0.722 (0.667–0.778) |  (0.667–0.778) | n/a, 0.667, 0.778 |
| repairs | 9.00 | 6–11 | 6, 10, 11 |
| shared_origin_max_citations | 7.00 | 0–12 | 0, 12, 9 |
| tokens_in | 965562.33 | 229171–1400354 | 229171, 1400354, 1267162 |
| tokens_out | 113982.67 | 18558–174347 | 18558, 174347, 149043 |
| tokens_per_supported_finding | 550888.875 (393675.250–708102.500) |  (393675.250–708102.500) | n/a, 393675.250, 708102.500 |
| tokens_total | 1079545.00 | 247729–1574701 | 247729, 1574701, 1416205 |
| tool_calls_failed | 9.00 | 0–23 | 23, 4, 0 |
| tool_calls_total | 24.00 | 11–35 | 35, 26, 11 |
| tool_failure_rate | 0.270 (0.000–0.657) |  (0.000–0.657) | 0.657, 0.154, 0.000 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| wall_s | 1513.848 (178.662–2435.724) |  (178.662–2435.724) | 178.662, 2435.724, 1927.156 |

## Arm: solo (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 233.381 (125.821–357.946) |  (125.821–357.946) | 357.946, 125.821, 216.376 |
| assess_supported_rate | n/a | n/a | n/a, n/a, n/a |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_partially_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_total | 0.00 | 0–0 | 0, 0, 0 |
| citations_exact | 0.00 | 0–0 | 0, 0, 0 |
| citations_normalized | 0.00 | 0–0 | 0, 0, 0 |
| citations_not_found | 0.00 | 0–0 | 0, 0, 0 |
| citations_total | 0.00 | 0–0 | 0, 0, 0 |
| disagreement_contested_preserved | 3.00 | 1–5 | 1, 3, 5 |
| disagreement_preservation_rate | 1.000 (1.000–1.000) |  (1.000–1.000) | 1.000, 1.000, 1.000 |
| domains_unique | 0.00 | 0–0 | 0, 0, 0 |
| finding_unsupported_rate | n/a | n/a | n/a, n/a, n/a |
| findings_contested | 3.00 | 1–5 | 1, 3, 5 |
| findings_supported | 0.00 | 0–0 | 0, 0, 0 |
| findings_supported_with_refs | 0.00 | 0–0 | 0, 0, 0 |
| findings_total | 3.00 | 1–5 | 1, 3, 5 |
| findings_unsupported | 0.00 | 0–0 | 0, 0, 0 |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.198 (0.143–0.250) |  (0.143–0.250) | 0.143, 0.250, 0.200 |
| logical_decisions | 24.00 | 24–24 | 24, 24, 24 |
| model_calls_invalid_output | 6.00 | 4–8 | 4, 8, 6 |
| model_calls_ok | 24.00 | 24–24 | 24, 24, 24 |
| model_calls_total | 30.00 | 28–32 | 28, 32, 30 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 6.00 | 4–8 | 4, 8, 6 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 164333.67 | 156120–173862 | 156120, 173862, 163019 |
| tokens_out | 16723.00 | 11939–19603 | 19603, 11939, 18627 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 181056.67 | 175723–185801 | 175723, 185801, 181646 |
| tool_calls_failed | 17.67 | 17–18 | 18, 18, 17 |
| tool_calls_total | 22.33 | 21–23 | 23, 23, 21 |
| tool_failure_rate | 0.792 (0.783–0.810) |  (0.783–0.810) | 0.783, 0.783, 0.810 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| wall_s | 233.381 (125.821–357.946) |  (125.821–357.946) | 357.946, 125.821, 216.376 |

## Notes

- Topic version: 1; code revision: 6517fd5.
- A ledger `supported` label is not objective truth (§23.2).
- Seeding does not prove deterministic live inference (§23.3).
