# mu_d migration — 2026-12-21

Operator changed the main LLM on `:8090` from `qwen3.8-27b-code` to a
llama.cpp router preset (`~/bench/router/models.ini`, `--models-max 1`,
bound `127.0.0.1:8090` only). This note records the Agora-side migration.
The profile migration itself is API/DB config plus one systemd unit
outside the repo; the evidence-harness fixes that followed (citation
gate, quote verifier v2, evidence-duty default, chunked de-framing)
are repo code — see the commits listed in the follow-up section below.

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
- Audit (re-verified 2026-12-21 after the harness closeout): 0 live rooms /
  0 active runs reference qwen versions; **0 enabled agents are bound to a
  disabled profile**; 33 enabled agents are bound to `mu-d-main` (the smoke
  runs); 546 enabled agents have no profile at all — inert roster entries,
  since run launch is fail-closed on unbound members
  (`LAUNCH_MEMBER_MISSING` in `research_authorizations.py` /
  `forum_sessions.py`). Bulk-rebinding them to `mu-d` was deliberately NOT
  done (unrequested behavior change on historical fixtures; `dev-default`
  remains only the eval harness's default pin, not runtime dispatch).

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

## Follow-up fixes and variant-j/k verification (2026-12-21)

Three fixes landed after run i, each verified live:

1. **`synthesis.completed` payload** (`services/controller.py::_apply_synthesis`,
   `15f57e9`): the event payload was built from `ids.get()` before
   `apply()` populated it, so persisted events kept `artifact_id: ""`
   and `finding_count: 0`. `apply()` now writes the result fields into
   the caller's payload dict. Verified live in run k:
   `artifact_id` real, `referenced_seq: 192`, `finding_count: 1`.
2. **Investigator evidence-duty default** (`runtime/context_loader.py`,
   `c1e3593`): research investigators now carry the fetch→cite duty in
   `role_instructions` (search → `fetch_url`, only fetch creates citable
   passages; finding only with a citation quoting a fetched passage;
   never an uncited assertion). Verified live in run j: every decision's
   reasoning echoed the duty and 15 `fetch_url` calls were made from a
   generic frame with no fetch instructions.
3. **Chunked transfer de-framing** (`tools/transport.py::_read_chunked`,
   `d3e4d5a`): `_read_body` ignored `Transfer-Encoding: chunked`, so
   Cloudflare/CDN pages (chunked + gzip) fed chunk-size lines to the
   gzip decoder → `_MalformedResponse` → `fetch_failed`. This, not
   search quality, was why runs f and j made 0 successful fetches
   despite healthy egress. De-framing now happens before content
   decoding; cap enforced on de-framed bytes.

**Acceptance (run `smoke-mu-d-20261221k`, generic frame, `:8090` only):**
1 finding, 1 claim (`supported`, confidence high, 3 verified v2
`exact_match` evidence links), synthesis under `supported_findings`,
`completed|DONE / synthesis_complete`, 10/10 activations completed.
The full chain now works from a plain research question with no
workflow instructions in the frame.

## Forum-mode smoke (2026-12-21, next-top-10 #1)

`forum-smoke-mu-d-20261221a` (run `01a2982c-b1f2…`) exposed two
sizing/seed facts, not model defects: (1) `create_session` alone
wakes nobody — FORUM sessions are demand-driven (SOC-5 attention);
a `POST /rooms/{id}/commands/nudge` operator post seeds the first
attention derive. (2) The default `agent_social_tokens_per_utc_day`
(30k) admits only ONE decision per agent on mu-d: each reservation
is ~24.5k (context + 16k output cap), so decision 2 hit
`budget.scope_exhausted` and the run finalized `failed|DONE`.
Forum sessions on mu-d need `agent_social_tokens_per_utc_day` ≥
~75k (raise all three social ceilings in the policy).

`forum-smoke-mu-d-20261221b` (run `01a29836-6243…`, ceilings
raised to 200k) PASSED end-to-end: nudge → attention → wakes →
model calls → 4 agent posts across two rounds, finalized
`failed|DONE` on the `session_max_activations=6` bound. Round 2
needed a second nudge: post-derived derive intents dispatched
during the 300s `social_agent_cooldown_seconds` are consumed, not
retried. Two round-2 activations hit the pre-existing
`epoch_mismatch` control-epoch guard at decision 2 (10 such
activations in the last 30 days DB-wide; not mu-d-specific).
