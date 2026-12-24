# EXP REQ 04 Phase 0 — retrieval-coverage check and parse-bug correction

Date: 2026-12-24. Supersedes the "debate-factuality 0.00 in all arms
(16/16)" reading in `exp-req-04-phase0-live-result-2026-12-24.md`.

## Question

Is debate-factuality 0.00 because retrieval missed the gold passages,
or because the model failed to synthesize from retrieved evidence?

## Answer: neither — the scorer discarded prose citations

`driver.py` evidence construction puts gold in every draw:

- S1: `gold[:3]` — gold only.
- S0: `gold + first 3 corpus passages`.

So gold was always present; retrieval cannot explain the zero.
`parse_response` only extracted citations from a JSON `cited` array.
mu_d frequently answers in prose with inline `[p-XXXX]` citations
(2 of 16 debate-factuality draws were JSON-ish; 8 were prompt echoes,
6 empty). Those citations were discarded, `cited_passage_ids` came
back empty, and the frozen majority-citation `score_pass` returned 0.

## Fix

`parse_response` now falls back to extracting inline `[p-\d{4}]`
citations from prose on JSON parse failure. Test added.
`pytest exp_req_04/ -q`: 18 passed.

## Post-hoc rescore of stored answers (directional, NOT a re-fire)

Rescored from the joined `answer` text in `phase0-20261224.json`:
any gold citation in the joined text = 2, non-gold citation = 1,
none = 0. This is *looser* than the frozen majority-per-persona rule
(the joined text loses per-persona attribution), so treat as an
upper bound:

| arm | debate-factuality | surface-code | asteroid (abstain) |
|-----|-------------------|--------------|--------------------|
| P0/S0 | 1.50 | 1.00 | 2.00 |
| P0/S1 | 1.00 | 0.50 | 2.00 |
| P1/S0 | 2.00 | 2.00 | 2.00 |
| P1/S1 | 0.50 | 2.00 | 2.00 |

The real signal that survives: **P1/S1 over-abstains on
debate-factuality** (0.50) — personas + restricted evidence
suppresses answering even when gold is in front of it. P1/S0 is
clean across the board. The persona/structure question is now
answerable only from a re-fire with the fixed parser — queued
behind the Leg 2 fire; Phase 0 numbers in the original note are
superseded for debate-factuality and surface-code.
