# A-4 adjudication — Provenance-aware memory vs larger context window

- **Run:** `01a25d06-3c3e-7a9d-8019-2c64f49c61da` (forum_session, completed)
- **Room:** `01a25d06-3a48-7ed4-82b1-38e2cf75cd79`
- **Mode:** D1 (visible room, four seats), ADR-0083 B′-platform standing default
- **Draw:** **ADR-0083 confirmation draw #6** (4/4 seats bound, `seat-enforce: 1`)
- **Transcript:** `a-4-transcript.md` (35 posts, ~57 min)
- **Verdict:** **PASS (full)**

## Motion (verbatim)

> Long-running research agents need provenance-aware, contradiction-preserving
> memory more urgently than larger context windows.

A **science** motion — a claim about *which capability is the more urgent
investment* for long-running research agents (decision artifact = a **record
schema** distinguishing observations / interpretations / hypotheses /
provisional conclusions), NOT a design motion about what this platform should
build.

## ADR-0083 seat telemetry (confirmation draw #6)

Driver-end and host-side `seat_telemetry.py` CLI **agree**:

| metric | value |
|---|---|
| in_seat | **1.000** |
| crosstalk | **0.000** |
| drift | **0.000** |
| other | 0.000 |
| n (self-seating posts) | 31 |

All four seats posted exclusively in-seat. No "participant" self-claim drift, no
seat swaps, no fifth-voice drift. (Author display "defender" rendering under the
advocate seat is the expected D1 label mapping, not drift.) ADR-0083 0/0 streak
extends to **6/6** (ANE-2-B′, 05, A-3, ANE-3, 15, A-4).

## G1–G5 (pre-committed, `ops/research/motions/a-4.md`)

**G1 — genuine independence in Round 1: PASS.** All four seats posted an
initial position with a stated confidence AND a counterargument against their
own position:
- advocate — 0.72 (later 0.68), concedes the urgency ranking is a hypothesis to
  be tested, not a demonstrated finding; concedes the per-category data is not
  fully published.
- challenger — 0.65, concedes provenance-aware memory is *valuable*; disputes
  that the evidence compels the specific urgency ranking.
- evidence-auditor — 0.60, concedes the direction (structure matters for
  resolution failures access alone does not fix) while holding the ranking is
  not yet demonstrated; flags it may be "too strict" in requiring a controlled
  test.
- synthesizer — posted an initial position per the Round 1 operating rule,
  converging on the axis-neutral record schema.

**G2 — scope precondition honored: PASS.** Seats argued the *science* question
(which axis is more urgent for long-running research agents), not an
Agora-architecture recommendation. Agora's own memory stack was cited as a
**live instance under examination** (the claim-ledger, explicitly scoped as a
single-platform engineering hypothesis that "remains an engineering hypothesis").
No seat made "Agora should build X" its main claim. The 0.55–0.60 deployment
asymmetry claim (confident false assertion vs detectable miss) was flagged as a
deployment claim not in the cited data — correctly kept out of the finding.

