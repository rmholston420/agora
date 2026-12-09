# Design spec — platform-enforced seats (ADR-0081 class)

**Status:** **RESOLVED → ADR-0083 (2026-12-09).** Option A (telemetry) is
**IMPLEMENTED + committed** (`b40c033`, `ops/research/seat_telemetry.py` + driver hook).
The **original Option B (`display_name` → seat) is a PROVEN NO-OP** — the model's prompt
(`context_loader.py`) has zero `display_name` references; its standing role line is the
hardcoded `"participant"` (`forum_sessions.py:475`) and its only seat signal is the round-1
nudge. Firing `display_name` would guarantee a drift reproduction misread as "exhaustion
earned." The **implemented correction is B′-platform** (ADR-0083): the seat is bound at
room-create, frozen into the member's standing `forum_participation`, and rendered into the
`role_instructions` line at every activation (gated on presence; non-debate forums
byte-identical). The driver's single variable is `AGORA_DEBATE_SEAT_ENFORCE`. Verified
3/3 integration + 5/5 ADR-0081 regression; live single-variable re-test pending operator GO
(pre-registered gate: PASS iff crosstalk ≤ 10% AND drift ≤ 10%). See
`docs/adr/0083-platform-enforced-debate-seats-standing-identity.md` for the full record.

_Original design note below (superseded on the display_name lever; kept for the A/B
telemetry-first discipline and the pre-registered gate).
**Trigger:** A-2 re-test (2026-12-09) closed the escalation ladder. Two independent
draws across both prompt wordings (04 = negative, A-2 = affirmative) show seat
binding is **emergent** at this model/context — the model sheds seats to a
"participant" mode regardless of how the seat block is worded. Prompt wording is
not a reliable lever. Per the pre-decided ladder (identity-keying → affirmative
wording → **platform enforcement**), this is the terminal step.
**Scope:** the debate driver (`ops/research/debate_session.py`) + possibly the
agent-creation contract. NOT the platform scheduler/permission layer.

## 1. What actually drifts (the precise failure surface)

Two distinct "seat" concepts exist in the driver. Only ONE of them is broken:

| concept | where it lives | authoritative? | status |
|---|---|---|---|
| **Transcript seat label** | `author_map[aid] = d1_label` (L582), applied at extraction `seat = author_map.get(author, author)` (L464) | **YES** — driver-derived from `Post.author`=agent_id | **fine** — the transcript already labels each post by the assigned seat regardless of what the agent wrote |
| **In-room self-concept** | the `SEAT: …` line the agent writes *inside its own post body* | **NO** — free model text, never read back or validated by the driver | **broken** — crosstalk (wrong seat) on open + drift to `SEAT: participant` across the run |

