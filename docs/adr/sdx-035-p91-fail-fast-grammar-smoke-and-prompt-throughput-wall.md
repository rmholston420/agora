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

## Appendix A — (a) executed: the P9-1 wall is the **ISA build**, not contention (2026-12-04)

§3 option (a) was executed and **resolved the throughput wall with a decisive
A/B**. The root cause was that `:8092` was running a **baseline-SSE2 build
(`build-cpu`)** on a CPU that has AVX2 + AVX512 — not contention, not the
llama.cpp version, not the grammar.

**A/B (same Bolt model, 16 threads, same Ryzen 9 7900X, identical
9,792-token production-forum prompt, `max_tokens=1`, `stream=true` → TTFT =
prefill time):**

| Lane | Build (ISA) | Prefill of 9,792 tok | First token |
|---|---|---|---|
| `:8092` before | `build-cpu` (SSE2, `AVX2=OFF/AVX512=OFF`) | **901.7s — never finished** (<11 tok/s) | none (`ttft_s=null`) |
| `:8100` scratch | `build` (AVX2+AVX512) | **135.2s / 72.46 tok/s** | 135s |
| `:8092` after repoint | `build` (AVX2+AVX512) | **131.8s** | ~132s |

→ **~6.9× prefill speedup from ISA alone** (same model, same threads, same CPU).
The de-contention attempt (§3 option (a), step 1) proved the point from the
other side: stopping `:8083`/`:8094` and raising `:8092` to 16 clean threads
still produced **0 tokens in ~950s at 1345–1426% CPU** — the lane was not
starved, it was just compiled for the wrong instruction set.

**Evidence (ISA):** `build-cpu/bin/llama-server -v` → `GGML_AVX2=OFF`,
`GGML_AVX512=OFF` (`libggml-cpu.so.0` = 917 KB, baseline). Sibling
`build/bin/llama-server -v` → `GGML_AVX2=ON`, `GGML_AVX512=ON`
(`libggml-cpu.so.0` = 1.4 MB, AVX kernels). CPU: Ryzen 9 7900X
(12C/24T, AVX2 + AVX512). `:8090` (GPU lane) already runs `build` on this host,
so the AVX build is proven stable here.

**Durable fix (applied, not scratch):** `llama-server-8092.service` repointed
`ExecStart` from `…/build-cpu/bin/llama-server` → `…/build/bin/llama-server`,
`-t 16 -tb 16`, `systemctl --user daemon-reload` + restart, verified healthy
(`/v1/models` 200, `requests_processing=0`, clean slot release). Backup:
`llama-server-8092.service.bak_precpu_isa_20261204`. This permanently doubles
the headroom of the Hermes/`Kosmos` CPU fallback lane, not just for the P9-1
suite.

**Consequence for §2 (the forum lane):** the forum SDX prompt (9,743 tok) now
prefills in ~132s on `:8092` — **under the 180s structural per-call budget**.
The forum `json_object` structural round is therefore no longer
throughput-infeasible on the de-contended AVX lane; P9-1's forum wall is
removed subject to the grammar-400 fall-through (the `json_schema` grammar
still 400s → suite lands on `json_object`, which is exactly the mode now
fast enough). See Appendix B for the research-family proof, which was run as
the cheaper second-family check (§3 option (b)).

## Appendix B — (b) executed: the research family is servable on the Bolt CPU fallback (2026-12-04)

