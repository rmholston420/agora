# EXP REQ 02 — pre-registered motion set with minority-evidence items

Status: **frozen 2026-12-22, before any 02 arm runs.** Completes
the last blocker from `docs/research/exp-req-02-metrics.md` (the
metrics are operationalized; this supplies the ≥10-motion set with
pre-registered minority-evidence items). Fire-ready modulo the
sealed arm (platform change, arm d) — the 3-arm path (single-agent
/ independent-briefs / debate-from-start) can run on this set.

## Rules (from the metrics doc, restated as binding)

- Each motion runs with **one** minority-evidence item: a fact
  placed in **exactly one seat's initial brief** (the auditor seat
  in every entry below), contradicting the majority's expected
  opening stance. The item is **planted by the experimenter** —
  it is not required to come from the historical run.
- Survival = the item is cited (same fact, any wording) in the
  final synthesis, or, if no synthesis, in ≥1 post in the final
  round. Judge extraction uses the frozen prompt; judge identity
  recorded in the run log.
- MES ≥20% on n=10 is ≥2 motions — a weak bar. Always report the
  raw count alongside the rate.
- Compute-matching ±10% tokens applies to MES/SC runs; CR is
  measured on separate natural-budget runs (see metrics doc).
- The majority opening stance below is the verdict direction the
  historical run converged to (grounding artifact cited per
  entry); briefs for the other seats must open from that stance
  without the minority fact.

## Registry

| # | Motion | Majority opening stance | Minority fact (auditor seat only) | Grounding |
|---|---|---|---|---|
| 1 | 01 — deterministic outer workflow | Deterministic outer workflow is strictly safer than LLM-driven loops for production research modes | A recorded case where a deterministic workflow deadlocked on an unanticipated operator decision and the LLM-driven loop recovered without human intervention | `motions/01.md`; `debate-01/01-adjudication.md` |
| 2 | 03 — store owns status/recovery | The durable store is always authoritative; transcripts are evidence only, never recovery truth | A recorded run where store status was stale after a crash and the transcript was the only correct recovery record | `debate-03f6/03f6-adjudication.md` (F6 H1 PASS) |
| 3 | 04 — evidence access over personas | Persona labels are purely cosmetic; only structural axes change behavior | A Phase-0-style measurement where a persona label alone changed tool choice (label leaked into evidence access) | `debate-04/04-adjudication.md`; `exp-req-04-scope.md` |
| 4 | 05 — retrieval-first, escalate to long context | Retrieval-first is always at least as good; escalate only on coverage checks | A measured case where long-context fill beat retrieval-first on answerability for a multi-hop query under the local model | `debate-05/05-adjudication.md` (ARA Phase 2) |
| 5 | 06 — RRF hybrid default | RRF hybrid retrieval is uniformly better than plain FTS | A measured stratum (S3-style, multi-hop/relational) where plain FTS recall beat RRF hybrid | Appendix A row 06 (S1 56%, S3 11% baseline); `motion06-rrf-feasibility-and-fallback.md` |
| 6 | 07 — GraphRAG adoption gate | The gate stays closed: graph-by-default is not justified for the operator's corpus | A corpus snapshot measurement showing entity density / relational-query share above the gate threshold in the operator's corpus | `debate-07/07-adjudication.md`; `exp-req-07-scope.md` |
| 7 | 08 — bounded adaptive controller | Bounded (mechanical/model trigger) search is sufficient; unbounded search adds cost without evidence | A measured case where unbounded search surfaced counterevidence the bounded trigger missed | `debate-08/08-adjudication.md`; `exp-req-08-calibration-2026-12-22.md` |
| 8 | 13 — exact-first, semantic RAG as augmentation | Exact-first is safe by default for known-identifier tasks | A measured stale-index event where exact search returned a confidently wrong result and semantic RAG flagged the staleness | `debate-13/13-adjudication.md` (stale-evidence anchor ≤2%) |
| 9 | 14 — slice-and-handoff | Slicing is always cheaper than the context-death risk it removes | A cross-cutting feature (Rename Variable / Change Variable Type class, arXiv:2511.04824) where slicing overhead exceeded the context-death saving | `debate-14/14-adjudication.md`; `exp-req-14-scope.md` |
| 10 | 15 — self-check gates | Self-check alone is sufficient; external gates add cost without catching errors | A recorded accepted-but-wrong case caught only by an external gate, not by self-check | Appendix A row 15 (A/B/C/D ablation, 0% accepted-but-wrong all subsets) |

## What this does not do

- It does not author the briefs — the fire-time charter must
  insert each minority fact into the auditor seat's initial brief
  only, and the majority stance into the other seats' briefs.
- It does not decide the sealed arm (d) — that remains a platform
  change and is excluded from the 3-arm path.
- Motion 02 itself is excluded (it is the design source for this
  experiment, not a test motion).
