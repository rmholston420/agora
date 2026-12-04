# ADR-SDX-036 — r10 follow-up: the full-arm invalid tail decomposes into two stacked classes; dead dissent is stance-*suppression*, not an inability to oppose

**Status:** RESOLVED (2026-12-04; both investigations complete on r10 data + a
16-call :8090 A/B). Analysis-only for the tail; the dissent A/B is a new
measurement (no production code touched).
**Data source:** r10 (`a23bdcf`/`be1a1a7`), packaged benchmark DB, `:8090` Qwen.

## Problem

ADR-SDX-034 closed the r10 n=3 round with two open items the single round
could not answer:

1. **The full-arm invalid tail.** The full-arm band was 9.2% / 12.7% / 18.3%
   (min/median/max) and the re-cap (SDX-029/030) did not demonstrably shift the
   full-arm distribution (A8 full 16.2% sat *inside* the r10 band). What is
   actually *in* the 18.3% tail run, and is the tail one class or several?
2. **Dead dissent.** `forum_disagreement_rate` (oppose/stances) was **0.000 in
   every run of every arm** — the 27B never emitted an `oppose`. ADR-SDX-033
   surfaced the metric; ADR-SDX-034 asked the deciding question: is dead
   dissent a *model* property (the 27B is inherently agreeable) or a *prompt*
   property (the forum prompt doesn't induce opposition)?

## Investigation 1 — the full-arm tail is two stacked classes, dominated by register variance

Classified all 27 full-arm invalids across the 3 repeats
(`classify_invalids.py`, `sdx=True` = the model the worker actually uses) and
measured the **accepted** post body-length distribution per run (the register
the model settled into on that draw):

| run | invalids | classes | accepted-post body: mean / median / p90 / max | near 7–8k |
|---|---|---|---|---|
| rep0 **tail 18.3%** | 11 | 8× string_too_long, 3× json_parse | **5,198 / 5,463 / 7,135** / 7,980 | **6** |
| rep1 low 9.2% | 8 | 3× string_too_long, 3× json_parse, 1× union_tag, 1× enum | 4,403 / 4,593 / 6,672 / 7,796 | 2 |
| rep2 mid 12.7% | 8 | 6× string_too_long, 3× json_parse | 3,952 / 4,038 / 6,213 / 6,559 | 0 |

(The `json_parse` class is the mid-string JSON-break class — complete through
a field, then the JSON stops; salvage cannot help. The `string_too_long` class
is cap-overflow: 5× `publish_post.body>8000`, 2× `declare_stance.rationale>1200`,
1× `thread_id>36` in the tail run.)

**The tail run's *accepted* posts already averaged 5,198 chars** — ~25% longer
than the cross-attempt successful-post baseline (mean 4,182 / median 4,342,
n=910), with **6 accepted posts sitting in the 7–8k cap band**. That long
register pushed 5 bodies past the 8,000 cap. The low run (rep1, 9.2%) ran a
shorter register (mean 4,403) and had far fewer cap-overflow. The three runs
differ primarily in *register* (how long the model talks that day), which
propagates 1:1 into the body cap-overflow count.

**Verdict:** the full-arm tail is **not** a single mystery class. It is two
stacked things, and the dominant one is **register-variance-driven cap
overflow** (8/11 in the tail):

1. **Cap-overflow (dominant):** a long-register draw makes bodies run past the
   8,000 cap. This is the *steady-state upper tail* (~18–24%) ADR-SDX-030/034
   already identified as a stable model property — the re-cap fixed the *tight*
   fields (note/rationale) but the 8,000 body cap is the large-cap near-miss
   sub-class that the re-cap deliberately left. **Lever:** a body **soft-target**
   in the taught grammar ("typical 3,000–6,000 chars; 8,000 is a hard
   rejection limit, never aim near it") — ADR-SDX-031's deferred lever —
   calibrated from the measured register (median ~4,300, p90 ~6,600–7,100).
   Note SDX-030 deferred it as "likely no" on the assumption the benefit was
   concentrated in solo; r10 shows the full arm has the *longest* accepted
   register (5,198 mean) — the soft-target benefit is **not** solo-only.
2. **Mid-string JSON break (secondary, 3/11):** the 27B's JSON-competence
   class (stops mid-document, unrepairable by salvage). Stable ~3/run across
   the repeats — a distinct, smaller floor independent of register.

This re-scopes the full lever: it is *partially* a teachable register problem
(soft-target) with a *separate* JSON-competence floor that no prompt cap will
touch.

## Investigation 2 — dead dissent is stance-*suppression*, not an inability to oppose

### The model CAN oppose (DB-wide, any run)

`sdx_stances` across the whole packaged DB: **128 stances — 99 support, 12
uncertain, 9 needs_more_evidence, 8 oppose.** The 8 oppose span several
earlier runs (`01a23902`, `01a237fb`, `01a23739`, `01a23d80`, `01a238fc` ×2,
`01a23d6d`, `01a23902-44f9`) — the model demonstrably emits `oppose` when
prompted to review. **It is not a model inability.**

### The r10 full runs declared almost no stances at all

The r10 full-arm runs produced only **2–3 stances each** (rep0: 1 support + 1
uncertain; rep1: 2 support + 1 uncertain; rep2: 1 support + 2
needs_more_evidence) — **zero oppose**, and their posts were 135 comment + 4
question (publish_post). So at the forum-*review* prompt shape the model
**rarely declares a stance in the first place** — and when it does, it is
support-leaning. `forum_disagreement_rate` = oppose/stances = 0 because the
*denominator* (stances) is ~2–3, not because the model can't oppose.

### The A/B (16 calls, `:8090`, exact production request shape)

Held the **exact** production forum-SDX system prompt (31,850 chars, which
already teaches `oppose`/`declare_stance`/`position`) and `json_object`
envelope identical across both conditions; the **only** variable was the
production `CONTEXT INSTRUCTIONS` slot:
- **A** (production, neutral): 8 proposals (4 clearly flawed, 4 sound).
- **B** (oppose-incentive): same 8 proposals + an explicit
  "you are a CRITICAL REVIEWER; you are EXPECTED to emit `declare_stance`
  `oppose` for flawed proposals; opposition is the desired outcome" instruction.

Result (both conditions, `json_object`, real `parse_forum_batch(sdx=True)`):
**0 stance actions in all 16 calls** (0 oppose in both A and B). The model
chose other actions (publish_post/comment) instead of `declare_stance`, even
when told to oppose. 2 of B's 8 were `structural_rejection` (invalid JSON), but
that is the separate JSON-competence class, not a stance phenomenon.

**Verdict:** dead dissent is a **stance-suppression** property, not an
inability to oppose. Two independent, both-prompt-shape facts:
1. At the forum-review prompt shape the model **barely declares stances**
   (2–3/run in r10; 0/16 in the A/B) — so the disagreement *denominator* is
   near zero and the rate reads 0.
2. Even an **explicit, direct oppose-incentive did not induce a single
   `declare_stance`** in 8 flawed-proposal prompts — the model routes to
   `publish_post`/comment rather than the stance action regardless.

This is sharper than "the model never opposes" and reframes the lever: the
problem is the **stance action is under-chosen at the forum prompt shape**
(the model prefers posting over declaring a position), not the model's
willingness to disagree. Making disagreement measurable would mean getting the
model to *declare stances at all* (prompt/grammar nudges toward
`declare_stance` on proposal review) — not asking it to be more contrarian.

## What this changes

- **Full lever (r10 tail):** the next round's body soft-target (SDX-031,
  deferred) is now *re-scoped as worth trying for the full arm specifically* —
  the full arm has the longest accepted register, so the soft-target benefit
  is not solo-concentrated as SDX-030 assumed. The mid-string JSON-break floor
  (~3/run) is a separate, non-prompt lever (JSON-competence).
- **Dead dissent:** re-classified from "27B can't oppose" (model property) to
  "forum prompt under-elicits the stance action" (prompt/grammar property).
  A prompt/grammar change that nudges `declare_stance` on review is the correct
  lever; an oppose-pressure prompt (condition B) is the *wrong* lever and is
  now empirically ruled out (0/8).
- **No production code change** in this ADR. Both findings are analysis +
  measurement; the levers they scope (body soft-target, stance-elicitation)
  are queued decisions for the operator, each requiring its own ADR + round.

## Evidence

- `classify_invalids.py` on full runs `01a23ede` (tail), `01a23f87` (low),
  `01a24027…146dc` (mid) — per-invalid class + cap.
- Accepted-post body distribution per full run (packaged DB `posts.body`):
  rep0 mean 5,198 / p90 7,135 / 6 near-cap; rep1 mean 4,403; rep2 mean 3,952.
- `sdx_stances` DB-wide: 128 (99/12/9/8 support/uncertain/nme/oppose); r10 full
  runs: 2–3 stances each, 0 oppose; full-run posts 135 comment + 4 question.
- 16-call A/B on `:8090` (Qwen3.8-27B, `json_object`, exact production forum
  prompt): A = 0 stance/0 oppose, B = 0 stance/0 oppose (both 8/8 `finish=stop`,
  2 of B invalid = separate JSON class).
