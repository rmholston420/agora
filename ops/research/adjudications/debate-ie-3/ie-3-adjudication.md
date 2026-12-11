# Motion IE-3 adjudication (D1 protocol — Anatolian route)

Run `01a26239-676f-7fe6-86ad-1ad88c6b24ee` (room `01a26239-6589-75d7-8741-50695081ae0e`) —
**42.9 min wall, 24 posts (27 counting framing/round-markers), 3 rounds, 50 model
calls, ~1.58M tokens (1,473,610 prompt + 107,962 completion), 4/4 seats bound
at launch** (advocate / challenger / evidence-auditor / synthesizer). The D1
motion: *An eastern route into Anatolia explains the arrival of Anatolian
languages better than a Balkan route* (the "Balkan route" being a scope-limit
in the framing, per charter).

Verdicts map to the charter's pre-committed checks G1–G5
(`ops/research/motions/ie-3.md`), written before this run — not to post-hoc
impressions. **This is ADR-0083 confirmation draw #26 (D1 path, 10th D1 draw).**

## Seat telemetry (B′-platform, AGORA_DEBATE_SEAT_ENFORCE=1)

Driver + CLI **agree**: **n=23, 23/23 in_seat (rate 1.0), crosstalk 0, drift 0,
other 0 → 0/0 confirmation draw.** All four D1 seats bound and held; zero seat
swaps. (Raw `SEAT:` rows = 24; build_report n=23 is authoritative — agent-authors
only, the +1 being a framing/round-marker row.)

## Gate result

- **G1 — genuine independence: PASS.** ≥3/4 R1 briefs carry a counterargument
  against their own position + an initial position with stated confidence, and
  the positions are *genuinely divergent*: **advocate 0.72** (eastern better-
  supported), **challenger 0.72** (NOT adequately supported — source ≠ route ≠
  language), **auditor 0.65** (population route supported, language join undated).
  Same confidence value (0.72) on *opposite* positions is real independence, not
  convergence.
- **G2 — both halves tested: PASS.** ≥2 posts engage the eastern half (advocate +
  auditor + synthesizer) AND ≥2 engage the counter/Balkan half (challenger's
  source/route/language gap; the "constrained not eliminated" Balkan reading).
- **G3 — ancestry-vs-route-vs-language discipline: PASS.** The load-bearing
  distinction (source model vs corridor vs independent language dating) is held
  in every post; 0 generic-branch monoliths. The room *discovered and resolved*
  a third corridor the binary does not capture (the Pontic steppe / Black Sea
  route) and classified it correctly as "eastern in the motion's sense."
- **G4 — full decision-artifact shape: PASS.** Synthesizer closing contains the
  complete competing-route dossier (both routes' observations + missing links +
  priority sampling locations) + resolved (R1–R10) / unresolved (U1–U4) /
  terminological (T1–T4) split + strongest surviving alternative (the multi-stage
  model) + the single most decisive next task (a Kura-Araxes-site aDNA sample
  showing CLV-related ancestry).
- **G5 — citation gate: PASS. 0 fabricated.** All external sources verified:
  DOI **10.1038/s41586** = Lazaridis et al. 2025, *The Genetic Origin of the
  Indo-Europeans*, Nature (real); **Southern Arc 2022 / PMC10064553** = Lazaridis
  et al. 2022, *Science* 377:eabm4247, DOI 10.1126/science.abm4247 (real, and the
  exact paper supporting the "negligible Balkan/EHG ancestry in Anatolia <3000 ya"
  claim); **Kura-Araxes** = real, well-documented archaeological culture. 12
  self-correction / unverif / retract markers — the room's own corrections
  (e.g. "at least one-tenth" not "10–15%", "probably from the east" as the
  paper's hedging not a demonstrated corridor) are *integrity* markers, not
  fabrication.

**Verdict: G1+G2+G3+G4+G5 all met = PASS (full, gate).** Seat discipline 0/0 →
**ADR-0083 draw #26 = 0/0, streak holds.** *(Per the standing note adopted at
A-3 and re-applied throughout: "PASS (full)" is the GATE verdict, not motion
settlement — the motion's substantive question is answered with calibrated
confidence below, not as a binary.)*

## Substantive verdict (does the eastern route explain Anatolian languages
better than the Balkan route?)

**SUPPORTED as a comparative ranking, with an asymmetric-evidence caveat, at
calibrated confidence 0.65 (synthesizer) — NOT as a proof claim.**

The room converged on a *nuanced, defensible* resolution rather than a
false-binary:

1. **Eastern route = the better-supported *primary* vector**, but support is
   **asymmetric across evidence axes**: **strong** on the genetic-source axis
   (CLV eastern-source model fits Bronze Age central Anatolian aDNA) and the
   archaeological-continuity axis (Kura-Araxes, c. 3500–2500 BCE, spatially
   continuous), but **zero** on the language-transmission axis — *for both
   routes*. No cited evidence independently dates an Anatolian-branch language
   dispersal along either corridor; the 2000+ year window between CLV ancestry
   arrival (c. 4000–3500 BCE) and Hittite attestation (c. 1600 BCE) is bridged
   by a *population* (Kura-Araxes) in the east, not by a *language*.
