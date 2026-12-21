# EXP REQ / DATA REQUIRED long-tail — verified inventory, 2026-12-21

Refresh of `docs/research/experiment-feasibility-triage.md` (2026-12-11/12), which
was stale: eight motions have since closed. Every status below was re-verified
against a closeout file, ADR, or commit in this session. "No closeout file" =
no `docs/research/*<n>*` closeout and no closeout commit found as of this date;
the motion remains at its last adjudicated provisional verdict.

## Closed since the triage (8)

| Motion | Closure | Evidence |
|---|---|---|
| 03 (F6 crash-recovery) | CLOSED | ADR-0015, commit `607db45` (2026-12-15) |
| 05 (ARA) | CLOSED | Phase 1 + Phase 2 closeouts (`docs/research/ara-phase*-closeout.md`) |
| 06 (RRF) | NO-GO at step-0 → fallback adopted | `docs/research/battery06-step0-no-go.md` + `ops/research/motion06-rrf-feasibility-and-fallback.md` (corpus <1,000 docs; FTS-only default kept) |
| 15 (verification scheme) | CLOSED | `docs/research/motion15-closeout.md` |
| 17 (migration probe) | CLOSED | `docs/research/motion17-closeout.md` (postscript: probe executed) |
| 18 (orphan ratio) | CLOSED, verdict (c) | `docs/research/motion18-orphan-ratio-closeout.md` + ADR-0084 |
| a-1 (Tier-2 existence) | CLOSED, kill Tier-2 | `docs/research/a-1-closeout-2026-12-21.md` |
| 21 (Part B) | CLOSED, provisional (c) | `ops/research/adjudications/debate-21/` |

## Open — mechanical (agent-executable, no human input)

| Motion | What the decisive experiment is | Cost class | Gate |
|---|---|---|---|
| 07 (graph-RAG gate) | **Anchor measured this session — see below. Specialist gate CONFIRMED; full experiment not justified.** | — (decided zero-GPU) | — |
| 02 | Multi-seed re-fire of the contested comparison | GPU burn, hours | ≥1h pre-flight |
| 04 | Compute-matched protocol comparison | GPU burn, hours | ≥1h pre-flight |
| 08 | Compute-matched protocol comparison | GPU burn, hours | ≥1h pre-flight |
| 10 | Contested comparison re-fire | GPU burn | ≥1h pre-flight |
| 13 | Retrieval/RAG comparison (candidate follow-ups drafted) | GPU burn | ≥1h pre-flight |
| 14 | C2 battery (spec draft exists; `14-c2-battery-spec-draft.md`) | GPU burn, hours | ≥1h pre-flight |
| 16 | Contested comparison (candidate follow-ups drafted) | GPU burn | ≥1h pre-flight |
| 20 | Verification-scheme comparison | GPU burn | ≥1h pre-flight |

## Open — human-gated (cannot be executed by the agent)

| Motion | Blocker |
|---|---|
| 09 | Operator usability battery — needs the operator as subject |
| 11 | Operator usability battery — needs the operator as subject |
| 12 | Operator usability battery — needs the operator as subject |

## Open — external-data / DATA REQUIRED

| Item | Blocker |
|---|---|
| ie-3 | External dataset not in hand |
| ie-4 | External dataset not in hand |
| ie-5 | DATA REQUIRED — external corpus |
| b-2 | DATA REQUIRED — external corpus |
| b-3 | DATA REQUIRED — external corpus |

## Motion 07 calibration-anchor measurement (executed 2026-12-21, zero GPU)

Pre-registered decision rules (`ops/research/adjudications/debate-07/07-adjudication.md`):
corpus <80K → specialist gate a priori; 80K–120K+ → full stratified comparison;
query mix >70% precise-lookup → specialist gate regardless of corpus scale;
35–40%+ relational → convergence regime; <35% relational → (c) with strata 3–4 triggers only.

**Corpus (packaged stack, `agora-app-postgres`, measured this session):**
376 distinct sources, 2,565 passages, 2,147,632 chars ≈ 358K–537K tokens
(chars/6–chars/4 bounds; no tokenizer in the venv). Dev DB is larger
(8,962 passages, 2,794,120 chars). Either way the corpus sits in the
80K–120K+ band, which alone would demand the full comparison — the
query-mix rule is the deciding one.

**Query mix (77 `library_search` calls, 49 distinct queries, packaged DB):**
44/49 (≈90%) are precise-lookup — single-paper title/author-year word bags
(Du 2023 multiagent-debate paper, "Should We Be Going MAD", surface-code
topic) and single-entity exact phrases ("capital of France Paris").
5/49 (10%) carry a causal "why became" marker; none are multi-entity
relational / corpus-wide (strata 3–4).

**Verdict:** query mix >70% precise-lookup (90%) AND <35% relational (10%)
→ **specialist gate (option c) confirmed**. The full 4×3×7×4 stratified
experiment is NOT justified. Caveat: n=49 distinct queries is below the
100+ target and strata 3–4 are under-powered (<30), so this is descriptive,
not confirmatory, for the relational strata — re-anchor only if the query
mix shifts (relational ≥35%) or the corpus grows past 1M tokens.

## Highest-ROI order for the remaining open items

1. **07 — done above** (zero-GPU decision, closes one EXP REQ).
2. **14 C2 battery spec → execution**: the only remaining open item with a
   draft spec already in hand; pre-flight then fire when the :8090 slot is free.
3. **02 / 04 / 08 / 10 / 13 / 16 / 20**: GPU-burn re-fires, one at a time,
   each behind the ≥1h pre-flight checklist; order by adjudication
   impact (paper claims depending on them), not by number.
4. **09 / 11 / 12**: schedule operator usability sessions — agent cannot do them.
5. **ie-3 / ie-4 / ie-5 / b-2 / b-3**: unblock only when the external data lands;
   no agent action available. Do not re-litigate.

No GPU was burned and no test suite was run for this inventory; the
motion-07 measurement is read-only DB queries against the packaged stack.
