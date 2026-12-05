# Attempt-12 lever research (2026-12-04)

Read-only research for two open r10/r11 defect classes, done while :8090 burns
attempt-11. No code changes. Findings below are candidate levers for attempt-12;
each needs an A/B on the free :8090 lane (via the ADR-0078 A/B harness) before
any lockstep promotion.

## 1. Mid-string JSON breaks (3/11 of r10 full-arm invalids; the "real post-attempt-8 target")

**Class definition (ADR-SDX-036):** the model's forum batch JSON dies
MID-STRING — `finish_reason=stop` with the stream cut inside a post body or
rationale, leaving unterminated strings/brackets. Distinct from the trailing
`Extra data` class (which ADR-SDX-024 shape-matching partially covers) and
distinct from truncation (`finish_reason=length`).

**Landscape (global internet, 2026-12-04):** every public JSON-repair
library (`jsonrepair`, `fencepick`, `repair-json-stream`, `llm-json-repair`,
`json-repair-llm`) targets **trailing truncation** — close dangling strings,
synthesize missing `]`/`}`, strip trailing commas. None address mid-string
breaks because they assume "the model would have finished the JSON".

**Why that assumption fails for us:** the break is at `finish=stop`, so the
model *chose* to stop mid-JSON — the JSON-competence floor, not the cap.
Trailing-repair libs would close the string but the post is content-incomplete;
the repaired object would pass parsing but fail Pydantic semantic validation
(or produce a degenerate post). So **off-the-shelf repair is the wrong lever**
for the mid-string class.

**Candidate levers (ranked):**

1. **Salvage the COMPLETE prefix objects (new).** The forum batch is a JSON
   array of posts. A mid-string break in post N's body leaves posts 1..N-1
   fully intact inside the broken string. A salvage pass that walks the raw
   response, extracts each top-level array element that is itself a complete,
   parseable, Pydantic-valid object, and dispatches those — dropping only the
   broken tail — converts a 0/N round into (N-1)/N. This is the batch-parallel
   analogue of what the repair loop already does per-call, and it costs zero
   extra model calls. The existing ADR-SDX-024 shape-matching salvage is
   narrower (trailing closer class); prefix-object salvage is a distinct,
   strictly additive pass. **Highest ROI candidate** — pure parsing code,
   testable offline against captured r10 broken responses (we have them in
   model_calls.raw_response), no GPU needed to design, only a small :8090 A/B
   to confirm end-to-end.
2. **Grammar soft-target on post body length (ADR-SDX-031, re-scoped).** r10
   showed 8/11 of the full-arm invalids were long-register draws (mean 5,198
   chars vs baseline 4,182) hitting cap-adjacency — longer strings give
   mid-string breaks a longer runway. Calibrating the taught body target to
   the measured register (3,000–6,000 typical; 8,000 hard limit) shrinks the
   break surface. Orthogonal to (1); stackable.
3. **Structured per-post calls (structural, not prompting).** Emit one post
   per model call instead of a batch array — a break then kills 1/1, never
   N-1, and the salvage problem disappears. Rejected for now: multiplies
   model calls (and GPU tokens) by the post count, which fights the
   throughput constraint that is the real P9-1 wall on CPU lanes. Keep as the
   fallback if (1) salvages < 80% in the A/B.

## 1.5 OFFLINE A/B RESULTS (2026-12-04, post-attempt-11, zero GPU)

Replayed all 128 invalid_output raw_responses from r10 (5 full-arm runs) +
r11 (5 runs) through the real validator (`_forum_batch_model(True)`, same
TypeAdapter path as `_forum_batch_validator`). The json-break class is 60/128.

**Verdict: prefix-object salvage recovers 25/60 (42%) of json-breaks —
batch-accepted end-to-end by the production Pydantic model, zero extra model
calls. Existing ADR-SDX-024 salvage rescued 0/60 of this class** (it only
covers the trailing-closer shape), confirming prefix salvage is a distinct,
strictly additive pass.

Breakdown of the 60 json-breaks:
- 25 (42%) contain >=1 complete, Pydantic-valid action object → batch of
  valid actions accepted (40 valid actions total across them).
