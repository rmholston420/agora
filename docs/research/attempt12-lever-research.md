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
2. **Oppose-floor metric in the round harness (cheap, first).** Track
   declare_stance breakdown per arm as a first-class column in the r11/12
   combined report (it's already in the DB; the `evaluate` verb just doesn't
   surface it). Zero model cost; makes the next round's stance outcome visible
   without a separate A/B.
3. **Multi-agent debate (rejected).** CFMAD-style critic rounds would work
   but multiply model calls 2–4× per activation — wrong trade under the
   throughput wall, and the stance-detection comparison says it isn't even
   more effective than the prompt-shape fix.

## Execution order (post-attempt-11, :8090 free)

1. ✅ **DONE — offline salvage A/B** (replayed r10+r11 captured broken
   raw_responses through the production validator): prefix-object salvage
   recovers **42%** of json-breaks (25/60), existing salvage 0%. See §1.5.
   **Below the 80% gate** this plan pre-committed — but the 80% gate assumed
   salvage could close most of the class; the measured ceiling is bounded by
   the JSON-competence floor (26/60 unescaped-quote breaks, unparseable).
   The salvage is still net-positive (zero extra model calls, recovers 40
   valid posts), so it is a candidate — not an automatic ship. **DECISION
   NEEDED (changes the action):** (a) implement the prefix-salvage pass
   behind a feature flag + A/B it end-to-end on :8090, or (b) hold it and
   spend attempt-12 on the prompt-shape levers (body re-scoped out by
   ADR-SDX-038; stance-independence prompt) which address the 58% the
   salvage structurally cannot reach.
2. If (a): :8090 A/B (16-call recipe) confirming end-to-end dispatch of
   salvaged posts + that no over-cap object is ever dispatched.
3. Stance-independence prompt A/B (same 16-call recipe, stacked or separate).
4. Oppose-floor column in the harness (merge anytime; docs + report only).

## Sources

- arXiv:2406.11514 — Counterfactual Debating with Preset Stances (CFMAD)
- arXiv:2606.00820 — Not All Flips Are Conformity (MAD stance decomposition)
- A Systematic Comparison of Prompting and Multi-Agent Methods for
  LLM-based Stance Detection (15 models, 14 subtasks)
- jsonrepair / fencepick / repair-json-stream / llm-json-repair repos
  (trailing-truncation repair landscape)
