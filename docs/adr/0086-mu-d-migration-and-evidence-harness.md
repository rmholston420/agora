# ADR-0086: Main-LLM migration to `mu_d` + evidence-backed findings harness

- **Status**: Accepted
- **Date**: 2026-12-21
- **Evidence**: `docs/research/mu-d-migration-2026-12-21.md`; live acceptance run
  `01a29816-7415-7b33-8505-a5425710c54d` (variant k, `smoke-mu-d-20261221k`);
  §21.5 capability reports for `mu-d-main` (research + forum, both `usable=true`)

## Context

The operator replaced the `:8090` model (`qwen3.8-27b-code`) with a
llama.cpp router preset serving `mu_d` (Muse-Glimmer-1.5-30B-INT4-Q4_K,
262,144 ctx), bound `127.0.0.1:8090` only. Agora's packaged containers
reach the model via `host.docker.internal` (172.17.0.1), which could not
reach the loopback-only router, so the first capability test failed
(`usable=False`) for a transport reason, not a model reason.

Separately, live research smokes exposed that the evidence chain was
leaky: bare assertions could be published as findings, clean quotes
failed verification against footnote-marked fetched text, and the
fetcher dropped every chunked+gzip (Cloudflare/CDN) response.

## Decision

1. **Profile migration (config only).** Create `mu-d-main`
   (temp 0.4, top_p 0.9, input 150,000, output 16,000 — raised from
   8,000 because `mu_d` is a thinking model and burns the cap on
   reasoning), disable all 579 enabled `qwen3.8-27b-code` profiles
   (rows preserved), §21.5-qualify research + forum
   (`json_object`, long-context valid @ 123,850 tokens).
2. **Durable bridge.** `~/.config/systemd/user/socat-8090-bridge.service`
   forwards `172.17.0.1:8090 → 127.0.0.1:8090` (enabled, Restart=always).
   No router rebind, no container-network changes.
3. **Evidence-backed findings (research harness only).** A
   `kind="finding"` `PublishPost` requires ≥1 citation, enforced at
   parse time so the repair loop can re-emit with citations
   (`eaf6cb3`). Forum actions are untouched. The research investigator's
   role instructions now carry the fetch→cite duty as a default
   (`c1e3593`): only `fetch_url` creates citable passages.
4. **Quote verifier v2.** Normalization strips bracketed footnote
   artifacts glued to a word (`(?<=\S)\[[^\]\n]{0,32}\]`) so a clean
   quote verifies against fetched text containing e.g. `Paris[b]`
   (`a4d9e8f`).
5. **Fetcher de-framing.** `HardenedFetcher._read_body` de-frames
   `Transfer-Encoding: chunked` before content decoding; chunk framing
   previously reached the gzip decoder and every CDN fetch failed
   (`d3e4d5a`).
6. **`synthesis.completed` payload.** `_apply_synthesis` writes
   `artifact_id`/`referenced_seq`/`finding_count` into the payload
   dict passed to `MutationService` (pre-apply skeleton values leaked
   `""`/`0` into persisted events) (`15f57e9`).
7. **No bulk agent re-binding.** 546 enabled agents have no profile;
   launch is fail-closed on unbound members (`LAUNCH_MEMBER_MISSING`).
   They are inert roster entries; re-binding them to `mu_d` was
   deliberately not done.

## Consequences

- Run k (generic frame, `:8090` only) closes `completed|DONE` with a
  finding, a `supported` claim (3 verified evidence links), and
  synthesis under `supported_findings` — the full chain works with no
  workflow instructions in the frame.
- Acceptance budgets: `max_tokens: 1000000`, `max_activations: 10`
  (200k / 4 starve auditor/synthesizer wakes with `budget_exhausted`).
- Tier-2 research was killed in the same window (mid-probe B-arm
  0.000, `8c1d1d5`); `mu_d`'s A-arm re-baseline (0.333) matches the
  qwen pilot band profile.
- Forum capability is qualified but not yet exercised end-to-end on
  `mu_d` — a forum smoke is the next live item.