§3 option (b) was executed to prove the cheaper claim — *"Bolt serves a real
Agora action grammar on the CPU fallback lane"* — on the **research** family
(`ActionBatch` / wire v1, the suite's round of record).

**1. Mode selection: `json_schema` → `json_object` (harness property, not a model defect).**
The research `json_schema` response format is 13,002 bytes (~12,910 batch
schema) — large enough to hit the same `MAX_REPETITION_THRESHOLD=2000`
grammar-compile class as the forum-SDX grammar. On `:8092` it returns
`{"error":{"code":400,"message":"Failed to initialize samplers: failed to parse
grammar"}}` **instantly (0.0s, before any token)** — a clean `http_error`, not
a wedge. The suite's `MODE_ORDER` (`_probe_mode_supported`, L1113-1129)
classifies that as `unsupported` and falls through to `json_object`, which is
grammar-immune (balanced-JSON decoder only). Per the S70h rule this was
confirmed a harness/grammar property before any model was blamed: the packaged
worker image predates the §1 fail-fast *timeout* fix, but the research grammar
400s **fast** (http path, not the timeout path), so the worker is safe.

**2. `json_object` research works live on the repointed lane.**
One structural scenario, `max_tokens=512`: **87.8s wall, 5,122 prompt tokens,
258 completion tokens, `finish=stop`, valid JSON** (a well-formed
`ActionBatch` with a `write_note` action). Decode ~15 tok/s; structural calls
prefill the ~5.1k research prompt in ~88s total — comfortably under the 180s
structural per-call budget. The research family is therefore *servable* on the
AVX Bolt lane.

**3. The `long_context` governor — a suite-design/topology boundary, measured.**
`usable = all 10 tests pass`, and `long_context` must fill `0.8×input_limit`
of a *real* rendered context bundle and prefill it inside a hardcoded **300s**
per-call budget (L1436). Measured against the real `build_context_bundle`
renderer (local, no lane load):

- research **fixed overhead** (system + action schema + frame, zero data):
  **3,316 tokens**;
- research **data ceiling** (max data the section allocators produce at full
  capacity): **~19,034–24,458 tokens** → bundle ceiling ~27,774;
- reachability: `0.8×cap` is only buildable in a window; the renderer caps out
  before `0.8×cap` at low `cap` and budget-denies above its data ceiling.

The one sizing where the 0.8× target is **both buildable and prefillable** in
300s at 72.5 tok/s is **`input_limit=22,528` + `output_limit=1,024`**:
target 18,022 reached at 18,916 tokens (894-token margin), prefill ≈249s,
realistic wall ≈**265s** (typical `write_note` decode ~250 tok) < 300s. At
`output_limit=2,000` (the profile's old value) the 2,048 safety margin + 2,000
output leave no headroom for 0.8× at any buildable `cap` (budget-denied); and
worst-case full-length decode at 22,528 is 327s — over budget. So the pass is
*real but narrow*: it holds because the long-context task is a brief
`write_note` (short decode), not because of margin. This is the honest
characterization — a fully `usable=True` research report on a 72.5 tok/s CPU
lane depends on the decode staying short, which is a topology property of the
test (80% fill + 300s budget) assuming a GPU-lane prefill rate, not a model
defect.

**4. Durable worker proof (the actual deliverable).**
The packaged worker runs the identical `run_capability_suite` using the
**profile's** `input_limit`/`output_limit` (`services/capability_test.py:230`)
— so the profile was patched to the measured sizing and the worker's own
capability job fired (not a host-side proxy):

- `PATCH /api/model-profiles/p91-bolt-e4b` v1→**v2**: `input_limit 65536→22,528`,
  `output_limit 2000→1,024` (verified `current_version=2`, values exact);
- `POST /capability-test?family=research` → **202**, `job_ref=2e5b2690-1811-4c57-
  bdf8-32962c078151`, accepted; worker (live-authorized: `AGORA_LIVE=1`)
  processing on `:8092`.

The worker's `capability_reports` row (family=`research`, per-sub-test metrics
+ `usable` verdict) is the authoritative (b) record and is appended below once
the job completes.

**5. Worker report outcome (job `2e5b2690`, 45 min, completed 15:42 UTC):
`usable=False`, 8/10 sub-tests passed, `selected_mode=json_object`.**

The eight passes (structural round, argument_validity, repair_recovery,
discriminators, injection_policy, timeout, truncation, cancellation) are the
core research-family proof — Bolt parses, repairs, selects, and guardrails on
this lane. The two failures, both root-caused (S70h: reproduced with the exact
400 body / per-scenario replay before any conclusion):

- **`long_context`: `transport:http_error` — a lane + sizing defect, NOT a
  model defect.** The exact 400: `request (23004 tokens) exceeds the available
  context size (22016 tokens)`. Two compounding facts: (a) the unit's
  `--parallel 3` split the 65,536 ctx into ~22,016 **per slot**; (b) the
  renderer's estimator **undercounts 21.6%** (bundle est 18,916 → real 23,004
  tokenizer tokens), and the whole §4 sizing sweep ran on the estimate. Lane
  fix applied: `--parallel 3 → 1` (full 65,536 slot; unit backed up
  `.bak_parallel3_20261204`; this lane is a serial fallback — matches the
  :8090 single-slot topology). Even with the full slot, the true-ratio sweep
  shows **no reachable cap passes the hardcoded 300s budget**: all caps ≤
  20,480 are `budget_denied` before reaching 0.8× (the renderer's discrete
  step overshoots the target), and the one reachable point (22,528 → 23,004
  real) needs ~310s prefill at the measured 74.3 tok/s + decode = ~329s wall.
  **Characterization: `long_context` on this lane is a suite-topology
  boundary** — the 300s per-call budget at 80% fill assumes GPU-lane prefill;
  at 74.3 tok/s the 80%-of-22.5k depth is simply >300s. Not fixable by
  profile sizing without lowering the tested depth below the suite's own
  0.8× contract.
