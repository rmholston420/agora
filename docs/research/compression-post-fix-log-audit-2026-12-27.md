# Compression post-fix log audit (2026-12-27)

Read-only audit of `~/.hermes/logs/agent.log` + `errors.log`
after the `.gguf`-path fix (`9e823349efc` + profile config
changes to `auxiliary.compression.model: mu_d`,
`context_length: 131072`, `threshold: 0.75` across all 7
profiles). The running gateway was deliberately not restarted;
the fix took effect in new sessions.

## Findings

- **Last `.gguf` 400: 2026-12-26 20:05:31** (`model
  '...Qwen_Qwen3.6-35B-A3B-Q5_K_M.gguf' not found` →
  fallback). Zero `model not found` / `.gguf` warnings after
  that timestamp in either log (40 historical hits total, all
  pre-fix).
- **Post-fix attempts use the alias directly**: `Auxiliary
  compression: using custom (mu_d) at http://127.0.0.1:8090/v1/`,
  `fallback_used: false`, `failure_class: null`,
  `effective_aux_context: 131072`, `effective_threshold: 98304`
  (the 75% floor, now explicit in config).
- First post-fix attempt (23:34:40) committed via
  `llm_summary`, messages 29 → 28, **10,059 tokens reclaimed**
  — vs. the 1,603-token worst case under the fallback path.

## Residual (unchanged, by design)

Latency, not identity: summary generation took 512s, and a
second attempt under Phase 1.5 fire contention hit the 600s
total ceiling and aborted (`commit_fence_cancelled`,
`fallback_used: false`). Root cause is the thinking model on
the single-parallel :8090 slot. Left alone: changing summary
budgets / tail anchoring is upstream-behavior surgery, not a
config fix, and the slot is shared with live fires.
