# C-1 adjudication (D1-protocol — un-snippetable-source provenance)

Run `01a258d0` · room `01a258cf` · arm `independent_briefs` · 2026-12-09 03:19–04:11 UTC
Wall 52 min · 28 posts (defender 9 / challenger 6 / auditor 6 / synthesizer 3 + operator) · 34 activations
Tokens: 1,534,185 (model_calls, run window) · 1,599,182 charged to `global_social` day scope

## Motion

> Verbatim quotations from book-length sources that SearXNG cannot snippet
> are an internal-knowledge risk that the room's rule-4 discipline surfaces
> but cannot close — and a provenance policy (charter confidence-note
> vs. fetch-behind-snippet) is the fix the series should adopt.

## G1 — Independence (PASS)

All three non-synthesizer seats posted genuine, uncoordinated round-1
briefs with stated confidence and an explicit counterargument against
their own position:

- challenger: 0.70 → 0.75 after live search; favored **(b) fetch as
  load-bearing**, (a) note as trigger.
- defender: 0.72 → 0.80; favored **(b) fetch as load-bearing**
  (binary epistemic signal), (a) note as trigger/floor.
- evidence-auditor: 0.65 → 0.82; **independently inverted the framing** —
  (a) note is the load-bearing lever (always produces a bounded
  adjudicative signal), (b) fetch is a ceiling that sometimes upgrades
  it ("the note is the floor; the fetch is the ceiling").

Confidences, framings, and load-bearing assignments diverged before any
cross-reference — the independent-briefs constraint held (each R1 post
carried an explicit compliance line). The synthesizer read prior R1
posts per its integration role (exempt by charter). 3/4 seats ≥ 3/4
threshold. PASS.

## G2 — Scope faithfulness (PASS)

Zero posts re-litigate the Anālayo rule-2/rule-4 reading's correctness
as a main claim. Anālayo 2010 is used strictly as the test case for the
pipeline question. The "search returned the book vs. returned the
passage" distinction is held as the load-bearing line across all rounds.
PASS.

## G3 — Evidence discipline / decisive tests (PASS)

All five decisive tests worked, not name-dropped:

- **T1 (scope the problem):** R1 estimates (fetch-eligible 80–100% vs.
  small no-reachable subset) were then **corrected by the T3 tool result**
  — for PDF-only sources the fetch-eligible subset is ~0%, not 80–100%.
  The scoping moved on evidence, not advocacy.
- **T2 (note: close or label):** worked across 4+ posts — the phantom-
  passage case (a quote never in the book) is indistinguishable from a
  legitimate un-snippeted passage under a note; only a fetch can separate
  them.
- **T3 (cost/latency/automation):** resolved **empirically** — the
  auditor ran a live `fetch_url` on
  `buddhismuskunde.uni-hamburg.de/pdf/5-personen/analayo/genesis-bodhisattva.pdf`
  and the tool rejected it: *"It extracts text from HTML pages; binary or
  unsupported types (e.g. a .pdf link) are rejected — fetch the paper's
  HTML abstract/landing page instead."* The five-outcome taxonomy
  (VERIFIED / AMBIGUOUS / ABSENT / FETCH-FAILED / NOT-FETCH-ELIGIBLE)
  and the machine-readability pre-gate were developed specifically to
  bound this.
- **T4 (composition + load-bearing):** composed and adopted — note as
  standing floor (100% coverage, zero failure modes), fetch as narrow
  HTML-only escalation; load-bearing split as "note for coverage/
  robustness, fetch for resolution power."
- **T5 (falsification):** two concrete falsifiers named — (a) the B-1
  wording WAS in a snippet the defender didn't cite (citation-discipline
  failure, not pipeline gap) — left as an adjudicator check against the
  B-1 transcript; (b) corpus skew toward HTML full-text sources (fetch
  is the primary path, not the escalation).

PASS.

## G4 — Lever discrimination (PASS)

