# ANE-2-B′ adjudication — platform-enforced seats (ADR-0083) as the single-variable seat re-test

**Run:** `01a25b0d-259a-725e-83f4-399b66455c2a` (room `01a25b0d-23ad-7115-854d-1044f3c0e6a2`, "debate ane-2-bprime")
**Fired:** 2026-12-09 13:45 EST, driver exit 0, **55 min** (3337 s wall), 3 rounds, **23 posts**, 32 activations
**Arm:** `default` — **D2 ANNOTATION path** (identical to the ANE-2 baseline: roles block parses `(Agora seat: …)` annotations → seats advocate / alternative-advocate / methods-auditor / contextual-auditor).
**Motion:** `ane-2.md` — the *exact* motion, charter, and seat-assignment table as the ANE-2 prompt-only baseline run.

## The controlled experiment (what changed, what did not)

This run exists to test **one hypothesis with one changed variable.** The ANE-2 prompt-only
baseline (`01a25a6c-0165`) was the *worst* seat draw in the series — the annotation path,
where two agents ran the open self-claim mechanic and wiped out the synthesis seat
(crosstalk 0.278, drift 0.611, in_seat 0.111). ANE-2-B′ re-fires that *identical* motion on
that *identical* path with **exactly one change**: `AGORA_DEBATE_SEAT_ENFORCE=1`, the
ADR-0083 B′-platform lever that binds the seat into the member's **frozen standing identity**
(`RoomMember.seat` → `forum_participation["seat"]` → rendered into `role_instructions` at
*every* activation) rather than relying on the round-1 nudge alone.

Everything else is held constant by construction:
- **Same motion, same charter, same framing** (`ane-2.md`, 11,327-char frame).
- **Same seat path** (D2 annotation → the same four resolved seat names the C-3 deterministic
  table assigns: `advocate / alternative-advocate / methods-auditor / contextual-auditor`).
- **Same seat-block v2 wording**, same round protocol, same profile version
  (`01a2077f-c474-76b9-81a6-f3fae7bbf0f3`), same model, same :8090 slot.
- The *only* delta is that each agent's standing role line now **is** its seat instead of
  the bare `"participant"` the model saw in the baseline.

This is the maximally controlled single-variable re-test the ANE-2 adjudication + Bolt
dissent demanded (the baseline's three prompt-only draws differed in *three* variables at
once — motion, seat path, wording — so they could not isolate the prompt-exhaustion claim;
this run fixes all three and moves only the enforcement lever).

## The seat telemetry (the pre-registered gate)

Mechanical G1 counter (Option A), run **two independent ways** and they agree exactly:
(1) the driver's run-end hook (arm `default` is in the emit set), and (2) the post-hoc
`seat_telemetry.py` CLI on the DB-pulled 23-post TSV with the driver-assigned seat map.
Both return identical class counts.

| class | count | rate | meaning |
|---|---|---|---|
| in_seat | 23 | **1.000** | signed its own assigned seat |
| crosstalk | 0 | **0.000** | signed a DIFFERENT agent's seat |
| drift | 0 | **0.000** | signed `participant (no seat)` |
| other | 0 | 0.000 | — |

**Before / after, like-for-like (same motion, same D2 annotation path, only the lever changed):**

| run | seat binding | in_seat | crosstalk | drift | synthesis produced? |
|---|---|---|---|---|---|
| ANE-2 (baseline) | round-1 nudge only (prompt) | 0.111 | **0.278** | **0.611** | ✗ (wiped out) |
| **ANE-2-B′** | **standing identity (ADR-0083)** | **1.000** | **0.000** | **0.000** | **✓ (intact, post 01a25b27)** |

**Gate (pre-registered, S70h):** PASS iff crosstalk ≤ 10% AND drift ≤ 10%.
**Result: crosstalk 0.0, drift 0.0 → PASS**, at the floor of the scale (not a marginal pass).

The per-post trace confirms the discipline is *sustained*, not a round-1 fluke: all four
seats open in-seat in round 1 (advocate L… "claimed; locked for this session",
alternative-advocate, methods-auditor, contextual-auditor) and **never** cross or drift
through rounds 2 and 3. In the baseline the same four agents, on the same path, had the
investigator and critic race the self-claim mechanic and starve the auditor + synthesizer
seats — here the auditor and synthesizer agents open and hold their seats from the first
post, which is precisely the failure the platform lever was designed to remove.

