# ADR-SDX-035 — P9-1 unblock: fail-fast grammar smoke check + the real P9-1 wall is prompt throughput, not the grammar

**Status:** RESOLVED (2026-12-04; code fix green 46/46, decisive throughput
measured on :8092). The fix is correct and landed; it does **not** by itself
unblock the P9-1 Bolt *forum* lane — that is a topology constraint, documented
below.
**Code:** `capability_tests.py::_probe_mode_supported` + 2 pins in
`test_capability_suite.py`.

## Problem

P9-1's second family (Bolt @ `:8092`, forum family) was blocked: the
capability suite ended `suite_unusable` and the `capability_reports` row was
correctly fail-closed (`usable=False`, dispatch blocked). The ADR-SDX-034
in-round note recorded the *visible* symptom — the forum wire-v4 SDX grammar
fails to compile on the CPU llama-server
(`parse: error parsing grammar: number of rules that are going to be repeated
multiplied by the new repetition exceeds sane defaults`) and **wedged** `:8092`
(429 grammar lines / 25 min, 0 slot releases, a trivial PING returned 0 bytes
in 60s while `/v1/models` answered in 0.4ms).

The queued unblock recommendation was **"try a newer llama.cpp build first."**
Investigating that recommendation before acting on it overturned it.

## What the investigation found (three separate facts that had been conflated)

### 1. The "newer build" path is a dead end (overturns the prior recommendation)

