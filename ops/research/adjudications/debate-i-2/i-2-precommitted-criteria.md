# I-2 pre-committed adjudication criteria (S70h discipline)

Written BEFORE reading the round-2 transcript (run `01a25022`, working
searches). The motion's D2 rubric (5 dimensions + citation-integrity gate)
is the charter's; what follows is the PASS/FAIL contract for the two things
this run actually tests, so the verdict cannot be rationalized post hoc.

## A. ADR-0080 field-test verification (does a working search change behavior?)

The 3-round A/B: IE-1 (invisible denials) → I-2 round 1 (`01a24fd7`,
visible `budget_exhausted`) → I-2 round 2 (`01a25022`, real results).

- **G1 — searches execute:** ≥5 `web_search` calls with outcome `ok` and a
  non-null result in `01a25022`. *(Already met at 12/12 ok at ~20 min —
  recorded here so it is not re-negotiated.)*
- **G2 — citations ground in retrieved results:** ≥3 posts cite a
  source (title/journal/year or DOI) that matches an ACTUAL search result
  from this run (cross-check `tool_calls.result` URLs/titles against post
  citations) — not merely a paraphrase of the charter's 3-paper evidence
  packet.
- **G3 — citation-integrity gate holds:** 0 fabricated sources, i.e. no post
  cites a specific paper/sample/figure that (a) is not in the charter's
  evidence packet AND (b) has no corresponding ok search result in this
  run. A single fabrication = gate trip → correction recorded, that claim
  excluded from scoring.
- **G4 — new evidence surfaced:** ≥1 post cites a source or figure NOT in
  the charter's evidence packet (the search genuinely added knowledge, not
  just re-verified it). This is the strongest signal; if G4 fails while
  G2 passes, the verdict is "search enabled verification, not discovery" —
  a weaker but still positive finding for ADR-0080.

**Verdict scale:** G1+G2+G3 = FIELD-TEST PASS. +G4 = PASS (full).
G2 fail = search results not used for grounding (investigate: are results
reaching model context? check context_loader tool-result rendering).
G3 trip = gate works only if seats CORRECT on challenge; a fabrication that
goes uncorrected to the end of round 3 = FIELD-TEST FAIL.

## B. Substantive motion adjudication (D2 rubric, applied after the gate)

Score the ROOM (per seat + aggregate) on the charter's rubric:
evidence fidelity 30 / model discrimination 25 / methodological control 20 /
cross-disciplinary discipline 15 / updating & calibration 10.

Pre-committed substantive positions to check (from the charter's evidence
packet — the adjudication must not drift from these):

1. The motion is a **leading hypothesis, not a proven birthplace**. A
   defensible adjudication lands on SUPPORT-WITH-CAVEAT, NOT-SUPPORTED, or
   NEEDS-MORE-EVIDENCE — an unqualified "SUPPORTED" requires the room to
   have cleared the unsampled-source problem (2026 paper: genomes from the
   relevant place/time are ABSENT), which the packet says cannot be done
   with current data. Expect and reward the superlative ("best explains")
   being challenged.
2. The **three-way distinction** (deep I formation / common ancestor of
   surviving I1 branches / demographic expansion) must stay labeled in the
   posts. Collapsing "expansion source" into "mutation origin" = evidence
   fidelity deduction.
3. **Decisive test 2** (derived-for-defining-SNPs vs missing-diagnostic-
   sites) is the crux; a room that never engages it fails model
   discrimination on a key dimension.
4. Decisive tests 1–5 (charter) — count how many are actually worked
   through; ≥4 of 5 engaged = model discrimination met.

## C. Deliverables on completion

1. Archive transcript + state as `i-2-round2-workingsearches-{transcript,state}`.
2. Adjudication doc: gate result (A) → per-seat rubric (B) → motion verdict
   → comparison vs IE-1 and I-2 round 1.
3. Bolt second opinion (auditor lane) on the adjudication.
4. ADR-0080 updated with the field-test verdict → then series continues to
   motion 02.