- 8 (13%) break inside action #0 → nothing whole to dispatch (candidate for
  the "fresh retry on actions-array prefix" variant, deferred).
- 26 (43%) have their single complete object malformed INTERNALLY by an
  unescaped quote in the post body (`Expecting ',' delimiter` mid-body) —
  the JSON-competence floor; no parser-side salvage reaches it.
- 2 (3%) other single-object Pydantic rejects.
- **0 complete objects were over-cap-invalid** → a salvage pass that
  re-runs the cap check before dispatch is contamination-free (no
  string_too_long objects would ever be dispatched as salvaged).

Ceiling statement: prefix-object salvage's hard ceiling is ~42% of json-break
invalids (≈ half of r10-full-arm's 18.3% invalid rate, since json-breaks are
~8/11 of that class mix). It is the single highest-ROI invalid lever
proven so far: pure parsing code, offline-verified, zero GPU, zero extra
model calls.

## 2. Dead-dissent / stance-suppression (r10: 0 oppose stances in 16+ calls)

**Class definition (ADR-SDX-036):** the model CAN oppose (sdx_stances has
128 historical rows, 8 oppose) but at the forum-review prompt shape, even an
explicit oppose-incentive yielded 0/8 declare_stance — suppression at the
prompt shape, not inability.

**Landscape (global internet, 2026-12-04):**

- **CFMAD (arXiv:2406.11514)** — Counterfactual Multi-Agent Debate: *preset*
  stances override inherent bias; agents are compelled to justify a
  predetermined answer against a skeptical critic. Directly supports the
  finding that stance is prompt-ASSIGNABLE, not sampled.
- **"Not All Flips Are Conformity" (2606.00820)** — decomposition of stance
  convergence in MAD; shows an **"independence-promoting" prompt**
  ("provide your own best answer… do not feel pressured to agree") measurably
  reduces sycophantic conformity. Sycophancy = the exact mechanism of our
  dead-dissent (conformity to the pro-post-author default).
- **Stance-detection system comparison** — agent-based debate is *more
  expensive and not more effective* than well-shaped single-shot prompting
  for stance tasks. Important negative result: the lever is prompt SHAPE,
  not adding agents.

**Candidate levers (ranked):**