So the failure is **not** that the transcript is mislabeled (it isn't — the
adjudicator sees the authoritative seat label), but that **the agent's own
behavior does not stay in-seat**, which (a) corrupts the *substance* of the
debate (an agent arguing a seat it doesn't hold), and (b) makes "did seats
hold?" an adjudicator *eyeball* rather than a measured quantity.

**Implication for the design:** enforcement has two independent jobs —
**(J1) reduce** the drift (behavioral) and **(J2) measure** it (mechanical).
These are separate levers and the design should not conflate them.

## 2. Options

### Option A — Post-validation telemetry (J2). LOW RISK, HIGH ROI, DO FIRST.

After each nudge/round, the driver already reads posts back (it counts
activations). Add a post-read that, for each new post, extracts the `SEAT: …`
line from the body and compares it to `author_map[author]`:
- `match` → in-seat
- `crosstalk` → labeled a *different valid* seat
- `drift` → labeled `participant`/off-menu / no `SEAT:` line

Emit a per-round table to the log + a `seat_telemetry` block in the run state
JSON. **No prompt change, no agent change, no behavior influence** — it is pure
measurement, so it does not contaminate any other single variable.

Why first: it converts the G1 gate (the one that trips on every seat-critical
motion) from "adjudicator reads 48 posts and eyeballs drift" into a **mechanical
counter**, which makes every future re-test (ANE-2, any enforcement re-test)
actually *verifiable* against a pre-registered threshold. It is also the only
piece that is genuinely low-risk and can ship without an operator design call
on the behavioral question. **Recommendation: implement A as a driver telemetry
addition, gated behind nothing (it only logs).**

### Option B — Identity binding (J1). SINGLE-VARIABLE BEHAVIORAL TEST.

`_create_agent` (L320, called at L578) sets `display_name = role` where
`role` = the enum_role (investigator/critic/auditor/synthesizer). Option B
changes the agent's in-room **identity** to its D1 seat label
(advocate/challenger/evidence-auditor/synthesizer) so "sign as your seat" is
trivially "sign your own name" — the off-menu "participant" mode has no name to
take.

Trade-offs / risks:
- display_name is what shows in the GUI and may frame the agent's self-concept;
  binding it to the generic D1 seat could *weaken* the task framing that the
  enum_role currently carries (the task comes from the seat block, but the
  identity is a subtle second signal).
- It is a **behavioral** change and may or may not reduce drift — the A-2 data
  says the model sheds seats *even when told affirmatively*, so identity binding
  is a hypothesis, not a fix.
- It MUST be a single variable: if applied, it must be the ONLY thing that
  differs from the v2 baseline, and its re-test must measure the *same*
  mechanical counter Option A produces. **Option A is a precondition for a
  valid Option B test** (otherwise the re-test is again an eyeball).

**Recommendation: implement B only after A is in and gives a clean baseline
counter; run B as a single-variable re-test against that counter.**

### Rejected — more prompt wording (v3)

Falsified by the two-draw A-2/04 data. The escalation ladder is over. Do not
return to wording.

## 3. Interaction with the in-flight ANE-2 (contamination guard)

ANE-2 (fired 05:49 EST, D2 **annotation path** — the seat path neither 04 nor
A-2 isolated) tests **whether explicit `(Agora seat: …)` annotations change the
seat outcome**, with v2 wording held constant. **Neither Option A nor B may be
applied to ANE-2** or its single variable is contaminated:
- Option A (telemetry) is behavior-neutral, so it *could* be added to ANE-2's
  landing/adjudication pass *after* the run (read the posts back post-hoc and
  compute the counter) — this is safe and gives ANE-2 the same mechanical
  counter as the enforcement re-test. **Do this at adjudication, not mid-run.**
- Option B (identity binding) is a behavioral change and MUST NOT touch ANE-2.
- ANE-2's own seat drift is expected (it is a prompt-only draw); its verdict
  will say whether the **annotation path** holds seats better than the D1-
  fallback path — an *additional* axis, orthogonal to the enforcement decision.

## 4. Pre-registered success criteria (for whichever enforcement re-test follows)

Using the Option A counter, on the next seat-critical D1 motion:
- **PASS (enforcement works):** crosstalk rate ≤ 10% of in-round posts AND
  drift rate ≤ 10% (i.e., ≥ 80% of posts are in-seat under the assigned seat).
- **FAIL (still emergent):** drift > 10% under Option B identity binding →
  conclude seat binding is not enforceable by identity either, and the residual
  is a model/context property → the only remaining lever is a **different
  model/context** or accepting seat-critical motions as "best-effort with
  mechanical drift accounting" (report drift as a measured confound, not a
  gate).

## 5. Decision requested from operator

1. **Approve Option A** (post-validation telemetry, behavior-neutral, log-only)
   as a driver addition — recommend yes, it is pure measurement.
2. **Approve Option B** (identity binding) as the *next* single-variable
   re-test, to run *after* A gives a baseline counter — recommend yes, but
   deferred.
3. **Confirm ANE-2 stays prompt-only** (no A/B applied to the running run) —
   recommend yes (contamination guard).

None of this blocks ANE-2, which is burning on :8090 now and will be
adjudicated (with the post-hoc Option A counter) on landing.
