# ADR-SDX-037 — next-round design: body soft-target for the full arm + stance-elicitation on proposal review

**Status:** IMPLEMENTED (code) — ROUND QUEUED. Both levers are in
`backend/src/agora/core/forum_actions.py` (sdx-conditional taught grammar) at
commit `d26050a`, with 4 lockstep pin tests; the attempt-11 launch machinery
(fail-closed `boundary_attempt11.sh`, per-arm-repeat driver, `launch_r11_forum.sh`)
is committed at `8b46ce3`. Execution = one worker rebuild + one round
(attempt-11, full×3 + panel×1 + solo×1 ≈ 3h on :8090), both levers together.
The round is gated behind the in-flight P9-1 capability re-test (job
`0b93a21a`) because that job and the rebuild share the one packaged worker.
**Predecessors:** ADR-SDX-031 (body soft-target, deferred), ADR-SDX-036
(tail decomposition + dead-dissent reclassification), ADR-SDX-034 (r10 bands).
**Round:** attempt-11 (PIN `d26050a`, spec `full:3,panel:1,solo:1`).

## Problem

ADR-SDX-036 closed the r10 follow-up with two queued operator decisions, each
"needing its own ADR + round":

1. **Body soft-target (SDX-031, re-scoped):** the full-arm invalid tail is
   dominated by register-variance cap-overflow (8/11 in the tail run;
   string_too_long@publish_post.body with the 8,000 hard cap). The tail run's
   *accepted* posts averaged 5,198 chars — the full arm runs the *longest*
   register of any arm, so the benefit is not solo-concentrated (SDX-030's
   deferral assumption, now disproven).
2. **Stance-elicitation:** dead dissent is stance-*suppression* — the model
   can oppose (8 oppose DB-wide) but declares almost no stances at the
   forum-review prompt shape (2–3/run in r10; 0/16 in the A/B), and an
   oppose-*pressure* prompt is empirically ruled out (0/8 declare_stance under
   explicit reviewer incentive). The correct lever is making `declare_stance`
   the *primary response action* to an existing proposal — not more
   contrarianism.

Both levers are taught-grammar-only, sdx=True-conditional, §21.5-safe, and
target **disjoint outcome classes** (invalid-rate class vs quality metric),
so they can ship in one round without a single-variable confound:
`classify_invalids.py` decomposition (per-invalid class) isolates lever 1's
effect, and the SDX-033 forum-quality columns (stances, positions, oppose,
position-diversity) isolate lever 2's.

## Lever 1 — body soft-target (full arm)

**Taught text** (added to the sdx=True caps fragment, alongside the SDX-022
consolidated HARD LENGTH CAPS line):

> `publish_post.body`: aim for 3,000–6,000; 8,000 is a hard rejection limit —
> never aim near it.

**Calibration (n=910 successful posts, A7+A8+A9):** body mean 4,182 /
median 4,342 / p90 6,601 / p95 7,094 / max 7,943; ~36% of successful posts
sit in 4,000–6,000. The soft target therefore covers the bulk of the model's
*natural successful* register and asks only that the long tail (p90+) come in
— it does not fight the model's register (teaching 2,000–4,000 would, and is
explicitly rejected on that evidence). Expected effect on the tail run:
5,198-mean register → bodies landing ~4,500–5,500, i.e. off the 7–8k cap band
(6 accepted posts there in rep0).

**§21.5 lockstep:** taught text only — the enforced cap stays 8,000 (no schema
change). **Pin risk (explicit):** SDX-027's `_taught_caps` regex parses
taught ranges/caps and asserts the schema enforces the same value; a naive
"3,000–6,000 chars" phrase would be parsed as a taught *enforced* cap and
false-fail against 8,000. Design rule: phrase the soft target WITHOUT the
"chars" suffix form the pin matches ("aim for 3,000–6,000;" not
"3,000–6,000 chars"), and add a dedicated pin: (a) soft-target text present
in sdx=True grammar, absent flag-off; (b) `_taught_caps` still returns exactly
the enforced caps set (soft target NOT parsed as enforced).

**Pre-committed verdict (n=3 full arm):**
- body `string_too_long` occurrences ≤ 2 per run (r10 tail: 5; low run: 3);
- full-arm invalid max across repeats ≤ 15% (r10 max 18.3%);
- mid-string JSON floor unchanged (~3/run) — a change here would indicate the
  lever touched something it shouldn't;
