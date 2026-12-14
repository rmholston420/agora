# Agora Research Debate Series — Master Index

Forty-one motions across four dossiers, run as Agora evidence-governed
forums (primary on :8090, second opinion on :8092 Bolt). Each motion:
forum debate → adjudication artifact → Bolt evidence-auditor diff → final
artifact under `docs/research/adjudications/`.

## Dossiers

| Doss. | File | Motions | Domain |
|-------|------|---------|--------|
| D1 | `agora-research-debate-topics.md` | 15 | IE origins (5), Buddhism (5), agentic architecture (5) |
| D2 | `agora-ane-i1-debate-dossier.md` | 6 | ANE ancestry (3), Y-DNA I/I1 (3) |
| D3 | `agora-20-local-ai-debate-topics.md` | 20 | architecture, RAG, GUI/UX, coding, Python |

## Per-dossier protocols (authoritative for their motions)

- **D1:** 5 roles (defender / challenger / evidence auditor / synthesizer /
  experimental designer) + 6-rule evidence discipline + adjudication artifact
  format, all in the dossier's §4. Suggested opening: IE-1, B-1, A-2.
- **D2:** 5 roles (advocate / alternative-advocate / methods auditor /
  contextual auditor / adjudicator) + 10 rules + rounds A–F + 5-dimension
  scoring rubric (evidence fidelity 30 / model discrimination 25 /
  methodological control 20 / cross-disciplinary discipline 15 /
  updating 10), plus a citation-integrity gate (invented sample or source →
  correction before scoring). Suggested opening: I-2, then ANE-1.
- **D3:** run contract → sealed opening briefs → evidence exchange →
  source/experiment audit → conditional synthesis (with ADR status) →
  compute-matched protocol ablation. Reproducibility contract table
  (model/hardware/agent/data/resources/outcomes/reliability) applies to all.

## Execution pipeline (per motion)

1. Seed the forum room: motion verbatim + scope + evidence packet + the
   dossier's roles/rules/rounds mapped into the room charter; SearXNG live
   so members retrieve primary sources (never paraphrase the dossier).
2. Forum runs on :8090 (3 members; the dossier's auditor/verifier role is a
   4th seat when the dossier specifies 4+ roles).
3. Adjudication artifact per the dossier's format → `adjudications/<id>.md`.
4. `ops/research/second_opinion_bolt.py --motion <ID> --artifact <file>`
   → `second-opinion/<id>-bolt.json` (CPU lane, parallel-safe).
5. Final artifact merges the Bolt diff (agreement/dissent) → commit.

## Suggested series order

Opening sequence (one per dossier, interleaved): **IE-1 → I-2 → 02**
(D1/D2/D3 openers — integration of heterogeneous evidence, the freshest
published model [McColl 2026], and the process-integrity meta-test).
Then: B-1 → ANE-1 → 04 → A-2 → ANE-2 → 05 → A-3 → ANE-3 → 15 → A-4 → I-1 → 03
→ A-5 → I-3 → 13 → … (alternating dossier, following each dossier's
suggested sequence within itself).

## Progress

