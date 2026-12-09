# Debate series — charter coverage audit

Lane-safe inventory of all 41 dossier motions + room-generated candidates,
against the actual `ops/research/motions/` charters. Regenerated 2026-12-08
(after pre-staging 04 + A-2). This is the single source of truth for "what
is chartered, what is complete, what is still open" — the series index
(`docs/research/debate-series-index.md`) carries the *narrative* progress;
this carries the *coverage* state.

**Tally (41 dossier motions):** 8 COMPLETE · 3 chartered (pending run) ·
30 unchartered. (Updated 2026-12-08: EXP-1 **closed** — B-5/IE-2/A-5 all
complete; `independent_briefs` ADOPTED as the default debate protocol, so the
remaining chartered dossier debates (04/A-2/ANE-2) run on that arm. Room-generated
C-1/C-2 are queued ahead per series order — C-1 is live.)

## D1 — `agora-research-debate-topics.md` (15)

| Motion | Topic (short) | Charter | State |
|--------|---------------|---------|-------|
| IE-1 | Caucasus–Lower Volga deepest-origin model | `ie-1.md` (+`ie-1-rerun.md`) | **COMPLETE** (att.2 + rerun, ADR-0080 PASS) |
| IE-2 | Tech vocabulary vs computational dates | `ie-2.md` | **COMPLETE** (EXP-1; ADOPT-IB) |
| IE-3 | Anatolian branch reach | — | unchartered |
| IE-4 | Indo-Iranian spread into South Asia | — | unchartered |
| IE-5 | Tree or network | — | unchartered |
| B-1 | Early-Buddhist textual recovery | `b-1.md` | **COMPLETE** (ADOPTED) |
| B-2 | One origin of Mahāyāna? | — | unchartered |
| B-3 | Does cognition require reflexive awareness? | — | unchartered |
| B-4 | Sudden vs gradual misleading? | — | unchartered |
| B-5 | Which evidence governs practice reconstructions? | `b-5.md` | **COMPLETE** (EXP-1 canary + scale) |
| A-1 | Should multi-agent debate be the default? | — | unchartered |
| A-2 | What diversity matters? | `a-2.md` | **chartered** (pre-staged `96d1f0d`) |
| A-3 | Where should autonomy end? | — | unchartered |
| A-4 | Better memory or larger context? | — | unchartered |
| A-5 | More deliberation or stronger verification? | `a-5.md` | **COMPLETE** (EXP-1; ADOPT-IB) |

**D1: 5 COMPLETE · 1 chartered · 9 unchartered.**

## D2 — `agora-ane-i1-debate-dossier.md` (6)

| Motion | Topic (short) | Charter | State |
|--------|---------------|---------|-------|
| ANE-1 | One population vs structured ANE family | `ane-1.md` | **COMPLETE** (D2 PASS full) |
| ANE-2 | ANE-related ancestry in one shared episode? | `ane-2.md` | **chartered** (pre-staged) |
| ANE-3 | Tarim persistence vs immigration | — | unchartered |
| I-1 | Present-day Hg I concentrations → refugia? | — | unchartered |
| I-2 | Where did the I1 expansion begin? | `i-2.md` | **COMPLETE** (ADR-0080 PASS) |
| I-3 | Did I1 expansion carry Germanic ancestry? | — | unchartered |

**D2: 2 COMPLETE · 1 chartered · 3 unchartered.**

## D3 — `agora-20-local-ai-debate-topics.md` (20)

| Motion | Topic (short) | Charter | State |
|--------|---------------|---------|-------|
| 01 | Deterministic outer workflows vs unrestricted orchestration | — | unchartered |
| 02 | Independent investigation before deliberation | `02.md` | **COMPLETE** (D3 PASS, motion not adopted) |
| 03 | Durable execution state vs transcript-as-authority | — | unchartered |
| 04 | Structural diversity vs multiplying personas | `04.md` | **chartered** (pre-staged `96d1f0d`) |
| 05 | Retrieval-first routing vs long-context fill | — | unchartered |
| 06 | Hybrid retrieval + rerank vs dense-only | — | unchartered |
| 07 | GraphRAG specialist vs universal | — | unchartered |
| 08 | Bounded adaptive retrieval vs unrestricted search | — | unchartered |
| 09 | Evidence-centered workspace vs chat-first console | — | unchartered |
| 10 | Risk-tiered autonomy vs uniform approval | — | unchartered |
| 11 | Progressive disclosure vs every-agent-event | — | unchartered |
| 12 | Explicit personalization vs silent adaptation | — | unchartered |
| 13 | Exact repo inspection vs semantic code RAG | — | unchartered |
| 14 | Incremental verified slices vs broad autonomous | — | unchartered |
| 15 | Independent verification vs self-declared success | — | unchartered |
| 16 | Local repeated eval vs headline-score selection | — | unchartered |
| 17 | Typed boundaries vs runtime validation everywhere | — | unchartered |
| 18 | Structured concurrency vs detached async | — | unchartered |
| 19 | Explicit idempotency vs assume exactly-once | — | unchartered |
| 20 | Stateful property testing vs unit-coverage confidence | — | unchartered |