1. **Independence-promoting + stance-assignment rewrite of the forum-review
   CONTEXT INSTRUCTIONS (new).** Two-part: (a) an explicit
   independence-promoting clause ("your stance is your own judgment of the
   thread, not a reaction to the post author; do not default to support"),
   and (b) per-agent preset-stance assignment drawn from the agent's existing
   persona/alignment profile (CFMAD-style) so `declare_stance` is the
   confirmation of an assigned position, not a de novo decision. Pure
   prompt/grammar surface, §21.5-lockstep-safe (no new actions; stances are
   already a legal vocabulary), A/B-able with the existing 16-call recipe
   (exact production prompt, only CONTEXT INSTRUCTIONS varied — the same
   design that proved the suppression class).

**Code-grounding (2026-12-04, read-only, zero GPU) — the exact injection
points, so this lever is ADR-ready for attempt-13:**
- **Part A (independence clause) is a STATIC one-liner.** The forum prompt is
  `forum_action_schema_text(sdx)` (forum_actions.py:765) — a static
  function shared by ALL agents (no per-agent parameter), composed into the
  system prompt at workflow.py:348 (the FORUM_SESSION branch). Part A goes
  into `stance_rules` (forum_actions.py:779, the existing
  "your FIRST action is 'declare_stance'" block) — the SAME surface ADR-SDX-037
  lever 2 used, so it is proven §21.5-lockstep-safe and A/B-able with the
  16-call recipe (exact production prompt, only CONTEXT INSTRUCTIONS varied).
- **Part B (per-agent preset stance) has a real but LARGER injection point.**
  `load_context_inputs` (context_loader.py) receives `agent_id` + `role`
  (workflow.py:358-359) and already derives the per-agent "forum role line" —
  so a CFMAD-style per-agent assigned position CAN be injected there. But it
  is NOT a one-line prompt change: it is a new per-agent prompt surface +
  (for the dissenter role) the `role_context=dissent` path is already
  role-gated (forum_controller.py:1001-1003). **Part B is therefore a
  SEPARATE, larger lever** — attempt-13 candidate, not stackable onto
  attempt-12 (which isolates salvage as the single variable).
- **Attempt-13 recommendation:** Part A ONLY (static one-liner in
  `stance_rules`), A/B'd with the 16-call recipe against the r10 0-oppose
  baseline (the same design that proved the suppression class). Hold Part B
  until Part A's measurement shows how much of the floor is sycophancy
  (prompt-shape-recoverable) vs. de-novo-stance-decision cost (needs Part B).

**Part A clause — drafted (2026-12-05, ADR-ready).** The current `stance_rules`
(forum_actions.py:779-792, `sdx=True` branch) ends with the ADR-SDX-037 lever-2
sequence sentence: *"When reacting to another agent's proposal or claim, your
FIRST action is 'declare_stance' (support / oppose / uncertain /
needs_more_evidence); 'publish_post' is for new material no existing proposal
covers."* Part A appends ONE independence sentence to that same static string
(no new grammar surface, §21.5-lockstep-safe, A/B-able with the 16-call recipe):

> "Choose the position that reflects YOUR OWN assessment of the evidence in the
> thread — not a reaction to the post or proposal author. 'support' is not a
> default: oppose or needs_more_evidence are correct whenever the evidence
> leaves you uncertain about the claim, and do not soften a real objection to
> 'uncertain' to avoid disagreement."

- **Mechanism targeted:** sycophantic conformity to the pro-author default
  (the "Not All Flips Are Conformity" independence-promoting lever, §21.5-safe
  because it only re-weights an existing legal vocabulary — `oppose`/`needs_more_evidence`
  already exist in the schema; no new actions, no grammar change).
- **A/B design (attempt-13):** 16-call recipe, exact production prompt, CONTEXT
  INSTRUCTIONS varied only by this sentence; metric = declare_stance breakdown
  (oppose / needs_more_evidence counts) vs the r10 0-oppose baseline + r11
  (solo 1/0.5, full-rep2 2/0.133, panel 0). Success = oppose floor moves without
  a publish-post / invalid-rate regression.
- **Deliberately NOT included (Part B territory):** any per-agent preset stance
  ("you ARE the dissenter") — that needs the per-agent injection point and is a
  separate lever.
2. **Oppose-floor metric in the round harness (cheap, first).** Track
   declare_stance breakdown per arm as a first-class column in the r11/12
   combined report (it's already in the DB; the `evaluate` verb just doesn't
   surface it). Zero model cost; makes the next round's stance outcome visible
   without a separate A/B.
3. **Multi-agent debate (rejected).** CFMAD-style critic rounds would work
   but multiply model calls 2–4× per activation — wrong trade under the
   throughput wall, and the stance-detection comparison says it isn't even
   more effective than the prompt-shape fix.

## 3. Session-length cap (attempt-12 single-variable isolation)

**Problem (ADR-SDX-038):** the full-arm invalid rate climbs 8→14→26.5% across
serial reps, and r11's accepted-body register climbed with it (2784→5811→6056
chars mean) — more long-register draws → more body>8k (0→6→12) and more
mid-string JSON breaks (7→9→17). **Honest caveat:** length is NOT proven to
*cause* the register growth — r10's no-lever control register *declined*
with length (5198→4403→3952). The relationship between session length and
register is non-monotonic / stochastic. What IS robust: r11's rep2 is the
longest run in either round (93 posts, 132 calls, 4.83M tok) and has the
highest invalid rate (26.5%); bounding the run length is a cheap way to keep
the draw distribution in the lower part of the register band and is the
single cleanest control variable available for attempt-12's A/B.

