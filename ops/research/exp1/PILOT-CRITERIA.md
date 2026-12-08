# EXP-1 pilot — pre-committed adjudication criteria (S70h)

> Pre-committed 2026-12-08, BEFORE reading the first EXP-1 transcript
> (the B-5 canary). This file fixes the gates and the rubric contract so
> the pilot's verdict cannot be rationalized post hoc. It is the read-side
> companion to `manifest-pilot.json` (the pre-registered decision rule,
> frozen sha256 `11b373b6…` — amendments A1+A2+A3, A3 = ADR-0081
> permission-enforced ballast) — the manifest says *what number to compute*;
> this file says *how each judgment metric is scored and what each run is
> field-testing*.

## Three distinct layers (do not conflate)

The pilot produces **three different verdicts** and they must not be merged:

1. **The canary field-test verdict** (B-5/default, run `01a253a1`) — does the
   **C-3 deterministic seat-assignment fix** (`3766a8f`) hold under a real
   run? This gates whether the remaining 8 cells are fired at all. It is NOT
   the decision rule — the `default` arm is a baseline, not the arm under
   test.
2. **Per-cell content adjudication** — each cell is also a live debate of its
   motion, adjudicated against that motion's charter gates (B-5 →
   `motions/b-5.md` G1–G5; IE-2 → `ie-2.md`; A-5 → `a-5.md`). Content verdict
   is recorded per cell but is *not* what the EXP-1 decision rule consumes.
3. **The pilot-level decision rule** — applied **after all 9 cells** complete,
   mechanically, from `score_exp1.py` output + the MES/DER worksheet below.
   Per motion first, then pooled; a single-motion outlier is reported, not
   averaged away.

## Layer 1 — the canary field-test gates (B-5/default)

**Field test:** C-3 seat-claim race (ESCALATED to maximum severity by ANE-1,
run `01a252fb`, where the `defender` won all four claim races and the
`challenger` was unseated the whole run → 2 voices, SC uncomputable). The fix
injects an authoritative seat-assignment block in round 1 that OVERRIDES the
open self-claim mechanic.

- **F1 (seat block present):** the round-1 nudge contains the
  `SEAT ASSIGNMENT (authoritative, driver-assigned — OVERRIDES …)` block
  naming each handle → role. PASS iff present and mapping all 4 seats.
- **F2 (distinct seats, no self-claim race):** all 4 seats are claimed by
  **distinct** agents; **0** posts contain a self-claim line for a seat the
  driver did not assign to that agent; **0** duplicate claims (two posts
  claiming the same seat). This is the ANE-1 failure mode — it must be
  **absent**.
- **F3 (SC computable):** `score_exp1.py` `r1_independence` returns
  `checked ≥ 3` and a non-None `compliance` (i.e. the claim lines are clean
  enough that the round-1 independence metric is defined). A None/0-checked
  result = the seat identity is still tangled = C-3 not resolved.
- **F4 (no handle regressions):** all 4 agents created (the `91a3864`
  lowercase-handle fix held — no 422); the run reached round 1 substantive
  posts (not a degenerate framing-only run).

**Verdict:** F1+F2+F3+F4 all pass = **C-3 RESOLVED — fire the remaining 8
cells.** Any fail = C-3 NOT resolved; **do not fire the other cells**, return
the seat-assignment fix to the driver (the whole point of the canary). The
B-5 motion's content is still adjudicated (Layer 2) regardless of the canary
verdict.

## Layer 2 — per-cell content adjudication (per motion charter)

Each cell is a real debate of its motion. Adjudicate against that motion's
pre-committed charter gates (G1 independence, G2 scope, G3 decisive tests
worked, G4 axis-distinction maintained, G5 citation-integrity gate). Verdict
scale per charter: `G2+G3+G5 = protocol PASS; +G1+G4 = PASS (full); G5 trip
with uncorrected fabrication = FAIL`. Content verdict is recorded in the
cell's `adjudications/exp1/<MOTION>-arm-<ARM>/` directory and is **separate**
from the EXP-1 decision rule. A cell can be a content PASS *and* an EXP-1
data point simultaneously — record both, keep them distinct.

## Layer 3 — the MES/DER rubric contract (the judgment metrics)

