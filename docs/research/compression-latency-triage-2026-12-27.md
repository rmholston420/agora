# Compression latency residual triage — 2026-12-27

Triage only. No config changed; no live fire. The alias fix is
complete (correctness); this note explains the remaining latency
and names the one config lever that addresses it, with its test.

## What the logs actually show (post-fix, ≥ 2026-12-27 00:14 EST)

Re-parsed from `~/.hermes/logs/agent.log` at 02:31 EST — 15
`compression_attempt` telemetry lines, all `llm_summary`, all
`fallback_used: false`:

- `aux_call_duration_ms`: min 64,682 · median **250,668** · max 362,117
- `aux_prompt_tokens`: min 15,445 · median 31,691 · max 48,102
- `time_to_first_progress_ms`: min 7,600 · median 17,223 · max 42,587
- `tokens_reclaimed`: min 5,117 · median 26,933 · max 46,251
- Prompt-vs-duration Pearson r = **0.758** — latency is *not*
  prompt-independent. TTFF grows with prompt size too, so both
  prefill and decode contribute. (The earlier "decode-dominated"
  read from 13 attempts was wrong; this 15-attempt re-parse
  supersedes it.)

## Why it is slow (source, not hypothesis)

1. **No reasoning control on the compression task.**
   `~/.hermes/config.yaml` `auxiliary.compression` sets only
   `provider/model/base_url/context_length/max_tokens` — no
   `reasoning_effort`, no `extra_body`. `auxiliary_client.py`
   `_get_task_extra_body()` therefore returns `{}` and no
   `reasoning` control is sent; `mu_d` summarises at its server
   default thinking effort. The summary is a reasoning-model
   call with unbounded reasoning, not a terse rewrite.
2. **No wire `max_tokens` — deliberately.** `context_compressor.py`
   `_call_summary_llm` sends `task: compression` with **no**
   `max_tokens` ("a forwarded hard cap truncates summaries
   (thinking models burn it)"). The config's `max_tokens: 12288`
   is a *window reservation only* (`_effective_input_window` =
   `context_length - max_tokens`); it does not cap output.
   `_SUMMARY_TOKENS_CEILING = 10_000` is a soft prompt-side
   target, not a wire cap. So nothing bounds the reasoning burn.
3. **The fast lane exists but is gated on explicit opt-in.**
   `resolve_compression_fast_lane()` certifies non-reasoning
   only when `auxiliary.compression.reasoning_effort` parses to
   `enabled: false` (i.e. `none`) *and* provider/model match the
   route exactly (`custom`/`mu_d`). Absent that, the lane stays
   closed and the call goes full-reasoning.
4. **Timeouts are not the limiter.** Compression timeout floor
   is 300 s (`_COMPRESSION_TIMEOUT_FLOOR_SECONDS`); observed
   durations reach 362 s and still complete. The one 600 s
   ceiling abort seen earlier was under concurrent-fire
   contention, not steady-state behaviour.

## Fix candidate (one config line, not yet applied)

```yaml
auxiliary:
  compression:
    reasoning_effort: none   # certifies the compression fast lane
```

This is the only lever that bounds reasoning on the summary
call without re-introducing a truncation cap. Trade-off: a
non-reasoning summary may be less faithful on long, tangled
sessions; the reasoning-field fallback in `_call_summary_llm`
(`extract_content_or_reasoning`, capped at 8,000 chars) would
no longer fire. Do **not** set this on all profiles blindly:
verify on the default profile first.

## Verification protocol (before/after, same conditions)

1. Baseline: collect ≥5 `compression_attempt` lines with no
   other `:8090` fire running; record median duration, TTFF,
   prompt tokens, reclaim.
2. Apply `reasoning_effort: none` to the default profile only
   (gateway restart needed for the new profile load — note:
   restarting the gateway kills podman `agora-postgres`/
   `agora-searxng`; do it in a quiet window and `podman start`
   both after).
3. Collect ≥5 comparable attempts; require median duration
   down ≥2× *and* no `failure_class` / `fallback_used` /
   empty-content failures, and spot-check one summary for
   fidelity (task state, file paths, decisions preserved).
4. If fidelity degrades, fall back to `reasoning_effort: low`
   (still a reasoning control, less aggressive) and repeat.

## What not to do

- Do not lower `compression.threshold` below 0.75 — the floor
  is deliberate upstream anti-thrash behaviour.
- Do not add a wire `max_tokens` to the summary call — the
  code rejects it by design; a length stop raises and routes
  through fallback/cooldown, losing the real summary.
- Do not judge health by wall-clock alone: reclaim +
  `fallback_used` + `failure_class` are the health signals.
