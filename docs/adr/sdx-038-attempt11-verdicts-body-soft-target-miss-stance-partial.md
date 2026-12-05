# ADR-SDX-038 — attempt-11 verdicts: body soft-target MISS, stance-elicitation PARTIAL; the accepted-body register is a drifting session property

**Status:** IMPLEMENTED (round executed, decomposed). Records the attempt-11
results against ADR-SDX-037's pre-committed verdicts and re-opens both levers
independently. Round = attempt-11 (PIN `d26050a`, spec full:3,panel:1,solo:1),
5 runs, all `state=completed stop=operator_stop [CLEAN]`.
**Predecessors:** ADR-SDX-037 (the design + verdicts), ADR-SDX-036 (tail
decomposition), ADR-SDX-034 (r10 bands). **Round report:**
`ops/benchmarks/section23/out/r11-forum/eval-r11/`.

## The round's numbers (all runs CLEAN)

| run | invalids | rate | body>8k | mid-JSON | stances | oppose | pos-div | accepted-body mean |
|---|---|---|---|---|---|---|---|---|
| full rep0 | 8/100 | 8.0% | 0 | 7 | 1 | 0 | 1.0 | 2784 (n=66) |
| full rep1 | 15/107 | 14.0% | 6 | 9 | 5 | 0 | 0.4 | 5811 (n=87) |
| full rep2 | 35/132 | 26.5% | 12 | 17 | 15 | 2 | 0.2 | 6056 (n=90) |
| panel rep0 | 9/73 | 12.3% | — | 6 | 11 | 0 | 0.27 | — |
| solo rep0 | 3/31 | 9.7% | — | 2 | 2 | 1 | 1.0 | — |

r10 control (no levers, same open_forum mode, same :8090), full arm:
rep0 18.3% (body register 5198), rep1 9.2% (4403), rep2 12.7% (3952).

Run→arm→rep mapping (authoritative, from the `evaluate`-verb CSV
`eval-01a2427b-fce3.csv`): full rep0 = `01a242f8-7e40`, full rep1 =
`01a2434c-62d5`, full rep2 = `01a243a7-3c7c`, panel rep0 = `01a242a5-49af`,
solo rep0 = `01a2427b-fce3`. "body>8k" / "mid-JSON" columns are the
`classify_invalids.py --sdx true` `string_too_long actions.N.publish_post.body
>cap8000` and `json_parse` counts respectively; "invalids" =
`model_calls_invalid_output/model_calls_total` from the same CSV.

## Verdict vs ADR-SDX-037 pre-commit

### Lever 1 — body soft-target: **MISS**

- body `string_too_long` ≤2/run: rep0=0 ✓, rep1=6 ✗, rep2=12 ✗.
- full-arm invalid max ≤15%: rep2=26.5% ✗.
- **The lever's own target moved the wrong way.** The accepted-body register
  did not come down — r11's accepted posts ran at **mean 5811 / 6056** (rep1/2)
  vs r10's **5198 / 4403 / 3952** (no lever). Teaching "aim for 3,000–6,000"
  did not pull the register to ~4,500–5,500 as the calibration predicted; it
  sat at the **top of the taught range**. This is the durable 27B
  cap-as-target property (A8–A10, SDX-029) re-manifesting on a *range* rather
  than a hard cap: the model anchors to the upper bound it is told to aim for.
- **The calibration was a moving target.** The n=910 "mean 4,182" that sized
  the range was measured over A7+A8+A9 accepted posts, but the accepted-body
  **register is not stable across sessions**: within r11 alone it drifted
  2784 → 5811 → 6056, and within r10 5198 → 4403 → 3952. A single pooled
  mean cannot pin a drifting register, so a static taught range cannot be
  expected to hold it.

### Lever 2 — stance-elicitation: **PARTIAL**

- stances/run median ≥5: full median = 5 ✓ (r10: 2–3). The *sequence* lever
  (declare_stance as the first review action) did increase stance volume —
  this is the real, reproducible win.
- oppose ≥1 in ≥2/3 repeats: **0/3 in the full arm** ✗ (rep2 reached 2; solo
  reached 1). Oppose capability is demonstrated (and matches the DB-wide 8
  oppose) but does not recur at the required rate under this prompt shape.
