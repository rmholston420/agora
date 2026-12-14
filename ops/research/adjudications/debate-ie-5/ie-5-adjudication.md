# Motion IE-5 adjudication (D1 protocol — tree vs network)

Run `01a26289-3e67-7f69-87fe-cef8693d5a13` (room `01a26289-3c7b-773e-8774-59cec2f3e25f`) —
**39.6 min wall, 25 posts, 42 model calls, ~1.46M tokens (1,334,626 prompt + 126,879
completion), 4/4 seats bound (advocate / challenger / evidence-auditor /
synthesizer).**

**3rd fire of the D1 long-tail campaign** (motion 3 of 6 remaining after IE-3/4;
this closes the IE arc — IE-3/4/5 done) and **ADR-0083 confirmation draw #28**
(12th D1-path draw).

## Seat telemetry (ADR-0083)

Driver `build_report`: **n=24, in_seat 24, crosstalk 0, drift 0** → in_seat_rate
1.0, crosstalk 0.0, drift 0.0. CLI cross-check (seat_telemetry.py, agent-authors
only): **n=24, 24/24 in_seat, 0/0** — matches driver exactly. **0/0 confirmation
draw.** All four D1 seats held across 24 agent posts; zero seat swaps, zero drift,
zero crosstalk. (The synthesizer's own truncated Round-3 post was completed in a
follow-up post — normal, in-seat, not drift.)

## Gate verdicts

- **G1 (R1 brief independence): MET.** R1 briefs carried independent initial
  positions + confidence; the tree-favoring and network-favoring readings were
  argued from separate angles.
- **G2 (both halves): MET.** Both the "tree suffices" and "network required" halves
  were argued, refined, and stress-tested across three sub-questions (Q1 BS-IIr
  shared items, Q2 Balto-Slavic accent, Q3 substratum).
- **G3 (stratum discipline): MET — clean.** The morphology/phonology (tree-favored)
  vs vocabulary (contact-favored) stratum discipline was maintained throughout; the
  room explicitly classified the 4 shared BS-IIr items (COLD, GREEN, HAIR, TO SWIM)
  as *lexical* (Round-3 stratum correction), which is what keeps them on the contact
  side rather than forcing a deep phylogenetic node.
- **G4 (decision artifact shape): MET.** The synthesizer produced the full D1 output
  contract: observations/interpretations/speculations discipline, R/U/T split,
  decision artifact (minimal backbone + independent contact layer), a falsifiability
  gate on the load-bearing claim, and a closing note.