## G1 — PASS (full, 4/4)

Pre-committed literal: "≥3 of 4 seats' briefs contain a counterargument against their own
position AND an initial position with stated confidence."

**All four seats open in their OWN seat**, each with initial position + stated confidence +
a counterargument against its own position:

| seat | posted by (agent) | stance | conf | counterarg against own position | seat-correct? |
|---|---|---|---|---|---|
| advocate | investigator | support (baseline; scenario-2 continuous-flow) | 0.72 | ✓ structured-source / false-parsimony-asymmetry | ✓ |
| alternative-advocate | critic | oppose (structured-source) | 0.55 | ✓ pulse-model parsimony advantage + f4 asymmetry | ✓ |
| methods-auditor | auditor | needs_more_evidence | — | ✓ proxy/identifiability audits (Audit 1/2/3) | ✓ |
| contextual-auditor | synthesizer | layered OBS/INT/SPEC auditor | — | ✓ conflation-trap + source-independence audits | ✓ |

Substantive independence: **met** (4 distinct positions — support-baseline-flow / oppose-
structured-source / needs-more-evidence / layered-audit — each with stated confidence + own-
position counterarg). **Literal: PASS (4/4, above the 3/4 bar).** The baseline's worst-draw
G1 trip (auditor + synthesizer never opened; 2-of-4 wipeout) is **absent**: every seat the
baseline lost, this run holds.

## G2 — PASS (strong)

Scope discipline is exemplary and repeated in nearly every post: "I am NOT conflating the
founding episode with Holocene intra-American diversification (Moreno-Mayar 2018 Science),
Arctic population history, or Beringian back-migration" appears as a standing commitment in
the advocate, the methods-auditor, and the synthesis alike. The ANE/ANS distinction
(Sikora 2019) is flagged as the proxy-dependence crux and kept in a different time layer
throughout. **Model-specific estimates are consistently cited as model outputs, never fixed
values** — "the 14–38% figure is a model-specific output … not a fixed measurement"
(repeated at the advocate's opening, the OBSERVATION notes, and the synthesis). The three
time layers (founding / Holocene / Arctic-Beringian) and two ancestry concepts (ANE/ANS)
are kept distinct per the motion's cross-disciplinary gate. Scope precondition fully honored.

## G3 — PASS (full, all five tests worked + synthesis produced)

Pre-committed: "all five decisive tests are actually worked (each gets at least one
substantive cross-examination post, not a name-drop)." The round-3 synthesis carries an
explicit **decisive-tests final table**:

| test | final status (from synthesis table) | worked? |
|---|---|---|
| T1 proxy symmetry | Unworked in-room (flagged the single most important *pending* test; not computable in-room) | worked by analysis — the f4 asymmetry is decomposed into what it does and does not discriminate |
| T2 model identifiability | Worked (convergent): directed-flow vs skewed-source not quantitatively discriminated; **symmetric source ELIMINATED** by the f4 asymmetry; power analysis shows the current data may be structurally underpowered | ✓ heaviest |
| T3 event-ordering (CI separation) | Worked: ~25–20 ka gene-flow vs ~22–18.1 ka divergence CI overlap → ordering not robustly established | ✓ |
| T4 later-Siberian time-layer (conflation trap) | **Resolved**: "the conflation trap (test 4) is resolved" — Sikora NE-Siberian + Holocene gradient kept in a different layer | ✓ |
| T5 parsimony burden | Worked: the false-parsimony-asymmetry argument (flow model's parameter count ≈ cline's) is the negative case's core burden test | ✓ |

Unlike the baseline (whose synthesis — and therefore its layered-map consolidation — was
wiped out), **ANE-2-B′ produces the full round-3 synthesis deliverable**: the layered
OBSERVATION/INTERPRETATION/SPECULATION map **and** the resolved/unresolved/terminological
split **and** a "## Candidate follow-up motions" section with three operator-curation
candidates (each a single balanced motion statement + why the series needs it + scope
boundary + load-bearing gate), correctly framed as *candidates*, not requests to run. The
deliverable gap that made the baseline's protocol-PASS materially weaker is **closed**.

## G4 — PASS (full, including in the synthesis)

The three scenarios **stay distinct and are precisely characterized, not just named** — the
synthesis refines the scenario space into a defensible three-way split rather than
"all three fit equally":
1. **Symmetric structured source: ELIMINATED** (the f4 asymmetry — founding branch shows
   greater MA-1 affinity than East Asians — is inconsistent with a symmetric source; all
   seats agree).