- solo/panel invalid medians within the r10 bands (no regression > +2 pt).

## Lever 2 — stance-elicitation (stance-first on proposal review)

**Taught text** (sdx=True conditional fragment in the forum review context,
next to the existing stance rules):

> When reacting to another agent's proposal or claim, your FIRST action is
> `declare_stance` (support / oppose / uncertain / needs_more_evidence).
> `publish_post` is for new material no existing proposal covers.

This is the *sequence* lever the A/B rules in toward: condition B proved
pressure ("you are EXPECTED to oppose") changes nothing because the model
never enters the stance action in the first place; making it the declared
first step of the review response is the structural change. No schema change
(the action exists and is already taught with `oppose`); flag-off
byte-identical.

**Budget impact (bounded):** +1 small action per reviewed proposal
(`declare_stance.rationale` ≤ 1,200 chars post-SDX-029). Full arm ≈ 2
invitations × ~3 reviewed proposals ≈ +3–6 stance actions/activation, each a
short decode — measured in-round via per-activation model-call counts.

**Pre-committed verdict (n=3 full arm):**
- stances/run median ≥ 5 (r10: 2–3);
- oppose ≥ 1 in ≥ 2 of 3 repeats (capability demonstrated DB-wide: 8 oppose
  across earlier runs);
- position diversity (positions/stances) not degraded (panel r10: 0.278 —
  we want stances up *without* collapsing to one position);
- invalid-rate medians within r10 bands (the extra actions must not buy
  invalids).
- **Escalation gate:** if stances/run stays ≤ 3 across all 3 repeats, the
  stance action is under-chosen at a level prompt text cannot fix → stop,
  document in ADR-SDX-038, and consider structural options (review-phase
  grammar ordering / a dedicated review pass) as a separate decision.

## Round design — attempt-11

- **Lane:** `:8090` (qwen3.8-27b-code, GPU) — same as r10; no CPU-lane
  involvement (the ADR-SDX-035 :8092 work is a separate, closed thread).
- **Arms:** full ×3 (decision arm for both levers) + panel ×1 + solo ×1
  (no-regression checks; full-arm wall ≈ 2 h, total ≈ 3 h → the 10-point
  pre-GPU-burn double-check is MANDATORY, including the new ISA item 10 for
  any CPU-lane touches and the usual :8090/containers/budgets/drains).
- **Image:** rebuilt at the boundary to carry `fd520a7` (grammar-smoke
  fail-fast — the running image still pre-dates it; the research grammar's
  fast 400 path makes it safe on the old image, but attempt-11's forum-SDX
  grammar needs the timeout class closed too). Boundary guard asserts the
  `grammar_smoke` marker present in-image (attempt-8 pattern) + ADR-SDX-026
  salvage still present.
- **Boundary drains (r10/SDX-025 lessons):** DBOS truncate + restart both API
  and worker; fail stale `active` test runs; archive dead test rooms
  (dynamics pass bloat → first-activation latency); `global_social` day-scope
  reset; SearXNG co-recreate + in-worker 200 verify.
- **Decomposition:** `classify_invalids.py` (sdx=True) per arm after each
  terminal run + SDX-033 forum-quality columns from the §23.3 report.
- **Both levers ON in this round** (disjoint-class rationale above); ADR-SDX-038
  records per-lever verdicts and closes or re-opens each independently.

## What this does NOT change

- Enforced caps, validator, salvage, repair loop, §18.x research surface:
  all byte-identical (sdx=True conditional taught text only).
- The mid-string JSON-break floor (~3/run full): no prompt lever is claimed
  for it; it stays a recorded non-prompt floor.
- The P9-1 CPU-fallback thread (ADR-SDX-035 A+B): closed separately; Bolt
  research-family capability lands on its own `capability_reports` row.

## Execution state

- DRAFT until operator GO. On GO: single commit (taught-grammar fragments +
  2 lockstep pins + ruff/format + targeted suite) → boundary (10-point
  pre-flight + marker guards) → attempt-11 launch → per-run decomposition →
  ADR-SDX-038 with verdicts.
