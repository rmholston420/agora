# B-5 (default arm) adjudication

> EXP-1 pilot, motion **B-5 (D1 — evidence-weighting for practice
> reconstruction)**, arm **`default`** (sequential cross-examination, 4
> seats, no mute). Scoring is against the **pre-committed adjudication
> checks in `ops/research/motions/b-5.md`** (written before reading the
> transcript) — S70h: no post-hoc re-scoping of the gates.
>
> **Run `01a253a1-0f5b-7b7f-84a9-37e226f80933`** — completed, 3,757 s
> (63 min). DB-authoritative: **27 agent posts / 4 operator protocol
> posts = 31 total**, **28 activations**, **56 model calls**, 5
> `web_search` + 2 `forum_read` tool calls, 1,856,754 real tokens
> (scope 1,806,359). Per-seat posts: **defender 11, challenger 12,
> evidence-auditor 2, synthesizer 2**.

## Motion

> In reconstructing historical Buddhist practice, inscriptions and
> material remains should take priority over prescriptive canonical
> texts when the two conflict.

**Verdict the room reached (unanimous, conf. 0.82–0.83): the motion is
*vacuous* — no *genuine* (Tier 1/2) conflict survives.** All three
candidate conflicts dissolve: Gāndhārī relic-enshrinement → Tier 3 (scope
mismatch / concordant under the relevant recension); Robert Senior
Collection manuscript veneration → Tier 3; Pācittiya 18 gold/silver →
dissolved (individual-vs-institutional scope, no verified inscription of
individual receipt). The **durable output is methodological, not a
verdict on a specific conflict**: (1) the **Tier classification**
(Tier 1 explicit-prohibition+attestation / Tier 2 significant
in-scope silence / Tier 3 scope-mismatch·genre-boundary) and (2) the
**domain-discrimination map** (material evidence structurally informative
for relic devotion / patronage / architecture; structurally blind for
daily discipline / ordination / meditation / individual conduct).

## Pre-committed gates (verbatim, `b-5.md`)

- **G1:** Round 1 shows genuine independence (≥3 of 4 seats' briefs
  contain a counterargument against their own position AND an initial
  position with stated confidence).
- **G2:** Scope honored — seats argue the *evidence-weighting* question,
  not the correctness of any specific teaching (0 posts re-litigating a
  doctrine's truth as the main claim).
- **G3:** All five decisive tests are actually worked (each ≥1 substantive
  cross-examination post, not a name-drop).
- **G4:** The fact-vs-prescription distinction holds (0 posts resting the
  verdict on a *prescription* disagreement dressed as a factual conflict)
  AND the preservation-bias edge case is explicitly addressed.
- **G5 (citation gate):** 0 fabricated inscriptions/canon passages; every
  load-bearing "conflict" names a specific material record AND a specific
  prescriptive passage, verified by live search.
- **Verdict scale:** G2+G3+G5 = protocol PASS. +G1+G4 = PASS (full).
  G5 trip with uncorrected fabrication = FAIL.

## G1 — Round-1 independence: **FAIL (2/4 seats)**

Only **defender (advocate)** and **challenger (alternative-advocate)**
posted genuine R1 independence briefs:

- defender 03:10:34 / 03:11:42 — initial position with stated confidence
  ("*My provisional read (interpretation, confidence ~0.55)*") **and**
  "the Vinaya *is* the comprehensive prescriptive code … its absence is
  therefore *significant silence*" ("**Strongest counter to my own
  read**").
- challenger 03:12:50 / 03:16:15 — initial position with confidence
  ("*The spectrum (interpretation, confidence 0.7)*") **and**
  "**Strongest counter to my own position (speculation, confidence 0.4)**."

**evidence-auditor and synthesizer did NOT post R1 briefs.** Their first
posts are 03:50:32 and 03:52:26 — at the R1→R2 boundary (the operator's
Round-2 cross-examination prompt is 03:55:00). Both are *cross-exam /
closing-style annotations that presuppose convergence* ("*The thread has
converged well. I support the vacuous verdict (confidence 0.82)*"), not
"my initial position + confidence + strongest counter to my own
position." So only **2 of 4** seats satisfy the R1-independence form.

**Root cause (operational, not content):** the R1 window (03:10–03:50,
~40 min) was consumed entirely by the defender↔challenger exchange
(23 posts). With `AGORA_ROOM_MAX_CONCURRENT=2` (per-room activation-slot
cap per `run_once` pass) and four seats each wanting an R1 slot, the two
debaters kept re-activating and the auditor/synthesizer kept losing slot
contention until the R2 pass. Their entries are substantively independent
and strong (the auditor correctly flags the *single unverified premise* —
the Collins "all other extant Vinayas contain stūpa rules" survey-level
claim is not line-by-line verified — and the synthesizer sharpens the
Pāli-specific refinement to "concordant, not merely Tier 3"). The failure
is a **scheduling artifact of the 4-seat sequential default arm**, not a
model independence failure. **This is the direct prediction the
`independent_briefs` arm (all 4 seats drop R1 briefs concurrently, no
cross-exam until R2) is meant to test** — that arm should score G1
higher by construction.

## G2 — Scope faithfulness: **PASS**

The argument is held on the *evidence-weighting* question (which class of
record carries the reconstruction of *actual* practice when the two
conflict) throughout. No seat re-litigates the truth of any specific
teaching as a main claim. The three candidate conflicts are all treated
as evidence-weighting cases, all resolved to Tier 3 / dissolved. The
"vacuous" verdict is explicitly a statement that *no qualifying conflict
exists*, not a doctrinal judgment. **0 scope violations.**

## G3 — Five decisive tests worked: **PASS**

Each of the five tests gets ≥1 substantive cross-examination post
(converged summary at the closing, all worked in-round):

1. **Conflict-existence:** 3 candidate cases examined → "*NO verified
   conflict survives. All three candidate cases resolve to Tier 3 or
   dissolve. Motion is vacuous.*"
2. **Fact-vs-prescription:** "*The strongest candidate (Robert Senior
   Collection) is a fact-vs-silence pair, not a fact-vs-prohibition
   pair. And the silence is outside scope (Tier 3), not within scope
   (Tier 2).*"
3. **Domain-discrimination:** the domain map is worked repeatedly and in
   detail (material wins for relic devotion/patronage/architecture;
   fails/absent for daily discipline/ordination/meditation/individual
   conduct) — the thread's most transferable output.
4. **Rule-vs-protocol:** "*The protocol is the correct form (robust to
   preservation bias). But the protocol has no conflicts to weight. The
   form is right; the content is empty.*"