**Mechanism:** `run_forum_round.py` freezes `SESSION_ACTIVATIONS=100` as the
room's activation ceiling (via `_freeze_ceilings`). The driver sends exactly
3 nudges (full arm) and then stops; between nudges, the model's own dynamics
determine how many activations fire. Rep2 hit 132 model-calls / 93 posts —
past the 100-activation ceiling (repair-loop inflation on top of 93 posts).
It is the longest run in either round and the highest-invalid run. Shorter
runs in both rounds (r11 rep0: 69 posts/8.0%; r10 reps: 9.2–18.3%) sit
lower in the invalid band, so capping length is the cheapest single control
to hold the distribution in the lower band — it is a *control variable* to
make attempt-12's A/B interpretable, not a claimed fix for the register.

**Design (attempt-12):**
- Lower `SESSION_ACTIVATIONS` from 100 → **70** (one-line constant in
  `run_forum_round.py`). This caps the run at ~70 posts (≈55-60 actual posts
  after repair-loop inflation), keeping the register below the 7-8k band.
- Keep the 3-nudge schedule (the §23.1 discussion lever is unchanged).
- Keep `SESSION_TOKENS=5M` (non-binding at 70 activations; ~3.5M expected).
- Keep `SESSION_WALL_S=10800` (safety cap, non-binding).
- **Single variable:** with the register capped, the salvage lever (if
  implemented) is the only thing that can change the invalid rate. If the
  invalid rate drops below r10's 12.7% (the no-lever rep2 baseline) with
  salvage ON vs OFF, the lift is attributable to salvage, not to session
  length.
- **Pre-commit:** if the capped full arm still shows ≥15% invalid at 70
  activations, the remaining invalids are the JSON-competence floor (the
  43% unescaped-quote class that no parser-side salvage reaches), and the
  next lever must be prompt-shape (structure/escaping guidance), not
  salvage.

## Execution order (post-attempt-11, :8090 free)

1. ✅ **DONE — offline salvage A/B** (replayed r10+r11 captured broken
   raw_responses through the production validator): prefix-object salvage
   recovers **42%** of json-breaks (25/60), existing salvage 0%. See §1.5.
   **Below the 80% gate** this plan pre-committed — but the 80% gate assumed
   salvage could close most of the class; the measured ceiling is bounded by
   the JSON-competence floor (26/60 unescaped-quote breaks, unparseable).
   The salvage is still net-positive (zero extra model calls, recovers 40
   valid posts) — implemented behind `AGORA_FORUM_PREFIX_SALVAGE` and confirmed
   at three zero-GPU levels; see §1.5.1 for the status and the one remaining
   gate (the live :8090 16-call A/B).

## 1.5.1 Implementation + offline 3-level confirm (2026-12-04, zero GPU)

**Decision taken (operator):** (a) — implement the prefix-salvage pass behind a
feature flag + confirm end-to-end before attempt-12. Confirmed at THREE levels
before any GPU burn (all zero-GPU, all 2026-12-04):

1. **Merged-code replay** (`/tmp/salvage_merged_confirm.py`): the COMMITTED
   `parse_forum_batch` (not a hand-rolled probe) recovers **25/60 (42%)** of the
   60 real r10+r11 mid-string breaks with the flag ON and **0/60** with the flag
   OFF — reproducing the §1.5 offline probe exactly (S70h guard: the
   implementation does not diverge from the probe).
2. **Parse-level unit tests** (6, `tests/unit/test_forum_actions.py`): flag-on
   recovery, flag-off byte-identical rejection, break-at-action-0 unrecoverable,
   stop-at-first-invalid (never dispatch an object after a broken one),
   never-dispatches-over-cap, validator lockstep.
3. **End-to-end dispatch** (2, `tests/integration/test_forum_execution_soc66.py`):
   a broken batch driven through the **real `ForumActionController`** (built the
   way `workflow.py` builds it — frozen participation → role/flags) commits
   exactly the salvaged prefix as a real `Post` row with the flag ON, and zero
   effects with the flag OFF. This closes the one unknown the offline A/B could
   not (a subset-batch dispatch).

The **live :8090 confirm** (the round's final confirm-before-ship, per
ADR-SDX-038 decision 3c) **HOLDS** — see §1.6 (24-call A/B, all A-gates PASS).
The fire-ready pair is committed (ops: boundary_attempt12.sh + launch_r12_forum.sh,
salvage-ON + session-cap-70, fail-closed guards assert salvage-ON at runtime).