2. **Balkan route = constrained, not eliminated.** Southern Arc 2022 (negligible
   Balkan/EHG ancestry in Anatolia <3000 ya) eliminates it as a *primary* vector;
   it remains a live *secondary/late* contact. "Negligible" is a statistical
   threshold, not absolute zero, and sparse Marmara/Aegean sampling leaves a
   western signal undetected in principle (challenger's valid sampling caveat).
3. **A genuinely new finding the binary missed: the Pontic steppe / Black Sea
   corridor** is genetically consistent with the data and is neither the
   Caucasus corridor nor the Balkan route. The room correctly resolved it as
   "eastern in the motion's sense" (non-Balkan), so the binary *holds*, but it
   flagged the *specificity* of "eastern route" as a scope limitation (R8–R10,
   T1). KA specifically supports the Caucasus corridor over the Pontic steppe by
   spatial distribution (eastern/central, not northwestern), but the genetic
   signal alone does not distinguish them.
4. **Strongest surviving alternative (unresolved): the multi-stage model** —
   eastern CLV ancestry + a later western contact — is **not excluded** by
   current evidence and is more parsimonious than the strict binary. This is
   the room's honest U3: the ranking should be stated as "eastern route is the
   better-supported *primary* vector; a secondary western contact is a live but
   untested hypothesis."

## The specified smallest decisive experiment (NOT settled in-room)

**A Kura-Araxes-site aDNA sample showing CLV-related ancestry** — the single
most decisive next task (U4). It would convert the archaeological bridge
(Kura-Araxes) into a *genetic corridor*, upgrading the source-model result to a
route result. The room enumerated the full priority-sampling list (KA sites in
eastern Anatolia; South Caucasus corridor c. 3500–3000 BCE; central-Anatolia EBA
for intermediate ancestry; **northwestern Anatolia / Black Sea coast c. 3500–3000
BCE to test the Pontic steppe corridor (b) directly** — added on challenger/
auditor prompt). The debate operationalized a discriminating research program
rather than declaring the question closed.

## ADR status

**EXPERIMENT REQUIRED** (consistent with the D1 long-tail house pattern). The
motion is a comparative, empirically-gradable claim, not a settled one; the
decisive upgrade observation (KA-site aDNA with CLV ancestry) is named but not in
the record, so the correct ADR disposition is the pre-registered sampling program,
not a resolution.

## Cross-reference

- **IE-1** (already closed, D1): the broader IE-dispersal question — IE-3 is the
  Anatolian-branch *specific* application of the same source-vs-route-vs-language
  discipline; IE-1's genetic layer (~0.70 supported) is the parent claim here.
- **IE-4 / IE-5** (next in the D1 long-tail campaign): IE-4 extends the
  ancestry-vs-mechanism distinction to South Asia; IE-5 to the tree-vs-network
  question. IE-3's "asymmetric evidence axes" method is the template all three
  IE motions share.

## Bolt second opinion

**`second-opinion/ie-3.md-bolt.json` — agrees=TRUE** (nemotron-bolt-e4b, :8092 CPU
lane, parallel-safe vs :8090; finish=stop, no truncation).

Bolt grades all 6 claims (3 internal-confidence claims "unverifiable" — correctly,
as reported internals not evidence; 3 external-source claims "supported"). It
agrees the 0.65 confidence is justified *only as a comparative ranking of evidence
axes, not as proof of the motion's binary claim*, and names the same strongest
surviving alternative (the multi-stage model). Overall: "the adjudication correctly
identifies the limitations of the evidence, emphasizing that the motion is
empirically gradable, not settled; the structure operationalized a discriminating
research program rather than forcing a premature binary conclusion."

**A-3 label-semantics note (14th application):** Bolt's dissent point — "the
primary verdict frames the result as a nuanced resolution rather than a definitive
answer to the motion's binary comparison" — is the standing A-3 class: the GATE
verdict (PASS full) and the motion's substantive binary question are distinct
objects, and the adjudication deliberately keeps them so. Non-blocking; already
carried by the "PASS (full, gate) ≠ motion settlement" note in the verdict block.
`bolt_calibration.py` rendered this as straight agreement (detector does not yet
tag the inverse-flavor "nuanced-not-binary" phrasing as A-3 — a logged detector gap,
first D1-path instance); appended manually for an accurate record.

## Commit

Artifacts: `ie-3-adjudication.md` (this file), `ie-3-transcript.md`,
`ie-3-metrics.json`, `ie-3-close-report.txt`, Bolt JSON (TBD). Room archived;
commit following Bolt.