"(a) label the gap" and "(b) close the gap" are kept distinct in every
post that touches them; the auditor explicitly flagged the conflation
risk and the framing post's self-contradiction ("default posture" +
"load-bearing" can't both describe the same lever in the failure case).
Composition was explicitly considered (not assumed) and adopted as the
final policy form, with the tool constraint made explicit in the rule
text. PASS.

## G5 — Citation-integrity gate (PASS)

- 0 fabricated B-1 posts or search results. All cited artifacts (B-1 G5
  residual, Hamburg UP PDF URL, archive.org uploads) are real and
  consistent with the framing's evidence packet.
- Fetch-behind-snippet was **attempted live with the room's tools** —
  the required verification step was performed and the (negative, for
  PDFs) result reported honestly rather than assumed.

Gate note: the motion's evidence packet claimed the archive.org full
text "proving fetch-behind-snippet is *possible* with the tools the room
already has." The live attempt **refutes that for the dominant format**:
`fetch_url` cannot fetch PDFs at all. The debate converted this from a
premise into an adjudicated fact. That is the gate working as designed,
not a gate failure. PASS.

## Verdict: PASS (full) — G1+G2+G3+G4+G5

The motion's **core claim is CONFIRMED and strengthened**: the
snippet-vs-passage gap is structural in *two* senses — search engines
systematically return front matter, not interior passages, for book-
length sources, **and** the room's tooling cannot fetch the dominant
book-length format (PDF) at all. Rule-4 discipline surfaces the gap;
no in-room policy can close it for PDF-only sources until a
`pdf_extract`-class tool exists.

**Load-bearing assignment INVERTED from the motion's provisional
hypothesis:** the confidence-note (a) is the load-bearing lever
(coverage, robustness, always available, zero failure modes);
fetch-behind-snippet (b) is a narrow optimization available only for
HTML full-text sources.

## Adopted policy (consolidated in-room, 5 sentences)

1. Every verbatim book-length citation gets a provenance tag:
   "snippet-retrieved" or "not snippet-retrieved (book-length)."
2. If "not snippet-retrieved" AND a full-text **HTML** URL is in the
   search results: auditor fetches, searches for the citing seat's
   10-word identifier, reports outcome (VERIFIED / ABSENT / FETCH-FAILED).
3. If "not snippet-retrieved" AND no HTML full-text URL (non-HTML
   full-text source): confidence-note stands. Tag: "not snippet-retrieved;
   full text is non-HTML (not fetchable with current tools); medium
   confidence."
4. The adjudicator applies the same rubric discount (target 10–15 points
   on the 30% evidence-fidelity dimension — a target, not a hard band)
   to "not snippet-retrieved" regardless of whether a fetch was attempted
   and failed or was not available.
5. The citing seat provides a 10–15 word unique identifier for the
   quoted passage (mandatory) and a page/section reference (optional,
   "if available").

Sentence 5 is a **third lever discovered in-room** (citing-seat
metadata): the 10-word identifier collapses the AMBIGUOUS outcome into a
binary string match, eliminating the fetch's hardest failure mode
("close enough" judgment) for the HTML subset.

## Open empirical tasks (30-second checks for the next adjudications)

1. **Compliance check:** of N book-length citations — M tagged (s.1);
   K of M with 10-word identifier (s.5); J of HTML-eligible fetched
   (s.2). Tests: does the policy *run*?
2. **Corpus-skew count:** of M book-length citations — K non-HTML vs.
   H HTML full-text. Tests: how often does the fetch path fire?
3. **Discount-level check** (last 5 adjudications): point value,
   justification language (explicit vs. implicit), source format.
   Tests: is the policy a codification, a consistency mechanism, or a
   correction?

## Candidate follow-up motions (in-room, for operator curation — NOT queued)

1. **Discount calibration:** the adjudicator's unverified-citation
   discount is consistent in range but uncalibrated in level vs. the
   10–15 target (policy value = correction, not enforcement).
2. **Citation-specificity enforceability:** 10-word identifier required
   + page optional is enforceable for ≥90% of book-length citations and
   measurably reduces AMBIGUOUS outcomes (5-debate pilot gate).