- position diversity not degraded: **degraded** ✗ — full pos-div 1.0/0.4/0.2
  (r10 mean 0.533); panel 0.27 (r10 0.278). More stances, but they collapse
  toward fewer positions: the lever buys *volume*, not *diversity*.

## The load-bearing finding (S70h: rule out the confound first)

**The invalid-rate climb 8 → 14 → 26.5% is a session-length effect, not a
lever effect.**

- The three full reps ran **serial, back-to-back** (launch deltas equal the
  prior wall exactly; 3 distinct rooms, same topic_version — no state
  inheritance, confirmed).
- rep2 ran ~30% longer than rep0 (132 calls / 93 posts / 4.83M tok vs
  100 / 69 / 2.46M tok). **Every invalid class climbed together with length** —
  mid-string JSON (6→8→16), body>8k (0→6→12), rationale/flag caps — which is
  the signature of "more long generations = more chances to break", not of one
  lever being toggled.
- r10's no-lever full arm did **not** climb (18.3→9.2→12.7%) *because its
  sessions were shorter* (60–87 calls), not because the levers were absent.
  The control is confounded by session length, so it does not exonerate the
  levers — but the within-r11 all-classes-climb-with-length pattern does
  exonerate any *single* lever as the driver of rep2's 26.5%.
- **Consequence:** the "mid-string JSON floor ~3/run" that ADR-SDX-037 treated
  as a fixed non-prompt floor is itself **length-scaled** (6/8/16 here, not
  ~3). The mid-string class is the largest invalid contributor in the long
  full arm (16/35 in rep2) and the prefix-object salvage lever
  (`docs/research/attempt12-lever-research.md`) is the highest-ROI response —
  it is offline-testable against these captured broken raw_responses with zero
  GPU burn.

## Decisions (each lever re-opened independently)

1. **Lever 1 (body soft-target): REVERT.** The taught range demonstrably
   pushed the register to its top, not its middle, and the register is too
   unstable across sessions for a static taught range to hold. Remove the
   "aim for 3,000–6,000" taught text (keep the 8,000 hard cap — unchanged).
   Do **not** try a *lower* range (2,000–4,000): SDX-029/A8–A10 show that
   fights the model's natural register and the cap-as-target property would
   anchor to 4,000, still above the drifting register's low sessions. The
   register is a session-dynamics property; the correct lever is to bound
   **session/activation length** (fewer posts per full-arm run) so the
   register never reaches the 7–8k band, not to teach a body range.
2. **Lever 2 (stance-elicitation): KEEP the sequence text, DROP the diversity
   expectation.** Stance volume (median 5, r10 2–3) is the real win and is
   cheap (short decodes). It does **not** buy oppose recurrence or position
   diversity at this prompt shape — record that as a bounded, non-goal. The
   oppose/diversity question is the separate stance-*elicitation* lever
   (`docs/research/attempt12-lever-research.md`: independence-promoting +
   per-agent preset-stance, CFMAD-style), which is a **prompt-shape** change,
   not this sequence text.
3. **Next round (attempt-12) shape:** (a) revert Lever 1; (b) keep Lever 2
   sequence text; (c) add **prefix-object JSON salvage** (offline A/B first,
   then one :8090 confirm); (d) **cap full-arm session length** (e.g. ~70–80
   posts) so the register and the length-scaled invalid floor stay in-band.
   This isolates the salvage lever as the single variable against rep2-class
   invalids.

## What this does NOT change

- Enforced caps, validator, salvage (ADR-SDX-024/026), repair loop — all
  unchanged this round. The round ran sdx=True production flag (classify
  confirmed §21.5 lockstep).
- The P9-1 CPU-fallback thread (ADR-SDX-035 A+B): closed separately.
- GPU telemetry blank (known snap/NVML mismatch); token/wall serial on the
  one :8090 slot.

## Post-round status (2026-12-04, ADR-SDX-038 decision 3c)

The prefix-object salvage lever (decision 3c) is **implemented and confirmed at
three zero-GPU levels** before any GPU burn: (1) merged-code replay of the 60
real r10+r11 mid-string breaks through the COMMITTED `parse_forum_batch` —
25/60 (42%) flag ON vs 0/60 flag OFF, reproducing the offline A/B exactly;
(2) six parse-level unit tests; (3) two end-to-end dispatch tests driving a
broken batch through the **real `ForumActionController`** (salvaged prefix
commits as a real `Post` row flag ON; zero effects flag OFF). It ships
behind `AGORA_FORUM_PREFIX_SALVAGE` (default `false` = byte-identical
pre-038). The attempt-12 fire-ready pair is committed (boundary_attempt12.sh +
launch_r12_forum.sh): salvage-ON + the §3 session-length cap (100→70), with
fail-closed guards that assert salvage is in the rebuilt worker image AND ON at
runtime, L1 body-soft-target absent (decision 1) and L2 stance-elicitation
present (decision 2). Full detail: `docs/research/attempt12-lever-research.md`
§1.5 / §1.5.1 / §3.