> **Cross-series synthesis (all 41 verdicts):** [`cross-series-synthesis.md`](cross-series-synthesis.md) —
> the seven cross-cutting verdict patterns, G5/Bolt/seat-enforcement reliability findings, and
> theme-level rollup (2026-12-11, post-41/41).
>
> **TRUE ROSTER (verified 2026-12-10, post-A-1):** **41/41 CLOSED — SERIES COMPLETE** — D3 20/20
> (01–20; **02 was ALWAYS closed** in the opening sequence, run `01a2508b`, D3
> PASS — the "02 gap" was a compaction grep artifact, not a real gap), D2 6/6
> (ANE-1/2/2-B′/3, I-1/2/3), D1 15/15 (IE-1, B-1, A-2, A-3, A-4, A-5 standalone +
> IE-2 & B-5 exercised within the EXP-1 additive pilot + **IE-3/4/5 + B-2/3/4 + A-1 CLOSED
> 2026-12-10 — the IE ARC, THE B-ARC, AND THE A-ARC ARE ALL COMPLETE**). **All 41
> motions of the series are closed.** The earlier "9 D1 unfired + 02 unclear" framing
> was the compaction miscount. **Post-series (2026-12-11): MOTION 21 (routing
> policy, D3 flagship, draw #33) CLOSED — PASS (full), ADR EXPERIMENT
> REQUIRED; the series count (41) is unchanged — 21 is a post-series
> flagship, not series motion #42.
>
> **POST-SERIES CONFIRMATION BATCH (2026-12-14):** charter re-drafts
> `ops/research/motion04-charter.md`, `motion08-charter.md`, `motion10-charter.md`
> (dated 2026-12-14, listing "Class-B batch" fire order 04 → 13 → 14 → 10 → 08 →
> 02 → 03 → 07) are **re-draw confirmations of already-CLOSED series motions,
> NOT new series motions** — 04 (CLOSED 2026-12-09, PASS (protocol), pre-streak),
> 10 (CLOSED 2026-12-10, draw #23, re-drawn 2026-12-14 as `MOTION 10 RE-DRAW` below),
> and 08 (CLOSED 2026-12-10, draw #21) all predate these charters. The series
> count (41) stays unchanged; re-draws are recorded as post-series confirmation
> entries, as motion 10's already is.**

**IE-3 (D1, Anatolian route) — CLOSED 2026-12-10: PASS (full, gate). ADR-0083 confirmation draw #26 (D1 path, 10th D1 draw), 0/0.**
Run `01a26239-676f` (room `01a26239-6589`), 42.9 min / 24 posts / 50 calls / ~1.58M
tokens, 4/4 seats bound. **Seat telemetry: driver + CLI both n=23, 23/23 in_seat,
crosstalk 0, drift 0 = 0/0** (all four D1 seats — advocate / challenger /
evidence-auditor / synthesizer — held; zero seat swaps). G1 (R1 briefs divergent:
advocate 0.72 pro vs challenger 0.72 con vs auditor 0.65), G2 (both halves), G3
(ancestry-vs-route-vs-language discipline — room discovered + classified a *third*
corridor, the Pontic steppe / Black Sea route, as "eastern in the motion's sense"),
G4 (full competing-route dossier + R1–R10/U1–U4/T1–T4 split + strongest surviving
alternative + decisive next task), **G5 0 fabricated** (DOI 10.1038/s41586 =
Lazaridis 2025 Nature; Southern Arc 2022 / PMC10064553 = Lazaridis 2022 Science
377:eabm4247; Kura-Araxes = real culture; 12 self-correction markers).
**Substantive verdict:** SUPPORTED as a *comparative* ranking (eastern = better-
supported primary vector), **not as a proof** — support asymmetric (strong on
genetic-source + archaeological-continuity axes, **zero on the language-transmission
axis for both routes**); Balkan route constrained-not-eliminated; strongest
surviving alternative = the multi-stage model (eastern CLV + later western contact).
ADR = EXPERIMENT REQUIRED (decisive upgrade = a Kura-Araxes-site aDNA sample with
CLV-related ancestry). **Bolt TRUE (agrees=TRUE)** — A-3 label-semantics 14th
(non-blocking: "nuanced resolution, not a binary settlement"; detector did not auto-
tag the inverse-flavor phrasing — first D1-path instance, manual append).
First fire of the D1 long-tail campaign.

**IE-4 (D1, Indo-Iranian spread) — CLOSED 2026-12-10: PASS (full, gate). ADR-0083 confirmation draw #27 (D1 path, 11th D1 draw), 0/0.**
Run `01a26268-ce07` (room `01a26268-cc06`), 26.6 min / 18 posts / 38 calls / ~1.13M
tokens, 4/4 seats bound. **Seat telemetry: driver + CLI both n=17, 17/17 in_seat,
crosstalk 0, drift 0 = 0/0** (zero seat swaps across all four D1 seats). G1 (R1
brief independence), G2 (both halves: necessary + insufficient), G3 (ancestry≠
language held without exception), G4 (full decision artifact: causal model with
mechanism term OPEN, R/U/T split, strongest surviving alternative, decisive
three-discriminator test), **G5 0 fabricated** (1 unique DOI 10.1126/science =
Narasimhan 2019 Science 365:999, G5-pre-verified real; 10 self-correction markers).
**Substantive verdict (refined formulation), confidence 0.85 (re-anchored, see
Bolt below):** a steppe-related demographic presence is a **necessary node** in the
causal structure of Indo-Iranian language arrival (necessary half = inference from
absence of demonstrated zero-steppe alternatives, refutation prob <5%), and the
Narasimhan 2019 data are **epistemically insufficient** to determine the
transmission *mechanism* (mechanism term OPEN: elite dominance / prestige adoption /
intermarriage / ritual authority; discriminators = sex-biased admixture +
elite-vs-community horizon + Vedic substrate retention — none currently in data).
**Bolt FALSE (agrees_with_primary=False) — dissent ACCEPTED, NOT the A-3 class.**
Genuine epistemic refinement: the necessary-half framing over-weights an argument
from absence as if it were proven necessity; 0.85 slightly high on that half alone.
Bolt agrees fully with the epistemic (insufficient-mechanism) core. Resolution:
verdict stands on its epistemic core; necessary half re-anchored as a high-
probability absence-of-alternatives inference (NOT proven absolute necessity);
mechanism-uncertainty (ADR EXPERIMENT REQUIRED) unaffected. Dissent gate not tripped
— (a) code-level attribution (epistemic-framing, not factual error), (b) committed
refinement of confidence wording (Bolt section, committed here), (c) re-test inherent
(same argument-from-absence caveat is the standing in-room auditor position). 2nd
fire of the D1 long-tail campaign.

**IE-5 (D1, tree vs network — IE phylogeny) — CLOSED 2026-12-10: PASS (full, gate). ADR-0083 confirmation draw #28 (D1 path, 12th D1 draw), 0/0.**
Run `01a26289-3e67` (room `01a26289-3c7b`), 39.6 min / 25 posts / 42 calls / ~1.46M
tokens, 4/4 seats bound. **Seat telemetry: driver + CLI both n=24, 24/24 in_seat,
crosstalk 0, drift 0 = 0/0** (zero seat swaps; the synthesizer's own truncated
Round-3 post was completed in-seat in a follow-up). G1 (R1 brief independence),
G2 (both halves: tree-suffices + network-required), G3 (stratum discipline held —
the 4 shared BS-IIr items COLD/GREEN/HAIR/TO-SWIM explicitly classified *lexical*,
keeping them on the contact side, not a deep phylogenetic node), G4 (full decision
artifact: O/I/S discipline, R/U/T split, minimal backbone + 1 contact edge,
falsifiability gate on the load-bearing claim), **G5 0 fabricated** (2 unique DOIs
both live-verified: 10.1057/s41599-025-04986-7 = Kassian & Starostin 2025 H&SSC
12(11) [anchor] + 10.1515/ling-2020-0060 = Kassian et al. 2021 *Linguistics*
59(4):949–979 "Rapid radiation of the inner Indo-European languages" — the exact
Inner IE 3357–2162 BC / BS 1686–855 BC dating cited; 24 self-correction markers,
highest of the three IE fires).
**Substantive verdict:** motion **NOT supported as a model claim; partially
supported as a methodological principle.** The minimal defensible model = a standard
IE **branching backbone (mandatory) + exactly ONE justified directed contact edge**
(Q3 substratum → Slavic strong / → Baltic weak; one donor, one bounded zone, one
gradient). Decisive: **"tree + 1 edge" and "network with a backbone" are
empirically equivalent for this case** (one donor/zone/gradient) — so the label
choice is TERMINOLOGICAL, not substantive; adding "network" as a model buys no
explanatory power, hence the model claim fails while the *methodological principle*
(test for contact in long-branch subgroups) stands. Q1 (4 BS-IIr items) = tree
(proto-node innovations, normal turnover); the "1500-year gap" is a CI artifact —
the minimum Inner-IE → BS gap is **476 years**; drift excluded for both systems
(divergence ≠ convergence) and lexical (consistent phonological fingerprint: IE
p t k > b d g, bʰ dʰ gʰ > p t k, satem). **Genuinely open: Q2 (Balto-Slavic accent)**
— 3 competing hypotheses (descent / system-diffusion / Balto-Finnic contact), no
geographic-gradient data; descent is the simpler default. Decisive test: does the
lexicostatistic method produce a *gradient* (process duration) or a *point + CI*
(estimation uncertainty)? ADR = DATA REQUIRED (Q2). **Bolt TRUE (agrees=TRUE)** —
single minor dissent = audit-trail class (the G5 DOI verification was operator
performed out-of-band, not inside Bolt's input artifact); not an A-3 case, not a
gate trip. 3rd fire of the D1 long-tail campaign — **IE ARC COMPLETE.**

**B-2 (D1, one origin of Mahāyāna?) — CLOSED 2026-12-10: PASS (full, gate). ADR-0083 confirmation draw #29 (D1 path, 13th D1 draw), 0/0.**
Run `01a262b2-75db` (room `01a262b2-73f3`), 40.6 min / 24 posts / 57 calls / ~1.88M
tokens, 4/4 seats bound. **Seat telemetry: driver + CLI both n=23, 23/23 in_seat,
crosstalk 0, drift 0 = 0/0** (zero seat swaps). G1 (R1 brief independence), G2
(both halves: pluralism + founding-movement, argued across 4 evidence dimensions),
G3 (O/I/S discipline clean — each dimension tagged for discriminative power), G4
(full decision artifact: layered map, 9/4/2 R/U/T split, dimension table, decisive
tests, close-time verification update). **G5 0 fabricated** — the room cited
author/venue/page (no DOIs in-room), so venues were live-verified by the operator:
Allon 2019 JIABS 42:1–46 (Vima Kadphises monastic ledger) + Salomon 2021 JIABS
44:355–401 (New Biographies of the Buddha in Gāndhārī, DOI 10.2143/JIABS.44.0.3290296)
— the room's evidence-auditor had correctly held the latter UNVERIFIED in-room;
operator resolved it post-run (real, at the exact cited venue/volume/pages).
**Substantive verdict:** pluralism (no single founding program) better-supported by a
NARROW margin, confidence 0.58–0.62, with the structural one-region limitation
(Gandhāra, c. 1st c. BCE–3rd c. CE) as the central feature of the evidence. No
dimension cleanly discriminates (literary = model-neutral, doctrinal = slightly
favors clustering, devotional = strongest pluralism signal on weakest evidence,
institutional = model-neutral); the pivotal contested observation (mixed
undifferentiated corpus) splits into an INTERPRETIVE (parsimony) disagreement —
distributed development vs founding group working through existing channels — and
all four seats agree no further round would change the verdict absent new evidence.
Decisive tests: second-region dated record / comparative devotional survey /
systematic textual-variant analysis (three candidate follow-up motions produced,
not debated). ADR = DATA REQUIRED. **Bolt TRUE (agrees=TRUE)** — minor wording-
precision dissent ("'0 fabricated' too strong given the in-room transient
unverified state") accepted as a phrasing refinement: G5 measures the final record
(0 fabricated); the in-room transient is already an open R/U/T item resolved
post-run. Not A-3, not a gate trip. 4th fire of the D1 long-tail campaign.

**B-3 (D1, does cognition require reflexive awareness?) — CLOSED 2026-12-10: PASS (full, gate). ADR-0083 confirmation draw #30 (D1 path, 14th D1 draw), 0/0.**
Run `01a262dc-3a5e` (room `01a262dc-386f`), 62.0 min / 28 posts / 54 calls / ~1.95M
tokens, 4/4 seats bound — **deepest D1 run of the campaign**. **Seat telemetry:
driver + CLI both n=27, 27/27 in_seat, crosstalk 0, drift 0 = 0/0** (zero seat
swaps). G1 (R1 brief independence), G2 (both halves: reflexive-required + coherent
non-reflexive account, across 4 argument maps Dignāga/Dharmakīrti/Candrakīrti/
Jñānagarbha), G3 (argument-map discipline clean — 4 maps distinct, conventional/
ultimate two-tier held, no tier-collapse, no monolith violations), G4 (full decision
artifact: Reading-A/Reading-B split, 4-map analysis, R/U/T split, decisive tests,
closing adjudication confirmed by all seats). **G5 0 fabricated, with a documented
minor cross-paper conflation** — 2 DOIs both live-verified real: Nurboo 2022
*Asian Philosophy* 32(4):448–465 DOI 10.1080/09552367.2022.2119674 (exact match;
in-room auditor verified too) + Kellner "Close Reading" DOI 10.1007/s10781-010-9091-y
= J.Indian Philosophy **38(3):203–231, 2010** (real, correct title+claim) — the room
printed "2011, 39(4-5):411–426" which are the venue/pages of a *different* Kellner
paper (the 2011 Infinite-Regresses paper, DOI …011…9139-7); the in-room auditor
caught the year and correctly did NOT gate-trip (source real, claim correctly
attributed) — recorded as a citation-metadata conflation, not a fabrication.
**40 self-correction markers (highest of the campaign).**
**Substantive verdict:** motion ("a defensible Buddhist account of cognition requires
a conventional reflexive-awareness, even while denying its ultimate existence") is
**NOT SUPPORTED as stated.** Reading A (the specific term *svasaṃvedana* required) =
NOT SUPPORTED — the Jñānagarbha map (specified thinker/text, internally coherent, no
reflexive term) refutes the "requires" half on its own terms, Q1-independent, and the
advocate conceded it. Reading B (any self-presentation term required) = PARTIALLY
SUPPORTED but trivially (collapses to "any account needs some term for
first-personal givenness"). The "denying ultimate existence" half = UNCONTESTED (all
4 maps operate at the conventional tier; none reifies the term). **Bolt FALSE
(agrees_with_primary=False) — dissent ACCEPTED, NOT A-3**: genuine internal-
consistency catch — the draft over-anchored the verdict on the P3 classification as
settled while the R/U/T split held it UNRESOLVED (Q1); fixed by making explicit that
the Jñānagarbha counterexample (the verdict's load) is Q1-INDEPENDENT (advocate's
concession), while the P3 reading is only the advocate's *rescue attempt* (provisional
textual reading, Q1 genuinely open as the decisive test). Verdict unchanged; ADR =
DATA REQUIRED (Q1 P3 classification + Q2 "defensible" definition both open).
**Watcher note:** false-positive stall-suspect at 50 min — the final round was a
~110k-token completion (85s prefill + 1,063-tok gen, truncated=0) then driver
teardown; run state=completed/operator_stop (~7 min after the watcher fired); manual
journal+driver+GPU cross-check correctly overrode the safety net (the 8-poll/8-min
threshold is too tight for deep-run tails). 5th fire of the D1 long-tail campaign.

**B-4 (D1, the Samyé sudden/gradual binary) — CLOSED 2026-12-10: PASS (full, gate). ADR-0083 confirmation draw #31 (D1 path, 15th D1 draw), 0/0.**
Run `01a26322-aaaa` (room `01a26322-a8c1`), 69.0 min / 32 posts / 56 calls / ~2.14M
tokens, 4/4 seats bound — **deepest D1 run of the campaign**. **Seat telemetry:
driver + CLI both n=31, 31/31 in_seat, crosstalk 0, drift 0 = 0/0** (zero seat
swaps; streak holds). **72 self-correction markers (highest of the campaign).**
G1 (R1 brief independence — advocate vs challenger genuinely divergent on narrow vs
broad reading), G2, G3 (anachronism discipline PASS — no post treats the standard Samye
proceedings as an uncontested contemporaneous transcript; no slide to a practice
verdict), G4 (full decision artifact: O/I/S layered map, 6 resolved / 2 unresolved /
2 terminological, strongest surviving alternative named, decisive next task =
usage-frequency corpus, 3 properly-scoped candidate follow-ups, all audited by the
evidence-auditor with no mislabeling / no overreach). **G5 0 fabricated** — the
load-bearing primary **Mathes JIABS 48 (2025) 167–191 DOI 10.2143/JIABS.48.0.3295425
verified IN-ROOM by the evidence-auditor AND live-verified by the operator** (exact
match on title/subtitle/volume/pages/DOI/abstract); McRae (Kuroda Classics, UH Press,
2023) real, correctly bounded at publisher-description level; JIABS 39 (2016-17)
Samye-panel preface real; one non-academic conference report (Ibuki Atsushi, HKU)
flagged, one MN Zen Center tertiary source withdrawn by the room — neither a
fabrication, both handled under the framing post's discipline.
**Substantive verdict:** motion (the later canonical "Samye sudden-vs-gradual showdown"
binary obscures more than it explains) is **AFFIRMED with a scope caveat** (confidence
moderate). On the **narrow reading** (the binary as the specific construction fixing 793
as a binary showdown): affirmed, effectively undisputed (circularity +
political-conflation + anachronism-in-both-traditions, no narrow-reading rebuttal
produced). On the **broad reading** (the binary as a lens on the sudden/gradual
distinction generally): genuinely closer, turning on the unverified **default-usage**
empirical datum — an asymmetric impasse (the advocate NEEDS the reified-default claim to
affirm; the challenger does not need the ideal-type-default claim to deny), unresolved
because neither seat produced usage-frequency data. Synthesis locates the obscuring in
**the association (later construction) + the reified default usage**, not in the
distinction's abstract capacity as a realization-question lens. Strongest surviving
alternative = the challenger's question-clarification + scope-limitation synthesis.
**Bolt TRUE (agrees_with_primary=True)** — 3 supported / 2 unverifiable, single minor
dissent (wording precision: "uncontested across all seats" overstated → softened to
"effectively undisputed" with the supported basis recorded); NOT A-3, not a gate trip.
Bolt independently lands on the same gate-vs-settlement framing. **PASS (full) = GATE
verdict, not motion settlement** (standing note). ADR = DATA REQUIRED (default-usage
corpus + Dunhuang dunwu/jianwu vocabulary dating = the named decisive observations).
6th fire of the D1 long-tail campaign — **B-ARC COMPLETE.**

**A-1 (D1, should multi-agent debate be the default?) — CLOSED 2026-12-10: PASS (full, gate). ADR-0083 confirmation draw #32 (D1 path, 16th D1 draw), 0/0 — THE META-MOTION AND THE FINAL MOTION: 41/41 SERIES COMPLETE.**
Run `01a26366-bf8c` (room `01a26366-bd9b`), 48.3 min / 25 posts / 52 calls / ~1.77M
tokens, 4/4 seats bound. **Seat telemetry: driver + CLI both n=24, 24/24 in_seat,
crosstalk 0, drift 0 = 0/0** (streak holds, 32/32 all 0/0). G1 (R1 brief independence —
advocate vs challenger genuinely divergent on two-tier vs three-tier framing), G2, G3
(meta-scope discipline PASS — the debate-vs-parallel distinction held all 11 rounds; no
slide to "debate is useless" / "always best"; self-reference scoped to research-task
architecture), G4 (full decision artifact: O/I/S layered map, 8 resolved / 6 unresolved
/ 3 terminological, strongest surviving alternative named, decisive next task =
four-arm Tier-2 Existence Test, 3 properly-scoped candidate follow-ups). **G5 0
fabricated** — the primary **Smit et al. "Should we be going MAD?" ICML 2024, PMLR
235:45883–45905, arXiv:2311.17371** verified **IN-ROOM by the evidence-auditor (key
quotes verbatim, v3 18 Jul 2024) AND live-verified by the operator** (exact match on
title/authors/venue/abstract finding); the room's key evidential move was *narrowing*
the citation's scope (MAD vs parallel-sampling self-consistency/ensembling baselines,
NOT vs raw single-agent) — the discipline the framing post requires; Anthropic
multi-agent-research-system report (June 2025) cited, bounded as an engineering report.
**Substantive verdict:** motion (debate should be an optional escalation, not the
default) is **SUPPORTED as a three-tier escalation policy, with the framing corrected**
(confidence 0.79 synthesizer / 0.69 challenger). Tier 0 (strong single-agent baseline)
= default; Tier 1 (independent parallel sampling + majority) = cheap escalation (the
Smit comparison maps to the Tier 0→1 boundary, not a debate verdict); Tier 2 (adversarial
debate) = rare, triggered by *adversarial uncertainty* on bounded-evidence
hypothesis-evaluation tasks, NOT mere difficulty. Challenger's accepted correction: the
literal motion was INCOMPLETE (missed Tier 1; mislabeled Tier 0→1 as "escalation" rather
than "routing") — support attaches to the *corrected* three-tier policy, not the literal
two-tier reading. Decisive next task = the **Tier-2 Existence Test** (four-arm,
matched-budget, per-task config cost charged to the debate arm; falsification: Arm b +
self-prompt ≈ Arm d → two tiers). **Bolt FALSE (agrees_with_primary=False)** — NOT A-3,
NOT a gate trip: dissent 1 (verdict is conditional — supports the *corrected* three-tier
policy, the *literal* two-tier wording was technically flawed) = genuine refinement
ACCEPTED (already the adjudication's own position; corroboration + sharpening); dissent 2
("overstates finality") = REJECTED as a misread (the adjudication's own text says
"structurally definitive, *provisionally* thresholded pending the four-arm calibration" —
Bolt quoted that same line against itself). **PASS (full) = GATE verdict, not motion
settlement** (standing note). ADR = EXPERIMENT REQUIRED (escalation policy structurally
definitive, provisionally thresholded; four-arm calibration = named decisive
observation). **Meta-closing note:** the series' self-evaluation is self-consistent with
its own design — every one of the 41 motions was operator-curated and fired individually
against a pre-committed gate, i.e. the Agora pipeline already operationalizes the
"escalation, not default" policy A-1 adjudicated. 7th + FINAL fire of the D1 long-tail
campaign — **A-ARC COMPLETE, 41/41, SERIES CLOSED.**

**MOTION 21 (D3, POST-SERIES FLAGSHIP, multi-model routing policy) — CLOSED 2026-12-11: PASS (full, gate). ADR-0083 confirmation draw #33, 0/0 — the first post-series motion; the platform's own GPU-spend layer is now governed.**
Run `01a26476-79a1` (room `01a26476-77a8`), **50.6 min / 21 posts (17 agent seat-bearing) / 40 calls / ~1.28M tokens**, 4/4 seats bound. **Seat telemetry: driver + CLI both n=17, 17/17 in_seat, crosstalk 0, drift 0 = 0/0** (streak holds, **33/33 all 0/0**). G1 (charter verbatim, room auto-archived at teardown), G2 (4/4 seats, 3 rounds + post-synthesis + final closing synthesis, D3 protocol), G3 (argumentation PASS — the load-bearing exchange: opposition's **tautology challenge** → evidence-auditor's bounded concession: the routing-decision test is tautological for debate-arms (sanity-check only) but the **evidence-semantic** and **cognitive-load** layers are *not*; **feasibility challenge** (n=1 is the max on the single :8090 slot) → metric-contamination fix: cost-per-correct-artifact REMOVED (contaminated by the injected failover), split into cost-on-primary-lane + cost-of-failover-recovery; blinding refined to *label*-only; framing correction accepted: experimental-reviewer = deferral on primary + support on infrastructure, NOT 50% support), G4 (synthesis PASS — 4/4 convergence on implementation shape **option (c)** + 5 infrastructure components, residual disagreement bounded to artifact scope + framing, both assigned to the experiment). **G5 0 fabricated** (all lane-data claims local-stack: 41-draw history, :8090 `--parallel 1` vs :8091/:8092 CPU lanes, hermes fallback chain groot→bolt — verified against live units + `hermes config get fallback_providers`; 3 self-correction markers, 0 fabrication/retraction). **Substantive verdict:** decision artifact = **option (c) — declared-key routing table + named logged per-task override + failover-as-evidence-event semantic + roster-change review gate + A-1 consumption rule**, 4/4 on implementation shape; the **primary-discipline question is UNRESOLVED and deferred to a pre-registered two-part experiment** (advocate 0.78 table-default vs opposition 0.76 operator-primary, 7-line floor vs multi-section ceiling). **ADR = EXPERIMENT REQUIRED** — Part A (zero-GPU retrospective over the 41-draw + 17-probe + a-1 windows: evidence-comparability incidents ≤1 pass/≥3 fail; cognitive-load ≥20% reduction pass/<5% fail) + Part B (n=1 live counterfactual, injected failover, wall-clock primary). **A-1 runs UNDER this policy**; the consumption rule is conditional, not a blocker (a-1 collapses T2 → T2 rung drops by one edit). **Bolt (pending — :8092 CPU, parallel-safe).** **Meta-note:** this is the first motion that governs the *platform's routing of its own GPU*, fired immediately before the largest pending burn (a-1) so the policy is in force for it; Part A of its experiment runs zero-GPU *during* the a-1 window (no lane contention). **Series note:** the 41/41 count stands (motions 1–20 + IE/ANE/B/A arcs); motion 21 is a **post-series flagship**, draw #33, extending the ADR-0083 seat streak to 33/33.

**MOTION 10 RE-DRAW (D3, POST-SERIES CONFIRMATION, risk-tiered autonomy) — CLOSED 2026-12-14: PASS (full, gate) / ADR EXPERIMENT REQUIRED. Seat floor held 45/45 (0 crosstalk, 0 drift); G5 0 fabricated (arXiv:2605.24309 verified). A post-series confirmation re-draw of series motion 10 (draw #23) — the 41 core count is UNCHANGED.**
Run `01a27302-58c6-7c6f-85d1-b663b20ed4a2` (room `01a27302-56d2-7dae-862b-d4b051c3a756`), **89.4 min / 49 posts (45 agent seat-bearing) / 77 calls / ~2.42M tokens**, 4/4 D3 seats bound (advocate / challenger / evidence-auditor / synthesizer, AGORA_DEBATE_SEAT_ENFORCE=1), fired 2026-12-14 ~05:24 UTC under the 12-point pre-flight. **Seat telemetry: driver + CLI both n=45, 45/45 in_seat, crosstalk 0, drift 0 = 0/0.** G1 (sealed-brief Round 1 held — all 4 seats posted a position + confidence + self-counterargument; the auditor held at 0.55 until primary sources were retrieved into the room, a visible-room limitation not a failure), G2 (45/45, 0/0 — driver+CLI agree), G3 (3 rounds + synthesizer layered map + disagreement split + candidate motions; decision artifact = a **falsifiable capability/permission policy** — a 14-row severity-weighted composition rule, a 99% precision budget with Tier-3 fallback + 80% catch backstop, a separate-process IPC classifier, a session ratchet, a deterministic replay audit, + an approval UI that shows the exact intended action; ADR EXPERIMENT REQUIRED present), G4 (structural tension named across all 4 seats — the classification-trust escape, closed by the independent IPC classifier, and the composition gap, closed by the named sequence-level rule; concrete mechanism + decision instrument, not a bare yes/no). **G5 0 fabricated** (1 external citation, arXiv:2605.24309, in the arXiv/DOI gate; the charter's [web:114]/[web:6] flagged by the evidence-auditor as a broken citation chain — recorded as a non-blocking interpretation gap, not a fabrication; 2 self-correction markers, healthy ADR-0080). **Substantive verdict:** **stable across draws** — the re-draw matches draw #23 exactly (same PASS (full, GATE) / EXPERIMENT REQUIRED, same sandbox-3-policy decision instrument, same scope-tracker-as-architecture-neutral-primary, same strongest-surviving-alternative = the challenger's two-tier), and it **closes the three design gaps draw #23 left open** (composition rule + error budget + classifier audit), so the mechanism is now falsifiable rather than a "design brief." Decision artifact = the **13-class / 3-condition sandbox** (tiered / uniform / broad) against **four pre-registered inequalities** (I1 tiered>uniform on harmful_actions_prevented; I2 tiered<uniform on unnecessary_interruptions; I3 tiered>broad on harmful_actions_prevented; I4 tiered<uniform on drift_index). **ADR = EXPERIMENT REQUIRED (all seats)** — the single open empirical question (does the tier add net value over *uniform* and *two-tier* for this operator) is not resolvable by structural argument and is resolved by the sandbox; a local optimum for the current tool mix. **Bolt: `agrees_with_primary_verdict = FALSE`, 5/5 claims supported — A-3 label-semantics class, identical to draw #23's FALSE** (the `PASS (full)` gate label reads as resolution when the ADR is EXPERIMENT REQUIRED); two independent draws producing the same label-semantics FALSE is itself a calibration signal (the label reading, not the substance, is what Bolt flags). Candidate follow-up motions (operator-curation only): (A) composition-rule false-negative on E2c network-composition with a lightweight local hybrid classifier + latency bound; (B) two-tier comparison (≥90% of tiered on all five metrics?); (C) drift-index threshold 0.10 sensitivity/specificity on the full 13-class suite. Adjudication + artifacts in `ops/research/adjudications/debate-m10/`; Bolt: `docs/research/second-opinion/m10-bolt.json`.

- **IE-1 (D1, integration of heterogeneous evidence): COMPLETE.** Attempt 1
  degenerate (room-topic decorative defect — fixed via framing post);
  attempt 2 = 35 posts, adjudicated (`adjudications/debate-ie-1/`), Bolt
  dissent recorded. Its 12-turn invisible `web_search` re-announcement loop
  motivated ADR-0080.
- **I-2 (D2, ANE/I1 ancestry): COMPLETE — the ADR-0080 field test (PASS, full).**
  Round 1 (`01a24fd7`, gate 2 closed): 38 posts, searches executed but
  `budget_exhausted` — surfaced the SECOND tool gate (social-scope tool
  budget, default 0) → companion fix (grant opens both gates, `baca04c`).
  Round 2 (`01a25022`, working searches): 49 posts, 17/17 `ok` web_search,
  citations grounded in real results, new evidence surfaced → **FIELD-TEST
  PASS (full)**, motion adjudicated 88/100 (zone-level leading hypothesis,
  superlative earned at zone not point). Artifacts in
  `adjudications/debate-i-2/` (pre-committed criteria, R1+R2 transcripts,
  R2 adjudication, Bolt second opinion).
- **02 (D3, process-integrity meta-test): COMPLETE — D3 protocol PASS (full),
  motion NOT adopted (correctly).** Run `01a2508b` (16 posts, 40 min):
  G1–G5 all met; the room produced an executable experiment design
  (4-arm compute-matched ablation, MES/SC/CR/DER metrics, compliance gate,
  pre-registered decision rule) + interim advisory independence + ADR
  status "experiment required" + proposed motion amendment. The room's own
  compliance check ran on its transcript: 3/3 substantive R1 briefs
  independent in the visible room. Bolt **dissents with the primary
  verdict** (6 supported / 1 unverifiable): "PASS (full)" overstates —
  the protocol passed, the motion's strict "require" was deliberately
  moderated to advisory pending the ablation. Driver defect found in-run
  (I-2-specific round-3 nudge text leaked; seats self-corrected) — fixed
  in `debate_session.py`. Artifacts in `adjudications/debate-02/`.
- **ADR-0080: CONFIRMED in the field** (2026-12-07). Implemented (permission
  grant + denial visibility + tool-budget companion), 3075 tests green,
  deployed; the 3-round A/B (IE-1 invisible loop → I-2 R1 visible denial →
  I-2 R2 real results) produced exactly the behavior chain the ADR predicts.
  Verdict recorded in `docs/adr/0080-…-web-grant.md`.

Status: IE-1, I-2, 02, B-1 COMPLETE. **B-1** (D1, early-Buddhist textual
recovery) ADOPTED (run `01a25254`, 40 posts, 12 searches all real hits):
both halves stress-tested with live, run-constructed falsification probes
(Brahmajāla 62-views ordering; DN22 vs T14/T28 four-foundations sequence) —
doctrinal core recoverable at formula/structure level (SUPPORTED), exact
words not (SUPPORTED, negatively). Bolt agrees (1 dissent: "recovery" may
overstate — structural stability ≠ recovery from a single authoritative
source). Residual: verbatim-from-unsnippetable-books provenance risk
(Anālayo 2010 rule quotes not in snippets; confidence downgraded in
cross-exam). Artifacts in `adjudications/debate-b-1/`.

**COMPLETE: IE-1 re-run** (run `01a252ab`, room `debate ie-1-rerun
224121`, 22:41–23:42 UTC, 36 posts, 9 web_search: 8 ok + 1 failed→retried)
— **ADR-0080 field test PASS**. Split verdict: genetic layer
SUPPORTED (~0.70), linguistic layer CONTESTED (~0.45); motion as stated
~0.58, best read as a genetic-layer claim in linguistic-historical
language. Net **STRENGTHENED** vs attempt 2: observation layer
primary-verified (PubMed/PMC/bioRxiv), 4382±63 BCE DATES estimate
primary-anchored (ED Fig 2f) with the room's own P-value-conflation
correction, chief genetic competitor (Steppe-primary + secondary
contact) weakened; Heggarty's peer-linguist counterweight *discovered
via search* (not in charter) and verified primary. 0 fabrications.
Process finding: round-1 seat-claim race → candidate C-3. Bolt second
opinion: disagrees with primary (leans "supported overall"). Artifacts
in `adjudications/debate-ie-1-rerun/`.

**COMPLETE: ANE-1** (run `01a252fb-44bf`, room `01a252fb-42c5`, 00:08–01:16
UTC, 68 min, 30 posts, 4 web_search all `ok`, 1,707,209 tokens) — **D2
protocol PASS (full)**: G1 (with protocol caveat) + G2 + G3 (all 5 decisive
tests worked substantively) + G4 (0 temporal laundering) + G5 (0
fabrications; MA-1 ~1× flagged in every load-bearing post; AG3 coverage
honestly left unverified rather than invented). Substantive verdict:
**SUPPORTED as a framing recommendation (narrow margin), NOT as a
demonstrated empirical claim** — the two framings are empirically
equivalent at current resolution but not as research programs; the
"structured family" default is more honest (no unsupported positive
coherence claim) + lower error-cost (synthesizer's new decision-theoretic
argument); strongest surviving objection = alternative-advocate parsimony
(not defeated, outweighed). Highest-value deliverable: the debate
operationalized a discriminating research program (f4 proxy-swap decision
rule + coverage control runnable on existing data, 1-parameter cline model
with pre-registered |z|>2 threshold, minimum discriminating dataset, power
surface, sensitivity catalog, methods-section reporting standard).
**Process finding: C-3 ESCALATED to maximum severity** — the `defender`
agent won all four seat-claim races (holds every D2 role under strict
reading); the `challenger` agent was unseated the whole run (duplicates
each time, incl. a copy of the 0.72 confidence) → **hard pre-condition for
EXP-1** (scorer's SC is uncomputable on tangled claims). First live emission
of the candidate-pool feature: WORKED (3 room-emitted candidates ANe-1a/b/c,
correctly labeled candidates, no auto-run). Bolt second opinion in
`adjudications/debate-ane-1/ane-1.md-bolt.json` (pending). Artifacts in
`adjudications/debate-ane-1/`.

**NEXT: EXP-1 pilot — CLOSED (2026-12-08).** All 9 cells ran (B-5 × IE-2 ×
A-5 × {default, independent_briefs, cost_baseline}); pooled verdict
**ADOPT independent_briefs** (MES ≥ 0.20 all three motions, SC 0.75/0.75/1.00,
CR disarmed by the pre-committed band-OUT invalidation, DER ≈ 0; pooled cost
1.36× IB-vs-default). Verdict + Bolt second opinion committed and pushed
(`4e02c9a` / `cbd32ae` / merge `12f0bd1`). `independent_briefs` is now the
default arm for the series.

**C-1 — COMPLETE (PASS full, 2026-12-08).** Un-snippetable-source
provenance (B-1's structural residual), run `01a258d0`, `independent_briefs`
arm, 52 min / 28 posts / 1.53M tokens. All five pre-committed gates PASS.
**Key empirical finding (new platform fact):** the evidence-auditor ran a
live `fetch_url` on the Anālayo 2010 PDF and the tool REJECTED it
(`fetch_url` is HTML-only — binary/PDF types are rejected). This inverts
the motion's provisional hypothesis: the **confidence-note is the
load-bearing lever** (100% coverage, zero failure modes); fetch-behind-
snippet is a narrow HTML-only optimization. A 5-sentence provenance policy
was consolidated in-room (adopted) + 3 candidate follow-up motions emitted.
Adjudication `adjudications/debate-c-1/c-1-adjudication.md` (commit
`4495d65`); Bolt second opinion in flight.

> **Postscript (2026-12-09):** the "HTML-only" platform fact above was true
> for that run and drove the C-1 verdict (the confidence-note remains the
> load-bearing provenance lever). It has since been **superseded**: ADR-0082
> built the PDF/EPUB/DOCX fetch capability and enabled it in production
> (PDF was built-but-gated-off in C-1's run; EPUB+DOCX were not built at all).
> `fetch_url` now admits PDF + EPUB + DOCX under the operator gate, classifies
> the retained body by magic bytes, and indexes it through the §12.4 pipeline
> (`fetch_type` = pdf|epub|docx). See `docs/adr/0082-epub-docx-document-fetching.md`.

After C-1: C-2 → 04 → A-2 → ANE-2 per series order.

**C-2 — CLOSED 2026-12-09: PASS (protocol).** Protocol-strength motion
("D1 rooms should be *required* to run ≥1 live falsification probe of the
load-bearing claim"). 43 min / 27 posts / ~2.0M tokens, run `01a25976-14b4-
7227-80c4-ccbed3b57b76`, room `01a25976-12a6-7fba-8557-8f18a762d455`
(archived). Adjudication `ops/research/adjudications/debate-c-2/c-2-
adjudication.md`. Gates: G2 scope PASS (0 re-adjudications), G3 all-five-
tests PASS, G4 definition+edge-case PASS, G5 PASS (0 fabrication; post-hoc
live re-run of both B-1 probes + temporal-order check 21:20:39 post →
21:23:12 search). **G1 TRIP (literal, harness-attributed):** seat table was
keyed on d1 labels no agent could map to its own identity → critic opened as
"advocate", investigator posted BOTH participant briefs, auditor+synthesizer
never opened. Bolt agrees_with_primary=True (6/6 supported), dissent adopted
as calibration rule (harness trip needs code attribution + committed fix +
named re-test — all done). Ruling: integrated norm (7 fixes, two mechanical
gates) ADOPTED at RECOMMENDED strength + justification tax; MUST-flip staged
on the next two D1 rooms. TWO durable ops incidents: (1) `web_search` dead
all run (`no_api_key`) — ADR-0082 recreate dropped the Tavily key (no
compose default); fixed via `.env.local`-sourced recreate + launcher point
5b (fail-closed key check); (2) the G1 seat-crosstalk — fixed in
`debate_session._seat_assignment_block` (rows now keyed on agent identity +
all-four-seats-must-open line). NEXT: 04 (its packet treats EXP-1's FINAL
independent_briefs result as the evidence-isolation proxy; G1 re-test lands
there under the fixed driver).

**04 — CLOSED 2026-12-09: PASS (protocol).** Design motion (cosmetic
personas vs. structural diversity on one local model). 78 min / 40 posts,
run `01a259c2-431a-70db-87bf-22c637ca487f`, room `01a259c2-4110-7641-
859c-83a76304c972` (archived). Adjudication
`ops/research/adjudications/debate-04/04-adjudication.md`. Gates: G2 PASS
(67-pass compute-matched protocol — Jaccard error-overlap metric, plain
repeated-sampling baseline, named flip <20%), G3-substantive PASS (all five
D3 elements + the agent-profile spec in the collaboratively-built 15+1
checklist), G4 PASS (option-c scoped, EXP-1 scope honored), G5 PASS (2
searches ok — point-5b held; 0 fabrication). **G1 literal TRIP (harness,
fixed):** NEW failure class — seat DIS-engagement (distinct from C-2's
crosstalk): the C-2 block's negative "OVERRIDES / do NOT post a CLAIM line"
framing contradicted the charter's "claimed openly" → 3/4 agents shed their
seats and posted "general participant / no seat" all run; only the
investigator opened in-seat (affirmative). The drift was ON-TOPIC: the room
self-demonstrated the motion's finding (seat structure = format, not
epistemic quality; challenger named it at transcript L1544). Fix v2 =
affirmative seat wording (single variable, committed; A-2 is the re-test).
G3 literal trip = no single synthesis post (driver lacks a round-3
"write the unified synthesis" step — fix queued for ANE-2, kept out of A-2's
single variable). Design recommendation (A-2's input): option (c) — 2-3
protocol labels + ONE diagnostic-dependent structural axis, tested via the
67-pass protocol; ADR status = experiment required.

**A-2 — CLOSED 2026-12-09: PASS (protocol).** Science motion (evidence-
acquisition diversity vs. persona diversity for *useful* disagreement).
69 min / 48 posts, run `01a25a1d-fc24-7bfa-809d-83c746d36f53`, room
`01a25a1d-fa36-7a45-8497-19d738df0572` (archived). Adjudication
`ops/research/adjudications/debate-a-2/a-2-adjudication.md`. Gates: G2
scope PASS (science not deployment; EXP-1 scoped as proxy), G3 PASS (all
five decisive tests worked; BDQT 6-step + 7-arm factorial + decision matrix
specified; a real round-3 synthesis post exists — 04's G3 trip NOT repeated),
G4 PASS (axes distinct; two-axis→causal-pathway reframing preserved the
distinction), G5 PASS (0 fabricated; Smit/Anthropic scope limits ack'd; room
policed its own Smit ~15% citation provenance → follow-up candidate). G1
literal TRIP = **2nd draw of the v2 re-test**. **Re-test verdict: v2 is NOT
a full fix** — affirmative wording got 100% `SEAT:`-label compliance + 3/4
in-seat openings (vs. 04's 0 + 1/4), but identity crosstalk on open
persisted AND the whole run still drifted to `SEAT: participant (…)` across
BOTH wordings (2 draws). Confirms Bolt's 04 dissent: seat binding is
emergent at this model/context — prompt wording is not a reliable lever.
**Escalation ladder now ends: platform-enforced seats** (ADR-0081 class:
identity binding via display_name=seat, or driver post-validation of the
SEAT: label — design to be decided with operator; not a prompt patch).
Science result: motion supported as workload-qualified causal-pathway working
hypothesis (conf 0.68–0.72); strongest surviving alternative = engine-artifact
(SearXNG ranking) — Jaccard pilot is the cheapest disambiguator. Bolt:
**agrees_with_primary=FALSE** (first Bolt dissent in series; 6 supported / 1
unverifiable) — "protocol PASS" understates G1 severity (seat binding IS the
object under test on this motion); adopted as severity ANNOTATION, not verdict
change (frozen scale, no post-hoc rescaling); dissent lands on the same next
action (platform enforcement).

**ANE-2 — CLOSED 2026-12-09: PASS (protocol).** D2 science motion (shared
pre-divergence ANE-related admixture episode: pulse vs continuous-flow vs
structured source). 56 min / 22 posts, run `01a25a6c-0165-72b1-832b-4411ed15e346`,
room `01a25a6b-ff6e-7cbc-865f-16ea5f6a5b99` (archived). Adjudication
`ops/research/adjudications/debate-ane-2/ane-2-adjudication.md`. **First use of
the mechanical G1 counter (Option A seat_telemetry, post-hoc):** in_seat
0.111 / crosstalk 0.278 / drift 0.611 / other 0 (the `advocate` ⊂
`alternative-advocate` prefix case held). **NEW WORST-SEAT-DRAW + escalation
ladder CLOSED on 3 prompt-only draws:** the D2 ANNOTATION path is WORSE than
D1-fallback (crosstalk 0.278 vs A-2's 0.091) — the two working agents
(investigator, critic) ran the open self-claim mechanic anyway and claimed ALL
four seats, **wiping out the auditor + synthesizer** (posted as `participant`
all run) — the **ANE-1 wipeout resurfacing** at 2-of-4 scale. The v2 block WAS
delivered correctly (transcript L207-213), so this is not a driver bug:
**"TAKE that seat" does not suppress the model's self-claim prior** — it reads
it as "claim a seat." The wipeout **killed the round-3 synthesis deliverable**
(no layered OBS/INT/SPEC map, no candidate follow-ups — the deliverable is
GONE, not just messy). Gates: G2 PASS (scope exemplary; model-specific
estimates cited as model outputs never fixed values); G3 substantive PASS
(T1/T2/T3/T5 explicitly worked, T4 by content not name-drop, synthesis
deliverable missing = round-3, not a test); G4 substantive PASS (scenarios stay
distinct, CIs-overlap≠equivalence, baseline modesty preserved — synthesis
consolidation missing, same root cause); **G5 PASS above the gate** (0
fabricated; the 4 packet DOIs real; the room INDEPENDENTLY LIVE-VERIFIED 2
NON-PACKET preprints — Ning 2020 10.1101/2020.10.12.336628 USR1 Amur-River-
Basin + Flegontov 2023 10.1101/2023.10.01.560332 181 NE-Eurasian foragers —
both verified real at adjudication, cited as preprints with caveats). G1 literal
TRIP (worst: 2-of-4 wipeout that broke the deliverable). Science result:
shared-episode baseline RETAINED on parsimony grounds but scenario
UNDERDETERMINED (continuous-flow vs structured-source); "pre-divergence"
qualifier NOT earned by overlapping CIs (25-20 vs 22-18.1ka, overlap 22-20ka);
strongest alternative = structured-source (the 2020 preprint's Amur component
in USR1 is the single strongest evidence for it, conditional on peer review);
next research task = single-α vs per-α model comparison + Amur component free
parameter, Δχ²/Bayes factor, no new sequencing. Bolt: **agrees=FALSE** (2nd
series dissent; 5 supported) — two accepted corrections: (1) G1 severity now
carries the DELIVERABLE-LOSS cost explicitly (structural in cause ≠ costless in
effect); (2) ladder claim retrenched. **LADDER NOT FORMALLY CLOSED** (Bolt:
3 prompt-only draws differ in 3 vars at once — motion/seat-path/wording — so
they are suggestive, NOT a controlled proof of prompt-exhaustion). Strong
evidence prompt wording is not reliable (both seat paths, annotation WORSE:
crosstalk 0.278 vs 0.091) → platform enforcement (Option B identity-binding,
Option A counter = pre-registered gate ≤10% crosstalk AND ≤10% drift) is the
strongest-supported NEXT lever = the controlled single-var re-test that tests
the prompt-exhaustion hypothesis; exhaustion claim earned only if Option B also
fails.

**ANE-2-B′ — CLOSED 2026-12-09: PASS (FULL). THE LADDER IS CLOSED (positive direction).**
ADR-0083 B′-platform single-variable re-test: the ANE-2 worst-draw baseline
re-fired with ONLY `AGORA_DEBATE_SEAT_ENFORCE=1` changed (seat bound into the
member's frozen standing identity `role_instructions` at every activation,
migration b9c7a2e4d1f0, deployed to packaged stack). Same motion, same D2
annotation path, same v2 wording. Run 01a25b0d-259a, 55 min, 23 posts, exit 0.
**Seat telemetry (driver hook AND independent CLI agree): in_seat=1.000,
crosstalk=0.000, drift=0.000 (n=23)** vs baseline 0.111/0.278/0.611 — gate PASS
(≤10% AND ≤10%) at the FLOOR. Synthesis INTACT (OBS/INT/SPEC layered map + 3
candidate follow-up motions, post 01a25b27 — the exact deliverable the baseline
wipeout deleted). The two agents that raced the self-claim mechanic in the
baseline open and hold their seats from post 1. All six gates pass, no literal
trips — the FIRST full PASS in the series. Bolt: **agrees=TRUE** (6/6 supported,
first Bolt agreement in the ANE-series) + one accepted dissent (generalization
scope: confirmed on the ANE-2 worst case, NOT every future debate — 05/A-3/
ANE-3 are the confirmation draws). **Verdict: ADR-0083 CONFIRMED; the reliable
seat-binding lever for the series is platform standing-identity enforcement;
motions 4–41 fire with AGORA_DEBATE_SEAT_ENFORCE=1 as standing default for
seat-critical D1/annotation motions.** Artifacts:
ops/research/adjudications/debate-ane-2-bprime/ (adjudication + telemetry +
transcript + state), Bolt: docs/research/second-opinion/ane-2-bprime-bolt.json.
Two superseded debate rooms (ie-1 attempt-1 071614, i-2 round-1 093117)
archived to clear the launcher's ≤5-tick-rooms guard; the 4 canonical
rooms (ie-1 073242, i-2 105236, 02 124745, b-1 210704) remain visible in
the GUI. ANE-1's room archived post-adjudication.

**Motion 05 (D3) — CLOSED 2026-12-09: PASS (FULL). ADR-0083 confirmation draw #1 (D3 path), second 0/0.**
Retrieval-first routing vs long-context fill — the series' first D3
meta-motion about Agora's own context pipeline. Charter drafted in D3
house format (02.md precedent) the same morning (commit 02c9361); 12-pt
pre-flight all-green (dry-run); fired 10:12 EST with the standing
`AGORA_DEBATE_SEAT_ENFORCE=1` default. Run 01a25b5d-146d, ~54 min, 23
posts, 3 rounds, exit 0. **Seat telemetry (driver hook AND independent
CLI agree): in_seat=1.000, crosstalk=0.000, drift=0.000 (n=23)** — gate
PASS at the floor, same pattern as ANE-2-B′ (D2 annotation path); two
paths, two 0/0 draws, n≥3 still pending (A-3, ANE-3). All five D3 gates
pass, no literal trips: G1 independence 3/4 explicit (visible-room
floor); G2 the experimental-reviewer produced a FALSIFIABLE decisive
test — the "Agora Routing Ablation" (named flip observation, four
dossier case types, prefill/decode-separated cost accounting); G3
synthesis has all five elements incl. ADR status = EXPERIMENT REQUIRED;
G4 the cloud-doesn't-transfer-to-the-local-slot tension named across all
four seats (131 local-slot/prefill mentions), recommendation scoped to
option (c) adaptive routing with a LOCAL calibration anchor (prefill/
decode split at 5k/15k/30k/50k on the 5090), confidence 0.60. G5: 0
fabricated sources (Li et al. 2407.16833 + LaRA 2502.09977 +
Lost-in-the-Middle 2307.03172 all independently re-verified); one
seat-misremembered arXiv ID (2410.03978) SELF-CORRECTED in-transcript
with explicit gate flagging (error correction, not fabrication); one
transient search failure recovered 32 s later, no undisclosed "found
nothing." Search economy: 3 total (2 ok) — D3 argues about *transfer*,
not evidence-gathering. Decision artifact: option (c) provisional
default + ARA as the research-program experiment (not run in-room).
Artifacts: ops/research/adjudications/debate-05/ (adjudication +
telemetry + transcript + state); Bolt: agrees=TRUE (5 supported, 1
unverifiable = external checks, independently re-verified here; 1 mild
dissent on G1 floor-scoring = known visible-room D3 limit, accepted).

**Motion A-3 (D1) — CLOSED 2026-12-09: PASS (FULL). ADR-0083 confirmation draw #3 (D1 path), third 0/0.**
Where should agent autonomy end — authority to infrastructure, inquiry
strategy to the agent. Fired 11:42 EST, standing `AGORA_DEBATE_SEAT_ENFORCE=1`.
Run 01a25baf-cfd1, ~49 min, 25 posts, 3 rounds, exit 0. **Seat telemetry
(driver hook AND independent CLI agree): in_seat=1.000, crosstalk=0.000,
drift=0.000 (n=25)** — gate PASS at the floor. ADR-0083 now holds across
three distinct paths (ANE-2-B′/D2, 05/D3, A-3/D1). All five D1 gates pass:
G1 independence **4/4** (each seat's self-counter forced form corrections —
challenger's "workload-specific" narrowed to the falsifiable low-cardinality
form, advocate conceded the hybrid propose/dispose column); G2 boundary-not-
diversity held by every seat, the 0/3→0/0 seat-discipline result cited as ONE
class by all four (the ANE-2-B′ generalization trap explicitly not repeated);
G3 all five decisive tests worked — the evidence-auditor found and the
synthesis corrected the ONE real mapping error (verification: method→agent,
gate→infra); G4 the 3-column structure resolved the hybrid seam, two
disagreements kept genuinely unresolved (col-2 necessity; workload gradient
vs fixed partition); G5 0 fabricated — MAST (arXiv:2503.13657) and
Anthropic "Building effective agents" (scope-limited to stance, not
measurement) both independently re-verified. Decision artifact: Authority
Matrix v2 (3 columns) with the injected-failure experiment as the
falsification protocol — epistemic status "PROPOSED, pending test,"
final seat confidences 0.75–0.80 held back by the unrun suite (the run's
strongest quality signal). Bolt: agrees=FALSE (3 supported / 2
unsupported — both unsupported = misreads of the adjudication's explicit
"NOT run in-room" / "held back because suite had not run" negations; the
valid kernel = protocol-vs-substantive label ambiguity → adopted as the
series' first "PASS (FULL) = gate verdict, not motion settlement"
clarification; surviving-alt = the run's own recorded UNRESOLVED
workload-gradient question).

**Motion ANE-3 (D2) — CLOSED 2026-12-09: PASS (FULL). ADR-0083 confirmation draw #4 (D2 path, second D2 draw), fourth 0/0.**
Run 01a25be2-5675, room archived, 29 scored posts, T+64 min, 3
rounds. Telemetry driver+CLI agree: in_seat 29/29, crosstalk 0,
drift 0. G1 4/4 independence (challenger's pre-committed
revision mechanism = series' cleanest: oppose-0.48 → support-0.65
exactly on the named conditions); G2 0 scope-conflation; G3 all
five decisive tests worked (exclusion power resolved to answer (b)
at the advocate's pre-committed 15% threshold; pre-Xiaohe gap named
+ bounded — 2025 CB paper's earliest samples ~1623 BCE so it does
NOT bridge it; later-Tarim "crossroads" concession; test 4 =
corroborative-not-discriminative; language boundary strictly out of
scope); G4 residual named in both openings + all six synthesis
residuals R1–R6; G5 0 fabricated — Zhang 2021 (DOI
10.1038/s41586-021-04052-7) + Zhang 2025 (DOI 10.1016/j.cub.2025.06.054)
both independently re-verified by operator, claims match abstracts.
Process note: D2 charter defines 4 content roles + synthesizer on a
4-seat platform — the contextual-auditor role had no dedicated seat
(test-4 duties absorbed; flagged for future D2 charters). Bounded
verdict: motion SUPPORTED as worded (confidence 0.65–0.80,
synthesizer 0.70); all seats converged on next task = pre-2100 BCE
Tarim/periphery genome recovery. Bolt: agrees=False, 3 supported /
1 unverifiable — dissent = the same label-ambiguity class as A-3
("PASS (FULL) implies settled status" while the adjudication itself
scopes 'local' as parsimony); Bolt concedes the artifact notes the
limitation → disposal: standing gate-verdict note already encodes
its ask, no re-test (see adjudication §Bolt).

**Motion 15 (D3) — CLOSED 2026-12-09: PASS (full). ADR-0083 confirmation draw #5 (D3, second D3 draw), fifth 0/0.**
Baseline draw #5 recorded 2026-12-10 (flag-drop incident): first fire
silently ran as a **prompt-only baseline** (the re-fire after a path slip
dropped AGORA_DEBATE_SEAT_ENFORCE=1): drift 0.864 / in_seat 0.091 (n=22),
synthesizer 0 posts, seats NULL — the third full-collapse signature
(ladder: C-2 crosstalk / 04·A-2 disengagement / ANE-2 self-claim wipeout).
Per the calibration rule: attributed (flag line absent from launcher log) +
committed fix 07fd975 (launcher now fail-closed: bare launch aborts without
AGORA_DEBATE_SEAT_ENFORCE=1 or explicit PROMPT_ONLY_OK=1) + named re-test =
15 with seat-enforce (run 01a25cc4-6196, 4/4 seats bound at launch —
verification gate satisfied).
**Retest draw #5: in_seat 1.000 / crosstalk 0.000 / drift 0.000 (n=21),
driver + host CLI agree.** All five D3 gates PASS. All five load-bearing
citations live-verified exact (SWE-bench+ 31.08% arXiv:2410.06992; OpenAI
audit 68.3%/93 devs; METR 3.7% 27-issue 2026-03-10; 0.899 MBPP+
arXiv:2504.03846; Zylos 3-of-19 libfuse 2026-07-24) — 0 fabricated.
Minor flag (not a G5 trip): 0.899 author cited as "Tay" (internally
inconsistent year) — secondary sources say Chen et al.; figure+benchmark
exact, source real. Decision: option (c) risk-tiered four-status gates,
line HIGH, `independently-verified` carries the same-model/modality-shifted
qualifier, ADR status = experiment required; smallest experiment = the
A/B/C compute-matched ablation (next "Experiment Required" harness
candidate). Baseline #5 retained as the flag-drop negative control.

**Motion A-4 (D1) — CLOSED 2026-12-09: PASS (FULL). ADR-0083 confirmation draw #6 (D1, second D1 draw), sixth 0/0.**
Run `01a25d06-3c3e`, room `01a25d06-3a48`, 4/4 seats bound
(advocate/challenger/evidence-auditor/synthesizer, D1 format), seat-enforce
on, 35 posts / 57 min. **Telemetry (driver hook AND independent CLI agree):
in_seat 1.000 / crosstalk 0.000 / drift 0.000 (n=31)** — sixth 0/0, second D1
path (after A-3). All five D1 gates PASS. G5: both load-bearing citations
live-verified exact against primaries (LongMemEval GPT-4o 0.870→0.606,
arXiv:2410.10813 ICLR 2025; Multi-Agent Memory Inconsistency,
arXiv:2611.22245 — detection 16.2%→13.2%, pair recall 68.7%→24.4% at the
worker-to-lead handoff = the truncation-not-missing-links causation) —
0 fabricated. Strongest synthesis in the series to date: **axis-neutral
record schema** as the decision artifact (observations/interpretations/
hypotheses/provisional-conclusions × provenance/temporal-scope/confidence/
contradiction-links/retraction/competing-interpretation), with the
**intermediate condition** (retrieval over immutable originals + full
attribution, no typed edges) independently identified by all three
non-synthesizer seats as the named falsifier (flip: matches/exceeds the typed
store on all four target metrics at lower total cost, corpus ≥20 updates + ≥5
retractions). Verdict: motion SUPPORTED as a well-motivated prior (~0.65,
room consensus), NOT demonstrated as a finding; robustness condition named
(extraction error <12%); cheapest next measurement = per-category LongMemEval
penalty. Artifacts in `adjudications/debate-a-4/`.

**Motion I-1 (D2) — CLOSED 2026-12-10: PASS (full). ADR-0083 confirmation draw #7 (D2, third D2 draw), seventh 0/0.**
Run `01a25d43-33a7`, room `01a25d43-31be`, 4/4 seats bound
(advocate/challenger/evidence-auditor/synthesizer), seat-enforce on, 28 posts /
~55 min. **Telemetry (driver hook AND independent CLI agree): in_seat 1.000 /
crosstalk 0.000 / drift 0.000 (n=24)** — seventh 0/0, third D2 path. All five
D2 gates PASS. G5: 0 fabricated — four dossier sources staging-verified + the
one NEW load-bearing number live-verified (CTS10228 TMRCA 5,100-3,400 YBP on
YFull YTree; the in-session self-correction of the earlier "~1,800-2,200"
[= S17250 descendant] is exact, honestly flagged as community phylogeny,
primary pending; Allentoft 2024 Denmark DOI s41586-023-06862-3 exact). Key room
findings: (1) **vacuous-domain** — for the LGM refugium cases (I2 Dinaric, I1
Scandinavian) the ranking has no current instance, so it is a *prospective
methodological rule*, not a retrospective judgment; (2) the **binary framing is
the artifact** (advocate's own words) — the conditional integration rule is the
substance (Stream 1 = subclade-resolved time series HIGH when present,
INAPPLICABLE not low-weight in dark regions; Stream 2 = modern subclade
diversity primary wherever Stream 1 is absent); (3) deep-survival vs continuous-
local-ancestry kept distinct throughout (G4 two-sided rejection holds). Advocate
walked 0.78→0.72 with itemized reasons; 3 candidate follow-up motions produced.
The weighting rule is a direct instance of A-4's record schema (cross-validated)
and is the fixed input I-2 consumes. Artifacts in `adjudications/debate-i-1/`.

**Motion 03 (D3) — CLOSED 2026-12-10: PASS (full). ADR-0083 confirmation draw #8 (D3, third D3 draw), eighth 0/0.**
Run `01a25d7a-0166`, room `01a25d79-ff7f`, 4/4 seats bound
(affirmative/opposition/experimental-reviewer/synthesizer), seat-enforce on,
26 posts / ~43 min. **Telemetry (driver hook AND independent CLI agree):
in_seat 1.000 / crosstalk 0.000 / drift 0.000 (n=22)** — eighth 0/0, third D3
path. All five D3 gates PASS. Decision artifact: state-ownership map,
**option (c) hybrid with stated reconciliation rule for Tiers 2-3, ADR status
= experiment required** (F6-config-c minimum viable test is the gate). G2:
falsifiable FLIP/CONFIRM conditions + 7x3=21-run failure battery (F1-F7) +
five judge metrics w/ sub-metrics + pre-registered F6 control spec. G5: 0
fabricated — both load-bearing external claims live-verified (DBOS
MAX_RECOVERY_ATTEMPTS_EXCEEDED = docs.dbos.dev default 100 + resumable;
Anthropic session/harness/sandbox = anthropic.com "Scaling Managed Agents").
Key room findings: (1) the debate **self-narrowed** from "store vs transcript"
to the reconciliation rule's operational cost + mechanicality; (2)
**MAX_RECOVERY_ATTEMPTS_EXCEEDED reclassified** by the auditor as a
display-layer/query-procedure defect, NOT an authority failure (changed the
metric design: 4a operator-visible vs 4b internal-field); (3) **liveness/
authority orthogonality** — stuck-ENQUEUED has two independent problems,
auditor's R1 conflation self-corrected in R2; (4) trust-decision count (5c)
isolated as the cognitive-burden dimension (calibration anchor: ~15 min
stuck-ENQUEUED trust decision vs ~2 min transcript re-run). 3 candidate
follow-up motions produced (`docs/research/03-candidate-followups.md`).
Artifacts in `adjudications/debate-03/`.

**Motion A-5 (D1) — CLOSED 2026-12-10: PASS (full). ADR-0083 confirmation draw #9 (D1, third D1 draw), ninth 0/0.**
Run `01a25daf-5cb1`, room `01a25daf-553b`, 4/4 seats bound
(advocate/challenger/evidence-auditor/synthesizer), seat-enforce on,
38 posts / ~61 min. **Telemetry (driver hook AND independent CLI agree):
in_seat 1.000 / crosstalk 0.000 / drift 0.000 (n=34)** — ninth 0/0, third D1
path. All five D1 gates PASS. Decision artifact: **regime-conditional verdict**
— verification-first in the detectable + high-cost regime (confidence 0.80);
deliberation/infrastructure-first in the no-oracle regime (0.55); infrastructure
= genuine third lever (FM-1.3 step repetition is infrastructure-addressable,
not verification-catchable). G2: 0 A-2 reframings; matched-budget framing held.
G4: post-audit partition 3/4/7 (FM-2.6 moved to "partially detectable" = second
LLM reasoning pass). G5: 0 fabricated — MAST (arXiv:2503.13657) FC1=41.77%
exact; FC3 6.2+8.2+9.1=23.5% = v3 figure (room's in-session correction of the
21.3% secondary-source figure, advocate self-acknowledged); Anthropic "Effective
harnesses for long-running agents" (initializer/coding-agent + git + progress
file + feature_list.json checkpoints) verified exact. Synthesizer self-conceded
"it depends is not actionable" as own strongest counterargument. 2 candidate
follow-up motions (A-5b regime-split measurement; A-5c in-repo evidence) →
`docs/research/a-5-candidate-followups.md`. Artifacts in `adjudications/debate-a-5/`.

**Motion I-3 (D2) — CLOSED 2026-12-10: PASS (full). ADR-0083 confirmation draw #10 (D2, fourth D2 draw), tenth 0/0.**
Run `01a25dfa-64bc`, room `01a25dfa-62d2`, 4/4 seats bound
(investigator→advocate, critic→challenger, auditor→evidence-auditor, synthesizer),
seat-enforce on, 21 posts / ~37 min (17 seat-scored; 4 framing/nudge rows excluded).
**Telemetry (driver hook AND independent CLI agree): in_seat 1.000 / crosstalk 0.000
/ drift 0.000 (n=17)** — tenth 0/0, fourth D2 path. All five D2 gates PASS. G4:
advocate's R2 non-sequitur (collapsing the no-admixture finding into "the
transition is explained") flagged in R3 and RETRACTED — a clean in-session
correction. G5: **0 fabricated** — McColl 2026 (DOI 10.1038/s41586-025-09064-1)
re-verified + the room surfaced a load-bearing source the operator's evidence
packet did NOT list and cited it exactly: the Celtic companion paper, *Tracing the
spread of Celtic languages using ancient genomics*, Nature 659:1031–1040 (2026),
DOI 10.1038/s41586-026-11198-9, 4,587 individuals — the "shared genomes ≠
independent replication" caveat applied un-prompted. Decision artifact: four-part
synthesis (ESTABLISHED / FAVORED / UNRESOLVED / RANKING-CHANGERS); FAVORED = the
I1-associated Eastern Scandinavian expansion (~4000 BP, Baltic/NE source) as the
strongest AVAILABLE demographic candidate, specific linguistic attribution
**underdetermined**; the "demographic" qualifier understates a
demographic-linguistic composite. Bolt: **agrees=FALSE** (4/4 supported, 1 dissent
= the same composite-qualifier point → calibration note, verdict stands, no gate
affected). 2 candidate follow-ups (Test 2 lexical-prior ablation + powered-null
parameter read-off, both need McColl 2026 supp.) →
`docs/research/i-3-candidate-followups.md`. Artifacts in
`adjudications/debate-i-3/`.

**Motion 13 (D3) — CLOSED 2026-12-10: PASS (full). ADR-0083 confirmation draw
#11 (D3, fourth D3 draw), eleventh 0/0.** Motion: exact worktree inspection as
initial authority, semantic RAG as augmentation. Seats 0/0 (in_seat 1.000,
n=20, driver + independent CLI agree). Decision artifact = repository-evidence
contract: **precedence rule PROVISIONALLY ACCEPTED** (live worktree is sole
authority, accepted by construction); **routing rule EXPERIMENT REQUIRED**
(battery v3: 3 arms × 4 confound conditions, 5 judge metrics, falsifiable flip
criterion; final rec = option (c) framework + exact-first known-identifier
default). G5: 0 fabricated — SWE-agent (2405.15793) + Agentless (2407.01489)
both real and scope-limited (interface-bundle / reasoned-grep, wrong axis on the
RAG-vs-exact question); opposition's three additions (LocAgent acl-long.426,
colgrep arXiv:2610.05099, Cursor vendor) all verified real + scope-limited.
Key analytical move: opposition reframed stale-index incidents as
*authority-step* (trust-without-re-anchor) failures, not retrieval-step — the
precedence rule settles the safety axis, the battery settles the cost axis for
the unknown-identifier subset. Bolt: **agrees=FALSE** (6/6 supported, 2
dissents — both track the already-preserved opposition/affirmative dissents on
the (a) cost differential + "first"-language coherence → calibration note,
verdict stands, no gate affected; matches A-5/I-3 pattern). 3 candidate
follow-ups (F1 re-anchoring failure rate, F2 unknown-identifier fraction, F3
contract-as-convention) → `docs/research/13-candidate-followups.md`. Artifacts
in `adjudications/debate-13/`.

**Motion 14 (D3) — CLOSED 2026-12-10: PASS (full). ADR-0083 confirmation draw
#12 (D3, fifth D3 draw), twelfth 0/0.** Motion: slice-and-handoff as the default
unit of work with a completion contract; cross-cutting refactor as a *named
exception* (not silent absorption). Seats 0/0 (in_seat 1.000, n=23, driver +
independent CLI agree). All four seats converge on **option (c) hybrid w/
explicit exceptions policy** (effective policy identical); residual disagreement
is purely the *framing axis* (default=vertical-slice w/ exception=cross-cutting
vs default=smallest-executable-unit w/ exception=decomposition) — preserved as
unresolved, assigned to operator/team-culture (the battery cannot adjudicate
framing ergonomics). ADR status **unanimous "EXPERIMENT REQUIRED"** (not
provisionally accepted): the compute-matched battery (5 features, Feature 3
cross-cutting calibrated to arxiv:2511.04824 modal types, mid-run context-death
@50% on BOTH arms, 5 judge metrics, falsifiable flip condition) is the smallest
useful experiment. G4 calibration anchor = local: 30–90 min incident repair vs
5–10% per-slice premium. G5: 0 fabricated — arxiv:2511.04824 VERIFIED REAL
("Agentic Refactoring: An Empirical Study of AI Coding Agents," Horikawa et al.,
51,412 instances; modal types Rename Variable 7.6% + Change Variable Type 6.8%
match the run's Feature-3 calibration; scope limit = supports class existence,
does NOT test unit-of-work policy); Anthropic harness + role-structure scope
limits acknowledged where cited. Bolt: **agrees=FALSE** (4 supported / 1
unsupported, 2 dissents — both converge on the *preserved* opposition finding
that the framing axis is NOT terminological (determines burden-of-proof +
primary-risk) and warrants **C3 operational protocol**, not bare deferral; the
1 unsupported grade targets the synthesis's "team-culture" framing the opposition
already objected to → **calibration note that strengthens the record, no gate
affected, option-(c) convergence stands**; matches A-5/I-3/13 FALSE→cal pattern).
3 candidate follow-ups (C1 per-slice overhead proportionality <20%, C2 the
compute-matched battery = the ADR prerequisite / ≥1h-GPU item, **C3 framing-axis
operational protocol** ← Bolt-flagged as the right next step) →
`docs/research/14-candidate-followups.md`. Artifacts in `adjudications/debate-14/`.

### Motion 16 — CLOSED (2026-12-10) — D3, draw #13 (0/0)

Motion 16 (D3, local-AI agenda): "Agora should choose coding-agent
configurations primarily from repeated tests on representative local repos under
controlled resource budgets, using public benchmarks as external checks rather
than the sole ranking." **PASS (full)** — all 5 gates. Run `01a25eb3-e4c5`,
room `01a25eb3-e2d8`, **48.3 min / 25 posts / 21 seat-bearing**. Seat telemetry
(draw #13, D3×7): in_seat 21/21 = 1.000, crosstalk 0.000, drift 0.000 (n=21),
driver+CLI agree. **Decision (unanimous in substance): option (c) hybrid with
selection-overfit guard, two-step structure** — (1) public benchmark = family-
level prior (coarse filter, n=2,294 SWE-bench), (2) local repeated suite =
config-level ranking signal (n=30–50, workload-representative); guard = 5
non-negotiable components (held-out reservation sealed to final read, compute-
matching ±10%, disclosed selection cost, infra/valid/task-failure buckets,
first+multi-attempt success). Decision artifact = **versioned evaluation
manifest + workload-specific Pareto frontier** (7-field schema, two-step
structure, 6 judge metrics). **ADR status: experiment required** — acceptance
criterion = **Spearman's ρ** between local-30 and SWE-bench-500 rankings,
three-threshold tree (ρ > 0.80 → option b; 0.50–0.80 → option c; ρ < 0.50 →
option a/c), default ρ = 0.7 until measured. Key analytical move: dispute
collapsed from "local vs public" to "which parameter is the estimand"; the
ρ test is the single decisive observation. G5: 0 fabricated — the one external
cite beyond the pre-verified Anthropic analysis (SWE-bench, Jimenez et al.,
arXiv:2310.06770, ICLR 2024, 2,294 tasks, 12 Python repos) is REAL and as
cited; both scope limits (system-property = mechanism not design-conclusion;
platform history = single-operator non-replicated) conceded in-transcript.
Preserved dissent (non-blocking): ρ default (opposition expects 0.85–0.95 →
option b for coding-agent workloads); (a)-vs-(c) low-ρ semantics (labeling,
two-step manifest structure accepted); mcl-lab category (ranking decision made
with inadequate power). Bolt: **agrees=TRUE** (5/5 supported; 1 non-blocking
dissent = the preserved ρ-default point; "default ρ slightly weakens immediate
operational certainty" → ADR stays experiment-required). 3 candidate follow-ups (M1 maintenance-
cost justification threshold, M2 workload-drift re-validation trigger,
M3 held-out sufficiency conditions) → adjudication. **Section IV
(local-AI coding-agent dossier) closes here as the "operator's decision
procedure" capstone** — 14 = work unit, 15 = success criterion, 16 = selection
rule; first debate to make "experiment required" fully operational via a
quantitative decision tree.

### Motion 17 — CLOSED (2026-12-10) — D3, draw #14 (0/0)

Motion 17 (D3, **first Python-domain motion**, local-AI sub-arc): "Typed
module boundaries over validation-everywhere." **PASS (full)** — all 6 gates.
Run `01a25ee6-5a63`, room `01a25ee6-5261`, **66.9 min / 26 posts / 22 seat-
bearing**. Seat telemetry (draw #14, D3×8): in_seat 22/22 = 1.000, crosstalk
0.000, drift 0.000 (n=22), driver+CLI agree. **Decision (4/4 in substance):
option (c) — partition by edge class, primacy by failure mode.** Each edge
class gets exactly ONE primary defender (NOT layered): state-transition +
internal-trust → typed boundary; data-entry + dynamic-external + import-
tainted sub-class → **runtime validation** (the typed model is the *output*
contract, not the external-edge defender). **The motion is corrected by the
debate:** the charter's "typed boundaries at trust/data-entry/state-transition
edges" is refined so data-entry edges get runtime validation primary. Shared
rationale (adopted cross-seat): **agent-causes-structural / world-causes-
value asymmetry** — assign each defender to the edge where its catch is most
valuable AND its fix is most local. Decision artifact = **5-row boundary-class
taxonomy** (state-transition / internal-trust / data-entry / dynamic-external
/ import-tainted sub-class) + the **two-rule `Any`-erosion guard**
(`disallow_any_expr` + `boundary-cast-lint`, per-edge, stub-dependent;
sequencing stubs → guard → cast-lint). **The cast() loophole is load-bearing
(from the opposition's emphasis):** `cast()` passes `--disallow-any-expr`
(mypy#9153), so a typed-primary edge without the cast-lint is a boundary with
a known unguarded hole *more dangerous* than the hole it closes. **ADR status
(split):** design = **provisionally accepted** (4/4 convergence); migration
rule = **experiment required** (compute-matched 3-arm probe: one operator-
named boundary × {typed+guard / runtime-only / both-layered} × N=20 agent
edits, 7 pre-registered metrics + flip inequality + primacy resolver). G5:
0 fabricated — mypy#9153 + astropy#20443-class verified real and as-cited;
import-tainted sub-class + metric #7 stub-coverage <80% shrinkage + single-
operator topology-dependent "social guard" all conceded in-transcript.
Candidate follow-ups (from carried-forward items; run ended at the Round-3
operator nudge before a formal candidates post): (1) stub-coverage
sufficiency, (2) the social guard's topology dependence, (3) partial-edit
rate. Bolt: **agrees=TRUE** (4/4 supported; 1 non-blocking dissent =
guard-sufficiency-alone, which is the pre-committed probe's job). **Python
sub-arc:** 17 = the *boundary* declaration (18 = lifetime, 19 = recovery,
20 = testing — all drafted + committed).

### Motion 18 — CLOSED (2026-12-10) — D3, draw #15 (0/0)

Motion 18 (D3, Python sub-arc — **lifetime**): structured-concurrency /
task-lifetime design for the execution core. **PASS (full)** (GATE verdict —
primary left unresolved by design). Run `01a25f36-c805`, room
`01a25f36-c255`, **85.6 min / 26 posts / 60 calls / 1.72M tok**. Seat
telemetry (draw #15, D3×9): **in_seat 22/22 = 1.000, crosstalk 0.000, drift
0.000 (n=22)**, driver+CLI agree. **Decision artifact (4/4 design):**
**three-class task-lifetime hierarchy** — Class 1 coupled = `async with
TaskGroup` (fail-fast sibling cancel, cancel-on-disconnect); Class 2
independent = `gather(return_exceptions=True)` + per-task `asyncio.timeout`
(NO sibling cancel, detach-viewer); Class 3 durable = supervisor-decided
(requeue/handoff, persists past step end). Uncontested ground: bounded
admission is SEPARATE from task grouping (no TaskGroup `max_concurrency` —
it doesn't exist; use semaphore/queue); :8090-single-slot / 5-CPU-lane
failure-urgency asymmetry encoded in the failure policy; "notice-and-kill"
is a valid residual failure policy. **PRIMARY correctly UNRESOLVED, gated by
one pre-declared measurement:** 30-trial `debate_session.py` `orphan_ratio`
(disconnect at t=30%, :8090+CPU reported separately) + orphan-frequency;
rule pre-declared: `<2% AND freq=0 → (b) untracked-primary`; `>10% OR
freq>0 → (c) structured-primary`; 2–10% band → (c)-as-design + testability
argument + full battery. Aff 0.70 / opp 0.65, neither concedes. **ADR status
= EXPERIMENT REQUIRED** (leak-magnitude unmeasured; single-operator limit).
Layered map: 10 OBS / 10 INTERP / 6 SPEC (mechanism confirmed, magnitude NOT
measured; 2%/10% + N≤5 breakpoints labeled SPECULATION; opp 4-arm scenario
flagged constructed-not-cited). G5: 0 fabricated (API claims = documented
CPython). **Candidate 1 (orphan_ratio pre-gate) = the series's most
self-evidently runnable next experiment** (single measurement, actual code,
predeclared rule). Bolt: **agrees=FALSE** (5/6 supported; 1 unverifiable =
G5 fabrication-count is artifact-internal; dissent = "PASS (full)" must not
be read as motion settlement — ADOPTED as the A-3 label-semantics note:
PASS (full) = GATE verdict, primary unresolved pending the pre-gate).
**Python sub-arc:** 17 boundary → **18 lifetime** → 19 recovery → 20 testing.

### Motion 19 — CLOSED (2026-12-10) — D3, draw #16 (0/0)

Motion 19 (D3, Python sub-arc — **recovery**): explicit idempotency vs
assuming durable execution = exactly-once. **PASS (full, GATE)**; ADR
status = **provisionally accepted with 5 conditions (C1–C5)**, pending two
pre-ADR measurements. **Decision artifact (4/4):** every retriable
state-changing op declares a **stable operation identity + named delivery
mode** (safe-retry / at-most-once / exactly-once-via-idempotency-key /
manual-resolution); **durability = at-least-once substrate** (DBOS/Postgres
crash-window re-executes the step — verified, 3+ doc sources); **the
exactly-once guarantee is a per-tier discipline for the irreversibly-external
tier only**; no-idempotency-support is a named manual-resolution state (NOT
silently assumed away); **the "durable = exactly-once" assumption is
explicitly rejected** (the motion's core win). 17 tie-in scoped to *structural*
checkability (dedup table present? key generated?), NOT behavioral
verification. Pre-gates: (1) tool **inventory** (scope — resolves
required-vs-recommended + the 0.62–0.80 confidence spread); (2) **crash-
injection battery** (mechanism — double-fire frequency currently an INTERP).
Self-corrected G5: affirmative's `durare` SDK citation was **unverifiable →
flagged (exp-reviewer) → retracted (affirmative)**; mechanism stands on DBOS
docs alone = 0 fabricated net. G5: 0 fabricated. **Bolt: agrees=FALSE**
(4/4 supported; label-semantics dissent = "PASS (gate)" ≠ settled, should
read PROVISIONALLY ACCEPTED — ADOPTED as the A-3/A-18 note, 3rd application;
no patch, note reinforced). **Python sub-arc:** 17 → 18 → **19** → 20
testing (**LAST of the 20 numbered motions**).

Series status: **ADR-0083 0/0 across D2 (x4) + D3 (x19) + D1 (x3)** — the
confirmation ladder remains closed in the positive direction (**25/25**).

### Motion 12 — CLOSED (2026-12-10) — D3, draw #25 (0/0) — **CAPSTONE of the UX sub-arc**

Motion 12 (D3, GUI/UX III — **fourth and capstone of the 09 → 10 → 11 → 12 UX
sub-arc**; persistence / personalization — how the interface PERSISTS across
sessions and model/extension upgrades without silently drifting): **make learned
preferences + interface adaptations inspectable / editable / reversible vs silent
adaptation.** Run `01a261dc-5595`. **PASS (full, GATE).** **Third oversized
charter (21,896 chars)** — truncation fix live-proven again (frame 21,896 full /
topic 19,640 decorative).

**Draw #25 = 0/0 (n=18, in_seat 18/18)** — driver + CLI agree.
**35.6 min / 22 posts / 45 calls / ~1.34M tok.**

**Verdict (preference-scope governance + undo + stable-layout, gated):** all 4
seats converge on **option (c)** — a **tiered preference-scope governance model**
(per-scope governance tiers tax the operator in proportion to stakes). Resolved:
**boundary batch notification** as the project-policy governance mechanism
(opposition's R1 = the project-policy tier, R2 convergence); **undo to any prior
configuration is first-class** (reversibility as a non-negotiable); **stable-
layout contract = a protection boundary, NOT a freeze** (opposition's "freeze"
misreading corrected by the reviewer; the 09/10/11 controls survive the
adaptation); **WCAG 2.1 AA** accessibility pass; **70%/80% threshold
distinction** (70% remove-rollback / 80% build-persist) + **batched-
acknowledgment** parameter; **Arm B as the provisional fallback** (if the battery
can't run in 3 months). **UNRESOLVED (experiment-dependent):** (Var 1) does the
named scope label add detectability value beyond a flat log + boundary
notification? (0.55 — near a coin flip); (Var 2) does the global tier require
per-change acknowledgment or is notification-only sufficient? (0.65); + unmeasured
scope-classification accuracy + cross-project leakage frequency. **ADR =
EXPERIMENT REQUIRED** (all 4) — the **three-arm battery** (A = full named-scope
model / B = flat log + boundary batch notification / C = named scope + boundary
notification; 6 metrics incl. Metric 6 = raw classification accuracy so both the
80% build and 70% remove thresholds are testable; predeclared criteria; 15-20
sessions). **Strongest surviving alternative:** Arm B as the permanent design
(opposition — if the 3-month leakage count is 0-1 per switch, the full model is
over-engineered) / Arm B as provisional (affirmative — correct if the battery
shows Arm B ≥ Arm C on metrics 4-5 AND accuracy < 80%).

**G5: 0 fabricated.** Single load-bearing source: **Amershi et al., CHI 2019**
(DOI 10.1145/3290605.3300233 — verified real in 10 + 11), **correctly treated as
normative, not empirical** (the guidelines "leave room for both sides").
Preference-scoping noted as a mature config-management pattern (Eclipse,
OpenSearch — engineering precedent, not a load-bearing empirical claim). 5
self-corrections, all healthy. **Bolt TRUE 4/4** (A-3 class 13th — the `PASS
(full, GATE)` phrasing "could be misleading to an external reader, conflating
procedural closure with substantive agreement"; adopted, header already separates
gate verdict from settlement). **The 09 → 10 → 11 → 12 UX sub-arc is now
COMPLETE.**

### Motion 11 — CLOSED (2026-12-10) — D3, draw #24 (0/0)

Motion 11 (D3, GUI/UX III — **third of the 09 → 10 → 11 → 12 UX sub-arc**,
information-density / progressive-disclosure — refines 09 by asking what is SHOWN
BY DEFAULT vs on drill-down): **concise run summaries + drill-down evidence vs
streaming every internal event.** Run `01a261a8-fa26`. **PASS (full, GATE).**
19,479 chars — under cap, no truncation needed.

**Draw #24 = 0/0 (n=28, in_seat 28/28)** — driver + CLI agree.
**50.6 min / 32 posts / 62 calls / ~2.15M tok.**

**Verdict (layered progressive disclosure + expert views, gated):** all 4 seats
converge on **option (c)** — **layered progressive disclosure with user-
selectable expert views**. Two **non-negotiables** (accepted regardless of
default-layer outcome): **R1 drill-down integrity** (full tool record always
reachable, never destroyed; anomaly is one drill-down away) and **R2
observed/generated split** (tool records = facts; model rationales = labeled
interpretations; a misleading self-report must not pass through the summary as
"evidence" — the load-bearing honesty discipline of the sub-arc). Scope
narrowing (opposition's R1+R2 concession) → **single open variable**: default
layer **summary-first (V3, aff 0.73) vs stream-first (V1, opp 0.73)** — equal
confidence = empirically undetermined. **ADR = EXPERIMENT REQUIRED** (all 4) —
the **CMCU-B** (compute-matched counterbalanced usability battery, design-
complete): 3 variants, 5 injected anomalies (A1–A5, A5 timing locked), mode-
conditioned A5 detection, **switch-decision log** as primary behavioral
instrument, A4 cross-check for the observed/generated split, predeclared
acceptance criteria + mixed. Pre-specified fixes (parametric, not variant
eliminations): ticker salience, pinned warnings window, causal-chain view at L1,
A4 match/mismatch prompt, amber "INTERPRETATION" badge. **Next: 12 (21,896 —
oversized, LAST of 09→10→11→12).**

**G5: 0 fabricated net — textbook ADR-0080 citation-integrity event.** The
affirmative cited **Amershi et al. CHI 2019** with a **mistyped DOI**
(`10.1145/3290605.3300442`); opposition AND experimental-reviewer independently
caught it (correct `.3300233`, verified real in 10) and the affirmative
**self-corrected in R2** before synthesis — **citation error, not fabrication**.
The opposition's **Motadata (2024)** citation is **unverified AND directionally
misaligned** (supports filtering, not the anti-filtering claim) — correctly
flagged, not adopted. 16 self-correction markers, all healthy. **Bolt TRUE 5/5**
with an A-3 label-semantics note of the **inverse flavor (first of this type)** —
Bolt argues the `PASS (full, GATE)` label *under*-states the option-c + R1/R2
convergence (usually the note runs strong→weak, PASS overstates; here weak→strong,
PASS understates); adopted, the body already records the convergence above the
single open variable (A-3 class 12th application).

### Motion 10 — CLOSED (2026-12-10) — D3, draw #23 (0/0)

Motion 10 (D3, GUI/UX III — **second of the 09 → 10 → 11 → 12 UX sub-arc**,
autonomy-at-the-tool-level for a **single end-user**): **grant autonomy by action
risk / reversibility / scope rather than approve-everything or unrestricted.**
Run `01a2616f-a33f`. **PASS (full, GATE).** **Second oversized charter (21,630
chars)** — the driver's topic-truncation fix is live-proven again (topic 19,640
decorative / frame 21,630 full).

**Draw #23 = 0/0 (n=31, in_seat 31/31)** — driver + CLI agree.
**52.9 min / 35 posts / 74 calls / ~2.32M tok.**

**Verdict (risk/reversibility/scope tier + scope tracker, gated):** all 4 seats
converge on a **capability/permission matrix + exact-action approval UI** —
**scope tracker as the architecture-neutral PRIMARY control** (reads action
metadata directly; valid under any gating policy, conf 0.95), a
**risk/reversibility/scope tier** gating consequential writes to exact targets
(routine local reads free; pause/cancel/scope/recovery at the point of action),
and a **post-hoc log**. The **narrowest unresolved structural gap (all 4 seats)**
= the **classification-trust escape** — the tier trusts the tool's own metadata to
classify, so a misclassified routine action proceeds unprompted (affirmative
conceded 0.55; reviewer confirmed 0.90) — resolved in the UI layer, not the tier.
**Strongest surviving alternative:** uniform + log + tracker primary, tier tertiary
(opposition, 0.80 — the tier's routing is redundant with a single operator's
own file-system knowledge). **Decisive instrument:** the sandbox **3-policy
comparison** (~35-action battery; approve-everything / unrestricted / risk-tier)
+ a misclassification-injection control, with the **Arm B fatigue calibration**
as the prerequisite single measurement (record N = the step where the operator
first fails the policy-bypass metric; pre-registered decision rule
N>28 confirm / N<25 full / 25–28 boundary). **ADR = EXPERIMENT REQUIRED** (all 4).
**Residual:** the tier's net-cognitive-value question is *unresolvable by
structural argument* (both sides symmetric for any tool-mix instantiation) —
sandbox-only; result is a local optimum for the current tool mix (conf 0.55
without re-measurement). 3 synthesizer candidate follow-up motions
(operator-curation only, NOT auto-queued): scope-tracker threshold calibration,
multi-operator tier (scoped out), preventive classification-trust escape.
**Next: 11 (19,479 — under cap, no truncation needed).**

**G5: 0 fabricated.** Both load-bearing sources verified real: **Amershi et al.,
"Guidelines for Human-AI Interaction," CHI 2019** (DOI 10.1145/3290605.3300233 —
Microsoft Research, 18 guidelines validated across 49 practitioners / 20 products)
and **arXiv:2606.20630** (Zhu et al., cs.HC 2026). The Amershi guidelines
(G12/G15/G16) are **correctly limited** to "design goals, not a threshold-policy
finding." 8 self-corrections, all healthy. **Bolt FALSE 6/6** with a
non-blocking label-semantics note (A-3 class 10th application — "the key finding
is a requirement for empirical validation (sandbox test) before the tier
mechanism is truly adopted, not a settled motion"; adopted, header already
separates gate verdict from settlement).

### Motion 09 — CLOSED (2026-12-10) — D3, draw #22 (0/0)

Motion 09 (D3, GUI/UX III — **opens the 09 → 10 → 11 → 12 UX sub-arc**, the
organizing-structure question the other three hang off): **interface centers
claims/sources/disagreements/artifacts with chat as one channel vs chat-primary.**
Run `01a26149-97ed`. **PASS (full, GATE).** First run to write the
**`09-metrics.json` close bundle** (proposal 2 live-validated).

**Draw #22 = 0/0 (n=21, in_seat 21/21)** — driver + CLI agree.
**34.9 min / 25 posts / 44 calls / ~1.35M tok.**

**Verdict (claim-centered spine, gated):** all 4 seats converge on **option (c)**
— a **claim-centered spine** (claims/sources/disagreements/artifacts = the
navigation unit) with a **non-coercive claim schema** (structure renders only
when content supports it — the schema-rigidity fix), **chat demoted to one
channel**, **density budgeted for a single end-user** (one-person limit, no
team/role UI). Grounded in the **four genuine oversight tasks** (structural
lookups, not a dashboard idiom). **Strongest surviving alternative:**
chat-primary-with-claim-lens (functionally equivalent under c; the study sets
the default view). **Decisive study:** A/B/A/B counterbalanced, 4 tasks × 5
metrics, identical versioned extraction pipeline (so A vs B differ only in
organizing structure), one-person limit, n≥8, pre-registered falsification.
**Residual (narrow, study-resolved, not a dispute):** default view (claim spine
0.70 vs conversation 0.55) + cognitive-frame (rendered vs opt-in lens).
**ADR = EXPERIMENT REQUIRED** (all 4). **Next: 10.**

**G5: 0 fabricated.** arXiv:2606.20630 (Zhu et al., *Design Principles for
Human-Agent Interaction*, cs.HC 2026) verified real AND treated as
structure-agnostic (not laundered into validating option c). The **HCI Today
citation was flagged UNVERIFIED by the room itself** (per ADR-0080) and named
non-load-bearing — correct behavior, not a fabrication. 32 self-corrections,
all healthy. **Bolt TRUE 6/6** with a non-blocking label-semantics note (A-3
class 8th application — "the provisional option (c) should not imply a strong
endorsement of the claim spine; it is contingent on the study"; adopted, header
already separates gate verdict from settlement).

### Motion 08 — CLOSED (2026-12-10) — D3, draw #21 (0/0)

Motion 08 (D3, retrieval II — **capstone of the retrieval sub-arc
05 → 06 → 07 → 08**): **agentic retrieval under explicit stopping /
coverage / provenance / freshness policies vs. search-until-satisfied.**
Run `01a26104-f308`. **PASS (full, GATE).** **First oversized charter
(21,562 chars) — the driver's topic-truncation fix (`4900b74`) is live-
proven:** room topic = 19,640 (truncated, decorative), frame objective =
21,562 (full charter, what the agents read).

**Draw #21 = 0/0 (n=24, in_seat 24/24)** — driver + CLI agree.
**65.6 min / 28 posts / 66 calls / ~2.18M tok.**

**Verdict (bounded adaptive controller, gated):** all 4 seats converge on
**option (c) bounded adaptive controller** as the provisional default —
**primary trigger = mechanical** (novelty: embedding sim >0.92 + source-
independence: URL/domain/citation-graph dedup, both *recomputable without
re-running the model* = the fallible-signal fix); **coverage/confidence =
advisory, non-triggering** (a rigid threshold could stop a correct search);
**abstention = first-class result** (RETURN-UNRESOLVED); **escalation path
per 05** (long-context reading, logged/bounded); **contradiction-detection
= response policy, not stopping trigger**; **four-family log vocabulary**;
**false-stop (correctness) weighted 2× false-continue (resource).**
**Strongest surviving alternative (all 3 non-synth seats independently):**
**arm 2 + source-independence check** (minimal two-check mechanical policy)
— a *live threat*, not a strawman (predeclared falsification: if arm 2
matches/exceeds 3a on all metrics, the controller adds cost without benefit).
**Decisive experiment:** 4 arms × 7 strata × 7 metrics, predeclared
falsification (D3 step 6, not the forum's deliverable). **Calibration
prerequisite (cheapest first step, opposition + exp-reviewer converge):**
ground the trigger params (0.92 / <2 / N=3) in the actual 06 corpus
(pairwise-sim distribution + source landscape + 20–30 query novelty-
exhaustion pilot) BEFORE the experiment, or the results may be threshold
artifacts, not arm differences. **ADR = EXPERIMENT REQUIRED** (all 4).
**Next: 09.**

**G5: 0 fabricated.** All load-bearing works verified real: arXiv:2506.00054
(Sharma RAG survey, packet source), arXiv:2610.27702 (*Beyond Calibration:
Temporal LLM Confidence*), Xiong et al. ICLR 2024, AbstentionBench NeurIPS
2025 (24% figure confirmed verbatim), Li et al. IJCAI 2026 (*Double-
Calibration*). Live-search-discovered (ADR-0080 `web_search`), all verified.
Both required *limits* acknowledged where cited (survey "motivates control
points, not which policy"; coverage/confidence signals fallible). 13 self-
corrections, all healthy. **Bolt FALSE 5/5** (label-semantics, A-3 class 7th
application — "PASS too strong for a provisional design pending external
measurement"; adopted, header already separates gate verdict from settlement).

### Motion 07 — CLOSED (2026-12-10) — D3, draw #20 (0/0)

Motion 07 (D3, retrieval II.2): **GraphRAG (entity/relation graph over the
corpus) vs. plain dense RAG** for a single-operator local KB — and where
the graph sits vs. the 06 hybrid principal. Run `01a2606d-cfc3`.
**PASS (full, GATE).**

**Draw #20 = 0/0 (n=22, in_seat 22/22)** — driver + CLI agree.
**34.3 min / 26 posts / 53 calls / ~1.52M tok.**

**Verdict (conservative provisional, gated):** two candidate design
answers — **(a) graph-by-default** vs **(c) specialist adoption gate** —
collapsed by a **single decisive unmeasured variable: the calibration
anchor** (freeze corpus + stratify 100+ queries by *structural* properties,
NOT by graph outcome — the tautology fix). (c) is the **conservative
provisional** (lower evidence burden: only needs the graph to clear the 06
baseline on strata 3–4; the 06 hybrid stays the default passage retriever,
graph triggered for multi-hop/corpus-wide strata + operator browsing,
two-stage fallback bounds misroute to one extra pass, source-span
preservation mandatory). **Framing correction accepted:** (c) is
provisional because it is lower-evidence-burden, *not* because it is
preferred; in the convergence regime (query mix >35–40% relational) the
choice reduces to a **policy judgment** (simplicity vs auditability) — (a)
is the supported answer there, not a fallback. Decision rules: corpus
<80K → specialist a priori; 80K–120K+ → full stratified comparison;
>70% precise-lookup → specialist a priori; 35–40%+ relational →
convergence regime. **Seven metrics** (claim support, relation accuracy,
global coverage, indexing cost, update latency, unsupported inferences,
escalation rate). **Workspace/discovery value = out-of-scope for retrieval,
separate usability study** (claim currently a SPECULATION). **ADR =
EXPERIMENT REQUIRED** (all 4 seats).

**G5: 0 fabricated.** GraphRAG (arXiv:2404.16130) pre-verified; opposition
**self-retracted a deflection** ("operator's own notes" as a graph
alternative → credited the workspace value as a reason to *build/maintain*
the graph, not make it the default path). **Bolt FALSE 4/4** (label-
semantics, A-3 class 6th application — PASS gate vs EXPERIMENT REQUIRED;
adopted, the header already separates them). **Cheapest first step:**
calibration anchor (Candidate 1) + **pre-register the full protocol before
measuring** (experimental-reviewer's guard → decisive, not descriptive).
**Sub-arc holds:** 05→06→07→08; 08 (autonomy-bounding) fires next and must
report gain vs both the 06 principal and the dense-only floor.

**07 room archived, guard #8 = 4.** Next per the pre-registered order:
**08** (autonomy-bounding; G5 pre-verified, **21,562 chars — first
oversized charter, live-tests the `topic`-truncation driver fix**
`4900b74`). 5 remaining (08–12); the other 2 oversized (10/12) also
protected by the fix.



### Motion 06 — CLOSED (2026-12-10) — D3, draw #19 (0/0)

Motion 06 (D3, retrieval II.1): **BGE-M3 multilingual hybrid retrieval
(dense + sparse, RRF fusion, optional cross-encoder rerank) vs. dense-only
RAG** as the principal retrieval sub-architecture + comparator floor for
the downstream sub-arc (05 → 06 → 07 → 08). Run `01a26041-f571`.
**PASS (full, GATE).**

**Draw #19 = 0/0 (n=21, in_seat 21/21)** — driver + CLI agree.
**42.3 min / 25 posts / 54 calls / ~1.78M tok.**

**Verdict (two-gate provisional default, gated):** the room converged on a
**two-gate** decision structure — Gate 1 (fusion vs dense-only): **RRF
fusion (k=60) is the *provisional* default** (negligible cost, structural
lexical-stratum gap), **dense-only is the ablation floor** + automatic
fallback; Gate 2 (reranker add-on, bge-reranker-v2-m3 ~1.1 GB FP16): **no
reranker default before measurement** (confidence 0.50 both sides).
Metrics: F1a exact-hit rate S1 (exact-token)/S2 (romanization); Recall@50
S3–S5; F1b/F2/F3 thresholds pre-registered. **Infeasibility fallback**
(corpus <1000 or no S1/S2 in query log) activates *immediately without
further debate*. Per-stratum win/tie/fail map required; named knobs: RRF k,
reranker K, fusion method. **ADR = EXPERIMENT REQUIRED** (150-query
battery).

**G5: 0 fabricated.** BGE-M3 (arXiv:2402.03216) + MIRACL (arXiv:2210.09984)
pre-verified; the "sparse weights = no additional cost" model-card claim
verified in-run. Opposition **self-retracted 2 over-claims** ("three
artifacts" → two; "ongoing maintenance tax" → rare RRF-k re-tune).

**Bolt FALSE 4/6** (label-semantics, A-3 class 5th application — PASS gate
vs EXPERIMENT REQUIRED; adopted, the adjudication header already separates
the two). **Cheapest first step:** the 10-minute feasibility check
(corpus ≥1000 + ≥5 S1 + ≥5 S2) — the design's own escape hatch; if it
fails, the fallback activates immediately and the sub-arc floor is
dense-only. **Sub-arc dependency now explicit:** 07 (GraphRAG) + 08
(autonomy-bounding) must report gain vs **both** the 06 principal and the
dense-only floor (comparator-floor candidate, one-sentence ADR addition).

**06 room archived, guard #8 = 4.** Next per the pre-registered order:
**07** (GraphRAG vs plain RAG for local knowledge bases; G5 pre-verified,
20,920 chars — under cap, no truncation needed). All 7 remaining charters
(07–12) verified + G5 pre-verified; the 3 oversized ones (08/10/12) safe
under the `topic`-truncation driver fix `4900b74`.



### Motion 01 — CLOSED (2026-12-10) — D3, draw #18 (0/0)

Motion 01 (D3, agentic-architecture I.1, *first of the remaining letters*):
one shared substrate with per-mode configuration ("one substrate, per-mode
configuration") vs. two named architectures; thin (agent-loop default) vs.
thick (gated replan = the D3 format) for exploratory research modes. Run
`01a26008-e273`. **PASS (full, GATE).**

**Draw #18 = 0/0 (n=26, in_seat 26/26)** — driver + CLI agree.
**55.6 min / 30 posts / 56 calls / ~1.92M tok.**

**Verdict (settled):** the codebase is **one substrate, per-mode
configuration** — a *dial* of "how much structure the code imposes on the
plan," not a binary thick/thin choice. Operational rule: **thin is the
default for exploratory research modes** (structured termination event +
fire-and-forget replan log with category tag); **thick is opt-in for
structured meta-tasks** (the D3 debate format sits at the thick end).
Completion predicate at thin = a log statement, not a layer. The ADR
specifies thin **unconditionally**, with the audit-cost experiment as a
*note* (future work), not a gate (the affirmative revised its "conditional"
framing → "unconditional + note"; same operational outcome, lower cognitive
load).

**One open empirical question** (pre-registered, 4 conditions, NOT run):
does the thin operational surface reduce operator audit cost by a
measurable, sustainable margin vs. the untagged transcript? Conditions:
(1) per-run delta measured, (2) sustainable ≥5 days, (3) thick
step-count overhead quantified, (4) **absolute ceiling ≤30 min/10 runs**
(opposition 01a26027, accepted). One-week A/B, no new infrastructure.

**G5: 0 fabricated.** The sole cited external source — Anthropic *Building
effective agents* (workflow/agent taxonomy) — was verified in-run by the
experimental-reviewer (confounds acknowledged: single provider, not a
local-stack ablation). **Bolt TRUE 5/5** (1 non-blocking label-semantics
dissent, A-3 class — the gate framing minimizes the *substantive*
settlement; adopted: the architecture is recorded as settled, the
configuration A/B left open).

**Cheapest candidate follow-up (synthesizer, ordered by tractability):**
**Candidate 3 — the new-mode cost metric** (add a 4th task family, count
the lines; ≤50 + self-contained = "one substrate" empirically confirmed)
is a one-afternoon code change. Same class as the 18 orphan_ratio pre-gate:
the pre-declared rule is in the ADR; execution is an operator choice.
Candidates 1 (audit-cost A/B, one week) and 2 (volume-dependence, 20+
runs/day) are the other two.

**01 room archived, guard #8 = 4.** Next per the pre-registered order:
**06** (fire-ready, G5 pre-verified: retrieval/BGE-M3 vs dense RAG).
All 8 remaining charters (06–12) verified + G5 pre-verified; the 4
oversized ones (08/10/12) safe under the `topic`-truncation driver fix
`4900b74` (20 was the live proof).



### Motion 20 — CLOSED (2026-12-10) — D3, draw #17 (0/0) — CAPSTONE

Motion 20 (D3, Python sub-arc — **testing**, capstone of section V.1):
state-machine invariants + failure-sequence tests over line-coverage
maximization. **PASS (full, GATE).** **55.1 min / 25 posts / 41 calls /
~1.12M tok.** First draw on the fixed driver (oversized-charter topic guard,
`4900b74`). **Decision artifact (4/4 on the layered-scheme architecture):**
invariants ← 18/19 **declared contracts** (fidelity-checked, NOT
implementation-derived); generated transition tests as the discovery
instrument for pause/restart/retry/cancel interleavings; every found fault
locked as a deterministic regression; scheduled crash-recovery against the
**real** Postgres persistence substrate (co-equal tier); **coverage = floor
metric, never the objective**; calibration anchor = this stack's 5-state
lifecycle machine + DBOS persistence layer. **Opposition conceded its
bug-class-B category error** (strongest structural argument off the table).
**UNRESOLVED (narrowed to a label, not a shape):** generated sequence testing
vs hand-written multi-step regressions as *primary* for the current 5-state
machine — adjudicated by the pre-registered **compute-matched ablation** (10
seeded faults, 40h/arm equal time, 5 judge metrics NOT coverage%, pre-
registered falsification conditions). Refinement adopted (outcome b): fidelity
check necessary-but-not-sufficient (generation can still catch guard-level
bugs the implementation-derived invariant misses); derivation-source record
logs *which layer* caught each fault. G5: **0 fabricated** (Hypothesis / DBOS
durable-exec / architecture / 17–19 all auditor-CONFIRMED; 1 citation
`dbos-transact-rust` ARCHITECTURE.md flagged-unverified, severity low, claim
survives via independent DBOS architecture doc = the gate working).
**ADR status = EXPERIMENT REQUIRED.** **Bolt: agrees=TRUE** (5/5 supported; 1
non-blocking label-semantics dissent, already handled by the A-3/A-18/A-19
note — **first Bolt TRUE since 16**).

**PYTHON SUB-ARC COMPLETE:** 17 boundary → 18 lifetime → 19 recovery → 20
testing. **THE 20 NUMBERED MOTIONS (01–20) ARE NOW ALL FIRED + CLOSED.**
Next = the agentic-architecture / RAG / GUI group charters (01/06/07/08/09/
10/11/12 — all drafted + G5-pre-verified + verbatim-audited + fire-ready) and
the lettered dossiers. 20 room archived, guard #8 = 4. All 20 numbered
charters (01–20) drafted + verified (motion
strings verbatim vs dossier; 06 en-dash corrected to match dossier exactly)
+ committed. **Verbatim integrity audit (2026-12-10, full, lane-safe):**
all 20 charter `## Motion` strings re-checked against the dossier
(`docs/research/agora-20-local-ai-debate-topics.md`) `Motion:` lines.
**16/20 strictly verbatim** (dossier core contiguous in the charter):
01/02/03/04/05/06/07/08/09/10/11/12/13/14/16/20. **4 are faithful
ADDITIVE expansions** (all already-fired, so the record is unaffected):
15 (+1 word "own"), 17 (rephrased into the operator-should-prefer-X-over-Y
frame), 18 (+ "in the local python stack" scope + operational parentheticals),
19 (+ same scope qualifier + parentheticals) — each semantically identical
to the dossier motion, an elaboration not a divergence; no patch needed.
**All 9 upcoming fires (01/06/07/08/09/10/11/12/20) are verbatim-clean.**

**G5 pre-verification (2026-12-10, pre-fire, lane-safe):**
20 and 01 web-verifiable evidence items all resolve to **primary sources**
— 01 item 1: Anthropic *Building effective agents* (anthropic.com/research/
building-effective-agents; workflows = "LLMs and tools orchestrated through
predefined code paths" vs agents = dynamic model-directed); 20 item 1:
Hypothesis *Stateful tests* docs (hypothesis.readthedocs.io/en/latest/
stateful.html; rule-based state machines / `RuleBasedStateMachine` generate
action *sequences* with minimized reproductions); 20 item 2: DBOS *How to
test the reliability of durable execution* (dbos.dev/blog/how-to-test-
durable-execution; "heavily rely on chaos testing" for Postgres-backed
workflows); 01 item 2 prescriptive-workflow framing = interpretive (already
confound-hedged in the packet, not a hard primary claim). Items 3–4 in both
charters are repo-self-referential (17–19 declarations; live execution core)
= no web dependency. **Both 20 + 01: G5 pre-verified, 0 fabricated** at
pre-fire; remaining evidence items are live-code ground-truth (the room's
job, per the ADR-0080 search rule).

**G5 pre-verification, round 2 (2026-12-10, lane-safe):** all 7 remaining
charters 06/07/08/09/10/11/12 — web-verifiable items resolve to primary /
authoritative sources: 06 A = BGE M3-Embedding (arXiv 2402.03216); 06 B =
MIRACL (arXiv 2210.09984); 07 A = GraphRAG "From Local to Global" (arXiv
2404.16130 / Microsoft Research); 08 A = context-engineering / JIT retrieval
(e.g.-level, illustrative, not a hard claim); 08 B = Agentic RAG survey
(arXiv 2501.09136); 09 A / 10 A = Amershi *Guidelines for Human-AI
Interaction* (CHI 2019, DOI 10.1145/3290605.3300233); 09 B = *Designing
meaningful human oversight in AI* (ResearchGate); 10 B = *Design Principles
for Human-Agent Interaction*; 11 A/B = progressive disclosure (established
HCI pattern); 12 A = user-controlled intent layers / Human Context Protocol
(personalization-governance). Items 3–4 in each are repo-self-referential
(05–07 local anchors; live corpus / run data / tool records) = no web
dependency. **All 7: G5 pre-verified, 0 fabricated** at pre-fire. With 20 +
01, **every fire-ready charter (01–20 except the closed subset) now has its
web-verifiable evidence pre-verified to primary sources** before its draw.

Series note from 02's artifact: the compute-matched ablation
(advisory-independence vs debate-from-start) is queued as a follow-up
experiment, not in the motion queue — needs a thin harness (arm
parameterization + pre-registered manifest + compute-matching + MES/DER
scorer); the sealed-via-platform-change arm is separate product work
(context-loader visibility scoping).