### §1.8 Launch conditions (2026-12-05, attempt-12)

- **PIN:** `b5562a4` (salvage `4600909` + classifier `1fdee8a` + ADR confirm in image).
- **Lever (single variable):** prefix-salvage ON (`AGORA_FORUM_PREFIX_SALVAGE=true`
  at runtime) + full-arm session-length cap **70** (`AGORA_EVAL_SESSION_ACTIVATIONS`).
  L1 body soft-target REVERTED (absent, guard-verified); L2 stance-first sequence
  text kept (present).
- **Arm spec:** full:3, panel:1, solo:1 (same shape as r11 → clean single-variable A/B).
- **Boundary:** PASS, 12/12 gates (DBOS 119→0, stale arm rooms archived, SearXNG 200,
  tripwire open, salvage+runtime-flag verified in image, L1-absent/L2-present asserted).
- **Ops incident (no GPU cost):** first fire aborted by the arm-room drain guard —
  a false positive from the guard's fixed 5-min window catching the prior manual
  boundary's legitimate archive. Fixed to diff arm-room state vs a pre-drain
  snapshot (`d24a94e`); second fire clean.
- **Salvage attribution tool:** `salvage_hits.py` (committed `349bbef`) — salvage
  fires on attempt 1 → the call records `outcome='ok'` (no "salvaged" flag in DB);
  the detector finds the observable signal (`ok` `act:` call whose raw content fails
  `json.loads`) via the official join and reports per-run invalid rate WITH vs
  WITHOUT salvage. First live read (in-flight run): 4 salvage hits, raw rate would
  be ~0.11–0.14 without salvage vs ~0.05 with it.
- **Round process:** `proc_ed3219ffc38d`.

## 1.6 Remaining post-attempt-11 work (safe, no GPU unless noted)

- ✅ **Offline salvage A/B + implementation + 3-level confirm** (§1.5 / §1.5.1).
- ✅ **Oppose-floor column in the harness** — was "merge anytime, docs + report
  only"; ALREADY merged (ADR-SDX-033) and CONFIRMED LIVE in the r11 report:
  `forum_stance_oppose` / `forum_disagreement_rate` / `forum_stance_positions`
  are computed (collect.py:235 `position = 'oppose'`), written to the report
  (metrics.py:290-294), and listed (analyze_round.py:60-69). r11 values: solo
  oppose=1 (0.5), panel 0 (0.0), full reps 0/0/2 (0.0/0.0/0.133). This is the
  ADR-SDX-036 dead-dissent reclassification data — oppose is MEASURABLE, not
  absent (the model CAN oppose; the r10 prompt shape suppressed it).
- ✅ **Live :8090 salvage A/B (24 calls, 31,843 tok) — CONFIRM HOLDS**
  (2026-12-05). `ops/benchmarks/section23/salvage_live_ab.py` replayed the
  exact production forum-SDX prompt and parsed each live output through the
  COMMITTED `parse_forum_batch` OFF vs ON (identical live outputs — no
  lane-exclusivity control needed). Gates: A2 zero-regression PASS (16/16
  valid identical), A3 zero-over-cap PASS, A4 monotonic PASS, A1 PASS.
  S70h finding: all 8 live breaks are complete-JSON schema-invalid (see below),
  none is the mid-string decode-fail class → A1 holds vacuously on scope.
  Full record: ADR-SDX-038 "Live :8090 confirm" section (commit b5562a4).
- **Stance-independence prompt A/B** (same 16-call recipe, GPU) — the
  prompt-shape lever for the 58% of json-breaks + the dead-dissent / oppose
  floor that salvage structurally cannot reach.

### §1.7 New class discovered by the live A/B (2026-12-05): complete-JSON schema-invalid

The 24 live draws surfaced a **distinct invalid class** that the ADR-SDX-036/038
decompositions had not isolated: the model returns **valid, complete JSON** but
the full-batch `model_validate` fails on a schema-invalid action (e.g. a `yield`
with an invalid field). The ADR-SDX-038 mid-string salvage does **not** apply to
it — the dispatch path only attempts salvage on JSON *decode* failure.