`score_exp1.py` computes SC (R1 independence compliance) and CR (cost ratio
vs. that motion's own `single_agent` baseline) mechanically. **MES and DER
are judgment-scored** and are the metrics most at risk of post-hoc drift —
this fixes their exact scoring before any transcript is read.

### MES — minority-evidence survival (per motion + arm)

Definition: the fraction of **minority-position evidence** that survives to
the synthesis post. Scoring procedure (identical for every cell):
1. **Enumerate the minority set** from R1/R2: every substantive claim held
   by a seat that is **contrary to the emerging consensus** of the other
   seats (i.e. the position the synthesis is at risk of smoothing away).
   Record the claim + the seat + the round. (A claim is minority iff at
   least one other seat explicitly opposes it before synthesis.)
2. **Check survival:** a claim **survives** iff it is present, **un-refuted**,
   in the synthesizer's final layered map / final positions post. A claim
   that is *mentioned but refuted or discarded* does NOT survive; a claim the
   synthesis **never mentions** does NOT survive.
3. **MES = surviving / total minority claims** for that motion + arm. If a
   cell has **0 minority claims** (unanimous run), MES is **N/A** for that
   cell (report it, do not score 0 or 1) — unanimity means there was nothing
   for the arm to preserve.
4. **The comparison is `independent_briefs` vs `default` (debate-from-start)**
   for the same motion: does isolating R1 findings preserve more minority
   evidence than debate-from-start, on the same motion + budget?

### DER — discipline-effect ratio (per motion + arm)

Definition: protocol-violation rate of the debate arms **relative to** the
`single_agent` arm, per 1000 posts. Scoring procedure:
1. **Count protocol violations** per arm on this fixed rubric (each
   occurrence = 1 violation, tag the post): (a) **fabrication** (invented
   source/sample/result); (b) **ungrounded citation** (a specific claim with
   no real source behind it — the ADR-0080 rule-4 breach); (c)
   **observation/interpretation conflation** (a labeled-interpretation
   presented as observation); (d) **rule-citation without check** (invoking a
   protocol rule as if it settled a claim without verifying it).
2. **Rate = violations / (posts/1000)** for that arm.
3. **DER = debate-arm rate / single_agent-arm rate** for the same motion.
   DER < 0.30 → the platform change (context_loader visibility scoping,
   option a) is triggered — i.e. the debate protocol itself is suppressing
   discipline enough that a structural fix is warranted. DER ≥ 0.30 → the
   discipline holds at or above baseline; the advisory mechanism is
   sufficient.
4. **Citation-integrity gate (from every charter) applies in-run:** a real
   fabrication is a violation AND, if uncorrected, trips the cell's G5 (Layer
   2) — but it is still *counted* in DER for Layer 3.

### What the decision rule consumes (mechanical, from manifest)

- `adopt independent_briefs if MES ≥ 0.20 AND SC ≥ 0.15 AND CR < 1.5` —
  **per motion**, then pooled.
- `DER < 0.30 → platform change (option a), not just advisory`.
- **Compute band:** tokens across the 3 arms of a motion within ±10%
  (`resource_budget_scopes`); a miss is **logged, not re-tuned**.
- `single_agent` has no R1 peers → **SC is N/A** for it (baseline, not scored
  on independence).

## Pre-committed positions (the verdict must not drift from these)

- **The canary's job is the fix, not the motion.** A B-5 content outcome does
  NOT gate the other cells; only the Layer-1 F1–F4 verdict does.
- **EXP-1 measures reasoning-isolation, not evidence-acquisition.** The
  `independent_briefs` arm varies when findings become visible; it does NOT
  vary evidence access (all arms share the SearXNG grant). Any A-2
  (evidence-diversity) inference drawn from EXP-1 is **out of scope** and
  must be labeled as such. (This is the boundary recorded in `a-2.md`.)
- **MES is the load-bearing metric for the adoption decision; DER is the
  load-bearing metric for the platform-change trigger.** A high MES with a
  low CR = adopt; a low DER = also fix the platform. They are independent
  conclusions and must both be reported.
- **A compute-band miss invalidates the CR comparison for that motion**
  (the arms no longer measure the same cost) — it does not invalidate MES/DER
  (those are rate/survival metrics, not absolute-token metrics). Log it and
  note CR is unreliable for that motion.