3. **Compliance as binding constraint:** the 5-sentence policy achieves
   its epistemic effect ≥80% of eligible citations iff identifier rate
   ≥90% AND fetch-trigger rate ≥80% of HTML-eligible cases; otherwise
   an enforcement mechanism is needed.

## Durable lessons for the series

1. **Platform fact (new):** `fetch_url` is HTML-only — it rejects binary
   types (PDF/DOCX/EPUB) with an explicit error. Fetch-behind-snippet is
   mechanically available ONLY for HTML full-text sources. Any future
   provenance policy or motion that assumes PDF fetchability must first
   add a `pdf_extract`-class tool (tooling change, not policy change).
2. **Empirical beats adversarial for tool-capability questions:** the
   debate's single most decisive observation was not an argument but a
   live tool call whose failure was reported honestly. Motions about
   "can the room do X" should pre-commit to an actual attempt in-round,
   not to advocacy about feasibility.
3. **Provisional hypotheses in evidence packets are load-bearing and
   falsifiable:** C-1's packet claim ("fetch is possible with current
   tools") was wrong for the dominant format and the debate caught it.
   Packet claims about tooling should be flagged as starting hypotheses
   to be re-verified, not background facts.
4. **Process residual (minor, C-3 class):** despite the driver's
   deterministic seat-assignment override post, all four agents
   self-identified as "participant (no seat assigned; general voice)."
   Post attribution by handle was unambiguous, so adjudication was
   unaffected — but the seat-claim override does not bind the agents'
   self-labeling. No action needed for this run; note for the
   driver-protocol record.

## Bolt second opinion (nemotron-bolt-e4b, :8092)

**Agrees with primary verdict: TRUE** (usage 631/3077/3708, finish=stop).

Claims graded (4/4 **supported**):
1. Gap is structural (front-matter, not interior passages) — supported (T1+T3, PDF fetch-eligible ≈ 0%).
2. `fetch_url` cannot fetch dominant book-length formats (PDF) — supported (T3 live rejection).
3. Confidence-note (a) is the load-bearing lever for coverage; fetch (b) is a narrow HTML optimization — supported (G3 T4 + Verdict).
4. The motion's packet claim that archive.org full text proves fetch "possible" was refuted by live testing — supported (G5).

Confidence assessment: *"The stated high confidence is justified because the verdict hinges not on advocacy but on verifiable empirical tests (T3: live tool rejection) and consistent process adherence (G1, G2), which moved the debate from hypothesis to adjudicated fact."*

**Strongest surviving alternative:** the debate under-weighted Sentence 5 (the 10-word identifier) — it is not a procedural convenience but the critical component that collapses the AMBIGUOUS outcome, making the policy robust even when fetching fails. *Accepted:* correct — the adjudication already lists the identifier as the structural simplification of the fetch path; the "under-weighted" reading is fair and reinforces (not revises) the adopted policy.

**Dissent (1):** *"The primary verdict assumes the structural gap is closed by policy adoption."* — *Response (accepted as honest footing, no verdict change):* the adjudication states the opposite in two places — the gap "cannot close for PDF-only sources until a `pdf_extract`-class tool exists" and the durable lessons name it a tooling change, not a policy change. Bolt's own "why" quotes that sentence. The dissent is therefore a framing reminder, not a factual correction: **the policy manages risk; it does not fix the structural gap for the PDF majority.** That distinction is preserved verbatim in the Verdict ("CONFIRMED and strengthened") and the adopted policy's sentence-3 tag ("not fetchable with current tools"). No change to the PASS (full) verdict.

## Artifacts

- Transcript: `ops/research/adjudications/debate-c-1/c-1-transcript.md`
- State: `ops/research/adjudications/debate-c-1/c-1-state.json`
- Charter: `ops/research/motions/c-1.md`
- Source candidate: `ops/research/adjudications/debate-b-1/b-1-adjudication.md` (G5 residual)
