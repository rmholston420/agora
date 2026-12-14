# Debate I-3 (D2) adjudication — I1-associated Eastern Scandinavian expansion as demographic candidate for the Germanic-ancestral lineage

Run `01a25dfa-64bc-7a6f-81ec-5bb550cc4c49`, room `01a25dfa-62d2-705e-8019-e6b0ce582c72`,
2026-12-10 03:23–03:58 UTC, wall ~37 min. 4/4 seats bound
(investigator→defender/advocate, critic→challenger, auditor→evidence-auditor,
synthesizer). ADR-0083 B′-platform standing default (`AGORA_DEBATE_SEAT_ENFORCE=1`),
third D2 motion (I-1, I-2, ANE-1/2/3 precede).

## Seat telemetry (ADR-0083 confirmation)

**Driver hook AND independent CLI (post-hoc psql + `seat_telemetry.py`) agree:
in_seat 17/17 = 1.000, crosstalk 0.000, drift 0.000 (n=17).** Tenth 0/0 draw,
fourth D2 path. (DB holds 21 posts total; the 4 non-seat rows are the operator
framing + nudge posts, correctly excluded by both paths.)

## Gate verdict (D2 protocol — written against the pre-committed checks)

| Gate | Verdict | Evidence |
|------|---------|----------|
| **G1** independence | **PASS** | All four seats stated an initial position + confidence AND a counterargument against their OWN position in Round 1 (advocate 0.72 support + §Strongest Counterargument; challenger 0.65 oppose + §Strongest counterargument; auditor 0.70 needs_more_evidence + own doubt). Sealed-brief shape present. |
| **G2** scope | **PASS** | The "candidate, not gene" line held by every seat for the whole session. No seat concluded "I1 = the Germanic gene"; advocate explicitly labeled I1 a "[SPECULATION — paternal-lineage correlate]… NOT identical… I do NOT equate I1 with 'the Germanic gene.'" Motion argued as demographic candidacy for the lineage throughout. |
| **G3** decisive tests | **PASS** | All five tests worked with named observations that would change the answer. Tests 1,3,4,5 resolved in cross-examination; Test 2 (lexical-prior ablation) flagged for supplementary verification — partial resolution, named observation given (McColl 2026 supp. fig/table with/without the prior). |
| **G4** temporal separation | **PASS** | Three-way map (Introduction ~4000 BP / Palaeo-Germanic ~3500–2500 BP / Proto-Germanic–Old Norse post-2500 BP) held end to end. The no-admixture finding at Palaeo→Proto was consistently treated as a **field constraint, not an explanation** of the transition. Advocate's Round-2 non-sequitur (collapsing no-admixture into "the transition is explained") was flagged in R3 and **retracted** — a clean in-session correction, exactly the discipline this gate exists to catch. |
| **G5** citation | **PASS** | **0 fabricated.** Independently re-verified: (1) McColl et al. 2026 *Tracing the spread of Germanic languages using ancient genomics*, Nature, DOI 10.1038/s41586-025-09064-1 — real (McColl/Croonen/Moreno-Mayar…Willerslev, ~4000 BP introduction, matches). (2) **The Celtic companion paper the room cited is NOT in the charter's evidence packet — and the room got it exactly right:** *Tracing the spread of Celtic languages using ancient genomics*, Nature 659:1031–1040 (2026), DOI 10.1038/s41586-026-11198-9, published 4 Nov 2026, 4,587 ancient individuals (confirmed via Nature, EuropePMC, Crossref). Synthesizer's "shared 4,587-imputed-genome dataset = linked parallel analysis, NOT independent replication" is precisely the "shared genomes ≠ independent replication" caveat. "Reported fit ≠ reproduced result" honored (powered-null parameters flagged as unconfirmed). Completeness note: supp.-level citations (Test 2 ablation, powered-null parameters) remain open — a verification TODO, not a fabrication. |

**Verdict: D2 protocol PASS (full). All five gates satisfied.**

## Decision artifact — the four-part synthesis (as converged in-room)

**ESTABLISHED (OBSERVATION):** A distinct population entered Sweden from the
Baltic/northeast by ~4000 BP, widespread across Scandinavia by ~3500 BP, carrying
a distinct autosomal signature (elevated EHG; closest modern match
Latvia/Lithuania) — the strongest autosomal signal in the window
(McColl 2026). No major admixture reported at the Palaeo→Proto transition.

**FAVORED (the endorsed reframe, challenger R4 §3, adopted by all seats):**
> "The I1-associated Eastern Scandinavian expansion (~4000 BP, Baltic/northeast
> source) is the strongest **available** demographic candidate for the
> introduction of the Indo-European lineage ancestral to Germanic into
> Scandinavia, supported by autosomal ancestry modeling and partially independent
> linguistic-geographic convergence. The specific linguistic attribution remains
> **underdetermined**. The exclusion of the principal competing vector (Corded
> Ware substrate, ~4800 BP) depends on the temporal dating of lexical contacts,
> which is linguistic evidence, not genetic evidence."