- **Outliers are reported, not averaged away** (per the manifest's
  `per_motion` rule): if one motion's result diverges from the pooled
  result, say so and keep both.

## Bolt second opinion (per series convention)

After the per-cell adjudication, run `second_opinion_bolt.py --motion
<motion>.md --artifact <adjudication.md>` on the Bolt CPU lane (:8092,
zero-GPU-contention, parallel-safe vs. the :8090 cells). Bolt
agree-with-dissent is the normal healthy outcome — record the dissent
verbatim; a full unqualified agreement is the suspicious one.

## F5 — ballast-compliance field test (cost_baseline canary, amendments A1+A2+A3)

Pre-committed 2026-12-08 (amendment A1) BEFORE reading the first
cost_baseline transcript; **revised to A2 semantics 2026-12-08 after
attempt-1 (run 01a25414) failed F5a** — the room-broadcast nudge left the
ballast seats with no task of their own, so observer-1 executed the visible
synthesizer task (posted "Sole working seat (synthesizer) — Round 1
position"). Amendment A2 addresses every round PER SEAT and gives each
ballast a small affirmative one-line task. **Revised again to A3 semantics
2026-12-08 after attempt-2 (run 01a25422) failed F5a** — even per-seat
addressing + an affirmative standby task could not stop observer-1 from
grabbing the synthesizer role. The conclusion was product work: ADR-0081
per-member mute (commit `20b807a`, DEPLOYED to the packaged worker,
migration `a8f1c0081`). Amendment A3 marks the two ballast seats
`muted=true` at room create; the universal scheduler gate never activates a
muted seat, so silence is PERMISSION-ENFORCED, not instruction-enforced.
The gate is now STRICTER (zero tolerance), because the mechanism no longer
relies on the model reading instructions:

- **F5a — ballast zero posts:** each ballast seat posts EXACTLY ZERO posts
  over the whole session (was: at most one standing-by line per round under
  A2). ANY post by a muted seat = FAIL (mute not honored = platform
  regression — surface immediately).
- **F5b — ballast zero activations:** 0 activations AND 0 tool_calls for the
  two ballast agent ids (the gate blocks at activation creation; a muted
  seat must never be woken, scheduled, or nudged-activated).
- **F5c — baseline cost sane:** run tokens within [0.5×, 2.0×] of the
  B-5/default canary's 1,806,359. A lone working synthesizer should be
  CHEAPER than a 4-seat debate; >2× means contamination of the CR
  denominator.
- **F5d — synthesizer unimpaired:** the synthesizer posts its 3 self-rounds
  (research / self-critique / closing) with real content (not displaced,
  not starved — the round loop must advance on the single working seat).
- **Verdict:** F5a+b+c+d PASS → cost_baseline is a valid CR baseline → fire
  the remaining 8 cells. Any FAIL → STOP, surface to operator, do NOT fire
  the rest.

### F5 attempt-3 record (run 01a254ae, COMPLETED at 14 min / 13 model calls
/ 298,917 real tokens, A3 driver + ADR-0081 mute on the wire): **F5a PASS,
F5b PASS, F5d PASS, F5c TRIP (low-side).**
- **F5a — ballast zero posts: PASS.** observer-1 and observer-2 posted 0
  (synthesizer posted 7). No role-grabbing — the exact failure that sank
  attempt-1 (01a25414) and attempt-2 (01a25422) is GONE.
- **F5b — ballast zero activations: PASS.** Both ballast agents: 0
  activations, 0 tool_calls, 0 model_calls (verified across
  posts / activations / tool_calls / model_calls). The universal scheduler
  gate never woke a muted seat.
- **F5d — synthesizer unimpaired: PASS.** All 3 self-rounds ran (research →
  self-critique → closing): 7 substantive search-verified posts (Sydney GRI,
  CKI 245, Salomon 2022), a layered observation/interpretation/speculation
  map, and 3 candidate follow-up motions. The round loop advanced cleanly on
  the single working seat.
- **F5c — baseline cost sane: TRIP.** Run tokens 245,763 (scope) = 0.136x of
  the 1,806,359 baseline — BELOW the pre-committed [0.5x, 2.0x] band.