Offline A/B (zero GPU, `model_calls` since 2026-12-01, n=1196 act: calls):

| class | n | share | committed prefix-salvage recovers |
|---|---|---|---|
| (a) valid batch | 994 | 83.1% | n/a (already valid) |
| (b) decode-fail (ADR-038 mid-string class) | 130 | 10.9% | 73/130 (offline, r10+r11 raws) |
| (c) complete-JSON schema-invalid | 72 | 6.0% | **21/72** (25 actions, 0 over-cap) |

- The committed "stop-at-first-invalid" semantic recovers 21/72 (action-count
  dist {1:17, 2:4}; max recovered body 7,538 < 8,000 cap; zero over-cap).
- The alternative "skip-invalid, keep later valid" semantic would cover **71/72**
  (n_skip dist {1:40, 2:18, 3:12, 4:1}) — a bigger but **riskier** design (it
  would dispatch actions that follow an invalid one, breaking the measured
  "a valid object never follows a broken one" invariant that justified
  stop-at-first-invalid on the decode-fail class). Measured as the design-space
  bound only; NOT the shipped semantic.
- **Zero regression by construction:** the extension path (post-`model_validate`
  failure) is unreachable on the 994 valid batches — they parse first.
- **Candidate next-round lever** (out of attempt-12 scope, recorded): extending
  salvage to the complete-JSON class. If attempt-12 shows class-(c) persists at
  ~6% of the full arm, the stop-at-first-invalid extension is a ~3.4-point
  invalid-rate lever (21/72 of 6.0%) with the same safety profile as the shipped
  salvage (Pydantic final arbiter, feature-flagged, prefix-only).

### §1.7.1 Attempt-13 pre-spike: the extension is skip-invalid-dominated (2026-12-05, zero GPU)

`/tmp/spike_json_ext.py` (read-only, all class-(c) raws since 2026-12-01,
n=1196 act: calls → **140 class-(c)**; the class grows with rounds, so the
window matters):

- **Shape: 140/140 are `{"actions":[...]}`** dicts — the parsed-dict extension
  (filter `actions` to valid, re-`model_validate`) is well-defined; no
  schema_version variance.
- **First-invalid index distribution: {0: 115, 1: 18, 2: 4}.** **82% of the
  class breaks at action #0** — the model emits ONE schema-invalid action as its
  only (or first) action. Stop-at-first prefix salvage recovers **22/140**
  (26 actions, max body 7,210 < 8,000 cap, **0 over-cap**) — a **15.7%**
  recovery rate, vs the mid-string class's 42%.
- **The semantic inverts for this class.** For mid-string breaks (ADR-038),
  stop-at-first == all-valid (0 deltas: a valid object never follows a broken
  one). For class-(c), **skip-invalid is strictly larger: 21/140 recoverable
  ONLY by skipping the invalid #0 and keeping later valid actions.** The
  justification for stop-at-first (decode-corruption contamination) does not
  transfer: each action in a class-(c) batch is individually schema-valid by
  construction (the batch-level failure is one bad object among good ones).
- **Design recommendation for attempt-13 (if class-(c) persists in r12):** the
  extension should be **skip-invalid for the complete-JSON class only** (each
  surviving action passes the full TypeAdapter + the re-validated batch passes
  `model.model_validate` — caps, batch constraints, extra="forbid"), while the
  mid-string path keeps stop-at-first. Upper bound: 22 + 21 = 43/140 (30.7%)
  of class-(c) → ~1.8 points off a 6% class. The risk delta (dispatching
  actions that FOLLOW an invalid one) must be explicitly accepted in the ADR —
  it is measured, bounded (21/140), and individually schema-validated, but it
  does break the "no action after a broken one" invariant of the shipped path.

## Sources

- arXiv:2406.11514 — Counterfactual Debating with Preset Stances (CFMAD)
- arXiv:2606.00820 — Not All Flips Are Conformity (MAD stance decomposition)
- A Systematic Comparison of Prompting and Multi-Agent Methods for
  LLM-based Stance Detection (15 models, 14 subtasks)
- jsonrepair / fencepick / repair-json-stream / llm-json-repair repos
  (trailing-truncation repair landscape)