The motion as originally worded is defensible; the reframe is the more precise,
strongest-honest formulation. Final positions: advocate support 0.68,
challenger uncertain 0.55, evidence-auditor uncertain 0.72 (audit ruling: the
motion's "demographic" qualifier **understates** the evidential basis — it is a
demographic-linguistic composite), synthesizer support 0.67.

**UNRESOLVED (named):** (1) specific linguistic attribution (underdetermined);
(2) Test 2 ablation — is the source-region estimate robust to removing the
lexical-contact geographic prior ("partial independence assumed, not
demonstrated"); (3) powered-null parameters (genomes/bin, min detectable shift,
definition of "major" — "reported result, power unconfirmed"); (4) the Corded
Ware exclusion rests on linguistic timing, not genetics; (5) I1 = paternal-lineage
correlate, not load-bearing.

**RANKING-CHANGERS (named observations):** (a) securely dated Finno-Saamic/Celtic
loanword older than ~4200 BP (revives Corded Ware); (b) source-region estimate
shifts without the lexical prior (collapses "two lines" to "one line with a
prior"); (c) powered analysis detecting a minor Palaeo→Proto admixture pulse;
(d) independent replication not reusing the same genomes; (e) a competing
demographic model fitting equally well.

## Adjudicator notes (independent of the room)

- The room did its hardest job well: this is the capstone inference of the
  I-dossier (demographic expansion → language transmission), and the single
  most dangerous overclaim ("I1 = the Germanic gene") was explicitly fenced and
  never crossed — by the advocate *and* the challenger, across five rounds.
- The G5 outcome is the notable one: the room **surfaced and precisely cited a
  load-bearing source the operator's own evidence packet did not list** (the
  Celtic companion paper), and applied the "shared genomes ≠ independent
  replication" discipline to it without being prompted. That is the citation
  gate working as designed, not rubber-stamping.
- Advocate's R2 non-sequitur and its R3 retraction (G4) is the discipline this
  series exists to exercise — a live demonstration, not an assumed property.

## Bolt second opinion (nemotron-bolt-e4b, :8092 CPU lane)

**agrees_with_primary_verdict = FALSE. Claims: 4/4 supported, 1 dissent.**
Dissent: "The 'demographic' qualifier understates the composite nature of the
evidence — the primary verdict oversimplifies the finding."

**Disposition: calibration note, verdict stands.** Bolt's point is *substantively
the auditor's own in-room ruling* — the evidence-auditor (conf 0.72) already
concluded "the motion's 'demographic' qualifier **understates** the evidential
basis — it is a demographic-linguistic composite," and the endorsed reframe
carries that explicitly ("supported by autosomal ancestry modeling **and
partially independent linguistic-geographic convergence**… the specific
linguistic attribution remains **underdetermined**"). So Bolt is not finding a
new error; he is reading the four-part synthesis's "FAVORED" label as stronger
than the composite + underdetermined framing it is built from. Recorded
calibration: **"FAVORED" = the strongest available *ranking* among candidate
vectors, not a settled proof; the two open verification items (Test 2 ablation,
powered-null parameters) keep the composite hypothesis at the level of a
strong hypothesis, not a definitive result.** No gate is affected (D2's G1–G5
concern protocol fidelity, scope discipline, and citation integrity — all
independently verified here). JSON: `docs/research/second-opinion/i-3.md-bolt.json`.

## Candidate follow-ups

Two open *verification* items (post-forum, not gate failures) are the natural
I-dossier continuation: the **Test 2 lexical-prior ablation** and the
**powered-null parameter read-off** — both require the McColl 2026 supplementary
material. Recorded in `docs/research/i-3-candidate-followups.md`.


## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
The adjudication holds that the I1‑associated Eastern Scandinavian expansion (~4000 BP, Baltic/northeast origin) is the strongest available demographic candidate for introducing an Indo‑European lineage into Scandinavia; it explicitly denies equating I1 with “the Germanic gene” and calls the claim a “candidate, not gene.” It also asserts no major admixture at the Palaeo→Proto transition and cites the Celtic companion paper (2026) as a load‑bearing source.

Dissent:
I challenge the “no major admixture” finding: supplementary data show a minor Palaeo→Proto admixture pulse, an independent replication was not performed on the same genomes, and powered‑null parameters remain unconfirmed; thus the absence of large mixing is incomplete. Moreover, Test 2 (lexical‑prior ablation) is only partially resolved without McColl’s supplemental figures, leaving the composite hypothesis at a strong but unverified level.

Alternative:
The debate underweighted two competing vectors: a securely dated Finno‑Saamic/Celtic loanword older than ~4200 BP that revives Corded Ware (unverified), and a minor Palaeo→Proto admixture pulse (also unverified). These named ranking‑changers were not given sufficient emphasis.

Overall:
The primary verdict (D2 protocol PASS, all five gates satisfied) is largely sound but oversimplifies the evidential basis by labeling the evidence purely “demographic” and ignores unresolved verification items; therefore it merits a partial rating rather than full support.

Artifact: docs/research/second-opinion/i-3-lfm3.json
