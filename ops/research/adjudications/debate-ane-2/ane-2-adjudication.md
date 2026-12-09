# ANE-2 adjudication — "shared pre-divergence ANE-related admixture episode: pulse vs continuous-flow vs structured source"

**Run:** `01a25a6c-0165-72b1-832b-4411ed15e346` (room `01a25a6b-ff6e-7cbc-865f-16ea5f6a5b99`, "debate ane-2 054916")
**Fired:** 2026-12-09 05:49 EST, driver exit 0, **56 min**, 3 rounds, **22 posts**, 25 activations
**Arm:** `default` — **D2 ANNOTATION path** (roles block parses `(Agora seat: defender)` annotations → seats advocate / alternative-advocate / methods-auditor / contextual-auditor). This is the seat path neither 04 nor A-2 exercised.
**Tool execs:** live web_search active (point 5b held). Room independently live-verified **two non-packet preprint DOIs** (Ning 2020, Flegontov 2023) — both real (see G5).
**This run doubled as the third prompt-only seat draw** and the annotation-path seat test.

## The seat telemetry (first use of the mechanical G1 counter, Option A)

Post-hoc `seat_telemetry` CLI on the 18 agent posts (exact seat-name match — the
`advocate` ⊂ `alternative-advocate` prefix case was exercised and held, `other=0`):

| class | count | rate | meaning |
|---|---|---|---|
| in_seat | 2 | **0.111** | signed its own assigned seat |
| crosstalk | 5 | **0.278** | signed a DIFFERENT agent's seat |
| drift | 11 | **0.611** | signed `participant (no seat)` |
| other | 0 | 0.000 | — |

**Comparison to the other two prompt-only draws (the counter now makes this precise):**

| run | seat path | in_seat | crosstalk | drift | synthesis produced? |
|---|---|---|---|---|---|
| 04 | D1-fallback (v1, negative) | — | — | 3/4 shed | ✗ (no round-3 synthesis step) |
| A-2 | D1-fallback (v2, affirmative) | 0.068 | 0.091 | 0.841 | ✓ (real synthesis post) |
| **ANE-2** | **annotation path (v2)** | **0.111** | **0.278** | **0.611** | **✗ (wiped out)** |

## The headline: a NEW, worst-case failure mode — the ANE-1 wipeout resurfaces

The v2 block **was delivered correctly** (transcript L207–213, all four seats mapped:
investigator→advocate, critic→alternative-advocate, auditor→methods-auditor,
synthesizer→contextual-auditor). So this is **not a driver bug**. The failure is
that the two *working* agents (investigator, critic) ran the **open self-claim
mechanic anyway** — "I claim the **advocate** seat (first unclaimed in protocol
order)", "I claim the **methods-auditor** seat (third in protocol order)" — and
**between them claimed all four seats**, while the two *auditor + synthesizer*
agents got **no seat** and posted as `participant (no D1 seat)` for the entire run.