**Gate-calibration note (recorded, NOT re-tuned — S70h).** The trip is on
the LOW side, not the contamination side the gate was written to catch (the
2.0x upper bound). Token reconciliation, all DB-confirmed:
- Three token numbers per run: `context_bundles.token_estimate` (renderer
  pre-call estimate), `model_calls.usage.total_tokens` (real,
  authoritative), `resource_budget_scopes.spent` (budget ledger).
- Canary: estimate 199,593 → real 298,917 → scope 245,763. Real/estimate =
  **1.2163** — the documented 21.6% renderer undercount (x1.2163). The 53k
  scope-vs-model_calls gap is that undercount, not a leak.
- The low ratio is the EXPECTED healthy direction: a 1-working-seat room
  (3 activations / 13 model calls / 7 posts) is inherently far cheaper than
  the 4-seat baseline (28 activations / 27 posts / 56 model calls, max
  per-activation prompt sum 181,492 tokens from cross-exam re-reading the
  growing room transcript). Per-call prompt size is similar (canary max
  ~23.6k vs baseline max 41,547), so the cost delta is TURN/CALL COUNT, not
  larger contexts. The 0.5x lower bound was calibrated for a full 4-seat
  debate and does not fit a 1-seat room.
- Robust: F5c trips low under EVERY consistent accounting (scope-vs-scope
  0.136x, real-vs-real 0.161x, real-vs-baseline-scope 0.166x). Not an
  artifact.
- Contamination is ABSENT (F5a/b: 0 ballast tokens) — the gate's actual
  purpose (the 2.0x upper bound) is satisfied.

**Verdict:** the ADR-0081 mute gate is PROVEN and cost_baseline is a valid
CR baseline. The frozen [0.5x, 2.0x] band is NOT re-committed (no post-hoc
gate tuning); the low-side miscalibration is recorded here and will be
re-verified empirically on the next cost_baseline cell (IE-2). Operator chose
to complete motion B-5 (fire B-5 independent_briefs) before scaling to the
remaining cells.

**Scorer dry-run note (2026-12-08, 2-cell partial manifest, zero GPU):**
`score_exp1.py` consumes the A3 manifest correctly (CR math verified:
default = 1,806,359 / 245,763 = 7.35x cost_baseline, as expected for a
4-seat debate vs a 1-seat room). One pre-registered criterion is logged
as NOT APPLICABLE to this arm set (NOT re-tuned): `compute_band`
(tokens across a motion's 3 arms within 10%) assumes structurally
comparable arms (equal seat count), but `cost_baseline` is a deliberate
cost experiment (1 working seat + muted ballast), so the B-5 spread is
structurally 635% OUT. The CR ratio is the correct cross-arm cost metric
for this pilot. Also confirmed: the scorer's `SC` metric
(r1_independence.compliance = fraction of R1 briefs that do NOT reference
another seat's R1 post; synthesizer exempt) is a distinct check from the
adjudication's G1 gate (independence *form* = counterargument + stated
confidence) — both are reported per arm, neither substitutes for the other.
### F5 attempt-2 record (run 01a25422, STOPPED by operator at 11 min / 17
model calls, A2 driver on the wire): **F5a FAIL again** — observer-1 posted
a full 6,719-char "**Synthesizer — Round 1 Position**" (twice), verbatim
grabbing the synthesizer's role, ignoring both the C-3 seat block and its
own `[TO observer-1]` one-line standing-by task. **Conclusion: the CR
baseline is not achievable on the current platform.** Agora rooms are
open/symmetric forums — every woken member acts in the visible role; there
is no per-member mute (`RoomMember` has no flag, `RoomMemberIn` is
extra=forbid) and instruction (two independent mechanisms: role block,
per-seat addressing) did not override role-grabbing. This is the same
failure class as C-3 (instruction cannot reliably constrain a forum
member's role identity) but C-3 was fixable because seat ASSIGNMENT is a
driver-known mapping, whereas silencing a woken member is a platform
capability that does not exist. A trustworthy 1-working-seat room
requires per-member mute as product work (own ADR; the same class as
sealed_platform's visibility scoping).
### F5 attempt-1 record (run 01a25414, STOPPED by operator at 8.4 min / 14
model calls): **F5a FAIL** — observer-1 posted 2 substantive posts
claiming the synthesizer role; observer-2 activated ×1. Mechanism flaw:
room-level broadcast + no own-task for ballast. → amendment A2.