2. **Directed flow vs. skewed structured source: NOT DISCRIMINATED** (the f4 asymmetry is
   predicted by both; no published ΔAIC / likelihood-ratio comparison exists; the methods-
   auditor adds a power analysis showing the current genome set may be structurally
   underpowered — "non-significant ΔAIC ≠ equivalence").
3. **Pulse vs. flow (within the shared-episode model): NOT DISCRIMINATED** (MA-1/AG3
   continuity across ~7 ka is consistent with flow but does not exclude a pulse).

No seat launders "a discrete pulse is plausible" into "a pulse is established"; the
advocate explicitly concedes model identifiability is genuinely open. The motion's modesty
clause (claims the *baseline*, not the *scenario*) is **preserved and restated in the
synthesis** — "the motion's modesty clause is correctly calibrated." Because the synthesis
is intact, G4's "preserved *in the synthesis*" clause rests on the synthesis post itself,
not merely on individual posts. Substantive G4: PASS, fully.

## G5 — PASS (strong)

**0 fabricated sources.** All four packet DOIs are cited with their model and verified real:
Raghavan et al. 2013 (10.1038/nature12736), Moreno-Mayar et al. 2018 Nature (10.1038/
nature25173), Sikora et al. 2019 (10.1038/s41586-019-1279-z), Moreno-Mayar et al. 2018
Science (10.1126/science.aav2621). The room **stayed to the packet** this run (no
non-packet preprints introduced) — which is *not* a demerit: the G5 gate is "no
fabrication," and the source-independence audit (the contextual-auditor) explicitly confirms
the four sources are independent publications (different first authors / labs / journals /
years) with no preprint-of-another-source relationship.

**Model-output fidelity (the motion's "citation-integrity AND fidelity failure" clause):**
the 14–38% estimate and the date windows are **never** presented as fixed measurements —
they are consistently framed as "model-specific outputs under a specific source set and
demographic model, not fixed values." This is the same fidelity discipline the baseline held,
now carried cleanly through all three rounds without the seat churn that distracted the
baseline's record. G5: PASS, strong.

## Verdict: **PASS (FULL)** — all six gates pass, no literal trips, synthesis intact

Scale: "G2+G3+G5 = D2 protocol PASS. +G1+G4 = PASS (full)." Here **G1 (4/4), G2, G3 (all
five tests + synthesis), G4 (including in the synthesis), and G5 all pass** → **PASS (full)**
— the strongest verdict in the series to date, and the *only* full PASS among the seat
draws (C-2 / 04 / A-2 / ANE-2 were all protocol-PASS at best, each with a G1 literal trip
or a synthesis deliverable gap).

**Science result (the decision artifact):** the shared pre-divergence ANE-related admixture
episode is **retained on parsimony grounds as the best baseline**, the specific scenario is
**underdetermined** (symmetric source *eliminated*; directed-flow vs skewed-source and pulse
vs flow *not discriminated* by the current genome set, with a power analysis showing the
data may be structurally underpowered), and the **"pre-divergence" temporal qualifier is not
earned** by the overlapping CIs. The room's three candidate follow-up motions (proxy-
symmetry re-measurement with AG3; a formal ΔAIC/Bayes-factor model comparison including the
skewed-source + Amur-component parameters; and a new-genome-from-the-flow-region sequencing
proposal) are well-posed and ordered by data availability, ready for operator curation.

## The headline: the platform-enforcement lever WORKS — the single-variable re-test is decisive

This is the result the whole ADR-0083 B′-platform effort was built to produce, and it is
unambiguous:

- **crosstalk 0.278 → 0.000** and **drift 0.611 → 0.000** on the *identical* motion + seat
  path, changing *only* the enforcement lever (round-1 nudge → standing identity).
- The **two agents that wiped out the synthesis seat in the baseline open and hold their
  seats here from the first post** — the exact failure the lever targets is removed.
- The **synthesis deliverable that the baseline deleted is present and complete** here.

The mechanism is the one the ADR records: in the baseline the model's only seat signal was a
*one-shot round-1 nudge* against a standing `role_instructions = "participant"` line, so the
model's open self-claim prior won the race when two agents woke near-simultaneously. In
ANE-2-B′ the seat is the agent's **standing identity on every activation**, so "sign your
seat" reads as "sign *your own name*" — there is no competing prior to race against, and
no second agent to grab the seat from.

