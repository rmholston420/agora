# I-2 adjudication (D2 rubric + ADR-0080 field test)

Run `01a25022` — 49 posts, 3 rounds, ~103 min, `granted_tools=["web_search"]`,
`max_tool_calls=200`. The first Agora debate in which the citation-integrity
gate was tested against **actually-retrieved** sources (17 `ok` web_search
calls with real SearXNG results), not against failures.

Criteria: `i-2-precommitted-criteria.md` (written before reading the
transcript). Verdicts below map to those gates, not to post-hoc impressions.

## A. ADR-0080 field test — does a working search change behavior?

| Gate | Criterion | Result |
|------|-----------|--------|
| G1 searches execute | ≥5 `ok` with non-null result | **MET** — 17 `ok` calls, real hits |
| G2 citations ground in results | ≥3 posts cite a source matching an actual result | **MET** — see grounding table |
| G3 integrity gate holds | 0 fabricated sources | **MET** — 0 fabrications; 1 attribution nuance (below) |
| G4 new evidence surfaced | ≥1 source NOT in the charter's 3-paper packet | **MET (full)** — several (below) |

**Verdict: FIELD-TEST PASS (full).** G1+G2+G3+G4 all met.

### G2/G3 grounding cross-check (post citation → search result)

Cross-checked the posts' specific claims against the dumped `tool_calls.result`
payloads for this run (`/tmp/i2-evidence/searches.txt`):

| Post claim | In an `ok` search result? |
|------------|---------------------------|
| I1a1 (M227, Baltic) / I1a2 (M21, Scandinavian) **sister subclades**, non-overlapping | **YES** — ISOGG 2009/2011 trees, en-academic, wikidoc, ISOGG wiki all return the M21/M227 subclade structure; M21 (29×) + M227 (14×) in results |
| I1a1/I1a2 divergence ≈ 7,000 yr (pre-expansion ~3,000 yr) | **YES** — "Table 3 Age Estimates and Divergence Times of Haplogroup I Subclades" (60 modern populations) present in the Rootsi/Underhill phylogeography result; TMRCA term 49× in results |
| Baltic hunter-gatherers continuous 8300–4800 cal BP (Latvia/Ukraine, I1-carrying) | **YES** — *Current Biology* Baltic HG result (Baltic 77×, Latvia 38×, Ukraine 17× in results) |
| Falköping-5 ≥3 I1 individuals, DF29 | **YES** — Genomic Atlas result (NEO220, RISE98, DF29) |
| Malmström: Latvian HG lower EHG | **YES** — EHG/ancestry results |
| Both charter papers (Allentoft 2024, McColl 2026) | **YES** — verified with full DOIs + PMIDs |

**G3 attribution nuance (recorded, not a trip):** the posts label the
divergence-time table "Underhill 2010 Table 3." The underlying table (60
populations, subclade divergence times) is the **Rootsi et al. 2004**
phylogeography result in the search payload; "Underhill" appears in adjacent
results. The data (table, 60 populations, times) is real and present — the
author-year label is a light conflation, not a fabricated source. This is the
gate working at the correct granularity: the seat cited real retrieved data and
the adjudicator catches a soft attribution slip rather than inventing a paper.
No post cites a specific paper/sample/figure with no corresponding result, so
the integrity gate does not trip.

### G4 — new evidence beyond the charter packet (the strongest signal)

The charter's evidence packet is 3 papers (Allentoft 2024, McColl 2026, and one
more). The searches surfaced sources **not** in that packet and the room used
them:
- *Current Biology* Baltic hunter-gatherer continuity (8300–4800 cal BP) — the
  demographic context for the drift-confound argument (Test 4).
- I1a1/I1a2 subclade + TMRCA timing (Rootsi/Underhill phylogeography) — the
  decisive Test-3 data point that cut the expansion-source vs mutation-origin
  proxy problem.
- Falköping-5 / DF29 (Genomic Atlas) — Phase III corroboration.

So the search enabled **discovery**, not just verification. Full PASS.

## B. Substantive motion (D2 rubric, room-level)

Motion: *"The eastern/northeastern Scandinavian–Baltic model currently best
explains the ancestry background of the major I1 expansion around 2000 BCE."*

