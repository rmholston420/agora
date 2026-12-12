# Uralic adjudication (origin-debate series, motion 1 — DEEP arm)

Run `01a26b05-bfe9-7659-84ac-97b19546f328` (room `01a26b05-bdea-7a4c-823b-4dc780bdb489`),
launched 2026-12-12 15:07 UTC, completed 18:58 UTC.

**Wall 10,060.6 s ≈ 167.7 min** (deep ceiling 25,200 s — 37% consumed).
73 posts, 146 model calls, **4,680,906 total tokens** (4,354,571 prompt +
326,335 completion — driver metrics bundle, authoritative).
Arm: `deep` — the series' first full-spec 6-seat × 5-round + final debate
(first successful fire after the 2/6-seat post-mortem; fanout fix verified
in-flight, see `docs/research/origin-debates/uralic-postmortem-2of6-seats.md`).

**Seat telemetry (driver + CLI cross-check agree, MUST-match holds):**
n=66, in_seat=66 (rate 1.0), crosstalk=0 (0.0), drift=0 (0.0). All six
seats authored: advocate-a 19, advocate-b 17, advocate-c 18,
linguistics-auditor 6, archaeogenetics-auditor 4, judge 2 (opening + final
synthesis). A clean full-spec deep debate: 6/6 seats, zero crosstalk,
zero drift.

## Gate results (charter rubric + non-negotiable limits, written pre-run)

**G1 (all six seats engaged, in-role): PASS.**
Seat telemetry in_seat=1.0 across n=66 agent posts; CLI cross-check
identical. No seat spoke out of role (crosstalk=0), none drifted from its
mandate (drift=0). The three advocates shared the investigator role but
held distinct bound seats and distinct model positions (Lena / West
Siberian formation / East-corridor decoupling) — the deep-arm crosstalk
guard keyed on the unique bound seat, and it held.