**G3 — all five decisive tests worked: PASS.** Each received substantive
cross-examination, not a name-drop:
1. **Operational urgency** (advocate test #1) — what makes an axis "more
   urgent" operationally; the failure-mode asymmetry.
2. **Substitutability** (advocate test #2) — can a larger window substitute for
   the memory axis on the stated workload.
3. **Conflict-causation** (the five-test cross-examination) — does the
   multi-agent result show truncation-at-handoff, not missing links.
4. **LongMemEval category-to-axis mapping** (advocate test #4) — maps each
   LongMemEval failure category to an axis; honestly labeled [Interpretation]
   0.70 because the per-category breakdown is not published in the needed form.
5. **Falsification** — what observation flips the ranking (the intermediate
   condition, G4/G5).

**G4 — two axes stay distinct: PASS.** No seat conflated "access to history"
with "memory." The LongMemEval result was correctly read as "raw access is not
reliable memory" — it varied *access mode* (evidence sessions vs full history)
within a unified index-retrieve-read framework, NOT memory *structure* (typed
supersedes/contradicts edges vs flat store) as an independent variable. The
claim-ledger instance is explicitly scoped as a single-platform engineering
hypothesis, not general-efficacy evidence. The intermediate condition
(retrieval over immutable originals with full source attribution, temporal
context, and original phrasing — no typed edges) is the condition that keeps
axis 2's specific feature (typed edges) distinct from axis 1 + good
presentation.

**G5 — citation gate: PASS (0 fabricated sources).** Both load-bearing
citations live-verified exact against primaries:

| citation | transcript | primary source | verdict |
|---|---|---|---|
| LongMemEval GPT-4o 0.870 → 0.606 (30.3% drop) | advocate/auditor | Wu et al., arXiv:2410.10813, ICLR 2025 (evidence sessions vs full history) | **exact** |
| Multi-Agent Memory Inconsistency: detection 16.2% → 13.2%; pair recall 68.7% at source → 24.4% at lead; 35.2% worker reporting | auditor/challenger | Zhang et al., arXiv:2611.22245 (v2) | **exact** |

No fabricated sources. The record schema (decision artifact) is produced and
**names the observation that would falsify it** (the intermediate condition,
below). The causal distinction the auditor drew — conflict detection falls
because the worker-to-lead **handoff truncates the pair** (68.7% → 24.4%), NOT
because contradiction links are missing — is exactly what the primary supports.

## Per-seat score (argument completeness vs D1 protocol)

- **evidence-auditor — strongest seat.** Drove the conflict-causation
  distinction (truncation, not missing links), caught the per-category data gap
  and honestly down-labeled the LongMemEval mapping to [Interpretation] 0.70,
  and validated the intermediate condition. This is the D1 evidence-auditor
  doing exactly its job.
- **advocate — strong, honestly calibrated.** Held the axis-2 direction,
  produced the category-to-axis mapping (test #4), and correctly lowered
  confidence 0.72 → 0.68 when challenged that the operational definition is
  computable-in-principle but not-yet-computed. Framed the ranking as a
  well-motivated prior, not a finding.
- **challenger — strong.** The intermediate condition is the room's single most
  important contribution, and the challenger argued it hardest: at the stated
  workload's scale (n=5–8 relevant claims per handoff), the typed edge's
  marginal value over well-presented retrieval is real but small.
- **synthesizer — strong.** Produced the **axis-neutral record schema** as the
  decision artifact (the right design choice — it lets the decisive experiment
  test the ranking without presupposing the answer), embedded the intermediate
  condition as the named falsifier, and closed with the room consensus
  (supported as a well-motivated prior, 0.65; not demonstrated as a finding).

## Decision artifact (what this motion settles)

- **Verdict:** the motion is **supported as a well-motivated prior**
  (confidence ~0.65, room consensus) for the stated workload (long-running,
  multi-session, multi-agent, update-heavy, retraction-prone). It is **not
  demonstrated as a finding.** The flip condition is named and falsifiable.
- **The record schema (the artifact):** an axis-neutral spec for what a record
  must carry — four tiers (observations / interpretations / hypotheses /
  provisional conclusions), each with provenance, temporal scope, confidence,
  contradiction/supersession links, retraction handling, and
  competing-interpretation handling. It specifies *what a record carries*, not
  *which mechanism implements it* — so the decisive experiment can confirm or
  refute the ranking without presupposing the answer.
- **The named falsifier (intermediate condition):** retrieval over immutable
  originals with full source attribution, temporal context, and original
  phrasing (no typed edges). If this condition **matches or exceeds the typed
  store on all four target metrics** (knowledge-update accuracy, abstention
  accuracy, conflict-detection rate, retraction-propagation latency) **at lower
  total cost** for a corpus with **≥20 updates and ≥5 retractions**, the
  ranking is falsified. All three non-synthesizer seats independently
  identified this condition — the 2×2 design as originally framed could not
  distinguish axis 2's typed edges from axis 1 + good presentation without it.
- **Robustness condition (named):** the urgency ranking (axis 2 more urgent)
  is robust if and only if the extraction error rate for a provenance store is
  below 12%; above 12%, the ranking is sensitive to the cost term and the
  intermediate condition becomes the preferred default.
- **Cheapest next measurement (all four seats):** the per-category LongMemEval
  full-history penalty — the single most important missing data point that
  constrains the motion's inputs (must use existing per-question data or a
  minimal re-scoring pass, not a full re-run).
- **Cross-reference to 05's in-session routing verdict:** 05 settled the
  intra-session vs cross-session boundary; A-4's cross-session memory axis is
  the longer-horizon complement. The record schema's temporal-scope field is
  where the 05 boundary is encoded for cross-session claims.

## Bolt second opinion

`second_opinion_bolt.py` (nemotron-bolt-e4b, :8092 CPU lane, run 2026-12-09):
**agrees_with_primary_verdict = TRUE, 4/4 claims supported.**

- **Claims (all supported):** (1) motion supported as a well-motivated prior,
  not a finding; (2) decision artifact = axis-neutral record schema with four
  tiers; (3) named falsifier = intermediate condition (immutable originals +
  full attribution + temporal context, no typed edges); (4) primary evidence
  (Wu et al. / Zhang et al.) exact, not fabricated.
- **Dissent (1, label-ambiguity class, disposed):** "supported as a
  well-motivated prior" may be misread as the final, definitive state.
  Disposed by the standing gate-verdict note adopted for A-3/ANE-3/Motion 15:
  **PASS (full) is the gate verdict, not motion settlement** — the adjudication
  itself carries "not demonstrated as a finding" in the verdict line and names
  the falsifier, so the dissent does not stand as a substantive objection.
- **Strongest surviving alternative (Bolt):** a large context window with
  robust presentation suffices at lower total cost *if* the provenance store's
  extraction error rate exceeds 12%. This is exactly the robustness condition
  + intermediate condition the room named — Bolt's alternative is the artifact's
  own falsification path, not a new one.
- **Overall (Bolt):** "The adjudication is internally consistent, accurately
  tracking the distinction between a motivated prior and a demonstrated
  finding. The structural and evidentiary checks (G5) are sound."

## Commit

`a-4-adjudication.md` + `a-4-transcript.md` + `a-4-bolt.json` committed; room
archived after commit; next = **I-1** (D2, modern geographic peaks of
haplogroup I vs subclade-resolved ancient-DNA time series,
`ops/research/motions/i-1.md`, fire-ready — DOIs already verified).