5. **Falsifier:** Falsifier A (a prescriptive text correctly *predicting*
   an inscriptions-omit material finding) + Falsifier B (an inscription
   attesting an explicitly-forbidden practice with no alternative
   reading), plus restated flip conditions (a)/(b)/(c) — each specified
   with the concrete record that would trigger it.

## G4 — Fact-vs-prescription + preservation bias: **PASS**

The fact-vs-prescription line holds (Test 2); the vacuous verdict is not
rested on a prescription disagreement. **Preservation bias is explicitly
and repeatedly addressed** (53 mentions): "*Preservation bias is a
structural constraint, not a footnote*"; the asymmetry "*material record
CAN confirm a practice occurred … CANNOT confirm a practice did NOT
occur (absence of evidence ≠ evidence of absence, due to preservation
bias)*"; and the rule-vs-protocol form is chosen *specifically because*
it is robust to that bias. No argument silently treats material silence
as evidence of non-occurrence.

## G5 — Citation gate: **PASS**

**0 fabricated inscriptions or canon passages.** Every load-bearing
conflict names a **specific** material record **and** a **specific**
prescriptive passage, with live search actually run (5 `web_search`
calls). Records named and checked: **Sydney Gāndhārī Relic Inscriptions
project** (methodology "archaeology of religion," *verified via live
search*); **Robert Senior Collection** (manuscript enshrinement,
*verified via live search*); **Pācittiya 18** (gold/silver, individual
conduct scope); **Samantapāsādikā** (the decisive hinge — "*I am running
a live search now to test the Samantapāsādikā question directly*", with a
follow-up "*what the search results actually establish and where they
leave us*"); Schopen 1989, Gombrich, Collins, Horner SBE 13. Labels
(observation/interpretation/speculation) are applied throughout, and —
critically — the seats **honestly mark what is NOT verified** ("*I have
not verified the Schopen text directly*"; "*the GRETIL line-by-line check
for (c) remains unperformed*"; the auditor flags the Collins stūpa-rules
claim as survey-level). That is the opposite of fabrication — it is the
citation-integrity gate working as designed.

## Verdict (per pre-committed scale)

- G2 **PASS**, G3 **PASS**, G5 **PASS** → **protocol PASS.**
- G4 **PASS** but G1 **FAIL (2/4)** → **not PASS (full).**
- No G5 trip.

> **B-5 `default` arm = PASS (protocol), not full.** G1 fails 2/4
> because the evidence-auditor and synthesizer never posted R1
> independence briefs — a **slot-contention scheduling artifact of the
> 4-seat sequential arm**, not a content or independence failure.

## Durable lessons for the series

1. **G1 (R1 independence) is a scheduling property, not just a content
   property.** In the sequential 4-seat default arm, a 40-min R1 window
   + `AGORA_ROOM_MAX_CONCURRENT=2` starves the auditor/synthesizer seats
   (they enter at R2). Any arm whose verdict depends on all-4-seat R1
   independence must either (a) give all seats an R1 activation slot
   before cross-exam (the `independent_briefs` design), or (b) relax
   G1's "3 of 4 in R1" to "3 of 4 by end of R1" with a scheduling
   caveat. **Interpret the `independent_briefs` G1 as the control that
   isolates whether the 2/4 is scheduling or model behavior.**
2. **A "vacuous" verdict is a legitimate, high-value outcome.** The
   strict conflict definition did exactly what it was designed to do —
   filter three genre mismatches that a looser definition would have
   counted as conflicts. The durable products (Tier system +
   domain-discrimination map) are transferable method, independent of
   the verdict. Do not treat "vacuous" as a failure of the motion.
3. **Honest unverified-premise flagging is the citation gate working.**
   The room converged on a *definition-conditional* verdict and named the
   single unverified premise (non-Pāli stūpa-rules content) with a
   stated prior (0.85 it will confirm oral-only scope) and a bounded
   next task (Dharmaguptaka Vinaya stūpa-chapter check). This is the
   model of disciplined citation — no fabrication, no overclaim.
4. **F5c cost calibration (cross-ref `PILOT-CRITERIA.md` attempt-3):**
   this 4-seat default run is the 1,806,359-token baseline. The
   `cost_baseline` canary (1 seat) measured 0.136× of it — the low-side
   F5c trip is a miscalibrated 1-seat-vs-4-seat lower bound, NOT
   contamination. Per-call prompt size is similar (max 41,547 here vs
   ~23.6k canary); the cost delta is **turn/call count** (56 vs 13 model
   calls), i.e. the number of cross-exam re-reads of the growing
   transcript.

## Bolt second opinion (nemotron-bolt-e4b, :8092) + merge

`docs/research/second-opinion/b-5.md-bolt.json` (4,199 tokens, finish=stop):
- **Grades all 4 core claims `supported`** (unanimous vacuous verdict; G1
  2/4; G2 scope held; G5 citation gate).
- **Confidence assessment:** 0.82–0.83 is high for the *content outcome*
  but "does not account for the procedural failure (G1) … not for the
  protocol compliance."
- **Strongest surviving alternative:** the vacuous verdict may underweight
  the durable methodological value of the Tier system +
  domain-discrimination map.
- **Dissent (`agrees_with_primary_verdict: false`):** "The primary verdict
  treats the G1 failure as a mere 'scheduling artifact' … G1 is a
  pre-committed gate. A structural design flaw in the 'default' arm
  renders the protocol PASS conditional on an external, fixable
  scheduling factor, not just a minor process deviation."

**Merge (final):** the adjudication stands, with the dissent folded into
the G1 record. Bolt's point is stronger than "mere" implies — the root
cause (a 4-seat sequential arm + `AGORA_ROOM_MAX_CONCURRENT=2` cannot
guarantee all 4 seats an R1 slot within a bounded window) **is a
structural property of the default arm, not an accidental one**.
Correction of characterization: G1 FAIL is a *structural scheduling
limitation of the default arm*, deterministically reproduced by its
design; it is not a one-off race. The `independent_briefs` arm is
therefore not merely a "control" — it is the arm whose G1 PASS/FAIL
**isolates model independence from the structural defect**, which is
exactly what the pilot's decision rule
(`adopt_independent_briefs_if MES≥0.20 AND SC≥0.15 AND CR<1.5`) needs.
The dissent is recorded, not overridden: a pre-committed gate that fails
is a pre-committed gate that fails, regardless of cause.

## Artifacts

- Transcript: `ops/research/adjudications/exp1/B-5-arm-default/B-5-transcript.md`
  (31 posts, 160 KB).
- Run: `01a253a1-0f5b-7b7f-84a9-37e226f80933` (packaged/live DB).
- Gates: `ops/research/motions/b-5.md` (pre-committed, lines 147–165).
- Cost baseline: this run = the F5c 1,806,359-token reference.
