# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** 45dea27 (image-verified tree; see clean-round.log)
- **Model(s):** qwen3.8-27b-code
- **Server fingerprint(s):** llama.cpp
- **Capability suite version(s):** t7.1/5
- **Mode(s):** research
- **Runs:** 9 (unsuccessful runs included)

> A ledger `supported` label is **not** objective truth (§23.2) — supported counts are ledger labels, not ground-truth correctness. Seeding does **not** prove deterministic live inference (§23.3).

## Arm: full (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 2163.080 (1987.330–2482.813) |  (1987.330–2482.813) | 2482.813, 1987.330, 2019.098 |
| assess_supported_rate | 0.734 (0.312–1.000) |  (0.312–1.000) | 0.312, 0.889, 1.000 |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_partially_supported | 4.00 | 0–11 | 11, 1, 0 |
| assessments_claims_supported | 6.00 | 5–8 | 5, 8, 5 |
| assessments_claims_total | 10.00 | 5–16 | 16, 9, 5 |
| citations_exact | 7.00 | 6–9 | 9, 6, 6 |
| citations_normalized | 0.33 | 0–1 | 0, 0, 1 |
| citations_not_found | 4.00 | 2–6 | 4, 6, 2 |
| citations_total | 11.33 | 9–13 | 13, 12, 9 |
| disagreement_contested_preserved | 1.00 | 0–2 | 1, 0, 2 |
| disagreement_preservation_rate | 0.433 (0.200–0.667) |  (0.200–0.667) | 0.200, n/a, 0.667 |
| domains_unique | 1.33 | 1–2 | 2, 1, 1 |
| finding_unsupported_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, n/a, 0.000 |
| findings_contested | 1.00 | 0–2 | 1, 0, 2 |
| findings_supported | 1.67 | 0–4 | 4, 0, 1 |
| findings_supported_with_refs | 1.67 | 0–4 | 4, 0, 1 |
| findings_total | 2.67 | 0–5 | 5, 0, 3 |
| findings_unsupported | 0.00 | 0–0 | 0, 0, 0 |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.111 (0.093–0.143) |  (0.093–0.143) | 0.143, 0.098, 0.093 |
| logical_decisions | 53.33 | 49–56 | 55, 56, 49 |
| model_calls_invalid_output | 6.67 | 5–9 | 9, 6, 5 |
| model_calls_ok | 52.67 | 49–55 | 54, 55, 49 |
| model_calls_total | 59.33 | 54–63 | 63, 61, 54 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | 0.620 (0.500–0.692) |  (0.500–0.692) | 0.692, 0.500, 0.667 |
| quote_normalized_rate | 0.037 (0.000–0.111) |  (0.000–0.111) | 0.000, 0.000, 0.111 |
| quote_verified_rate | 0.657 (0.500–0.778) |  (0.500–0.778) | 0.692, 0.500, 0.778 |
| repairs | 6.00 | 5–8 | 8, 5, 5 |
| shared_origin_max_citations | 10.00 | 9–12 | 9, 12, 9 |
| tokens_in | 1324597.33 | 639242–1902424 | 639242, 1432126, 1902424 |
| tokens_out | 171763.67 | 139162–197445 | 139162, 197445, 178684 |
| tokens_per_supported_finding | 1137854.500 (194601.000–2081108.000) |  (194601.000–2081108.000) | 194601.000, n/a, 2081108.000 |
| tokens_total | 1496361.00 | 778404–2081108 | 778404, 1629571, 2081108 |
| tool_calls_failed | 0.00 | 0–0 | 0, 0, 0 |
| tool_calls_total | 12.67 | 5–26 | 26, 7, 5 |
| tool_failure_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| wall_s | 2163.080 (1987.330–2482.813) |  (1987.330–2482.813) | 2482.813, 1987.330, 2019.098 |

