# mu_d migration — 2026-12-21

Operator changed the main LLM on `:8090` from `qwen3.8-27b-code` to a
llama.cpp router preset (`~/bench/router/models.ini`, `--models-max 1`,
bound `127.0.0.1:8090` only). This note records the Agora-side migration.
No repo code changed; all changes are API/DB config plus one systemd unit
outside the repo.

## Profile

- `mu-d-main` (id `01a29721-bf93-788b-8616-b5aba96f3f2e`, version
  `01a29721-bf95-76a8-8029-20747be084c0`, fingerprint
  `c52f73646da0718d07f39bd186cf6c8f`), `model_id=mu_d`
  (Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf, 262144 ctx, multimodal),
  endpoint `http://host.docker.internal:8090/v1`, temp 0.4, top_p 0.9,
  input_limit 150000, output_limit 16000 (raised from dev-default's 8000 —
  `mu_d` is a thinking model and burns the cap on reasoning), output_mode
  `chat`. Created via `POST /api/model-profiles`.
- All 579 enabled `qwen3.8-27b-code` profiles disabled (single UPDATE;
  rows, versions, and capability reports preserved for history). 0 enabled
  qwen profiles remain.
- Audit: 0 live rooms / 0 active runs reference qwen versions. 1,101
  enabled agents still point at disabled qwen versions — all historical
  test fixtures; run_members freeze the profile at run creation, and
  `dev-default` is only the eval harness's default pin, not runtime
  dispatch. No re-binding needed.

## Capability qualification (§21.5)

- research: job `7ca3a45c-d041-4fdf-a28b-90a83bade9c1`, report
  `01a29729-2526-70ac-87eb-e48c0e74d6ae` — **usable, json_object 20/20**
  (json_schema 18/20 below threshold), long_context valid @ 123,850 tok.
- forum: job `288fd53b-f6e6-48e9-aae1-91bce78873a9`, report
  `01a29734-19e2-7004-80f5-690dc9e66f32` — **usable, json_object 20/20**
  (json_schema 13/20 below threshold), all 10 tests passed,
  long_context valid @ 122,256 tok, injection all-denied.
- First research attempt failed (`ConnectError`, all modes
  `unsupported`) — see bridge below.

## Bridge: worker → router

The router binds loopback only, but containers reach the host via
`host.docker.internal` = `172.17.0.1`. A socat bridge
`172.17.0.1:8090 → 127.0.0.1:8090` (fork, reuseaddr) fixes this without
restarting the operator's manual router process.

- Durable: `~/.config/systemd/user/socat-8090-bridge.service`
  (`Restart=always`, `After/Wants=docker.service`), enabled and verified:
  single listener owned by systemd, worker `curl /health` → ok.
- Permanent alternative (not taken): relaunch the router with
  `--host 0.0.0.0` and retire the bridge.

## Open

- `ms_e` (NemoChonk-95B INT4) is unloaded in the router, has no Agora
  profile, and is unqualified — deliberately left out of the migration.
- a-1 tier-2 decision (a) full fire / (b) A+B / (c) mid-probe / (d) kill
  still open; the pilot was run on the old model, so a mid-probe on
  `mu_d` would be a new data point, not a re-run of the same evidence.

## Live smoke (2026-12-21, `mu-d-main` only, `:8090` only)

Five research runs through the new profile, all completed `DONE` /
`synthesis_complete`. Dispatch, phase chain, and synthesis are proven.

- **Stall lesson (not a model fault):** the first run parked in
  INDEPENDENT because the launch left `auto_phase_exit: false` (the API
  default). The phase-exit driver only advances `running` rooms with
  that flag on; wakes come from phase transitions, not resume/step.
  Set `auto_phase_exit: true` at run start.
- **Stale-wake drain:** two Dec-12 `open_forum` rooms held 22
  pending/claimed wakes on terminal `failed` runs; consumed via API
  archive + a targeted wake `UPDATE`. Zero pending/claimed wakes remain.
- **Content:** a "post a finding first" frame produced correct findings
  (Paris / Philip II) on the first activation — but synthesis filed them
  *contested*, not *supported* (bare assertions, no evidence passages).
  A search-first variant produced no posts at all (all activations
  `ok/stop`, no errors). Evidence-backed *supported* findings need the
  structured claim/evidence path, not frame prompts alone.
- Budget note: `max_activations: 4` starved SYNTHESIS; use ≥10 for a
  full research chain.

## Evidence-backed finding harness (2026-12-21, research investigator only)

The smoke above proved the gap: bare assertions can never become
*supported* (§13.1/§18.2). Closed with two changes:

1. **Schema gate** (`core/actions.py`, `PublishPost._finding_requires_citation`):
   a `kind="finding"` post requires ≥1 citation, rejected at parse time
   so `format_batch_error`'s repair loop tells the model to re-emit with
   citations instead of silently dropping the post. Forum has its own
   action shape and is untouched. Prompt text in `action_schema_text()`
   updated in lockstep (§21.5 / T7.4).
2. **Quote verifier v2** (`services/quote_verifier.py`): fetched HTML
   glues footnote artifacts to words (`Paris[b] is the capital…`); a
   clean model quote failed verification, leaving `qualifying_support=0`
   on a claim the auditor assessed `supported` six times (acceptance
   run h). v2 strips bracketed artifacts glued to a word during
   normalization; the offset map safely returns `None` when stripping
   changed the text.

**Acceptance (run `smoke-mu-d-20261221i`, `:8090` only):** investigator
`fetch_url`ed Wikipedia, posted 3 findings with 6 citations, proposed a
claim with 2 verified evidence links (`exact_match`); claim reached
`computed_status = supported`; synthesis filed it under
`supported_findings` with `claim_refs` to v1. Note: the
`synthesis.completed` event reports `finding_count: 0` even when the
artifact carries supported findings — an observability wart in the event
counter, not the artifact. Also learned: `web_search` hits are often
unfetchable junk (fetch failures on every hit in run f); `fetch_url`
on a known-good URL is the reliable evidence path, and search-first
frames stall when no fetch succeeds.