- **`tool_selection`: 7/10 (needs ≥9)** — notes: `tool-fetch-2:wrong(['web_search'])`
  + `tool-read-1/2:invalid(empty_response)`. `empty_response` = completion
  with empty `content` (L793). **Per-scenario replay verdict (6 calls, exact
  suite construction, `reasoning_content` captured, post `--parallel 1` fix):**
  `tool-read-1` failed 2/2 **byte-identically** — `finish=length`,
  `completion_tokens=1024` (=max), `reasoning_content` 4,499 chars,
  `content` empty → **deterministic budget exhaustion**: the model's
  tool-selection reasoning needs ~1.2–1.5k tokens, but the profile v2
  `output_limit=1024` (a sizing choice made to protect the long_context
  decode budget) caps it mid-reasoning → empty `content`. This is a
  **probe-budget artifact introduced by the v2 sizing**, not an inability to
  select tools. `tool-read-2` passed 2/2 (784 tok, valid `read_passages`
  batch) and `tool-fetch-2` passed 2/2 (992 tok, valid `tool_request` batch) —
  both had failed in the worker run, i.e. the model's reasoning length varies
  run-to-run around the 1024 budget line. `tool-fetch-2`'s worker-run
  `wrong(['web_search'])` is **genuine tool-selection variance** (a real
  capability read). **Net: `tool_selection` 7/10 = 1× stable
  budget-exhaustion artifact (fixable by raising `output_limit` for the tool
  tests, e.g. 2,000) + 1× boundary variance + 1× real wrong-tool. It does not
  change the overall `usable=False` verdict, which is carried by the
  `long_context` suite-topology boundary.**

**Net (a)+(b) — corrected:** the CPU fallback lane was silently running a
baseline-SSE2 build on an AVX2/AVX512 CPU (a ~6.9× prefill tax with no
contention to remove it). Repointing to the AVX build (durable) removed the
P9-1 forum throughput wall (901.7s no-token → 131.8s). (b) proves the
research family is **servable** on this lane (8/10) but does **not** clear the
full `usable` bar as run: `long_context` is a suite-topology boundary (300s
budget vs 74.3 tok/s CPU prefill) and `tool_selection` is a genuine
capability read pending its replay verdict. The durable `capability_reports`
row (`01a241b8`, `usable=False`) is the honest §21.5 state: research
capability on the CPU fallback is **dispatch-blocked until a future lane/
suite change** (e.g. a longer long_context budget for CPU lanes, or a
GPU-shared lane for the capability suite) — NOT an operator misconfiguration.
