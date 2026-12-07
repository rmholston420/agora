# B-1 adjudication (D1 — early-Buddhist textual recovery)

Run: `01a25254` (room `debate b-1 210704`), 2026-12-07, 21:07–22:12 UTC (~65 min), 40 posts, 3 rounds, 12 `web_search` calls (all returned hits), 4 seats.

## Motion

> Cross-tradition textual comparison can recover an early Buddhist doctrinal core, but not the Buddha's exact words.

Balanced motion — G2 required BOTH halves to be tested, with the boundary "recoverability ≠ religious authority" held throughout.

## G1 — Protocol (PASS)

D1 executed as chartered: 4 seats (defender / challenger / evidence-auditor / synthesizer), 3 rounds (positioning → cross-examination → synthesis), all six evidence rules stated up-front by the defender and invoked by name in cross-examination (rules 1, 2, 4, 6 cited; rule 3 applied in the URL-vs-snippet checks; rule 5 applied in the confidence labeling). Round markers and chair posts present in the transcript.

## G2 — Scope faithfulness (PASS)

**Half 1 (doctrinal core recoverable): tested to completion.**
- The room built and *ran* two falsification probes of its own:
  1. **Brahmajāla 62-views ordering test** — if the Pāli DN1 and Chinese Dīrgha-āgama T2905 lists had been independently composed, the internal order of the 62 views should diverge; if a stable early stratum was transmitted, order-level agreement should appear. Found: the 4-family āgama sequence (dīrgha, madhyama, saṃyukta, ekottarika) is preserved across traditions, and the 62-views treatment exists in the Dīrgha-āgama parallel with substantive agreement — while individual-view ordering within the list is NOT preserved. The room correctly read this as *structural/formula-level* stability, not word-level.
  2. **Mahāsatipaṭṭhāna DN 22 vs T14/T28** — the four foundations (kāya/vedanā/citta/dhamma) appear in identical order across the Pāli and Chinese parallels; the room treated this as doctrinal-core recovery, explicitly not verbatim recovery (wording differs substantially).
- Convergence of the doctrinal inventory (four noble truths, eightfold path, dependent origination, karma) across canons was established as the positive case, with the "formula is the stable unit, not the sutra" framing (Wynne 2019, PMC8789374) as the mechanism.

**Half 2 (exact words not recoverable): tested to completion.**
- The same two probes are the counter-evidence: word-level wording diverges substantially even where structure agrees; the 62-views internal ordering is not preserved; the "absolute accuracy" limitation (Wisdom Podcast 2022, retrieved live) states the transmission ceiling.
- The room handled the nuance that structural preservation is *evidence against* exact-word claims without collapsing the distinction — this is exactly the discrimination the motion requires.

**Boundary held:** no post argued for/against the truth of the doctrine; all claims framed as textual-critical methodological scope.

## G3 — Evidence discipline (PASS, with one documented caveat)

- 12/12 searches returned real hits (ARIRIAB journal refs, SuttaCentral discourse, PMC8789374, buddhistinquiry.org, Google Books, Wisdom Podcast).
- The evidence-auditor enforced rule 4 (uncertainty stated) and rule 5 (confidence labels), and the challenger's cross-examination forced two confidence downgrades (defender's "high" on rule-2/rule-4 quotation provenance → "medium" after the auditor noted the monograph text itself was not in the returned snippets, only reviews of it).

**Caveat (recorded for the series):** the defender's *verbatim rule-2/rule-4 quotations* from Anālayo 2010 ("reliable memory", "2,000 years", "18 parallel suttas") were **not verifiable in the returned snippets** — searches returned secondary reviews (Wynne, Shirley, Gethin thread) and the podcast, not the book's pages. The *substance* cross-verifies against those reviews; the exact rule numbering is model internal knowledge of the monograph. The room's own rule-4 discipline surfaced this (the confidence downgrade), which is the system working as designed — but the adjudication records it: **verbatim quotation provenance from books that are not snippet-able via SearXNG remains an internal-knowledge risk.** (Same class as 02's G5 lesson: the check that matters is substance-vs-snippet, and it was performed here; last adjudication with clean provenance for every verbatim quote.)

## G4 — Synthesis & verdict (PASS)

Synthesizer's final post resolved both halves:
- **Half 1: SUPPORTED** — cross-tradition comparison recovers a doctrinal core at formula/structure level, with the two run-constructed probes as positive evidence.
- **Half 2: SUPPORTED (as stated, negatively)** — exact words are not recoverable; word-level divergence is documented even where structure converges.

**Motion: ADOPTED** (as a methodological-scope statement).

## G5 — Citation cross-check (PASS)

Adjudicator re-ran the checks against the actual `tool_calls` results (not the transcript):
- ARIRIAB (Anālayo 2015, 18: 79–94): present in results ✓ (×4)
- Brahmajāla 62-views / Dīrgha-āgama parallel: present ✓ (×31 / ×3 / "sixty-two" ×13)
- DN 22 / Mahāsatipaṭṭhāna / T14 / T28: present ✓ (DN 22 ×9, kāya ×15, vedanā ×14, citta ×9, dhamma ×34, "identical" ×4)
- "passed down by generation" (buddhistinquiry.org): present ✓ (×2, page ×12)
- "absolute accuracy" transmission ceiling (Wisdom Podcast 2022): present ✓
- 0 fabricated citations.

## Durable lessons for the series

1. **The room self-constructed falsification probes** (Brahmajāla ordering, DN22/T14/T28 sequence) and ran them via live search — the strongest evidence-quality behavior in the series so far. This is D1's intended end-state; future D1/D2 motions should keep the "propose a test" norm explicit.
2. **Verbatim-from-unsnippetable-books** is the residual provenance gap (rule numbering of a 2010 monograph). Mitigation candidates: (a) charter note for book-heavy motions ("quoting book X's internal structure = medium confidence unless snippet-retrieved"), (b) SearXNG index coverage of archive.org full text (the ARIRIAB full text WAS on archive.org in results — deeper retrieval than SearXNG snippets could close the gap).
3. **Confidence downgrade under audit worked**: one "high" → "medium" in cross-examination, no resistance. The D1 six-rule discipline is load-bearing and observable.

## Artifacts

- Transcript: `b-1-transcript.md` (40 posts)
- State: `b-1-state.json`
- Bolt second opinion: `b-1.md-bolt.json` (pending)
