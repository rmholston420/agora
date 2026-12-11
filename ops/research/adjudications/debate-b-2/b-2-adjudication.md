# Motion B-2 adjudication (D1 protocol — one origin of Mahāyāna?)

Run `01a262b2-75db-79a6-83f1-9f2e84a69a08` (room `01a262b2-73f3-76d7-878d-9619ef5e80e9`) —
**40.6 min wall, 24 posts, 57 model calls, ~1.88M tokens (1,760,690 prompt + 118,973
completion), 4/4 seats bound (advocate / challenger / evidence-auditor /
synthesizer).**

**4th fire of the D1 long-tail campaign** (motion 4 of 6; B-2 is the first of the
three B-motions) and **ADR-0083 confirmation draw #29** (13th D1-path draw).

## Seat telemetry (ADR-0083)

Driver `build_report`: **n=23, in_seat 23, crosstalk 0, drift 0** → in_seat_rate
1.0, crosstalk 0.0, drift 0.0. CLI cross-check (seat_telemetry.py, agent-authors
only): **n=23, 23/23 in_seat, 0/0** — matches driver exactly. **0/0 confirmation
draw.** All four D1 seats held across 23 agent posts; zero seat swaps, zero drift,
zero crosstalk.

## Gate verdicts

- **G1 (R1 brief independence): MET.** R1 briefs carried independent initial
  positions + confidence; the pluralism and founding-movement readings were argued
  from separate angles.
- **G2 (both halves): MET.** Both the "no single origin" (pluralism/distributed) and
  "single founding movement" halves were argued, refined, and stress-tested across
  four evidence dimensions (literary / doctrinal / devotional / institutional).
- **G3 (evidence-tier discipline): MET — clean.** The O/I/S layered map kept
  observations (citation-verified) separate from interpretations (contested vs agreed)
  and speculations (untested). The room explicitly tagged each dimension's
  discriminative power and noted where evidence was weakest.
- **G4 (decision artifact shape): MET.** The synthesizer produced the full D1 output
  contract: layered evidence map, 9/4/2 resolved/unresolved/terminological split,
  dimension-by-dimension discriminative table, decisive-tests summary, and a
  verification-update correction at the close.