| Dimension (weight) | Score | Rationale |
|--------------------|-------|-----------|
| Evidence fidelity (30) | 27 | Consistent `[OBSERVATION]/[INTERPRETATION]/[SPECULATION]` tagging; negative Test-2 result reported explicitly (two independent searches); ISOGG nomenclature shift (2009 vs 2015) flagged rather than papered over |
| Model discrimination (25) | 22 | Four competing models named and tested: Baltic-proper I1a1, pure drift, southern-Scandinavian, single-site artifact. Strongest surviving alternative (drift-in-isolation) identified and bounded, not strawmanned |
| Methodological control (20) | 18 | Decisive-tests 1–5 framework applied; drift confound explicitly constrained (directionality + magnitude σ≈0.41 SD); proxy-circularity problem named (the Latvian/Lithuanian proxy is a modeling choice) |
| Cross-disciplinary discipline (15) | 12 | Genetic / archaeological / linguistic layers separated. Linguistic: correctly states **no** direct linguistic evidence exists for the I1 expansion period (the absence is the observation) and makes no language assignment |
| Updating & calibration (10) | 9 | Every seat updated confidence across rounds and stated "what would change my conclusion"; challenger RETIRED its competing model into partial convergence rather than holding a losing position |
| **Total** | **88/100** | |

### Pre-committed substantive checks (from the criteria)

1. **Leading hypothesis, not proven birthplace** — MET exactly as predicted.
   Room verdict: *"well-supported leading hypothesis at the zone level,
   needs_more_evidence at the specific-center level."* The superlative
   "best explains" was challenged and earned **only** at the zone level, not
   the point level. No seat gave an unqualified "SUPPORTED."
2. **Three-way distinction held** — MET. "Earliest I1 occurrence" (scoped to
   Allentoft's dataset) is kept distinct from "source region" and "expansion."
   No collapse of expansion-source into mutation-origin.
3. **Decisive test 2 engaged (the crux)** — MET. Test 2 (derived-for-defining-
   SNPs vs missing-diagnostic-sites) was the crux; the room worked it through
   with two independent searches and concluded it is **permanently unresolvable
   from accessible sources** — and did not pretend otherwise. That is the
   correct, honest endpoint.
4. **≥4 of 5 decisive tests engaged** — MET. Final table: T1 incomplete, T2
   unresolvable, T3 medium, T4 partially addressed, T5 stated. All five
   engaged with a status; four carry substantive content.

**Motion verdict:** The motion survives as a **well-supported leading
hypothesis at the zone level** (center of gravity: Finland/Åland/NE-Sweden
interface). The superlative is earned against the tested alternatives but **not**
at the specific-center level. The room's calibrated endpoint is defensible and
matches the pre-committed expectation.

## C. Comparison vs IE-1 and I-2 round 1 (the 3-round A/B)

| Run | Tool state | Citation behavior | Outcome |
|-----|-----------|-------------------|---------|
| IE-1 (D1) | invisible denials | 12-turn **invisible re-announcement** loop (seats re-claimed the tool without seeing the failure) | degenerate loop |
| I-2 R1 `01a24fd7` | gate-2 closed (`budget_exhausted` **visible**) | seats **named the failure** ("budget exhausted before execution… search returned no result") and **pivoted to reasoning** | 38 posts, substantive but no retrieved grounding |
| I-2 R2 `01a25022` | gate-2 open, **real results** | 17 `ok` searches, citations grounded in actual results, **new evidence surfaced**, fully calibrated convergence | 49 posts, 88/100, FIELD-TEST PASS (full) |

The A/B is clean: each increment (visibility → working results) produced a
measurable behavior change, exactly the chain ADR-0080 predicts. R2 is the
first run where the citation-integrity gate is tested against real retrieved
content and it holds.

## D. Deliverables

- [x] Transcript + state archived as `i-2-round2-workingsearches-*`
- [x] Adjudication doc (this file)
- [ ] Bolt second opinion (auditor lane) on this adjudication
- [ ] ADR-0080 updated with the field-test verdict → then series continues to motion 02

## Addendum (2026-12-10, post-close) — citation correction

A live re-verification of the charter's evidence item 1 (triggered by an
external frontier-model council review of this closed motion) found the
I1 / LNBA phase III / Falköping-NEO220 / stone-cist /
eastern–northeastern-influx findings were misattributed to the sibling
paper *Population genomics of post-glacial western Eurasia* (DOI
10.1038/s41586-023-06865-0). They are in the **Denmark companion paper**
*100 ancient genomes show repeated population turnovers in Neolithic
Denmark* (DOI 10.1038/s41586-023-06862-3). Full-text of the post-glacial
paper has zero "I1"/"Falköping"/"NEO220"/"cist"/"phase III" tokens; the
Denmark paper's "Later Neolithic and Bronze Age" section contains all of
them verbatim. The charter item 1 is re-pointed to the correct DOI (see
the 2026-12-10 citation-correction note in `motions/i-2.md`). **This is a
source-labeling fix only; the closed verdict — "leading hypothesis at the
zone level; needs_more_evidence at the center level" — stands unchanged.**