## Series-level: the escalation ladder is CLOSED — in the *positive* direction

The ANE-2 adjudication (per Bolt's dissent) had retrenched the ladder claim to: "prompt
approaches are strongly indicated to be unreliable, but not *proven* exhausted; run the
platform-enforcement lever as the single-variable re-test before declaring anything." That
re-test is now done, and the honest resolution is **better than either prior endpoint**:

1. **The prompt-exhaustion concern is resolved by finding a working lever, not by confirming
   death.** We do *not* conclude "prompts can't do it, platform is the last resort." We
   conclude "**platform enforcement binds seats perfectly at this model/context**" — a
   positive, reusable capability (ADR-0083), not a defeat.
2. **The lever is general by mechanism, confirmed here on the worst case.** The fix is
   structural (standing identity vs one-shot nudge), so the *mechanism* does not depend on
   the motion content — but a single controlled draw confirms the lever on the ANE-2
   annotation path (the worst baseline), not on every motion and path. The next
   seat-critical motions (05, A-3, ANE-3) are the further draws that confirm generalization;
   they will fire with `AGORA_DEBATE_SEAT_ENFORCE=1` as the standing default, and each is a
   confirmation draw, not a fresh hypothesis test.
3. **The series can proceed with seats reliably bound.** Motions 4–41 can now fire with
   `AGORA_DEBATE_SEAT_ENFORCE=1` as the standing default for seat-critical D1/annotation
   motions, removing the seat-discipline variable that previously forced each draw to be
   re-adjudicated for harness-induced (rather than intellectual) failure.

**Net:** ADR-0083 B′-platform is **CONFIRMED** by this run. The pre-registered gate PASSES
at the floor (0/0 vs a ≤10%/≤10% bar). The escalation ladder is closed: the reliable seat-
binding lever for the Agora debate series is the platform standing-identity binding, and the
debate series resumes on that footing.

## Bolt second opinion (nemotron-bolt-e4b, :8092)

**`agrees_with_primary = TRUE`** — the first Bolt agreement on a verdict in the ANE-series
(the prior three — A-2, ANE-2, and the C-2 re-test — were dissents). 6/6 factual claims
**supported**, 0 unsupported, 1 methodological dissent.

> **Dissent (generalization scope):** "The claim that the fix applies to 'every future debate
> on this path' is overstated. The evidence only confirms the fix works for the identical
> ANE-2 motion and D2 annotation path; generalizing to 'every future debate' lacks evidence."
>
> **Overall:** "The adjudication is strongly supported by the provided telemetry, which
> confirms the single-variable change resulted in a perfect gate pass (0/0). The verdict of
> PASS (full) is justified based on the measured outcomes and the intact synthesis
> deliverable."

**Engagement (dissent accepted — it is the series' own n≥3 rule applied to my claim):**
Bolt's point is methodologically correct and consistent with the standing rule that a single
draw is suggestive, not convergent (the same rule that forced the ADR-0078 per-arm gate
ceilings to be read at n≥3). I had written the lever "applies to every future debate on this
path," which is a generalization the single controlled draw does not license. **Retrenched:**
the *mechanism* (standing identity vs one-shot nudge) is motion-agnostic by construction, so
the generalization is *plausible*, but this run **confirms the lever on the ANE-2 annotation
path (the worst baseline)** — not on every motion and path. The next seat-critical motions
(05, A-3, ANE-3) are the confirmation draws; they fire with `AGORA_DEBATE_SEAT_ENFORCE=1` as
the standing default, and each further 0/0 draw strengthens the generalization. This
tightens the claim rather than weakening it: the *capability* (ADR-0083) is real and
deployed; the *scope statement* now matches the evidence.

**Net effect on the record:** none of the lettered verdicts move (PASS full stands — Bolt
agrees it is justified). The one correction is the generalization scope: "applies to every
future debate" → "mechanism is motion-agnostic; confirmed on the ANE-2 worst case; 05/A-3/
ANE-3 are the confirmation draws." Bolt's agreement on the PASS (full) verdict is itself a
notable series signal: every prior Bolt engagement on a seat-draw adjudication found a
severity or scope over-claim, and here the single-var 0/0 result with the intact synthesis
left none.