**G2 (non-negotiable inference limits held): PASS.**
- No language identification from ancestry alone: the judge's final verdict
  is explicitly the ASYMMETRY claim ("more securely than it identifies the
  location where Proto-Uralic formed"), and the judge rejected the
  inverse overclaim throughout.
- Deeper prehistory vs. last common ancestor vs. early branches: tracked
  separately; the judge names "the coupling question" (did the specific
  ancestry carry the specific language?) as unresolved pending
  Volga-Kama 3,000–2,500 BP data.
- Climate hypotheses kept separate from demonstrated chronology.
- No ancestry-trail→linguistic-label collapse: A's "Lena basin"
  specificity COLLAPSED in-round precisely on the "model output, not a
  genealogy" audit — the limit the charter existed to enforce.

**G3 (discriminating pressure, not parallel monologues): PASS.**
The judge's round-4 synthesis is an adversarial-tracking record: four
claims SURVIVED (multi-source Seima-Turbino structure; the CANNOT list for
the 16 individuals; the linguistic non-discrimination verdict; the motion's
core asymmetry), five COLLAPSED or were weakened (A's Lena specificity,
A's Grünthal-clause tilt, B's morphological-integration test — not
operational, C-4a bidirectionality, the clean single-wave transport
reading), three questions remained an EMPIRICAL impasse (coupling,
formation event, decoupling) — each with a named pending test. 17
self-correction / unverif / retract markers in the transcript (G5).

**G4 (mandatory evidence ledger + deliverables): PASS.**
All per-model deliverables present in the synthesis: parallel demographic
+ linguistic timelines; Indo-Iranian loanword-layer audit (linguistics
auditor: shallow, one-directional, uniformly adapted loan layer; core
regular, no koiné signature; verbatim Grünthal-clause check →
relational-temporal negative, not a community-coherence claim); the 16
Seima-Turbino individuals' can/cannot list (the structural backbone of
C's decoupling claim, independently confirmed); best-supported corridor
with remaining alternatives and change-of-result evidence.

**G5 (citations + self-corrections): PASS.**
G5 scan: unique citations incl. 10.1038/s41586 (Zeng et al. 2025, the
motion's anchor), 10.1016/j, 10.1075/dia; 17 self-correction / unverif /
retract markers; venue-citation manual-confirm: none pending. No
untraceable citation found in the synthesis.

## Verdict

**Agora (judge): SUPPORTED.**
> "Yakutia_LNBA-related ancestry identifies an eastern demographic
> precursor to Uralic expansion more securely than it identifies the
> location where the reconstructible Proto-Uralic language formed."

Corridor (final): **East Siberia (broadly, incl. Lena basin region) →
Altai-Sayan → West Siberia (Ob-Yenesei interfluve) → Volga-Kama** — a
constraint, not a pinpoint; Volga-Kama a later dispersal hub, not a
homeland claim. Model ranking (record, not winner): C fewest unsupported
assumptions; B most falsifiable, least confirmed; A only positive
demographic vector, specificity collapsed, coupling unconfirmed. "No model
is refuted. No model is confirmed… the evidence constrains all three but
does not discriminate among them."

**Gold standard (Perplexity Deep Research): motion accepted narrowly.**
Same asymmetry ("different confidence levels of demographic and linguistic
conclusions"); "no decisive winner" between Lena-basin last-common-language
origin and deeper-eastern-precursor + western common-language formation;
rejected overclaim: "the 2025 genomes conclusively locate Proto-Uralic in
Yakutia."

**Convergence: STRONG.** Both reached the same verdict on the same
motion, with the same strongest-supported proposition (eastward-origin
ancestry moved west, robustly associated with Uralic population history),
the same rejected overclaim, and the same most-useful next test (chronology
across the Lena–Kansk–Altai–West-Siberian corridor that separates early
ancestral movement from later common-language formation, integrating
Indo-Iranian loan layers + branch distributions + dated samples).
Agora's deep arm added three things the 3-member Council did not:
(a) explicit per-claim survival/collapse tracking under adversarial
pressure, (b) the CANNOT list as a first-class deliverable, and
(c) an empirical-vs-logical-impasse distinction with named pending tests.

## Findings for the record

- **F-1 (deep-arm quality):** the 6-seat deep arm produced a
  materially richer adjudication than the 4-seat series standard —
  the adversarial tracking survives the record in the transcript, and
  seat hygiene was perfect (1.0/0.0/0.0). The fanout fix
  (`c3deaa8`) + 7h ceiling (`e98c7e3`) are the durable config.
- **F-2 (pacing):** 2.8h actual vs ~5.5–6h projection — the deep ceiling
  (7h) had ~2× headroom; 25,200 s stays the right default (context
  growth was milder than projected, but a single slow round would have
  consumed the margin).
- **F-3 (supervisor):** the serialization supervisor verified this run
  automatically (rc + completed + 6/6 seats + archived) and chained to
  motion 2 after a fail-closed stop on a motion-name typo (fixed
  `3d753a3`) — the first supervised hand-off in the series.

## Bolt second opinion

(`docs/research/second-opinion/uralic-origin-bolt.json`, nemotron-bolt-e4b @ :8092,
2,830 tokens, 2026-12-12 14:20 EST / 19:20 UTC — fired in parallel with the
Yeniseian debate on the CPU lane, zero :8090 contention)

**Verdict: AGREES with the primary verdict (`agrees_with_primary_verdict: true`).**

> "The adjudication process demonstrated high internal rigor, meeting all
> stated process gates (G1-G5) and achieving convergence on the core
> asymmetric finding. The verdict correctly reflects the evidence
> constraints: strong demographic vector, but unconfirmed
> linguistic/locational origin."

- Claim grades: all core claims `supported` (incl. G4 CANNOT list —
  "the list was a deliverable and independently confirmed").
- Confidence: the SUPPORTED confidence is justified by internal process
  checks (G1–G5) + the direct judge quotation; factual accuracy of the
  underlying claims "cannot be assessed without the cited evidence
  itself" — a fair methodological caveat, not a dissent.
- **Dissent point (1):** "The verdict relies heavily on the 'asymmetry'
  of confidence rather than a definitive resolution of origin… framing
  this as a 'SUPPORTED' motion risks implying a conclusive finding,
  whereas the text notes 'No model is refuted. No model is confirmed.'"
  → **Action: none required.** The adjudication text already carries the
  asymmetry framing verbatim from the judge (SUPPORTED = the motion as
  worded, which IS the asymmetry claim — "more securely than it
  identifies the location where Proto-Uralic formed"), and the findings
  section records "No model is refuted. No model is confirmed." The
  dissent is a reading note on label semantics, not a contradiction of
  the record. Per the Bolt calibration rule, an agreeing draw with a
  documented reading-note dissent closes without code-level attribution.
- Strongest surviving alternative (Bolt): "a more balanced constraint,
  rather than East Siberia being a broad corridor leading to
  West Siberia/Volga-Kama" — consistent with the adjudication's own
  "constraint, not a pinpoint" corridor language.

**Bolt tally for motion 1: AGREES (1/1).**