**Non-clean outcomes (1):**
- `01a2131e-86a5-72d7-86bd-a232ad48810a` (repeat 2): state=awaiting_operator stop=synthesis_fallback invalid_rate=0.098

## Arm: panel_no_discussion (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 3092.147 (1927.726–4190.592) |  (1927.726–4190.592) | 4190.592, 1927.726, 3158.123 |
| assess_supported_rate | 0.350 (0.200–0.500) |  (0.200–0.500) | 0.200, n/a, 0.500 |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_partially_supported | 2.00 | 0–4 | 4, 0, 2 |
| assessments_claims_supported | 1.00 | 0–2 | 1, 0, 2 |
| assessments_claims_total | 3.00 | 0–5 | 5, 0, 4 |
| citations_exact | 3.00 | 0–6 | 3, 0, 6 |
| citations_normalized | 0.33 | 0–1 | 0, 0, 1 |
| citations_not_found | 2.67 | 0–5 | 3, 0, 5 |
| citations_total | 6.00 | 0–12 | 6, 0, 12 |
| disagreement_contested_preserved | 0.67 | 0–2 | 0, 0, 2 |
| disagreement_preservation_rate | 0.333 |  | n/a, n/a, 0.333 |
| domains_unique | 1.00 | 0–2 | 1, 0, 2 |
| finding_unsupported_rate | 0.000 |  | n/a, n/a, 0.000 |
| findings_contested | 0.67 | 0–2 | 0, 0, 2 |
| findings_supported | 1.33 | 0–4 | 0, 0, 4 |
| findings_supported_with_refs | 1.33 | 0–4 | 0, 0, 4 |
| findings_total | 2.00 | 0–6 | 0, 0, 6 |
| findings_unsupported | 0.00 | 0–0 | 0, 0, 0 |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.089 (0.048–0.143) |  (0.048–0.143) | 0.048, 0.077, 0.143 |
| logical_decisions | 33.33 | 12–48 | 40, 12, 48 |
| model_calls_invalid_output | 3.67 | 1–8 | 2, 1, 8 |
| model_calls_ok | 28.00 | 4–48 | 32, 4, 48 |
| model_calls_total | 37.00 | 13–56 | 42, 13, 56 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | 0.500 (0.500–0.500) |  (0.500–0.500) | 0.500, n/a, 0.500 |
| quote_normalized_rate | 0.042 (0.000–0.083) |  (0.000–0.083) | 0.000, n/a, 0.083 |
| quote_verified_rate | 0.542 (0.500–0.583) |  (0.500–0.583) | 0.500, n/a, 0.583 |
| repairs | 3.67 | 1–8 | 2, 1, 8 |
| shared_origin_max_citations | 3.33 | 0–6 | 4, 0, 6 |
| tokens_in | 396393.67 | 35088–834877 | 319216, 35088, 834877 |
| tokens_out | 55789.00 | 3790–105049 | 58528, 3790, 105049 |
| tokens_per_supported_finding | 234981.500 |  | n/a, n/a, 234981.500 |
| tokens_total | 452182.67 | 38878–939926 | 377744, 38878, 939926 |
| tool_calls_failed | 0.00 | 0–0 | 0, 0, 0 |
| tool_calls_total | 19.33 | 4–28 | 26, 4, 28 |
| tool_failure_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| unknown_usage_calls | 5.33 | 0–8 | 8, 8, 0 |
| unknown_usage_rate | 0.269 (0.000–0.615) |  (0.000–0.615) | 0.190, 0.615, 0.000 |
| wall_s | 3092.147 (1927.726–4190.592) |  (1927.726–4190.592) | 4190.592, 1927.726, 3158.123 |

**Non-clean outcomes (2):**
- `01a21269-976c-7bbc-85a9-32a83e80a6b9` (repeat 1): state=awaiting_operator stop=synthesis_fallback invalid_rate=0.048
- `01a212a9-f48a-74e4-8755-e269dd735cb7` (repeat 2): state=awaiting_operator stop=synthesis_fallback invalid_rate=0.077