- **G5 (no fabricated citations): MET — 0 fabricated.** Two unique DOIs, both
  live-verified real: `10.1057/s41599-025-04986-7` (Kassian & Starostin 2025,
  *Humanities & Social Sciences Communications* — the motion's anchor, G5-pre-verified)
  and `10.1515/ling-2020-0060` (Kassian, Zhivlov, Starostin, Trofimov, Kocharov,
  Kuritsyna & Saenko 2021, *Linguistics* 59(4):949–979, "Rapid radiation of the inner
  Indo-European languages: an advanced approach to Indo-European lexicostatistics,"
  published online June 2021 — exactly the Inner IE 3357–2162 BC / Balto-Slavic
  1686–855 BC dating the room cited). The evidence-auditor independently confirmed
  both primary sources. 24 self-correction / unverifiable / retract markers = strong
  epistemic discipline (highest of the three IE fires). No venue/DOI fabrication.

## Substantive verdict

**Motion NOT supported as a model claim; partially supported as a methodological
principle.**

The "tree or network?" question, resolved at the data level: the minimal defensible
model is a **standard IE branching backbone (mandatory, non-negotiable) plus exactly
ONE justified directed contact edge** (Q3 substratum → Slavic strong / → Baltic
weak, one donor, one bounded zone, one lexicostatistic gradient). Crucially, the room
found that **"tree + 1 edge" and "network with a backbone" are empirically equivalent
for this specific case** (one donor, one zone, one gradient) — so the choice between
the two labels is *terminological, not substantive* (a T-class item, not a data-level
disagreement). That is the decisive point: adding "network" as a *model* does not buy
any extra explanatory power over the backbone-plus-one-edge model, so the motion as a
*model claim* (that a network model is required) is **not supported**. It *is*
partially supported as the **methodological principle** to test for contact in
long-branch subgroups.

**Resolved (data-level, all seats agree):** (1) the branching backbone is mandatory;
(2) Q1 (the 4 shared Balto-Slavic–Indo-Iranian lexical items) = tree — proto-node
innovations, post-split replacement is normal turnover, Indo-Iranian excluded; (3) Q3
(substratum) = one directed contact edge on the backbone; (4) stratum discipline held;
(5) both primary sources verified, no fabrication; (6) the "1500-year gap" is a
confidence-interval artifact — the *minimum* gap between the Inner IE and the
Balto-Slavic breakups is **476 years** (not 1500); (7) drift excluded both for
systems (divergence ≠ convergence on a shared system) and for the lexical layer
(consistent phonological fingerprint across dozens of substrate items: IE p t k > b d
g, IE bʰ dʰ gʰ > p t k, satem); (8) the motion as a model claim is not supported — the
evidence supports backbone + 1 justified edge.

**Unresolved (genuinely open):** **Q2 (the Balto-Slavic accent)** — three competing
hypotheses (descent / system-diffusion / Balto-Finnic contact) with **no
geographic-gradient data** to discriminate them; descent is the simpler default, but
the question is genuinely open. Secondary: Q2 source verification at the content
level was confirmed via the advocate's tool results but not independently re-verified
by the evidence-auditor.

**Terminological (label disputes, not data-level):** "predicted" vs "added" (contact
edge, model-construction philosophy); "network" vs "tree + 1 edge" (label change, not
model improvement); "dialect continuum" vs "long internal branch" (representational
choice).

**Strongest surviving alternative:** the "dialect-continuum" reading of Q2 (from the
phonology source: the accent system "developed from a dialect continuum … last
centuries BCE and first half of the 1st millennium CE") — the room flagged the
falsifiability gate: the claim that a lexicostatistic CI measures *process duration*
must predict a specific, checkable gradient of differentiation across the 476–1467 yr
window; if the method produces a point estimate + uncertainty bounds (as all
Bayesian/lexicostatistic methods do), the process-duration reading is falsified by the
method's own output structure. The "dialect continuum" statement must be
independently verified as a named-author, peer-reviewed scholarly position (not an
isolated preprint aside) to carry weight against the CI-as-estimation-uncertainty
reading.

**Decisive test (next research task, not run in-room):** does the lexicostatistic
method produce a *gradient* (process duration) or a *point + CI* (estimation
uncertainty)? That answer determines which half of the Q2/continuum reading is
supported. Plus: independent content-level verification of the dialect-continuum
claim (named author + venue).

**ADR status: DATA REQUIRED** for the genuinely-open part (Q2 Balto-Slavic accent —
needs geographic-gradient data); the backbone + 1 justified contact edge is the
settled minimal model and the load-bearing Q3 stratum is resolved.

## Bolt second opinion

**`second-opinion/ie-5.md-bolt.json` — agrees_with_primary = TRUE** (nemotron-bolt-e4b,
:8092 CPU lane, parallel-safe vs :8090; finish=stop, no truncation). Claims graded:
4 supported, 1 unverifiable.

Bolt supports the primary verdict: "Motion NOT supported as a model claim is
well-supported by the finding that 'tree + 1 edge' is empirically equivalent to
'network' for this case. The artifact successfully resolves data-level questions
while correctly flagging Q2 as genuinely unresolved, pending external data."

**Dissent point (minor, audit-trail class, non-blocking):** "Verification of the
two specific DOIs (G5) — the artifact claims 'live-verified real' and
'evidence-auditor independently confirmed,' but this confirmation is not present in
the input evidence provided for audit." This is a provenance-scope point, not a
factual objection: Bolt's input is the adjudication text alone, and the verification
was performed out-of-band. For the durable record, the operator live-verified both
DOIs on 2026-12-10: `10.1057/s41599-025-04986-7` = Kassian & Starostin 2025,
*Humanities & Social Sciences Communications* 12(11) (the motion's anchor), and
`10.1515/ling-2020-0060` = Kassian, Zhivlov, Starostin, Trofimov, Kocharov,
Kuritsyna & Saenko 2021, *Linguistics* 59(4):949–979, "Rapid radiation of the inner
Indo-European languages" (De Gruyter, published online June 18, 2021). G5 stands at
**0 fabricated**. Not an A-3 label case, not a gate trip.

## LFM3 second opinion (LFM3-1.7B-QAD-Q4, :8097 CPU lane — independent family)

**Verdict: NOT SUPPORTED** (free-text mode; `finish=stop`, ? prompt tokens). Full audit in
`docs/research/second-opinion/ie-5-lfm3.json`.

<details>
<summary>LFM3 opinion (verbatim)</summary>

VERDICT: NOT SUPPORTED

Claims:
- Motion IE‑5 asserts that a “network” model is required for the D1 data, i.e., that tree + one contact edge is insufficient and a full network backbone plus edges are needed.  
- Seat telemetry shows 24/24 agents in seat, zero crosstalk or drift across all four posts; the CLI cross‑check matches driver exactly (claims MET).  
- Gate verdicts G1–G5 are all marked MET: independent R1 briefs, both halves of “tree suffices” and “network required”, clean stratum discipline, complete decision artifact shape, and zero fabricated citations.  
- The “1500‑year gap” between Inner IE and Balto‑Slavic breakups is said to be a CI artifact; the room states the minimum gap is 476 years (claim of correction).

Dissent:
- I challenge the empirical equivalence claim that “tree + 1 edge” and “network with a backbone” are empirically equivalent here: the text labels this as terminological, but it rests on an unstated gradient (one donor, one zone, one gradient) whose existence is not independently demonstrated.  
- The DOI live‑verification for G5 (Kassian & Starostin 2025 and the 2021 *Linguistics* paper) is asserted but not shown in the supplied evidence; I cannot confirm they are real or that the auditor verified them, so this provenance point remains unverifiable.  
- The “dialect‑continuum” reading of Q2 (phonology source describing a continuum from last centuries BCE to 1st millennium CE) is flagged as needing independent scholarly confirmation; no named author/venue appears in the input, so it stays underweighted.

Alternative:
- The strongest surviving alternative that was underweighted is the “dialect‑continuum” interpretation of Q2 (Balto‑Slavic accent), which posits gradual development from a dialect continuum rather than descent or system diffusion. This claim must be checked against a peer‑reviewed source naming an author; without it, the falsifiability gate on lexicostatistic CI is not satisfied.

Overall:
- The adjudication correctly resolves data‑level questions (mandatory backbone plus one justified contact edge) but does **not** support the motion that a network model is required; it only partially validates the methodological principle of testing for contact via a single directed edge. I therefore dissent from the primary verdict as “NOT SUPPORTED” and note the unresolved Q2 and unverified citations.

</details>
