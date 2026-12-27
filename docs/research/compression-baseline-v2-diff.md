# Compression baseline v2 — diff vs frozen v1 (2026-12-27)

Lane-safe, zero GPU. Both snapshots: `ops/research/compression_baseline.py`,
last-5 committed `llm_summary` attempts from `~/.hermes/logs/agent.log`.
v1 is frozen (`docs/research/compression-baseline-2026-12-27.json`); v2 is
a fresh read (`docs/research/compression-baseline-v2-2026-12-27.json`).

| Metric | v1 (frozen) | v2 | Delta |
|--------|-------------|----|-------|
| n_total committed llm_summary | 37 | 50 | +13 |
| median_total_duration_ms | 283,559 | 419,609 | +48.0% |
| median_summary_generation_ms | 312,544 | 402,434 | +28.7% |
| median_aux_call_duration_ms | 312,544 | 402,437 | +28.7% |
| median_tokens_reclaimed | 16,038 | 14,140 | −11.9% |
| median_tokens_before | 72,096 | 63,996 | −11.2% |
| median_tokens_after | 46,562 | 55,385 | +19.0% |

Window attempt ids (v2): 938d4f91, 6e643206, 8649c5f3, 7c0302b7,
50ef057d (v1 ids are listed in the frozen file).

## Reading

- Latency is drifting **up** under the current thinking-model regime:
  median total +48% and summary generation +29% between snapshots,
  while reclaimed tokens fell ~12%. The fast-lane A/B
  (`reasoning_effort: none`) therefore has a larger headroom to prove
  than the v1 baseline suggested — but it still compares against the
  **frozen v1**, not v2, so the trial's comparison is unchanged.
- Note: in both snapshots `median_summary_generation_ms` exceeds
  `median_total_duration_ms`; the two fields are reported as logged
  by the agent (they measure overlapping spans), so the diff tracks
  each field separately rather than treating one as a subset of the
  other.
- v2 is a monitoring snapshot, not a new baseline: no config changed
  between v1 and v2, and the A/B remains human-GO-gated.