## Live :8090 confirm (2026-12-05, decision 3c gate — HOLDS)

The final confirm-before-ship ran as a live :8090 A/B — 24 calls, 31,843
completion tokens, the EXACT production forum-SDX prompt (system 34,442c + user
98,981c, `json_object`, temp 0.4 / top_p 0.9 / max_tokens 8000) via
`ops/benchmarks/section23/salvage_live_ab.py`. Each live output was parsed
through the COMMITTED `parse_forum_batch` **both ways** (`prefix_salvage` OFF vs
ON), so the A/B is on identical live outputs — no lane-exclusivity control
needed, validity is per-call.

Pre-registered gates:

- **A2 zero-regression — PASS.** For every OFF-accepted batch, ON accepted the
  *identical* action set (16/16 valid live batches). Salvage never touches valid
  output.
- **A3 zero-over-cap — PASS.** No salvaged action exceeds an enforced cap
  (structurally guaranteed by the Pydantic `model_validate` inside
  `_prefix_salvage_forum_batch`; asserted explicitly).
- **A4 monotonicity — PASS.** ON never rejects a batch OFF accepted.
- **A1 no missed-salvage (mid-string decode-fail class) — PASS** (vacuously on
  scope).

The 8 live breaks are **all complete-JSON schema-invalid** — `json.loads`
succeeds but the full-batch `model_validate` fails on a schema-invalid trailing
action (e.g. a `yield` with an invalid field). **None** is the ADR-038 mid-string
decode-fail class (`json.loads` fails). This is a **S70h finding**: the first
classifier flagged 2 of the 8 as "A1-BUG" because it validated action objects
individually (found a valid prefix), but the committed dispatch path does **not**
invoke prefix salvage on complete-JSON batches — salvage is wired in only for the
decode-fail class. So those 2 were out of A1's scope, not missed-salvages. The
harness classifier was corrected (`classify_break` now returns a dispatch class;
A1-BUG requires decode-fail + valid prefix + no salvage) and the 24 live raws
re-classified: 8 schema-invalid, 0 mid-string decode-fail → A1 holds.

**New distinct lever (out of decision-3c scope, recorded for a future round):**
the complete-JSON schema-invalid class is a pre-existing invalid class — **6.0%
of r10+r11 production `act:` calls** (72/1196, zero-GPU read), of which **21 are
prefix-salvageable** (a valid action before the invalid one). Extending salvage to
complete-JSON batches is a candidate follow-up; it is *not* part of the
mid-string decision-3c scope and does not affect the confirm.

**Verdict: CONFIRM HOLDS.** Salvage is safe live (zero regression on 24 live
outputs) and its effectiveness rests on the three zero-GPU levels (offline A/B
25/60 = 42%, merged-code replay 25/60 = 41% exact, two end-to-end dispatch tests
through the real `ForumActionController`). Note: the mid-string decode-fail class
(10.7% of production calls, 73/128 salvageable offline) did **not recur** in the
24 live draws (0 mid-string breaks; all 8 were schema-invalid) — consistent with
the session-length scaling in this ADR's load-bearing finding: the live A/B drew
from a fresh, short bundle, where long-generation breaks are less frequent.
**Attempt-12 ships salvage.**

## Evidence

- Round report + per-lever analysis: `ops/benchmarks/section23/out/r11-forum/eval-r11/`.
- Per-invalid decomposition (`classify_invalids.py --sdx true`, 5 runs):
  json_parse (mid-string) 32, string_too_long 28 (body 20 / rationale 4 /
  flag 3 / other 1), pydantic_shape 3.
- Accepted-body register per run: `SELECT length(body)` per run_id (above).
- r10 control CSV: `ops/benchmarks/section23/out/r10-forum/eval-r7/`.
- Salvage + stance-elicitation candidate levers: `docs/research/attempt12-lever-research.md`.