- **G5 (no fabricated citations): MET — 0 fabricated.** The close report found no
  DOI strings in-room (the room cited by author/venue/page, not DOI), so the venue
  claims were verified live by the operator on 2026-12-10:
  - **Allon 2019, JIABS 42:1–46** — "A Unique Gāndhārī Monastic Ledger Recording
    Gifts by Vima Kadphises (Studies in Gāndhārī Manuscripts 2)," *JIABS* 42:1–46 —
    **VERIFIED real** (the room's evidence-auditor independently confirmed it in-R5b).
  - **Salomon 2021, JIABS 44:355–401** — "New Biographies of the Buddha in Gāndhārī
    (Studies in Gāndhārī Manuscripts 3)," *JIABS* 44:355–401, DOI
    10.2143/JIABS.44.0.3290296 — **VERIFIED real** (the room's evidence-auditor had
    correctly flagged this one as *unverified* in-room; the operator resolved it
    post-run — the room's caution was correct, and the citation turned out to be real
    at exactly the cited venue/volume/pages).
  - The motion's anchor (Salomon, "How the Gandhāran Manuscripts Change Buddhist
    History," *Lion's Roar* essay) was G5-pre-verified real.
  - **22 self-correction / unverifiable / retract markers** = strong epistemic
    discipline; the room's explicit "Salomon 2021 UNVERIFIED" tag is a textbook
    example of the evidence-auditor doing its job, not a defect.
  - No venue/DOI fabrication. **G5 = 0 fabricated.**

## Substantive verdict

**Pluralism (no single founding program) is the better-supported model by a narrow
margin — confidence 0.58–0.62 — with the structural one-region limitation as the
central feature of the evidence, not a footnote.**

The four evidence dimensions, scored by the room for discriminative power:

| Dimension | Origin signature | Model fit | Discriminative power |
|---|---|---|---|
| Literary | Sūtra genre in Gāndhārī; co-located with non-Mahāyāna; textual plasticity | MODEL-NEUTRAL | LOW |
| Doctrinal | Bodhisattva aspiration + prajñāpāramitā co-located with literary form | SLIGHTLY FAVORS CLUSTERING | LOW–MODERATE |
| Devotional | Relic deposits, stūpa patronage; regionally specific; patronage-driven not text-driven | WEAKLY DISCRIMINATING | MODERATE (most discriminating IF a comparative survey confirms structural independence) |
| Institutional | Dharmaguptaka; no separate saṅgha; embedded; multiple settings within one region | MODEL-NEUTRAL | LOW |

**No dimension cleanly discriminates.** The mixed, undifferentiated corpus across
multiple settings is the pivotal contested observation: the advocate reads it as
favoring *distributed development*; the challenger reads it as the expected output of
a *founding group working through existing channels* (a founding movement need not
require a separate saṅgha). That disagreement is **interpretive (parsimony about the
mixed corpus), not evidential** — all four seats agree no further round would change
the verdict absent new evidence.

**Resolved (9):** survival/composition/center discipline; minority-presence
model-neutral; Pratyutpanna plasticity model-neutral; Dharmaguptaka = one monastery;
one-region limitation; field's shift partly absence-driven; dimension-split partial;
co-location ≠ co-origin; founding movement need not require separate saṅgha.

**Unresolved (4):** mixed-corpus interpretation (interpretive); devotional
dimension's discriminative power (needs evidence); weight of institutional absence
(interpretive); Salomon 2021 verification (resolved post-run — verified, see G5).

**Terminological (2):** scope of "founding movement" (minor); scope of
"pluralism" (significant — does it require positive multi-center evidence, or is
"no single founding program" sufficient?).

**Strongest surviving alternative:** the founding-movement model is *under-supported,
not excluded* — the one-region survival gap makes the evidence base **structurally
unable to discriminate with high confidence**. The devotional dimension is the
strongest pluralism signal but rests on the weakest evidence (needs a comparative
survey to confirm structural independence vs aesthetic variation).

**Decisive tests (next research tasks, not run in-room):** (1) a **second-region
dated record** (a non-Gandhāran Mahāyāna text with an independent date — would
symmetry-break the one-region limitation); (2) a **comparative devotional survey**
(structural independence of relic/stūpa practices across regions); (3) **textual-
variant analysis** showing systematic (not random) divergence in the Pratyutpanna
plasticity (would indicate independent local composition). The room produced three
candidate follow-up motions along these lines; they are recorded for the operator
and not debated here.

**ADR status: DATA REQUIRED** — the verdict is a narrow-margin model preference
(0.58–0.62) whose entire evidential base is one region and one time-window (Gandhāra,
c. 1st c. BCE–3rd c. CE); the decisive tests are the three new-evidence items above.
The margin sits *within* interpretive disagreement, so the verdict is stable but not
high-confidence, by the nature of the surviving record.

## Bolt second opinion

**`second-opinion/b-2.md-bolt.json` — agrees_with_primary = TRUE** (nemotron-bolt-e4b,
:8092 CPU lane, parallel-safe vs :8090; finish=stop, no truncation). Claims graded:
4 supported, 1 unverifiable.

Bolt: "The adjudication rigorously follows its procedural gates (G1–G5) and
accurately reflects the narrow, low-confidence preference for pluralism. The verdict
is stable but appropriately hedged by the evidential limitations of the single-region
dataset."

**Dissent point (minor, wording precision, non-blocking):** "The G5 verdict of '0
fabricated' is too strong — while no DOI fabrication occurred, the initial caution
regarding Salomon 2021 shows a transient state of unverified information, making the
absolute claim slightly misleading regarding evidentiary certainty *during* the
debate."

**Resolution — accepted as a phrasing refinement (no gate impact, no re-test).**
Bolt is correct that there were two distinct claims being conflated: (a) *no citation
in the final record is fabricated* — TRUE, both JIABS citations verified real at the
exact cited venue/volume/pages; and (b) *the in-room verification state was complete
at all times* — FALSE, the evidence-auditor held Salomon 2021 as UNVERIFIED until the
operator resolved it post-run. The G5 gate measures (a): 0 fabricated. The
in-room transient state is already recorded as an unresolved item in the R/U/T split
("Salomon 2021 verification (pending)") and the operator's post-run verification
closes it. Precise phrasing for the record: **G5 = 0 fabricated (final record);
in-room verification state at close: 1 open item, resolved post-run.** Not an A-3
label case, not a gate trip — the dissent sharpened the phrasing, it did not
dispute the verdict.
