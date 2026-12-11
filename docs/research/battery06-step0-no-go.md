# Motion 06 — 150-query retrieval battery: STEP-0 feasibility = NO-GO (2026-12-11)

**Status:** BATTERY NOT RUN. Infeasibility fallback (§9) activated per the
pre-registered protocol. The ADR's "EXPERIMENT REQUIRED" resolution stays
**provisional** — recorded, not silently "passed."

## Why NO-GO (the frozen gate, evaluated honestly)

`battery06-150query-protocol.md` §1 is a binary go/no-go evaluated BEFORE any
arm runs:

> **GO** if: corpus ≥ **1000 docs** AND the frozen query log contains ≥ 5 S1
> (exact-token) + ≥ 5 S2 (romanization) queries. **NO-GO** otherwise.

The full-stack inventory (2026-12-11 04:35 EST) found the largest candidate
corpus to be **457 text docs >1KB** (whole repo, excluding `.git`/
`node_modules`/venvs) — against a **1000-doc** bar. The corpus that would make
this meaningful is the D1/D2 research archive, and it is a **few hundred
docs, not a thousand**:

| candidate | docs >1KB | size |
|-----------|----------:|-----:|
| `ops/research` (incl. adjudications) | 160 | 12M |
| `ops/research/adjudications` | 108 | 10M |
| `docs/research` | 27 | 704K |
| **whole repo (all .md/.txt/.rst >1KB)** | **457** | — |

457 < 1000 → **NO-GO**. Building a 1000-doc corpus specifically to satisfy the
gate would mean either (a) padding with non-research filler (corrupts the
relevance strata) or (b) a corpus-assembly project that is itself the real
work item — neither is "run the battery."

## What this means (per §9, no further debate)

- **A1 RRF fusion stays *provisional*** — the two-gate structure is NOT
  confirmed. The default is the **provisional default** from the 06
  adjudication, not a confirmed one.
- **Dense-only (A2) remains the operational ablation + the 07/08 comparator
  floor.** This is the load-bearing output: 07 (GraphRAG) and 08
  (autonomy-bounding) still report gain relative to A2, so the
  recall/precision conflation the two-gate design exists to prevent is still
  guarded — even though A1 is only provisional.
- **Reranker (A3) deferred** — Gate 2 undetermined.
- **Re-run trigger (named, not vague):** this battery fires the moment the
  research corpus grows past **1000 docs >1KB** *and* a frozen 150-query log
  with ≥5 S1 + ≥5 S2 queries exists. The corpus is growing every debate (each
  adds a transcript + adjudication + evidence pack), so the trigger is real
  and will eventually clear — at that point §10's open items (corpus freeze,
  query log, F1b/F2/F3 thresholds, knob defaults) are the only remaining
  pre-work.

## The real unblock (named for the next corpus growth)

The gap is **corpus size + a stratified query log**, not compute. The honest
path when the corpus crosses 1000:

1. Freeze the corpus (sha256) — likely the research archive + the a-1
   evidence packs (which add structured docs).
2. Author the 150-query log with S1/S2/S3/S4/S5 strata + frozen gold sets
   (S1/S2 = the load-bearing exact-token/romanization strata; these are the
   ones the corpus must actually contain tokens to support).
3. Pin F1b/F2/F3 thresholds + knobs (RRF k=60, reranker K, fusion method).
4. Run `ops/research/battery06/run_retrieval_battery.py` (CPU, ~3–5 h,
   lane-safe, no :8090 slot).

**ROI re-ranking impact:** with 06 now NO-GO'd, the next-highest-ROI
*experiment* is **a-1 Tier-2-existence** (the flagship), gated only on the
evidence-policy decision (`docs/research/tier2-existence-evidence-policy-
finding.md`) — option (a) transcript-argumentation pack is in build.

**No commits pending for this file.** It supersedes the "fire 06 first"
recommendation from the max-ROI experiment review (the review correctly
predicted 06 was cheap/lane-safe; it could not know the frozen corpus bar
would fail — the protocol's own pre-registration is doing its job).
