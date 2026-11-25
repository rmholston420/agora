# Agora evaluation report (§23)

- **Topic version:** 1
- **Code revision:** b7e715e
- **Model(s):** qwen3.8-27b-code
- **Server fingerprint(s):** llama.cpp
- **Capability suite version(s):** t7.1/5
- **Mode(s):** research
- **Runs:** 3 (unsuccessful runs included)

> A ledger `supported` label is **not** objective truth (§23.2) — supported counts are ledger labels, not ground-truth correctness. Seeding does **not** prove deterministic live inference (§23.3).

## Arm: full (3 run(s))

| metric | mean | spread | per-repeat |
|---|---|---|---|
| active_s | 332.739 (310.325–360.802) |  (310.325–360.802) | 310.325, 327.089, 360.802 |
| assess_supported_rate | n/a | n/a | n/a, n/a, n/a |
| assessments_claims_not_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_partially_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_supported | 0.00 | 0–0 | 0, 0, 0 |
| assessments_claims_total | 0.00 | 0–0 | 0, 0, 0 |
| citations_exact | 0.00 | 0–0 | 0, 0, 0 |
| citations_normalized | 0.00 | 0–0 | 0, 0, 0 |
| citations_not_found | 0.00 | 0–0 | 0, 0, 0 |
| citations_total | 0.00 | 0–0 | 0, 0, 0 |
| disagreement_contested_preserved | 3.00 | 0–6 | 3, 6, 0 |
| disagreement_preservation_rate | 1.000 (1.000–1.000) |  (1.000–1.000) | 1.000, 1.000, n/a |
| domains_unique | 0.00 | 0–0 | 0, 0, 0 |
| finding_unsupported_rate | n/a | n/a | n/a, n/a, n/a |
| findings_contested | 3.00 | 0–6 | 3, 6, 0 |
| findings_supported | 0.00 | 0–0 | 0, 0, 0 |
| findings_supported_with_refs | 0.00 | 0–0 | 0, 0, 0 |
| findings_total | 3.00 | 0–6 | 3, 6, 0 |
| findings_unsupported | 0.00 | 0–0 | 0, 0, 0 |
| gpu_max_power_w | n/a | n/a | n/a, n/a, n/a |
| gpu_max_temp_c | n/a | n/a | n/a, n/a, n/a |
| gpu_max_vram | n/a | n/a | n/a, n/a, n/a |
| gpu_sample_coverage | n/a | n/a | n/a, n/a, n/a |
| gpu_samples | 0.00 | 0–0 | 0, 0, 0 |
| gpu_thermal_holds | 0.00 | 0–0 | 0, 0, 0 |
| invalid_output_rate | 0.172 (0.100–0.217) |  (0.100–0.217) | 0.217, 0.100, 0.200 |
| logical_decisions | 35.00 | 33–36 | 36, 36, 33 |
| model_calls_invalid_output | 7.33 | 4–10 | 10, 4, 8 |
| model_calls_ok | 34.67 | 32–36 | 36, 36, 32 |
| model_calls_total | 42.00 | 40–46 | 46, 40, 40 |
| paused_s | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| quote_exact_rate | n/a | n/a | n/a, n/a, n/a |
| quote_normalized_rate | n/a | n/a | n/a, n/a, n/a |
| quote_verified_rate | n/a | n/a | n/a, n/a, n/a |
| repairs | 7.00 | 4–10 | 10, 4, 7 |
| shared_origin_max_citations | 0.00 | 0–0 | 0, 0, 0 |
| tokens_in | 258502.33 | 244561–284227 | 284227, 244561, 246719 |
| tokens_out | 24662.67 | 19739–29836 | 24413, 29836, 19739 |
| tokens_per_supported_finding | n/a | n/a | n/a, n/a, n/a |
| tokens_total | 283165.00 | 266458–308640 | 308640, 274397, 266458 |
| tool_calls_failed | 0.00 | 0–0 | 0, 0, 0 |
| tool_calls_total | 32.33 | 31–34 | 34, 32, 31 |
| tool_failure_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| unknown_usage_calls | 0.00 | 0–0 | 0, 0, 0 |
| unknown_usage_rate | 0.000 (0.000–0.000) |  (0.000–0.000) | 0.000, 0.000, 0.000 |
| wall_s | 332.739 (310.325–360.802) |  (310.325–360.802) | 310.325, 327.089, 360.802 |

**Non-clean outcomes (1):**
- `01a21147-09fc-7047-85e3-713fd55e6061` (repeat 3): state=awaiting_operator stop=synthesis_fallback invalid_rate=0.200

## Notes

- Topic version: 1; code revision: b7e715e.
- A ledger `supported` label is not objective truth (§23.2).
- Seeding does not prove deterministic live inference (§23.3).
