# I-2 single-agent deep-research run (2026-12-10)

**Purpose.** Run the closed I-2 motion (*"The eastern/northeastern
Scandinavian–Baltic model currently best explains the ancestry background
of the major I1 expansion around 2000 BCE"*) as a **single-agent**
deep-research pass — no multi-seat debate — to give a fair comparison
against Perplexity's single-agent mode. The closed D2 forum run
(i-2-round2) is the multi-agent baseline; this is the single-agent one.

## Timing (measured, wall clock, EST)

- Start: **2026-12-10 04:54:59**
- End:   **2026-12-10 05:14:47**
- Wall:  **19 min 48 s** (single agent = Hermes on Qwen3.8-27B @ :8090)

Method: live `web_search` + `web_extract` + **full-text download and
grep-verification** of the primary papers (the post-glacial western Eurasia
paper, 133,818 chars; the Denmark companion paper, 105,647 chars; the McColl
Germanic paper, PMC full text). This is what distinguishes it from a
snippet-index engine: every load-bearing figure was checked against the
actual paper text, not a pre-indexed abstract.

Retrieval operations: 11 web searches + 3 full-text extractions +
2 local full-text greps = ~16 retrieval/verification ops.

## What was verified (with sources)

1. **The I1 / phase III / Falköping-NEO220 / stone-cist /
   eastern–northeastern-influx findings are in the Denmark companion
   paper**, Allentoft et al. 2024, *100 ancient genomes show repeated
   population turnovers in Neolithic Denmark*, Nature 625, 329–337,
   DOI 10.1038/s41586-023-06862-3 — **NOT** in the sibling *Population
   genomics of post-glacial western Eurasia* (DOI 10.1038/s41586-023-06865-0).
   **Direct evidence (decisive):** a case-insensitive grep of the full
   post-glacial paper (133,818 chars) returns **0** hits for
   "I1"/"Falköping"/"NEO220"/"cist"/"phase III"; the Denmark paper's
   "Later Neolithic and Bronze Age" section returns all of them, verbatim:
   > "LNBA phase III: a final stage from around 4,000 cal. bp onwards, in
   > which a distinct cluster of Scandinavian individuals dominated by males
   > with I1 Y-haplogroups appears… we here document its earliest occurrence
   > in an approximately 4,000-year-old individual from Falköping in southern
   > Sweden (NEO220)… suggesting an influx of people from eastern or
   > northeastern regions of Scandinavia, and the emergence of stone cist
   > burials in Southern Sweden."

   → **This confirms the external (Perplexity) council's finding and the
   2026-12-10 citation correction applied to `motions/i-2.md` + the
   adjudication addendum.**

2. **McColl et al. 2026**, *Tracing the spread of Germanic languages using
   ancient genomics*, Nature 659, 1022–1030, DOI 10.1038/s41586-025-09064-1
   (PMID 42983076, PMC13808898). Verified from the PMC full text:
   - "sequencing **712** ancient human genomes and analysing them alongside
     **4,009** previously published genomes"; final imputed dataset =
     **578 new + 4,009 published** (690,211 SNPs). Matches charter item 2.
   - "**Eastern Scandinavians have additional Hunter-Gatherer ancestry
     modelled entirely by the Latvian/Lithuanian Hunter-Gatherer source,
     rather than the local Scandinavian Hunter-Gatherers**." Matches item 3.
   - "**these results point to the presence of an unsampled
     hunter-gatherer population, likely carrying I1 haplogroups, admixing
     with a Corded Ware-related population… somewhere between Finland and
     Northeast Sweden. At present, no genomes from this region and time
     period exist.**" Matches item 3's "source population is unsampled."
   - **DATES admixture timing** (the specific figures the Perplexity council
     surfaced): Eastern↔Southern Scandinavian admixture in **Denmark
     3750–3250 bp**; in **Norway 4200–2600 bp**. Independent of the charter,
     directly in the text.

3. **Independent corroboration (not in the charter):** the I-M253 Wikipedia
   article independently states I1 "expanded rapidly during a migration from
   the eastern or northeastern parts of Scandinavia… around 2000 BC…
   associated with the introduction of stone cists" — matching the Denmark
   paper's account from a secondary source.

## The crux (derived-vs-missing) — the load-bearing question

The motion's actual discriminating test is whether early I1 carriers are
**derived for the defining SNPs** or merely **missing diagnostic sites**.
This run did not reach a secure, adequately-covered pre-expansion I1
genome that cleanly separates those two cases — the earliest named I1
occurrence (NEO220, Falköping, ~4000 cal BP) is a Bronze-Age *expansion*
sample, not a secured deep pre-expansion anchor, and the source population
itself is explicitly **unsampled**. That is the same structural limit the
closed i-2 adjudication already named.

## Independent verdict

**Indeterminate, leaning "leading hypothesis" — at the ZONE level the
eastern/northeastern Scandinavian–Baltic source is the best-supported
account (the only model with positive genetic support: the Latvian/
Lithuanian-HG proxy + the unsampled I1-HG + Finland/NE-Sweden
admixiture + DATES timing consistent with a west/south spread after
formation). At the CENTER level (a specific sampled source community) it is
needs_more_evidence, because the source population is unsampled and the
earliest secure I1 occurrence does not resolve derived-vs-missing.**

No unqualified "best explains" is earned against the unsampled-source
problem. This is **identical in substance to the closed i-2 adjudication**
("leading hypothesis at the zone level; needs_more_evidence at the center
level") and **identical to the Perplexity single answer**
("indeterminate, moderate confidence; a serious leading hypothesis, but the
evidence does not establish that the particular source outperforms all
alternatives").

## Comparison table (all same question, I-2)

| Engine | Mode | Wall time | Unit cost | Verified? | Verdict |
|---|---|---|---|---|---|
| **Agora D2 (closed i-2-round2)** | 4-seat debate + adjudication | **103 min** | 138 calls / **4.76M tok** | Live per-seat search + full-text | Leading hypothesis (zone); needs_more_evidence (center) |
| **This run (Agora single-agent)** | 1 agent, deep research | **~20 min** | ~16 retrieval ops / 1 agent | **Full-text download + grep** | Same (zone/center split) |
| **Perplexity single** | 1 frontier model | **~60 s** | n/a | Snippet-index | Indeterminate / moderate / leading hypothesis |
| **Perplexity council** | 3 frontier models | **~240 s** | n/a | Snippet-index | 65/45/55%; **caught our DOI bug** |

## Honest read

- **Speed:** the frontier engines are ~20× faster than our single-agent
  run and ~100× faster than the full debate. Expected — they read
  pre-indexed snippets; we downloaded and grepped 133k+105k-char full texts.
- **Provenance:** ours is the only one that can produce a **direct
  full-text artifact** for every load-bearing claim (the 0-hit-vs-present
  grep is a receipt Perplexity cannot show). We independently **confirmed**
  the DOI bug its council flagged, with primary-text evidence, and patched
  the closed record.
- **Reproducibility:** this run is replayable locally with no frontier-model
  or API dependency; the others are not.
- **Epistemic:** on this well-bounded question, all four landed on the same
  calibrated verdict. The multi-seat debate and the council add
  cross-examination and dissent; the single-agent run and the single
  frontier model add little *beyond* that single question — which is the
  honest signal. The debate's added cost is bought for (a) the
  pre-committed anti-overclaim gate, (b) the citation-integrity gate being
  *field-tested* (it caught/confirmed a real misattribution), and (c) local
  provenance — not for a different answer here.

**Bottom line:** same verdict, four ways. The frontier council is the better
*research-answer engine* (granularity + speed); our harness is the better
*provenance / anti-gaming engine* (primary-text receipts + pre-committed
gate). They are complementary, not in conflict.