The compile failure is llama.cpp's `MAX_REPETITION_THRESHOLD = 2000` guard — a
**hardcoded `#define`** at `src/llama-grammar.cpp:13`, enforced at
`if (n_prev_rules * total_rules >= MAX_REPETITION_THRESHOLD)`. It was added
upstream in commit `990e4d969` (#18604, "fix grammar parsing issues to prevent
stack overflow and hangs", 2026-03-21) **on purpose**, to stop the grammar
compiler from blowing the stack / hanging on deeply-repetitive schemas.

Both of our lanes already carry it — so a newer build changes nothing:

| lane | binary | build | commit | date | has guard |
|---|---|---|---|---|---|
| `:8090` (GPU, Qwen) | `llama.cpp/build/bin/llama-server` | 10509 | `fe8156f78` | 2026-08-19 | yes (4 refs) |
| `:8092` (CPU, Bolt) | `llama.cpp/build-cpu/bin/llama-server` | 10674 | `866322481` | 2026-08-28 | yes (4 refs) |

The guard (`990e4d969`) is an **ancestor of both** build commits. Rebuilding
llama.cpp at HEAD would keep the guard (it is upstream-on-purpose) and would
burn build time to change nothing. **The grammar legitimately exceeds the
threshold** (forum SDX = 24 action variants + a recursive `until-5`
thinking-channel rule; 27,535-byte JSON schema, 30 `$defs`) — that is *why*
the guard exists.

### 2. The `:8090` vs `:8092` asymmetry is a build regression in error surfacing, and the *code* defect is in our suite

The **same guard, two builds, two failure modes**:
- `:8090` (10509): the forum SDX `json_schema` request **400s cleanly**
  (T8.6: llama.cpp 400s on the discriminated-union grammar; the suite falls
  through to `json_object`, which is the production mode).
- `:8092` (10674): the same request **wedges** the slot instead of 400ing —
  the schema-to-grammar compile hangs rather than failing fast.

The defect that let the wedge brick the lane is **ours**, in the capability
suite. `_probe_mode_supported` runs one tiny live call per mode to decide if
the endpoint can serve it. Its terminal branch treated a smoke-call **timeout**
as `"unknown"` → **supported** — so for a grammar mode that wedges, the suite
concluded "json_schema is supported" and plowed into the full 20-scenario
structural round, which hung ~60 min (20 × 180s per-call budget) and left
`:8092` wedged → `suite_unusable`. A healthy server either compiles the grammar
(→ `ok`) or rejects it before any token (→ `http_error` → correctly reported
unsupported); a **timeout is neither** — it is the wedge signature.

### 3. The real P9-1 wall is prompt *throughput*, not the grammar (decisive)

Isolating the mode from the prompt on `:8092`:
- **Tiny prompt + trivial schema, `json_object` mode:** 110-char system prompt,
  valid parsed batch in **17.2s**. → `json_object` *works*; the grammar is not
  the problem for `json_object` (it carries no field grammar, so it is immune
  to the repetition guard).
- **Production forum SDX system prompt (`json_object`):** 31,850 chars ≈
  **7,962 tokens**. True-cold prefill on the contended CPU lane
  (5 llama-servers on 16 cores, `:8092` at 8 threads): **`tokens_predicted_total`
  stayed `0` for 600+ seconds** (`requests_processing=1`, 3–4 cores busy,
  `prompt_seconds_total` climbing) — no first token within the run's budget,
  **3.3×+ over the suite's 180s per-call bound.** The probe finalized at
  **901.7s wall with `ttft_s=null` — the stream ended with zero content
  tokens** (client-side timeout), i.e. the production prompt never reached a
  first token in 15+ minutes on this lane.

So the P9-1 forum lane is blocked by **prefill throughput of an 8k-token
production prompt on a contended 8-thread CPU lane**, not by the grammar and
not by the mode. The grammar problem (`json_schema`) is real but is *not* the
mode that carries the forum family in production (`:8090` already runs
`json_object`).

## Decision

### 1. (Code, this commit) Fail-fast: a grammar-mode smoke timeout is a wedge → report unsupported

In `_probe_mode_supported`, a smoke-call `timeout`/`cancelled` on a
**grammar-bearing mode** (`json_schema` / `tool_call`) now returns
`False, "grammar_smoke_<outcome>"` (unsupported) instead of
`True, "unknown(...)"`. The suite therefore reports `json_schema`
unsupported and falls through to `json_object` — instead of running the
20-scenario round against a wedged slot. Fail-closed is the safe direction
(§21.5): we never wrongly **accept** a wedged mode; at worst we fall back to a
weaker-but-working one. A `json_object`/`prompted` smoke timeout is **not**
treated as unsupported (no field grammar to compile → a timeout is slow
prefill, governed by the structural round's own per-call budget, reported on
throughput — not a mode-unsupported signal).

Effect: no more `:8092` wedge from a capability probe, no more ~60-min hang,
correct `unsupported:` reporting. This also protects **production**: a
capability report that now says `json_schema` unsupported means §21.5 dispatch
will never send `json_schema` to a lane that wedges on it.

### 2. (Verdict) The P9-1 Bolt forum lane is throughput-infeasible under current contention — a topology constraint, not a code bug

With the fail-fast fix in place, the P9-1 forum suite on `:8092` would:
report `json_schema` unsupported (fast), attempt `json_object`, and have its
structural round time out per call (8k-token prompt prefill > 180s budget) →
`usable=False`. **Correctly and honestly blocked, but still blocked.** The
blocker is that an ~8k-token production prompt cannot prefill within the suite
budget on an 8-thread CPU lane shared 5 ways. A newer llama.cpp does not change
this (and would not, per §1).

### 3. (Scoped, NOT auto-executed — each is a topology/burn decision for the operator)

- **(a) De-contend the lane + re-measure:** idle one or more of the other
  llama-servers (or raise `:8092`'s thread budget) and re-run a true-cold TTFT
  on the 8k prompt. If TTFT drops below 180s, the forum suite passes on
  `json_object` and P9-1 unblocks. This is the cleanest unblock but moves a
  production fallback lane off its current config.
- **(b) Proven mixed-family with the *research* prompt instead:** the research
  system prompt is 17,058 chars ≈ **4,264 tokens** — roughly **half** the forum
  SDX prompt (7,962). If P9-1's intent is a *second-family proof on the CPU
  fallback* (not specifically the forum family), proving it on the research
  family halves the distance to the budget and is the cheaper test of the
  "Bolt serves a real Agora grammar on the fallback lane" claim.
- **(c) Serve the P9-1 forum family on a higher-headroom lane** (e.g. the GPU
  lane already does, or a dedicated un-contended CPU lane) — the forum family
  itself is fine; it is the shared-CPU budget that cannot carry it.

## Evidence

- Git: `git log -S MAX_REPETITION_THRESHOLD src/llama-grammar.cpp` → `990e4d969`
  (#18604, 2026-03-21) + `92c0b387a` (#17381 integer-overflow). `git
  merge-base --is-ancestor 990e4d969 fe8156f78` → yes; `... 866322481` → yes
  (guard in both builds). `build/bin/llama-server --version` → 10509
  (`fe8156f78`); `build-cpu/bin/llama-server --version` → 10674
  (`866322481`).
- Forum SDX schema: `batch_json_schema('forum', sdx=True)` → 27,535 bytes, 30
  `$defs`.
- Prompt sizes: research 17,058 (~4,264 tok) / forum v2 19,696 (~4,924) / forum
  SDX 31,850 (~7,962) chars.
- `:8092` live probes (all true-cold, post-restart so `--cache-prompt` empty):
  tiny `json_object` (110-char prompt) → valid batch 17.2s; production forum
  `json_object` (8k-token prompt, `stream`, `max_tokens=1`) → **no first token;
  stream ended at 901.7s wall with `ttft_s=null`** (`tokens_predicted_total=0`
  through T+596, `requests_processing=1`). Diagnostics via
  `/metrics` (the authoritative live-state source — `requests_processing`,
  `tokens_predicted_total`, `prompt_seconds_total`).
- GATE: `ruff check` + `ruff format --check` clean on both files;
  `test_capability_suite.py` + `test_production_mode_application.py`
  **46/46 passed** (incl. 2 new pins: `test_grammar_smoke_timeout_fails_closed_to_json_object`
  and `test_json_object_smoke_timeout_not_rejected`).