## Arm: solo (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 1680.145 (620.142–2421.456) |  (620.142–2421.456) | 1998.837, 620.142, 2421.456 |
| assess_supported_rate | 0.917 (0.833–1.000) |  (0.833–1.000) | 0.833, n/a, 1.000 |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_partially_supported | 0.67 | 0–2 | 2, 0, 0 |
| assessments_claims_supported | 5.00 | 0–10 | 10, 0, 5 |
| assessments_claims_total | 5.67 | 0–12 | 12, 0, 5 |
| citations_exact | 6.33 | 0–11 | 11, 0, 8 |
| citations_normalized | 0.33 | 0–1 | 0, 0, 1 |
| citations_not_found | 1.67 | 0–3 | 2, 0, 3 |
| citations_total | 8.33 | 0–13 | 13, 0, 12 |
| disagreement_contested_preserved | 2.33 | 1–5 | 1, 5, 1 |
| disagreement_preservation_rate | 0.500 (0.250–1.000) |  (0.250–1.000) | 0.250, 1.000, 0.250 |
| domains_unique | 1.00 | 0–2 | 2, 0, 1 |
| finding_unsupported_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, n/a, 0.000 |
| findings_contested | 2.33 | 1–5 | 1, 5, 1 |
| findings_supported | 2.00 | 0–3 | 3, 0, 3 |
| findings_supported_with_refs | 2.00 | 0–3 | 3, 0, 3 |
| findings_total | 4.33 | 4–5 | 4, 5, 4 |
| findings_unsupported | 0.00 | 0–0 | 0, 0, 0 |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.165 (0.105–0.207) |  (0.105–0.207) | 0.184, 0.207, 0.105 |
| logical_decisions | 32.33 | 23–40 | 40, 23, 34 |
| model_calls_invalid_output | 6.33 | 4–9 | 9, 6, 4 |
| model_calls_ok | 32.00 | 23–40 | 40, 23, 33 |
| model_calls_total | 38.67 | 29–49 | 49, 29, 38 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | 0.756 (0.667–0.846) |  (0.667–0.846) | 0.846, n/a, 0.667 |
| quote_normalized_rate | 0.042 (0.000–0.083) |  (0.000–0.083) | 0.000, n/a, 0.083 |
| quote_verified_rate | 0.798 (0.750–0.846) |  (0.750–0.846) | 0.846, n/a, 0.750 |
| repairs | 6.33 | 4–9 | 9, 6, 4 |
| shared_origin_max_citations | 6.00 | 0–12 | 6, 0, 12 |
| tokens_in | 891182.67 | 289205–1817613 | 566730, 289205, 1817613 |
| tokens_out | 84856.00 | 61132–100453 | 100453, 61132, 92983 |
| tokens_per_supported_finding | 429629.833 (222394.333–636865.333) |  (222394.333–636865.333) | 222394.333, n/a, 636865.333 |
| tokens_total | 976038.67 | 350337–1910596 | 667183, 350337, 1910596 |
| tool_calls_failed | 0.67 | 0–1 | 1, 1, 0 |
| tool_calls_total | 11.67 | 4–17 | 17, 14, 4 |
| tool_failure_rate | 0.043 (0.000–0.071) |  (0.000–0.071) | 0.059, 0.071, 0.000 |
| unknown_usage_calls | 0.33 | 0–1 | 0, 0, 1 |
| unknown_usage_rate | 0.009 (0.000–0.026) |  (0.000–0.026) | 0.000, 0.000, 0.026 |
| wall_s | 1680.145 (620.142–2421.456) |  (620.142–2421.456) | 1998.837, 620.142, 2421.456 |

## Notes

- Topic version: 1; code revision: 45dea27 (image-verified tree; see clean-round.log).
- A ledger `supported` label is not objective truth (§23.2).
- Seeding does not prove deterministic live inference (§23.3).