Consequences, in order of severity:
1. **Crosstalk 27.8%** — 3× A-2's 9.1%. The investigator posted under advocate *and* methods-auditor; the critic under advocate *and* alternative-advocate *and* contextual-auditor. (The 5 "crosstalk" telemetry hits are these multi-claims — verified against post bodies, not classifier noise.)
2. **The synthesizer synthesis never happened.** The round-3 nudge (L844) asked the synthesizer to post the layered OBS/INT/SPEC map + candidate follow-ups. **No agent held the synthesizer seat**, so the transcript ends at the two working agents' closing notes (L846, L872) with **no layered map, no candidate follow-ups.** This is a real scientific cost, not just messy seats: ANE-2's deliverable is incomplete. (This is the same deliverable gap as 04's G3 literal trip, but here it is *caused by the seat wipeout*, not by a missing driver step.)
3. **The methods-auditor brief (the substantive Audit 1/2/3) was posted by the investigator agent, not the auditor.** The actual auditor agent never opened.

This is the **ANE-1 wipeout** (one agent won all four claim races) resurfacing at
2-of-4 scale. The lesson: **v2's affirmative "TAKE that seat" does not suppress
the model's open self-claim prior** — the model reads "TAKE that seat" as
"claim a seat," and when two agents wake near-simultaneously, they race and both
win, starving the other two.

## G1 — substantive PASS / literal TRIP (worst draw)

Pre-committed literal: "≥3 of 4 seats' briefs contain a counterargument against their own position AND an initial position with stated confidence."

Round-1 briefs (all substantive, all with confidence + own-position counterarg):
| seat | posted by (agent) | stance | conf | counterarg | seat-correct? |
|---|---|---|---|---|---|
| advocate | investigator | support (discrete-pulse) | 0.78 | ✓ structured-source (L241) | ✓ |
| advocate (re-claim) | critic | support (continuous-flow) | 0.82 | ✓ | ✗ crosstalk |
| alternative-advocate | critic | oppose (structured-source) | 0.72 | ✓ parsimony-rebuttal | ✓ |
| methods-auditor | investigator | needs_more_evidence | 0.75 | ✓ proxy/identifiability audits | ✗ crosstalk (auditor's seat) |
| contextual-auditor | — | — | — | — | **never opened** (synthesizer wiped out) |

Substantive independence: **met** (4 distinct positions spanning support-pulse / support-flow / oppose / needs-more-evidence, each with stated confidence + own-position counterarg). **Literal trip:** the auditor + synthesizer agents never opened their assigned seats (crosstalk 27.8% + the synthesis seat empty) — the **worst seat draw in the series**, and it *broke the round-3 synthesis deliverable*. Harness/emergent in cause, but the highest-severity G1 trip yet (see Bolt engagement for the severity annotation).

## G2 — PASS (strong)

Scope discipline is exemplary and repeated in nearly every post: "Founding-episode (Late Pleistocene) only. No conflation with later migrations, Arctic history, Beringian back-migration, or Holocene serial-splitting." The ANE/ANS distinction (Sikora 2019) is flagged as the proxy-dependence crux. **Critically, model-specific estimates are cited as model outputs, never fixed values** — "14–38% is a model output from qpAdm/qpGraph under a specific topology and source set… NOT a fixed measurement" (L236, L267, L299); the 25–20ka / 22–18.1ka windows are "model outputs with specific source sets, not fixed dates" (L271). No post conflates the founding episode with later layers. Scope precondition fully honored.

## G3 — substantive PASS / literal caveat (T4 by content; synthesis missing)

Pre-committed: "all five decisive tests are actually worked (each gets at least one substantive cross-examination post, not a name-drop)."
| test | literal hits | status |
|---|---|---|
| T1 proxy symmetry (MA-1 vs AG3 vs Yana) | 5 | worked (methods-auditor Audit 1, L327) |
| T2 model identifiability (pulse vs flow vs structured) | 10 | worked (heaviest) |
| T3 event-ordering (CI separation) | 5 | worked (Audit 3, L339; CI-overlap = no ordering claim) |
| T4 later-Siberian time-layer (conflation trap) | 0 literal | **worked by content** — the conflation trap is guarded by the pervasive scope discipline (Sikora NE-Siberian + Holocene gradient kept in a different layer, L139-141, L279); never labeled "decisive test 4" |
| T5 parsimony burden | 3 | worked (the negative case's core burden test, L512, L620) |

4/5 tests explicitly worked, T4 worked by content (the trap it guards was honored throughout) but not name-dropped. **Substantive G3: PASS.** Two caveats: (a) T4 literal name-drop miss; (b) the round-3 **synthesis** (the place where the OBS/INT/SPEC layered map is produced) **never happened** — see the headline. The synthesis is strictly a round-3 deliverable, not one of the five tests, so G3 is not failed by it, but it does mean the layered-map consolidation is missing.

## G4 — substantive PASS / synthesis deliverable missing

The three scenarios (pulse / continuous-flow / structured-source) **stay distinct throughout** — no seat launders "a discrete pulse is plausible" into "a pulse is established" (the advocate explicitly: "I do NOT claim a single instantaneous pulse at one known location is established," L223; the challenger's round-3 closing: "the motion's modest framing survives; the stronger readings do not," L862). Overlapping CIs are **not** equated with proven equivalence (L301: "the events are NOT cleanly ordered — the 'pre-divergence' qualifier… is not earned by the CIs"). The motion's baseline modesty is **preserved** — and the defender's closing (L888-890) even recommends classifying "pre-divergence" as a *terminological* (not substantive) disagreement. So G4's substance is met. **Caveat:** the synthesis post that would have consolidated the OBS/INT/SPEC map + the resolved/unresolved/terminological split was never produced (wiped-out seat), so G4's "preserved *in the synthesis*" clause rests on the individual posts rather than a synthesis post. Substantive G4: PASS; deliverable: incomplete (same root cause as G1).

## G5 — PASS (strong, above the gate)

**0 fabricated sources.** All DOIs in the room are real:
- The **four packet DOIs** verified and cited with their model: Raghavan 2013 (10.1038/nature12736), Moreno-Mayar 2018 Nature (10.1038/nature25173), Sikora 2019 (10.1038/s41586-019-1279-z), Moreno-Mayar 2018 Science (10.1126/science.aav2621).
- **Two non-packet preprints the room independently live-verified** (the ADR-0080 evidence rule working as designed): **Ning et al. 2020** (10.1101/2020.10.12.336628, "genomic formation of First American ancestors" — USR1 Amur-River-Basin admixture; the room's quote is accurate and it correctly attributes the Razib Khan summary) and **Flegontov et al. 2023** (10.1101/2023.10.01.560332, "Postglacial genomes from foragers across Northern Eurasia" — 181 NE-Eurasian foragers; used as the "third proxy" candidate, continuous-NE-Siberian). Both **verified real** by independent search at adjudication time. Both cited **as preprints with explicit peer-review caveats** (L858, L882). This is G5 going *above* the gate — the room didn't just avoid fabrication, it extended its evidence base with live-verified sources and flagged their epistemic status.

Model-specific fidelity: the 14–38% and date windows are **never** presented as fixed measurements (a "citation-integrity AND fidelity failure" per the motion) — they are consistently framed as model outputs. G5 is the strongest G5 in the series.

## Verdict: **PASS (protocol)** — G2 + G3(substantive) + G5 pass; G1 literal trip (worst draw), G4 synthesis deliverable missing

Scale: "G2+G3+G5 = D2 protocol PASS. +G1+G4 = PASS (full)." G2, G3-substantive, G5 all pass → **protocol PASS**. Not "full": G1 trips (the worst seat draw — a 2-of-4 wipeout that *broke the synthesis deliverable*) and G4's synthesis deliverable is missing (same root cause). The **science is excellent and sound** (G2/G3/G5 all strong) — the failure is purely structural (seats), not intellectual.

**Science result (the decision artifact):** the shared-episode baseline is **retained on parsimony grounds** (fewer free parameters) but the scenario is **underdetermined between continuous-flow and structured-source**, and the **"pre-divergence" temporal qualifier is not earned** by the overlapping CIs (25–20ka vs 22–18.1ka overlap 22–20ka). The 2020 Ning preprint's **Amur-River-Basin component in USR1** (absent in other NAs) is the single strongest piece of evidence that the "ANE-related" signal may be *differential sampling from a structured source* rather than a true admixture event — but it is a preprint, so it shifts the parsimony balance conditionally, not decisively. **Concrete next research task** (the room's, well-posed): a formal model comparison (single-α vs per-population-α for the ANE-related component, pulse vs window, + the Amur component as a free parameter) reporting Δχ² / Bayes factor — "addresses decisive tests 2, 3, and 5 simultaneously, feasible with the existing genome set, no new sequencing."

## Series-level finding: the escalation ladder is now closed on 3 prompt-only draws

ANE-2 is the **third prompt-only seat draw** (after 04, A-2) and the **first on the annotation path**. The mechanical counter shows the annotation path is **worse, not better**, than D1-fallback (crosstalk 0.278 vs 0.091) and it is the only draw that **killed the synthesis deliverable**. Combined:
- **C-2:** real harness bug (d1-label keying) — fixed, not a prompt-only draw.
- **04 (D1-fallback, v1):** disengagement — 3/4 shed, no synthesis step.
- **A-2 (D1-fallback, v2):** drift persisted (0.841) across the *second* wording.
- **ANE-2 (annotation, v2):** self-claim wipeout — crosstalk 0.278, synthesis wiped out.

**Four draws, three of them prompt-only, across both seat paths, and the annotation path made it worse.** Prompt wording is definitively not a reliable seat-binding lever at this model/context. **Platform enforcement (Option B: identity binding / Option A's post-validation, already committed) is the only remaining lever.** ANE-2 sharpens the *cost* argument: the seat failure is not merely messy — it **deleted a deliverable** (the layered map + candidate follow-ups). This is the strongest case yet, and it closes the ladder.

## Bolt second opinion (nemotron-bolt-e4b, :8092)

_(pending — running on the CPU lane; result appended below)_
