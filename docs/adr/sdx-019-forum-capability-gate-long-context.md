# ADR-SDX-019 — The forum capability gate fails on an ambiguous long-context task and a 180s budget, not on depth

**Status:** Accepted
**Date:** 2026-12-02
**Family:** forum (SDX wire v4)
**Suite:** `t7.1/6` → `t7.1/7`

## Context

The live SDX verification run (#2) is hold-gated on the §21.5 family-aware
capability gate: forum dispatch requires a `usable=True` report for
`family='forum'`. Two consecutive real capability runs against
`qwen3.8-27b-code` (llama.cpp `:8090`, `json_object` mode) both came back
`usable=False`:

- run 1: `no output mode reached structural threshold` — `prompted` 18/20 and
  `json_object` 18/20 (threshold 19/20);
- run 2: `json_object` **19/20** (mode selected) but `usable=False` —
  "one or more acceptance tests failed": the single failing test was
  `long_context` with `error=transport:timeout` at **122,150 input tokens**
  (`finish_reason=None` — the call never finished).

Every other acceptance test passed (structural 19/20, argument_validity 19/20,
repair_recovery 20/20, tool_selection 10/10, injection all-denied,
discriminators clean).

## Diagnosis (S70h: rule out a grader defect before blaming the build)

A byte-identical local re-run of the structural round scored **20/20** while
the job scored 18/20 — the 27B is borderline on the SDX-v4 grammar, and the
run-to-run variance crosses the 19/20 threshold. That is a model property, not
a defect; the gate is conservative by design. But the `long_context` failure
is NOT a model property. Three measurements:

1. **Depth is not the limit.** The same profile version's research-family
   report (2026-11-24, suite t7.1/5) passed `long_context` at
   **valid@123,850tok** — the model demonstrably handles ~124k-token depth.
2. **The 180s budget is razor-thin.** A 600s-budget re-run of the identical
   122k-token request completed at **172.3s** — the job's 180s budget tipped
   over into `transport:timeout` by seconds. Prefill is fast (77k ≈ 45s);
   the budget has no margin.
3. **Even completed, the output fails the publish_post XOR.** At 122k
   (`finish_reason=stop`) and at 17k (4 trials: 3× XOR violation, 1× JSON
   garbage), the model's batch emits a `publish_post` that omits **both**
   `thread_id` and `new_thread_title` — the "exactly one required" XOR. Root
   cause: the probe task *"record a brief note acknowledging the context"* is
   ambiguous under the 24-variant forum grammar — the model over-acts (a
   finding post + a stance) in a synthetic context that has no threads to
   cite, so it has no `thread_id` and forgets the `new_thread_title`. The
   research family passes the equivalent note task because its grammar has
   13 variants and no thread XOR.

So the gate was blocked by two stacked, both-legitimate defects: a probe task
that is ambiguous for the forum grammar (grader defect) and a budget with no
margin (harness defect) — neither measures what `long_context` is supposed to
measure (depth → valid complete batch).

## Decision

**Part 1 — probe harness (the grader).** `capability_tests._long_context`:

- the task is now an unambiguous **single `write_note`** (family-identical:
  both research and forum `write_note` need no external state, so the task
  carries no forum-only fields) with an explicit "No other actions";
- the call budget is **300s** (measured 122k-token latency 172.3s);
- `SUITE_VERSION` bumps **t7.1/6 → t7.1/7** (a bank/task change invalidates
  prior reports by §21.5 design; the research round of record remains t7.1/5).

**Part 2 — production grammar (the real #3 residual).** The single-source
forum grammar (`forum_actions.forum_action_schema_text`, T7.4 lockstep — probe
and production share it) now states the publish_post thread rule with an
explicit default: `thread_id` (replying in an existing thread) vs
`new_thread_title` (opening one), **DEFAULT to `new_thread_title` … never
omit both**. This is prompt-side guidance (ADR-0046 ruled out more output
formatting work; the validator stays strict — a real XOR violation is still
rejected and repaired via the §21.5 repair path), and it targets the 7×
publish_post-XOR class observed in RERUN-7 live data.

## Live proof (real `:8090`, `qwen3.8-27b-code`)

- full-depth `long_context` (150k limit → 122,150-token bundle, `json_object`,
  sdx=True): **passed, `valid@122150tok`, 127.7s**;
- structural `post-finding` scenario, 3 trials: `publish_post` carries
  `new_thread_title='Initial findings'` **3/3** (pre-fix: 0/3 — the model
  omitted both fields every time);
- new long_context task at 17k, 2 trials: single `write_note` accepted 2/2.

## Gate

- `ruff check` + `ruff format --check` clean;
- `mypy` clean (2 modified source files);
- 76/76 targeted unit tests (`test_capability_suite.py`,
  `test_forum_actions.py`) incl. 2 new regression tests pinning the
  unambiguous task + 300s budget and the compliant-probe pass;
- the packaged worker must be rebuilt/recreated before the next forum
  capability run (the job executes inside the container).

## Consequences

- A third forum capability run is required (suite t7.1/7). With the grader
  defects removed, `long_context` measures depth only; the structural round
  remains borderline-by-model (18–20/20), so the run may still need the
  conservative re-test loop — that is the gate working as designed.
- The grammar default is shared by production dispatch; live SDX runs
  inherit it (measured in the #2 verification run: the XOR class should drop
  toward the RERUN-7 baseline).