**D3: 1 COMPLETE · 1 chartered · 18 unchartered.**

## Room-generated candidates (NOT part of the 41 — supplement the tail)

From `ops/research/candidate-pool.md` (room proposes → I formalize → operator
picks; **never auto-queued**):

| ID | Source | State | Note |
|----|--------|-------|------|
| C-1 | B-1 | `chartered` (`c-1.md`) | un-snippetable-source provenance; ~1 h |
| C-2 | B-1 | `chartered` (`c-2.md`) | self-constructed falsification probes as D1 norm; ~1 h |
| C-3 | IE-1 rerun / ANE-1 | `candidate` → **driver fix applied** (`3766a8f`) | seat-claim race; a protocol fix, not a debate topic |
| ANe-1a | ANE-1 | `candidate` | f4 proxy-swap; research-program (2-wk genotypes), not a debate |
| ANe-1b | ANE-1 | `candidate` | min discriminating aDNA dataset; research-program (field), not a debate |
| ANe-1c | ANE-1 | `candidate` | topology-agnostic lineage framing; debatable in-series |

## Run order & the "rank vs unrank" resolution

The series index already fixes the **pre-registered run order** (IE-1 → I-2 →
02 → B-1 → ANE-1 → **EXP-1** → C-1 → C-2 → 04 → A-2 → ANE-2 → 05 → A-3 →
ANE-3 → 15 → A-4 → I-1 → 03 → A-5 → I-3 → 13 → …). The pool's own rule is
that it **does not reorder** that series order — it supplements the tail.

**Decision (lane-safe, recorded 2026-12-08):** do NOT introduce a separate
ROI rank that competes with the pre-registered series order. The series order
*is* the run rank (it was chosen to interleave dossiers and follow each
dossier's internal sequence); a competing ROI ranking would create two
contradictory queues and invite post-hoc reordering (the same failure class
as post-hoc gate rationalization). Instead: (a) the pre-registered order
stays authoritative, (b) the pool annotates each candidate with compute +
why-now (below) so the operator can *insert* at a chosen slot (logged, per
the pool's queue-interaction rule), and (c) the EXP-1 pilot is the current
head of the queue (canary live) — the 04→A-2 pair is the next chartered
pair after it. This is the "keep unranked, keep the pre-registered order"
option, made explicit rather than left ambiguous.

### Compute + why-now for the open candidates (the enrichment)

- **C-1 (un-snippetable-source provenance):** ~1 h (D1, 4 seats, 3 rounds).
  *Why now:* B-1's live residual — the structural gap (pipeline has no
  fetch-behind-snippet step) is the single most reproducible evidence-quality
  finding in the series; C-2's probes depend on a clear provenance posture,
  so C-1 first.
- **C-2 (self-constructed falsification probes as D1 norm):** ~1 h. *Why
  now:* B-1's room-invented probes were the strongest evidence behavior;
  making it a standing D1 requirement is cheap and compounds on C-1.
- **ANe-1c (topology-agnostic lineage framing):** ~1 h (D1, 4 seats, 3
  rounds). *Why now:* the only ANE-1 candidate that is a *live debate* (not a
  field/genomics task) and directly closes the vocabulary gap ANE-1 left;
  runnable in-series. ANe-1a/b are research-program motions (2-week
  genotypes / field sampling) — route to a research task, not the debate
  queue.
- **04 → A-2 (the chartered pair):** 04 ~1 h (D3), A-2 ~1 h (D1). *Why now:*
  both are pre-staged and cross-scoped; they run after EXP-1 so A-2's
  science verdict can use EXP-1's reasoning-isolation result + 04's
  agent-profile spec as inputs (see `motions/a-2.md` sequencing note).

## What this means for the queue right now

1. **EXP-1 pilot — CLOSED (2026-12-08).** All 9 cells ran (B-5 + IE-2 + A-5,
   3 arms each); pooled verdict **ADOPT independent_briefs** (MES ≥ 0.20 all
   three motions, SC 0.75/0.75/1.00, CR disarmed by band-OUT, DER ≈ 0; pooled
   cost 1.36× IB-vs-default). Verdict + Bolt second opinion committed and
   pushed (`4e02c9a` / `cbd32ae` / merge `12f0bd1`). `independent_briefs` is
   now the default arm for the series.
2. **C-1 (un-snippetable-source provenance)** — LIVE (run `01a258d0`,
   `independent_briefs` arm, ~1 h). Head of queue; B-1's structural residual.
3. **C-2 (self-constructed falsification probes as a D1 norm)** — chartered,
   ~1 h, next after C-1 (depends on C-1's provenance posture).
4. **04 → A-2 — chartered pair:** 04 ~1 h (D3, design), A-2 ~1 h (D1,
   science). 04 runs first so A-2 can test 04's agent-profile recommendation +
   the EXP-1 isolation result.
5. **ANE-2** — chartered (pre-staged); after 04→A-2 per series order.
6. **30 unchartered dossier motions** — pre-stage ~1 ahead as each slot
   approaches (05, A-3, ANE-3, …); do NOT pre-stage the whole tail.
