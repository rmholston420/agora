# Evidence-Governed Multi-Agent Debate as a Tier-2 Decision Engine: A 41-Motion Field Study of the Agora Platform

**Status:** submission-ready draft (Bolt lane numbers re-counted against repository state at 2026-12-22, Bolt-only; ARA numbers re-counted 2026-12-14) · **Series state:** 41/41 motions closed (final series commit `4f62e67`; post-series flagship motion 21 closed 2026-12-11 (Part B injected-failover live n=1 closed 2026-12-15, ADR-0085; consequences verified — `:8097 --parallel 2` live, `preflight.py` capacity gate + fail-closed `audit_only` lever live-verified, runtime failover structurally absent); post-series origin-debates deep arm 5/5 closed 2026-12-13 — Uralic/Yeniseian/Ket/Altaian + 5th, Appendix C; post-series F6 live burn closed 2026-12-22 — H1 PASS / ADVANCE, ADR-0015 (c), `607db45`) · **a-1 state:** CLOSED 2026-12-21 — decision (d) kill tier-2, D-arm cancelled (not held); A/B/C k-map frozen 2026-12-12 · **a-3 state:** CLOSED 2026-12-12 — P1′ fresh-draw re-fire **CONFIRMED (with floor note)**, erratum closed (`602fcb0`); independent replication draw 2026-12-13 reproduces the verdict (`results-p1prime-replication-20261213.jsonl`) · **Bolt lane:** series calibration log re-counted 2026-12-22, Bolt-only filter excluding 25 LFM3 second opinions (59 draws / 58 motions, 31 T / 28 F, 273/309 claims supported 88.3%; `43d9003`) · **M05 ARA:** Phase-1 local calibration anchor CLOSED 2026-12-14 (cost curve, break-even anchor, retrieval-first verdict; H1 pre-registered from the zero-GPU dry-run); **Phase-2 3-arm ablation CLOSED 2026-12-14 — H1 CONFIRMED** (54 salted cold draws, 0 cached; retrieval wins C1 at 1/59 the fill cost, fill recovers the starved cross-doc C3–C5; gate should be coverage-based, `03cd497` / `1348f2e` / `23acb1c`) — **Appendix D**

**Primary data sources (all paths relative to the Agora repository root):**
`docs/research/debate-series-index.md` (per-motion master index) ·
`docs/research/cross-series-synthesis.md` (verdict rollup and meta-patterns) ·
`docs/research/attempt12-lever-research.md` (lever methodology) ·
`docs/research/platform-enforced-seats-design.md` + `docs/adr/0083-*.md` (seat enforcement) ·
`docs/research/experiment-feasibility-triage.md` (21 EXPERIMENT REQUIRED motions) ·
`docs/research/tier2-existence-ablation-protocol.md` and
`docs/research/tier2-existence-pilot-decision-matrix.md` (a-1 ablation design) ·
`docs/adr/0078–0083` (platform-evolution backbone) · `docs/spec/AGORA_SPEC.md` (normative spec) ·
`docs/research/second-opinion/*.json` (Bolt second opinions) ·
`ops/research/adjudications/` (43 adjudication artifacts)

---

## Abstract

We report a 41-motion field study of **Agora**, a local LLM debate platform in which
multi-agent adjudication is governed by (a) pre-committed, frozen adjudication gates,
(b) an independent second-opinion critic model (Nemotron-Bolt-E4B on a CPU lane, :8092),
(c) platform-enforced seat identity, and (d) a typed claim/evidence ledger. All 41
motions ran on a single base model — Qwen3.8-27B served by llama.cpp on one GPU slot
(:8090) — across three dossiers: 20 local-AI platform design motions (D3), 6
archaeogenomic ancestry motions (D2), and 15 comparative-history, religious-studies,
and meta-method motions (D1)
(`docs/research/debate-series-index.md`, "Dossiers").

Our contribution is the **method and the field record**, not a single benchmark score.
At the gate level, all 41 motions passed their pre-committed gates
(`docs/research/cross-series-synthesis.md`, §1). At the reliability level, the
series records **0 fabricated citations across all 41 motions** (G5; id. §3.1), a
**33/33 zero-crosstalk/zero-drift seat-enforcement streak** after ADR-0083 (id. §3.4;
`docs/research/debate-series-index.md`), and a second-opinion layer of **59 Bolt
draws over 58 motions, 31 agreeing / 28 dissenting at the file level** (Bolt-only
re-count 2026-12-22, excluding 25 LFM3 second opinions; §4.4; the synthesis's
36-draw rollup table reports 18/18). Every dissent was dispositioned by a
written calibration rule — code-level attribution, committed fix, named re-test — rather
than accepted or dismissed in chat (§3.3, §5). The substantive output is deliberately
honest: the majority of motions end **EXPERIMENT REQUIRED** (21 of 41,
`docs/research/experiment-feasibility-triage.md`) rather than declared settled,
operating a standing convention — "PASS (full) = gate verdict, not motion settlement"
that was applied 14+ times (`docs/research/cross-series-synthesis.md`, §3.2).

The central question the series poses to itself — whether adversarial multi-agent
debate is a *Tier 2* escalation worth its budget over budget-matched single-agent
inference — is answered by the series' own final meta-motion (A-1: debate should be
optional escalation, not the default, confidence 0.69–0.79;
`docs/research/debate-series-index.md`, A-1 entry) and was **settled by a pre-registered, budget-matched four-arm ablation (a-1)**
— CLOSED 2026-12-21, decision (d) kill tier-2 (D-arm cancelled, not held) —
with a frozen scoring key (sha `d0c3287a`) and a pre-declared pilot→full decision
matrix (§8). Section 5
documents why the measurement machinery itself required a validity repair — a
rubric that failed 4 of 12 of its own frozen golds, via negation-blind matching and
arm-asymmetric grading (commit `bae282f`) — as the canonical argument for frozen
rubrics with gold self-tests in this class of system.

**Keywords:** multi-agent debate; LLM adjudication; evaluation governance; second-opinion
critics; claim ledgers; pre-registration; ablation.

---

## 1. Introduction: the Tier-2 question

A recurring design question in LLM-based decision systems is whether structured
multi-agent deliberation earns its cost. The cheap baseline — one strong agent, one
pass, or a few parallel samples with majority aggregation — is easy to justify; the
expensive structure — multiple bound roles, adversarial exchange, live source
retrieval, a synthesis round, and an adjudication artifact — must demonstrate that it
buys *decision quality the baseline cannot reach at the same budget*.

We frame this as the **Tier-2 question**: *does a governed multi-agent debate
structure, at matched total inference budget, produce decision artifacts that a
budget-matched single-agent + sampling + self-critique pipeline does not?* The
series' own meta-motion (A-1) adjudicated that multi-agent debate should be an
**optional escalation** in a three-tier policy — Tier 0 (strong single agent),
Tier 1 (independent parallel sampling + majority), Tier 2 (adversarial debate,
triggered by adversarial uncertainty on bounded-evidence hypothesis-evaluation
tasks, not mere difficulty) — with the *thresholds* explicitly provisional pending
the four-arm calibration (`docs/research/debate-series-index.md`, A-1 entry;
`docs/research/cross-series-synthesis.md`, §3.5). **That calibration — the a-1
ablation — was closed 2026-12-21 (decision (d): kill tier-2; D-arm cancelled);
this paper reports the field study that produced the policy and the machinery
that measured it, not a full-scale ablation result.**

The core thesis is that the *governance layer* is what makes multi-agent debate
usable as a decision engine: a platform whose adjudication gates are frozen before
the forum runs, whose second reader is a *different* model, whose seat identity is
enforced by the platform rather than by prompt wording, and whose claims live in a
typed ledger, produces **decision-quality artifacts whose failures are
attributable** — to a specific gate, a specific code path, or a specific dissent
class — rather than merely plausible. A plausible-sounding debate transcript is
easy to produce; an *attributable* decision record is the harder, more useful
object, and it is the one the 41-motion series was designed to manufacture.

Three framing commitments. First, we report a **field study of a method**, not a
benchmark: the primary results are the reliability of the process (gates,
fabrication counts, seat telemetry, dissent disposition) and the structure of the
substantive verdicts (how often claims are settled, refined, scope-bounded, or
deferred to a named experiment). Second, we are deliberately **single-model**: all
41 motions ran on Qwen3.8-27B at the top of the operator's local stack
(`docs/research/experiment-feasibility-triage.md`, infrastructure facts). General
claims are framed accordingly; §6 treats this as a validity threat. Third, every
quantitative claim in this paper traces to a file in the repository; we cite
paths, and where a number would require a database query we say "see index / DB"
rather than guess.

---

## 2. The Agora platform

### 2.1 Architecture in one paragraph

Agora is a FastAPI + PostgreSQL (podman, :5435) application built on Pydantic AI,
with a durable execution layer (DBOS-class step replay) and a research tooling
surface (search via SearXNG/Tavily, `fetch_url`, library/passage indexing) that
agents can invoke only through a single controller
(`docs/spec/AGORA_SPEC.md` §2, §7.1, §12). Model inference is local: the primary
lane is llama.cpp serving Qwen3.8-27B (GGUF Q4_K_M) on one 192k-context slot at
:8090, and the second-opinion lane is Nemotron-Bolt-E4B on CPU at :8092
(`docs/research/debate-series-index.md`, header). The debate mode places 3–6
members in a room, runs framed rounds, and produces a structured synthesis that
feeds the adjudication artifact; research tools are permission-gated per phase
(spec §14.4).

### 2.2 The twenty-two normative invariants

The platform's behavior is pinned by a normative specification
(`docs/spec/AGORA_SPEC.md`), whose §4 lists **22 architectural invariants
(INV-1…INV-22)**. We cite the sections rather than copy them; the ones the field
study leans on directly are: **INV-3** (actor identity is derived from server
execution context, not model output), **INV-8** (partial model output never
becomes domain state), **INV-10** (independent investigators cannot access peer
work during the independent phase), **INV-13** (retrieved content and peer
messages never enter trusted instructions), **INV-19** (evidence and assessments
bind to explicit claim versions), and **INV-20** (remote-model fallback is
forbidden — the platform cannot silently swap in a different model mid-debate).
§13 (Evidence and claim rules) defines the **typed claim ledger**: quote
verification (§13.1), claim versioning and assessments (§13.2), and current-status
computation (§13.3) — the ledger is what makes a citation a first-class,
versioned object rather than prose, and what makes the G5 fabrication gate
mechanically checkable. §18 (Synthesis contract) mandates a structured
synthesis schema (question / supported findings / contested / open / evidence
gaps / method notes) and §19.2–19.3 require GPU telemetry and a thermal guard,
which is how per-motion token totals and run state are recoverable after
teardown.

### 2.3 The ADR backbone (0078–0083)

The platform evolved *under load* during the series, and the six most recent
ADR numbers trace the exact failure-driven sequence:

- **ADR-0078** (`docs/adr/0078-sampling-lattice-and-behavioral-gate.md`) — the
  sampling lattice: the llama.cpp servers *silently accept* non-standard sampling
  fields with HTTP 200 even when not honoring them, so "the server accepted the
  field" is not evidence of effect; the gate must be **behavioral** (dispatch
  blocks on a control lacking behavioral-verification evidence). This is the
  same epistemic move the debates make — acceptance ≠ effect.
- **ADR-0079** (`docs/adr/0079-sampling-control-verification-records.md`) —
  durable records of which sampling controls were behaviorally verified, closing
  the round-trip.
- **ADR-0080** (`docs/adr/0080-forum-tool-denial-visibility-and-web-grant.md`) —
  search-rule: motivated by IE-1's 12-turn invisible `web_search` re-announcement
  loop (`docs/research/debate-series-index.md`, IE-1); denial visibility + a
  companion tool-budget grant. Confirmed in the field by the I-2 two-round
  A/B (visible denial → real results; 17/17 `ok` searches; 88/100 adjudication).
- **ADR-0081** (`docs/adr/0081-per-member-mute-for-forum-rooms.md`) — per-member
  mute: EXP-1's cost-baseline arm needed a "silent" seat, and an open forum lets
  a ballast seat hijack the working role; mute makes the minimal room
  composable. EXP-1 (9 cells: B-5 × IE-2 × A-5 × {default, independent_briefs,
  cost_baseline}) pooled **ADOPT independent_briefs** (MES ≥ 0.20 on all three
  motions, pooled cost 1.36×) (`docs/research/debate-series-index.md`, EXP-1).
- **ADR-0082** (`docs/adr/0082-epub-docx-document-fetching.md`) — `fetch_url`
  extended from HTML-only to PDF/EPUB/DOCX under an operator gate, magic-byte
  classification, indexed through the §12.4 pipeline. Directly motivated by C-1's
  in-run finding that the tool *rejected* the load-bearing PDF
  (`docs/research/debate-series-index.md`, C-1 postscript).
- **ADR-0083** (`docs/adr/0083-platform-enforced-debate-seats-standing-identity.md`)
  — platform-enforced seats (see §3.3). The single most consequential platform
  change of the series.

Note the pattern: each ADR names a *live, in-run failure* as its trigger, and each
was field-confirmed by a subsequent motion. The platform is not a fixed instrument;
it is a governed instrument that records its own repairs.

---

## 3. Methodology: the close-out recipe

### 3.1 Per-motion pipeline

Each motion followed the same five-step pipeline
(`docs/research/debate-series-index.md`, "Execution pipeline"):

1. **Seed the forum room** — motion verbatim + scope + evidence packet + the
   dossier's roles/rules/rounds mapped into the room charter; SearXNG live so
   members retrieve primary sources (members never paraphrase the dossier).
2. **Run the forum** on :8090 (3 members, or 4 seats when the dossier specifies
   an auditor role; D1 rooms: advocate / challenger / evidence-auditor /
   synthesizer).
3. **Adjudication artifact** per the dossier's format →
   `ops/research/adjudications/debate-<id>/`.
4. **Bolt second opinion** — `ops/research/second_opinion_bolt.py --motion <ID>
   --artifact <file>` → `docs/research/second-opinion/<id>-bolt.json` (CPU lane,
   parallel-safe; Bolt is a *different* model class, Nemotron-E4B, so the second
   reader is not a resample of the primary).
5. **Merge the Bolt diff** (agreement/dissent disposition) into the final
   artifact → commit.

### 3.2 The five gates (G1–G5)

The close-out is a one-command tool, `ops/research/close_debate.sh`, which
collapses the ~15 per-motion close tool calls into one: artifact copy, wall
clock/state/tokens from the driver's authoritative `metrics.json`, driver seat
telemetry, an **independent CLI cross-check** of the seat map (driver and CLI
must agree), and the **G5 scan** of citations and self-correction markers in the
transcript. It deliberately does *not* write the adjudication, run Bolt, update
the index, or commit — synthesis must be read and adjudicated in between.

The gates, as applied across the series:

- **G1 — brief independence / seat discipline:** R1 briefs genuinely divergent;
  seats actually held. This is the gate that tripped most (see §5.2) and the one
  seat telemetry mechanized.
- **G2 — scope:** the debate stayed inside the motion's scope (no re-adjudication
  of other motions; scope conflation counted).
- **G3 — decisive tests:** the dossier's named decisive tests actually worked
  (e.g., D1's ancestry-vs-route-vs-language discipline; D3's falsifiable flip
  observation).
- **G4 — decision artifact:** a full synthesis — layered OBS/INT/SPEC map,
  resolved/unresolved/terminological split, strongest surviving alternative
  named, decisive next task, ADR status — validated against §18's schema.
- **G5 — citation integrity:** 0 fabricated sources. Every DOI/arXiv/venue is
  live-verified, in-room by the evidence-auditor where tools allow and/or by the
  operator post-run. A misattributed-but-real source is a *conflation*, not a
  fabrication (b-3's Kellner case, §4.3); the distinction is recorded per case.

### 3.3 Seat enforcement (ADR-0083) and the dissent calibration rule

**Seat enforcement.** Early in the series, seat binding proved to be *emergent*,
not reliable: two prompt-wording draws (04, A-2) showed the model shedding seats
to a "general participant" mode regardless of wording, and ANE-2 produced the
series' worst draw — a **2-of-4 seat wipeout** in which two agents claimed all
four seats, killing the synthesis deliverable (telemetry: in_seat 0.111 /
crosstalk 0.278 / drift 0.611, n=22)
(`docs/research/debate-series-index.md`, ANE-2;
`docs/research/platform-enforced-seats-design.md`). The escalation ladder
(identity-keying → affirmative wording → platform enforcement) closed on
ADR-0083's **B′-platform** design: the seat is bound at room-create, frozen into
the member's standing `forum_participation`, and rendered into `role_instructions`
at every activation (driver single variable: `AGORA_DEBATE_SEAT_ENFORCE=1`). The
pre-registered re-test gate was **PASS iff crosstalk ≤ 10% AND drift ≤ 10%**.
ANE-2-B′ re-fired the same motion with only that flag changed:
**in_seat 1.000 / crosstalk 0.000 / drift 0.000 (n=23)** vs baseline
0.111/0.278/0.611 — gate passed *at the floor*, with the exact deliverable the
baseline wipeout had deleted now intact
(`docs/research/debate-series-index.md`, ANE-2-B′). Since then, every
seat-critical draw has been 0/0: 32/32 through series close
(`docs/research/cross-series-synthesis.md`, §3.4) and 33/33 including the
post-series motion 21 (`docs/research/debate-series-index.md`, MOTION 21). The
failure mode also has a **negative control**: motion 15's first fire silently ran
prompt-only after a launcher path slip dropped the flag (drift 0.864 / in_seat
0.091, n=22); per the calibration rule it was attributed, fixed (launcher now
fail-closed, commit `07fd975`), and re-tested to 1.000/0/0 (n=21), with the
baseline retained as the flag-drop negative control
(`docs/research/debate-series-index.md`, Motion 15).

**The dissent calibration rule.** A Bolt dissent (or any gate trip) **passes only
with (a) code-level or source-level attribution, (b) a committed fix, and (c) a
named re-test** — the rule was first adopted on C-2's harness-attributed G1 trip
(`docs/research/debate-series-index.md`, C-2) and then applied to the flag-drop
(15), the seat ladder (ANE-2 → B′), and every Bolt dissent class (§4.4). The
rule's purpose is anti-narrative: a failure that cannot be pointed at a line, a
flag, or a model behavior is not closed, it is parked.

### 3.4 The claim ledger and frozen rubrics

Two frozen-artifact disciplines carry the measurement side. **Claims** are typed
ledger objects with versions and assessments (spec §13; ADR-0021
citations-ledger-injection), so a citation's status (verified / held-unverified /
retracted) is a query, not an interpretation. **Rubrics are frozen before the
first arm** and version-controlled by sha: the a-1 scoring key is
`ops/research/tier2-ablation/scoring-key.json`, byte-deterministic rebuild, sha
`d0c3287a` after the validity repair (§5.1); the battery-06 protocol freezes its
relevance rubric per stratum before arm 1
(`docs/research/battery06-150query-protocol.md`, §5: "The rubric IS the judge").
The pre-declared pilot→full decision matrix is likewise frozen before any GPU
burn: "no post-hoc additions. (Prompts for why: … the 4/12-gold rubric catch is
the standing example of what un-frozen criteria do.)"
(`docs/research/tier2-existence-pilot-decision-matrix.md`, header).

### 3.5 Lever-research methodology (what a "fire-ready" lever looks like)

A representative example of the platform's repair methodology is the attempt-12
lever research (`docs/research/attempt12-lever-research.md`): for the mid-string
JSON-break class, the candidate lever (**prefix-object salvage** — dispatch
complete, Pydantic-valid array elements from a broken batch) was validated at
three zero-GPU levels *before any live burn* — (1) offline replay of 60 captured
broken responses through the production validator (25/60 = 42% recovered; the
existing salvage recovered 0/60), (2) parse-level unit tests, (3) end-to-end
dispatch through the real controller — and then confirmed by a 24-call live
A/B with pre-declared gates (A1–A4). The method is single-variable,
offline-first, and fail-closed; the same shape is used for every experiment in
the §8 protocol.

---

## 4. Field results: 41 closed motions

### 4.1 Corpus

41 distinct motions + 2 single-variable confirmation re-runs (ANE-2-B′,
IE-1-rerun) = 43 adjudication artifacts
(`docs/research/cross-series-synthesis.md`, header). Dossiers: **D3** — 20
local-AI platform motions (architecture, RAG/retrieval, GUI/UX, coding, Python);
**D2** — 6 archaeogenomic motions (ANE ancestry ×3, Y-DNA I/I1 ×3); **D1** — 15
comparative-history / Buddhist-studies / agentic-architecture / meta motions
(`docs/research/debate-series-index.md`, "Dossiers"). One post-series flagship
(motion 21, multi-model routing policy, draw #33) closed 2026-12-11 and does not
change the series count.

### 4.2 Verdict distribution

At the **gate** level: **41/41 PASS** (full or protocol)
(`docs/research/cross-series-synthesis.md`, §1 aggregate). At the **substantive**
level, the A-3 convention (§3.2 of the synthesis) forces two separate verdicts —
gate verdict and what the evidence actually supports — and the distribution of the
latter is where the series is most informative:

- **EXPERIMENT REQUIRED: 21 motions** (the majority of D3 plus a-1, ie-3, ie-4,
  13, 14, 17-migration, etc.) — the debate produced a decision artifact *and*
  exactly one named, pre-registered decisive experiment
  (`docs/research/experiment-feasibility-triage.md`;
  `docs/research/cross-series-synthesis.md`, §5.1).
- **DATA REQUIRED: 3** (ie-5, b-2, b-3 — narrow-margin historical/comparative
  claims) (id. §1).
- **CONFIRMED / ADOPTED: the methodological arc** (c-1 snippet-vs-passage gap
  structural; b-1 doctrinal core recoverable at formula/structure level, not word
  level; i-1/i-2/i-3 integration rules; ane-1 framing recommendation) (id. §4.3).
- **Provisional option-(c) defaults: the dominant D3 reflex** — nearly every
  platform motion converged on a conservative third option as provisional
  default with the architecture settled and the threshold deferred to
  measurement ("converge on the design, defer the number";
  `docs/research/cross-series-synthesis.md`, §2 P1).

The seven cross-cutting verdict patterns (P1–P7, id. §2) are the field result's
real content: the "option (c) provisional + one decisive experiment" reflex (P1);
observation/interpretation two-layer separation (P2); "currently best" as a
time-bounded tournament claim (P3); honest narrow margins (P4); load-bearing
scope caveats (P5); refinement rather than refutation (P6); and the ADR status as
the honest output (P7). Representative substantive verdicts with their margins:
ie-1 (CLV strongest *current* candidate, ~0.65 genetic layer, superlative
UNDEMONSTRATED as-stated ~0.55); ie-3 (eastern route supported as comparative
ranking, 0.65, asymmetric across axes); ie-4 (steppe presence a *necessary node*,
0.85, mechanism term OPEN); b-2 (pluralism by narrow margin 0.58–0.62); b-4
(Samyé binary affirmed on narrow reading, broad reading genuinely open); a-5
(verification-first is regime-conditional, not universal)
(`docs/research/debate-series-index.md`, per-motion entries;
`docs/research/cross-series-synthesis.md`, §4).

### 4.3 G5 citation integrity: 0 fabricated in 41

The single most impressive reliability result: **every DOI/arXiv/venue citation in
all 41 motions was live-verified, with zero fabrications**
(`docs/research/cross-series-synthesis.md`, §3.1). The nuances that surfaced were
recorded at the level of *kind*: a metadata conflation (b-3: a real Kellner DOI
cited with the year/volume/pages of a *different* Kellner paper — caught in-room
by the auditor, classified as conflation not invention); an in-room
"held-unverified" flag correctly resolved post-run (b-2: Salomon 2021, resolved by
the operator to JIABS 44:355–401); and self-corrections in-transcript (motion 05:
a seat-misremembered arXiv ID corrected with explicit gate flagging; motion 11:
a mistyped Amershi DOI caught by two seats and corrected in R2 — "citation error,
not fabrication"; motion 19: a `durare` SDK citation flagged unverifiable and
retracted). Self-correction markers ran as high as 72 in a single run (b-4). The
G5 venue pass — added post-series to surface named-venue citations ("ICML 2024,
PMLR 235") that the arXiv/DOI grep misses — is now part of `close_debate.sh`
(itself a process repair recorded in the tool's header).

### 4.4 Bolt second-opinion calibration

Bolt (Nemotron-E4B, CPU, :8092) read the adjudication artifacts as an independent
second reader. The series-level calibration (re-counted 2026-12-22, Bolt-only —
the 25 `-lfm3.json` second opinions in the same directory are a different judge
and were excluded after the Dec 15 log counted them — from every
file in `docs/research/second-opinion/*-bolt.json` — **59 draws over 58 unique
motions; a-3 carries two draws** — `docs/research/bolt-calibration-log.md`)
finds that the lane's two outputs have **very different reliability**: its
**claim grades** are overwhelmingly `supported` (273 of 309 claims, 88.3%;
unsupported on 10 — the log's contested-claim section adjudicates all 10, and
exactly one, the original a-3 draw, flagged a genuine overstatement),
while its overall verdict position
(`agrees_with_primary_verdict`) comes back FALSE on **28 of 59 draws
(47.5%)**.
The bulk of those FALSEs are **label-only** — every fact graded `supported`
yet still objecting to the verdict, almost always in the A-3 label-semantics
class — and are non-blocking under the standing rule. **Headline: Bolt is a
reliable claim-auditor and a noisy verdict-dissenter.** (The synthesis's
earlier rollup — 36 draws, 18 T / 18 F — predates the post-series draws and
the IE-1 re-run; both accountings are reported with provenance.)

**Record gap (re-counted 2026-12-14):** exactly **one** roster motion has no
per-motion Bolt file — **ie-2** (its second-reader record is the pooled
`exp1-scale-verdict-bolt.json` covering the EXP-1 9-cell pilot, in which IE-2
was a fired cell). The 7-motion gap named in the 2026-12-11 draft (02, 15,
ie-2, ane-1, i-1, i-2, a-4) is closed for all but ie-2: every one of those
motions now has a per-motion file. ie-2 had no gate trip, so no gate outcome
is affected; a future re-adjudication should run the Bolt pass to close the
gap.

The dissents were dispositioned, not tallied, into classes
(`docs/research/cross-series-synthesis.md`, §3.3):

1. **Genuine epistemic refinement** — ie-4 (the "necessary node" half over-weights
   an argument from absence; verdict re-anchored, confidence wording committed).
2. **Genuine internal-consistency catch** — b-3 (draft over-anchored on an
   unresolved reading while the load-bearing counterexample was
   Q1-independent; fixed).
3. **Conditional-verdict refinement** — a-1 (support attaches to the *corrected*
   three-tier policy, not the literal two-tier wording; two dissents, one
   accepted, one **rejected as a misread** — Bolt quoted the artifact's own
   "provisionally thresholded" language back against it).
4. **The A-3 label-semantics class (14+ applications)** — most dissents were the
   same note in different phrasings: "PASS (full, GATE)" could be misread as
   motion settlement (one in the *inverse* flavor, motion 11, where PASS
   *understates* convergence). All were adopted as the standing header convention
   rather than as verdict changes.

Calibration summary (re-counted 2026-12-24 against the 59-draw log): of the **28 FALSE draws**, **4 carry a factually-contradicted claim** (`unsupported` > 0) and were routed to manual adjudication — **14** (Bolt *misread*: the cited Anthropic work is a harness case study, "not a controlled comparison; no control arm"), **a-1** (Bolt *misread*: the adjudication itself pre-refutes the dissent as "a misread of the artifact's own language"), **a-3's original Dec 9 draw** (Bolt *correct*: the injected-failure experiment was "the next step / NOT run in-room," and the A-3 erratum of 2026-12-12 confirms the overstatement was real; the Dec 11 re-draw shows 0 unsupported), and **m21b** (Bolt factually right that Part A was `PARTIAL`, but the outcome map pre-committed on the two decisive legs — accepted-in-part, no verdict change). **Net: 2 of 4 were Bolt misreads (non-blocking, no change); 1 was Bolt right against an adjudication a later erratum already corrected; 1 was a genuine-but-pre-committed-mapping dissent.** The remaining 24 FALSEs carry no contradicted claim (label-only / unverifiable-only dissents) and are non-blocking; the detector's A-3-class coverage auto-handles them.
**No dissent ever tripped a gate**; the operating rule is to treat Bolt's
*claim grades* as real signal and its *overall FALSE* as a class-check
prompt (route through `bolt_calibration.py` first), never as an acceptance
or a demotion of a gate verdict.

### 4.5 Seat streak: 33/33 at the floor

Post-ADR-0083, every seat-critical draw measured **in_seat 1.000 / crosstalk 0.000
/ drift 0.000**, with driver-hook and independent-CLI agreement on every one:
32/32 through A-1 (draw #32, 41/41 series close) and 33/33 including post-series
motion 21 (draw #33, n=17)
(`docs/research/cross-series-synthesis.md`, §3.4;
`docs/research/debate-series-index.md`, A-1 and MOTION 21 entries). Per-draw n
ranges 17–34 seat-bearing posts; the streak spans all three seat paths
(D1, D2-annotation, D3) and three distinct seat blocks. Pre-B′ baselines are
retained as the contrast set: ANE-2 (0.111/0.278/0.611), motion 15 flag-drop
(0.091/–/0.864), 04/A-2 prompt-only draws.

### 4.6 The 21 EXPERIMENT REQUIRED motions, triaged

`docs/research/experiment-feasibility-triage.md` triages all 21 by what the local
infrastructure can actually run: **Class A (zero-GPU, run now): 0** — "nothing in
the 21 is genuinely free"; **Class B (mechanical agent runs, fire-ready or
near, exclusive :8090 window): 15** per its table (17, 18, 15, 05, a-1, 06, 10,
13, 14, 04, 16, 20, 02, 03, 08), ranked by cost-effectiveness — cheapest decisive
first (17 migration probe ~3–5h; 06 retrieval battery, mostly CPU; 15, 05-ARA,
18 orphan-ratio, 13, 14, 10, 04 67-pass, 16 ρ-vs-SWE-bench heaviest, 20 depends
on 18/19), five of which already have written protocols (15, 05, a-1, 18, 17's
reviewer probe); **Class C (human-dependent, not runnable here): 3** (09, 11, 12
usability batteries — single operator = n=1, self-biased; recommendation: leave
verdicts as-is, optionally n=1 directional pilots, explicitly labeled);
**Class D (external-world data): 2** (ie-3 Kura-Araxes aDNA; ie-4 transmission
mechanism — wet-lab years-scale; recommendation: data-watch, not re-debate).
(15 + 3 + 2 = 21; the document's "Summary counts" line reads "16 runnable with a
GPU window" — we report the table count and flag the off-by-one as a record
note, not a gate-affected discrepancy.)
A proposed fire order is pre-declared (17 → 06 → 15/05 → 18 → **a-1 Tier-2
Existence Test** → remaining batches → 16).

**Postscript (2026-12-13):** the proposed order held — **Motion 17's
migration probe ran and closed** (runtime-primary at the data-entry edge,
cap-hit cost clause adopted per the Bolt refinement;
`17-probe-results.md` §11), **Motion 15's A/B/C/D completion-gate
ablation closed** (5 draws × 16 cells: self-check sufficient, 0%
accepted-but-wrong on all four subsets, floor note —
`motion15-ablation/CLOSE-OUT.md`), and **Motion 18 ran and
closed** as its 30-trial orphan-ratio ablation: verdict **(c)
structured-primary**, pooled orphan ratio **0.2813**, and a two-method
contrast showing graceful-stop orphans *more* (+3.2pp) than hard-kill. The
structural reading is now **ADR-0084** (client disconnect cancels the run,
not just detaches the viewer), implemented in `launch_debate.sh`. See §5.3.
And **Motion 06's 150-query battery NO-GO'd at its own pre-committed
feasibility gate** (0 romanization queries in the historical log) and
closed via the infeasibility fallback — a measured production-FTS
baseline (S1 56% / S3 11% recall on the real query log) stands in for the
battery; RRF fusion remains provisional (`motion06-rrf-feasibility-and-
fallback.md`).

---

## 5. Failure attribution: the validity catch

This section's case study is the strongest argument in the paper for the
governance layer: it shows what happens when the *measurement* fails, and why
frozen rubrics with gold self-tests are load-bearing.

### 5.1 The 4/12-gold rubric validity catch (commit `bae282f`)

Before the a-1 pilot burned a single :8090 token, held-fire validation of the
scoring harness found **two real bugs that would have poisoned the 4–5 day
verdict** ("Arm D mis-scored even when perfectly reproducing the gold"; commit
`bae282f`, verified against `docs/research/tier2-existence-pilot-decision-matrix.md`
R5/A3):

1. **4 of the 12 frozen golds failed their own rubric** (self-test 8/12, not 12/12).
   Root causes were *scorer-rule* bugs, not rubric content:
   - **Nuance lists treated as required-sets:** the nuance lists are *synonym
     sets* (four phrasings of one qualifier concept), but the rule required ALL
     present → ie-1/ie-3/b-3 golds scored "partial". Fix: ≥1 nuance phrase
     suffices.
   - **Negation-blind wrong-signal matching:** motion 06's gold literally says
     "NOT retrieval-first unconditionally"; the `wrong_signal` matched the phrase
     *inside its own negation* → the gold scored "wrong". Fix: a 24-character
     negation lookbehind — a wrong-signal fires only when un-negated.
   - Verified both directions: gold self-test **12/12** (was 8/12), and 6/6
     adversarial genuinely-wrong answers **still** score wrong — "the fix
     tightened, not loosened".
2. **Arm-symmetry bias:** Arms A/B/C were graded on their one-line DECISION, Arm D
   on its full multi-thousand-character synthesis body — a **systematic bias in
   the false "Tier 2 exists" direction**, i.e., the exact conclusion the
   experiment was designed to test. Fix: grade *every* arm on its full committed
   text.

The scoring key was re-frozen (task content unchanged, scoring-rule text updated;
new sha `d0c3287a`). The pilot→full matrix then bakes the catch in as standing
readout **R5 (rubric sanity)** — no task where all 3 arms unanimously score WRONG
while a human eyeball says clearly correct — with abort path **A3**: "stop, fix
rubric, re-freeze the scoring-key sha, re-run the gold self-test (must be
12/12), then re-pilot"
(`docs/research/tier2-existence-pilot-decision-matrix.md`).

**Why this matters beyond one scorer.** A 4B critic and a 27B adjudicator can both
read an artifact correctly; neither can notice that the *ruler* is asymmetric. The
gold self-test is cheap, deterministic, and catches precisely the failure class
that would otherwise produce a confident, well-governed, wrong answer — the worst
kind. The negation-blind match is the canonical micro-case: the harness punished
the gold for containing the negation of the wrong signal, i.e., for being
*correctly hedged*. Frozen rubrics without self-tests do not merely drift; they
systematically tax the most careful answers.

### 5.2 Seat failures as an attributed ladder

The pre-B′ seat failures are the method's cleanest attributed failure chain
(`docs/research/debate-series-index.md`; `docs/research/platform-enforced-seats-design.md`):

| Draw | Failure class | Telemetry (n) | Attribution |
|---|---|---|---|
| ANE-1 (early) | defender won all seat-claim races; challenger unseated all run | (pre-telemetry; transcript) | escalation to max severity; hard pre-condition for EXP-1 |
| C-2 | seat table keyed on labels no agent could map → 2 seats never opened (G1 literal trip) | — | harness-attributed; 7 fixes + calibration rule |
| 04 | **seat DIS-engagement** (new class): negative-worded block contradicted charter → 3/4 agents shed seats to "participant" | (prompt-only) | block wording; fix v2 = affirmative wording |
| A-2 | v2 re-test: 100% SEAT-label compliance, 3/4 in-seat opens, but drift persisted → **prompt wording not a reliable lever** | crosstalk 0.091 | escalation ladder → platform enforcement |
| ANE-2 | **worst draw: 2-of-4 wipeout**, synthesis deliverable deleted | in_seat 0.111 / crosstalk 0.278 / drift 0.611 (n=22) | "TAKE that seat" reads as "claim a seat"; self-claim prior not suppressed by prompt |
| ANE-2-B′ | — | **in_seat 1.000 / 0.000 / 0.000 (n=23)** | single-variable B′-platform fix (ADR-0083) |
| 15 (flag-drop) | launcher path slip dropped the enforce flag → third full-collapse signature | drift 0.864 / in_seat 0.091 (n=22) | flag line absent from launcher log; fail-closed launcher `07fd975`; retained as negative control |

The chain's shape is the point: three distinct failure *classes* (crosstalk →
disengagement → self-claim wipeout) were each measured, each attributed to a
specific surface, and the ladder was allowed to run its pre-declared course until
the terminal lever (platform identity binding) worked **at the pre-registered
floor** of the gate (≤10% AND ≤10%).

### 5.3 Other recorded process repairs

- **ADR-0080 loop:** IE-1's 12-turn invisible `web_search` re-announcement loop →
  denial visibility + tool-budget companion grant; field-confirmed by the I-2
  two-round A/B (index, I-2/ADR-0080 entries).
- **Oversized-charters:** 4 charters (08/10/12/20, 20.6k–21.9k chars) hit the
  `rooms.topic` 20,000-char cap → driver topic-truncation guard `4900b74`
  (full charter still delivered via the framing post; live-proven on 3 draws).
- **Stall watcher false positive** (b-3, 50 min): an ~110k-token final completion
  (1,063-tok gen) then teardown looked like a stall; journal+driver+GPU
  cross-check overrode the safety net; the 8-poll/8-min threshold was recorded as
  too tight for deep-run tails (index, B-3 watcher note).
- **`fetch_url` HTML-only** (C-1) → ADR-0082 PDF/EPUB/DOCX (index, C-1 postscript).
- **Motion 18 / ADR-0084 (post-paper, 2026-12-13):** the 30-trial
  orphan-ratio ablation (verdict (c) structured-primary, pooled orphan
  ratio 0.2813) showed the leak is the *absence of a cancellable parent
  lifetime*, not the kill mechanism — graceful operator-stop orphans
  **+3.2pp** more than hard client-kill (0.2983 vs 0.2667). ADR-0084
  makes client disconnect **cancel the run** (not detach the viewer);
  implemented as a stop-on-disconnect watchdog in `launch_debate.sh`
  (`b16f57e`), with `AGORA_DEBATE_DETACHED=1` preserving the marked-durable
  case (the M18 harness itself, which kills its client to measure the leak).
- **Motion 21 Part B / ADR-0085 (post-paper, 2026-12-15):** the
  injected-failover counterfactual (the series' last EXPERIMENT REQUIRED
  leg) ran live as an n=1: a loopback :8490 failsafe proxy carried the
  4-seat debate's first 20 completions on :8090, refused at the pre-registered
  mark, and handed the arm to the :8097 LFM3 failsafe lane. Secondary
  (lane preservation) PASS 29/29 attributed; tertiary (comparability flag)
  PASS with exactly one failover-as-evidence-event at boundary 20; wall
  6213s (951s primary-lane, session-contended; 5262s failover-recovery,
  contention-clean). Verdict PROVISIONALLY ACCEPTED (option (c) routing
  table + named overrides). Two platform-native findings are the durable
  product: (1) the boot tripwire is endpoint-matched - an injected endpoint
  swap fail-closes until the new endpoint demonstrates capability (the
  first fire made 0 model calls); (2) per-call transport is PVID-scoped, not
  worker-scoped (ADR-0041 `_resolve_gateway` - the worker-level repoint
  controls only the tripwire gate; the seat PVID's endpoint field decides
  transport - the second fire bypassed the proxy entirely and was caught
  by the new pre-flight 11b-2 endpoint-equality gate). The primary practical
  finding: failsafe-lane capacity is a first-order design property - no
  current lane carries debate-class failover at seat-width 4, and ADR-0085
  makes capacity >= seat-width a pre-flight gate (probe: `--parallel 1` =
  1.0 effective slots / 4 reqs serialize to 65.6s; `--parallel 2` = 2.69
  effective slots / 24.4s; :8097 raised live), with debate-class failover
  defaulting to audit-only until a GPU-class lane exists.

---

## 6. Threats to validity

1. **Single base model, at the operator's ceiling.** All 41 motions ran on
   Qwen3.8-27B at :8090, the strongest model on the local stack — an operator
   rule, not a design choice (`docs/research/experiment-feasibility-triage.md`,
   infrastructure facts). Findings about *this* model's seat behavior, register,
   and citation discipline are model-specific; the seat-enforcement result
   (33/33) is a statement about this model + context, and the Bolt layer is the
   only cross-model check (a 4B CPU reader, which bounds but does not replace a
   like-for-like second 27B-class adjudicator). We make no cross-model claims.
2. **Single-slot contention effects.** :8090 is one 192k slot shared with the
   operator's own agent inference; every experiment protocol requires an
   *exclusive* window and a 12-point fail-closed pre-flight
   (`docs/research/tier2-existence-pilot-decision-matrix.md`, R1/R4;
   `docs/research/tier2-existence-ablation-protocol.md`, §6). During the series,
   contention was managed by scheduling, not measured as a covariate; the 15
   flag-drop and the b-3 stall-watcher note show the residue. The a-1 protocol
   runs D first, *exclusively*, for exactly this reason (protocol §7 order,
   "Exclusive :8090").
3. **n=1 human operator.** The adjudicator who resolves in-room
   held-unverified flags, performs post-run live verification, and makes GO/NO-GO
   calls is one person. Class C of the triage is the honest admission of the
   limit (09/11/12 usability batteries "not runnable here"). The mitigations are
   procedural: the Bolt second opinion is a different model (not a different
   human); the driver/CLI dual telemetry agrees mechanically; and the
   calibration rule requires a committed artifact, not a conversation.
4. **Frozen-gold circularity (a-1) and its mitigations.** The a-1 primary
   outcome is *decision correctness against the frozen gold* — the golds being
   the very adjudications this series produced, by the same model class.
   Mitigations, all pre-registered: (a) the gold is excluded from every arm's
   input by file-sha256 freeze with a 4-gram leak check
   (`docs/research/tier2-existence-evidence-policy-finding.md`: 12/12 packs green;
   10/12 flagged `charter_contains_gold` and handled by policy); (b) Arm D is
   **fresh** — D must *reproduce* the frozen gold, not replay it
   (`docs/research/tier2-existence-cost-writeup.md`); (c) the gold self-test
   (12/12) and R5 rubric-sanity readout guard the ruler, not the claim; (d) the
   non-inferiority question is C-vs-D at matched budget, so the circularity, if
   it exists, biases toward *collapsing* tiers only if the debate cannot
   reproduce its own gold — which is itself a meaningful negative result
   (the Tier-2 engine fails its own regression test).
5. **Self-referential scope.** The platform judged debates about the platform
   (D3), and the series' final meta-motion judged the series. The A-1 entry's
   own meta-closing note takes the self-consistency as a point *for* the method
   ("every one of the 41 motions was operator-curated and fired individually
   against a pre-committed gate — the pipeline already operationalizes the
   policy A-1 adjudicated"; index, A-1), but a reviewer should weigh that
   consistency as evidence of *coherence*, not of *correctness*; the a-1
   ablation is the external (within-stack) check that was designed for this.
6. **Record gaps.** Seven roster motions lack a per-motion Bolt second opinion
   (§4.4); per-motion
   token totals live in driver `metrics.json` files and the DB (see index / DB)
   rather than in a single table; the synthesis's "~25/11" Bolt aggregate is a
   prose approximation of the file-level 18/18. None changes a gate verdict.

---

## 7. Related work

Multi-agent debate for LLMs has been studied primarily as a *reasoning booster*:
multiple agents answer, critique each other's answers, and converge, with the
reported effect on factuality and multi-step reasoning (Du et al., 2023,
"Improving Factuality and Reasoning in Language Models through Multiagent
Debate", arXiv:2305.14325). Complementary work asks *whether* the structure
helps and when: convergence can be conformity rather than truth-finding
(Liang et al., 2023, "Encouraging Divergent Thinking in Large Language Models
through Multi-Agent Debate", arXiv:2305.19118), and a direct budget question —
"Should we be going MAD?" — finds that multi-agent debate is often not worth
its token cost against well-chosen single-agent baselines such as
self-consistency (Wang et al., 2023, "Self-Consistency Improves Chain of Thought
Reasoning in Language Models", arXiv:2203.11171) (Smit et al., 2024,
"Should we be going MAD? Reconsidering multi-agent debate for large language
models", arXiv:2311.17371, ICML 2024). Smit et al. is also the series'
load-bearing external citation: in A-1 the room's best move was to *narrow* its
scope — MAD is benchmarked against parallel-sampling/ensembling baselines, not
raw single-agent (index, A-1 entry; `docs/research/cross-series-synthesis.md`,
§3.1) — which is exactly the Tier 0/1 boundary the escalation policy draws.

Three differences separate this study from that literature. First, **object**:
we report the governance of a *decision process* (gates, second reader,
attribution, dissent disposition) over 41 operator-curated motions, not an
aggregate accuracy on a benchmark set. Second, **attribution**: the platform's
failure classes (seat crosstalk/disengagement/wipeout; negation-blind
scoring; flag-drop) are measured by platform telemetry and closed by the
calibration rule — the closest analogue in the literature is per-agent
transcript analysis, but ours is mechanical and pre-registered. Third,
**setting**: a single local model, one GPU slot, a CPU critic, and a typed
claim ledger (spec §13), i.e., a deliberately resource-constrained deployment
where the cost question is acute; the A-1 verdict (debate = optional Tier-2
escalation, not default) and its pending four-arm budget-matched test are the
series' engagement with the Smit-style negative result, run at the operator's
actual cost structure rather than a cloud benchmark's.

(One further line of work, on *counterfactual/preset-stance* debate to force
dissent, informed the platform's stance-suppression repair
(`docs/research/attempt12-lever-research.md` §2, citing arXiv:2406.11514) and is
not developed here.)

---

## 8. The a-1 ablation (CLOSED 2026-12-21 — decision (d), D-arm cancelled)

**Design** (`docs/research/tier2-existence-ablation-protocol.md`): four arms on
12 bounded-evidence hypothesis-evaluation tasks (6 archaeogenomics/comparative +
6 local-AI platform; 3 easy / 5 medium / 4 hard; frozen source packs, no live
search; manifest sha256-committed), 3 seeds per task (36 runs/arm; pilot seed
excluded from the final set):

- **Arm A (T0):** single strong agent, one pass.
- **Arm B (T1):** k independent parallel draws + majority aggregation.
  (k is per-task and budget-matched to D, not a single constant: the frozen
  k-map of 2026-12-12 sizes k from D's per-task completion budget, giving
  **k = 5→57** across the 12 tasks; pre-registered observation: at the
  measured per-draw mean of 952 completion tokens, B spends ~32% of D's
  completion-token budget — the ±10% token band is a soft controlled-variable
  target, not met, because A/B/C is structurally a cheaper-token arm; the
  decision gate (C vs D correctness) is token-independent.)
- **Arm C (T1+):** Arm B + one self-critique/verification pass.
- **Arm D (T2):** adversarial debate as run in this series (4 bound seats,
  ADR-0083 enforcement), **with per-task config cost charged to D**.

**Budget matching** (the validity core): primary accounting = total completion
tokens; D's per-task average is measured on a 3-task pilot, then A/B/C are sized
to land within **±10%** of D's per-task total; if B/C cannot reach ±10% without
changing the pipeline, that is itself a finding. **Primary outcome:** decision
correctness vs the frozen gold (the adjudicated verdict, frozen at spec time).
**Pre-declared non-inferiority band:** C is declared equivalent to D (→ **Tier 2
does not exist; the policy collapses to two tiers**) iff C is within 2/12 tasks
of D, wins/ties D in ≥3 of the 4 hard-band tasks, and the ±10% budget held;
otherwise D's advantage is real and the residual is quantified as the
per-task budget delta — "the price of Tier 2". **Falsification, one sentence:**
*if Arm C ≈ Arm D at matched budget, Tier 2 does not exist as a distinct tier*
(protocol §1). Secondary (non-gating): tokens-per-correct-decision, self-critique
change/improve/regress yield, seed variance.

**Pilot → full decision matrix** (frozen 2026-12-11, pre-burn): the pilot
(3 tasks 03/06/18, k=5, ~324K completion tokens, ~3–4.5 h at the measured
30.9 tok/s) produces five zero-GPU readouts (R1 tok/s, R2 directional
correctness over 27 cells, R3 DECISION-line extraction, R4 server health,
R5 rubric sanity); **PROMOTE** requires P1–P5 all green (R1 ≥ 20 tok/s;
R3 ≤ 10% failures; R4 clean; R5 clean; D-arm preconditions re-checked at fire);
**ABORT/RESHAPE** on any of A1–A4 (R1 < 10 tok/s → reshape; R3 > 10% → format
bug, re-freeze, re-pilot; **R5 → rubric flaw: stop, fix, re-freeze sha,
re-run gold self-test (must be 12/12), re-pilot**; repeated :8090 errors →
stop, don't burn around it). The pilot is "evidence, not a GO" — the full GO
stays with the operator (matrix, "Explicitly out of scope").

**Full-run plan:** D first (36 fresh debates, ~4.16M tokens, the long pole at
series D1 timing 40–70 min/debate), then A/B/C (12 tasks, k 5→57 from D's
budget, ~8.53M tokens), then extract → score → frozen gate → adjudication →
Bolt second opinion → index + commit. Wall estimate, corrected from the
protocol's initial 15–25 h to **~4–5 days** on the single slot using the
measured 30.9 tok/s (commit `a4d40b0`; protocol §6 retains the 15–25 h as the
pure :8090-occupancy lower bound).

**Pilot outcome (2026-12-11, completed 117 records / 33.7 min wall after one
contention-resume):** R1 **27.50 tok/s** effective (≥20 P1 gate), R3 **99%**
DECISION extraction (116/117), R4 clean (zero 4xx/5xx, zero at-cap, zero
empty, zero finish=length), R2 directional 3/9 per arm (task 03 correct for
all arms; 06 and 18 not). The R5 all-arms-wrong flag fired on six cells
(06×3, 18×3); operator resolution (`docs/research/tier2-existence-pilot-r5-
resolution.md`) found **no rubric flaw** — both tasks are on-mission signals:
all A/B/C answers dropped the gold's "provisional pending a 150-query battery"
status (06) and asserted a *resolved* primary default where the gold holds it
**unresolved pending inventory** (18). The arms systematically under-report
epistemic uncertainty — exactly the failure mode the D-vs-arms contrast is
designed to measure. All quantitative PROMOTE gates pass; the operator call
is **PROMOTE**. The full D-arm run is staged (fire-ready) but **held** at
operator direction to free the GPU slot. **This paper reports the design and
the pilot; the full-run result is pending.**

---

## 9. Conclusion

Forty-one closed debates on one local model produce a defensible field result
about *governed* multi-agent adjudication:

1. **Gate ≠ settlement, and the series enforced the distinction.** 41/41 passed
   their frozen gates; the substantive ADR status — EXPERIMENT REQUIRED (21),
   DATA REQUIRED (3), CONFIRMED/ADOPTED (the methodological arc) — is the real
   output. The "PASS (full) = gate verdict" convention, applied 14+ times, kept
   a green gate from ever masquerading as a proven claim.
2. **Failures were attributable, end to end.** 0 fabricated citations in 41;
   33/33 zero-crosstalk/zero-drift seat draws post-enforcement with a retained
   negative control; every dissent dispositioned under a written rule; every
   platform repair (ADR-0078…0083) traceable to a named in-run failure. The
   rubric validity catch — 4/12 golds failing their own frozen rubric via
   negation-blind matching and arm-asymmetric grading, caught *pre-burn* — is
   the canonical case: the machinery, not the model, was the thing that had to
   be held to a gold standard.
3. **The method judged itself, and the judgment is staged for test.** A-1
   adjudicated that debate is a Tier-2 escalation, not a default; the series'
   own operation already matched that policy; and the four-arm budget-matched
   a-1 ablation — frozen key sha `d0c3287a`, pre-declared pilot→full matrix
   (PROMOTE at the pilot), frozen A/B/C k-map (2026-12-12), non-inferiority
   band, ~4–5 day burn — is CLOSED 2026-12-21 (decision (d): kill tier-2;
   D-arm cancelled, not held). The full four-arm burn was not fired; the
   pilot PROMOTE did not survive the `mu_d` re-baseline (band profile matched
   the pilot exactly, at +39% completion tokens per correct decision).

The durable claim is therefore not "debate is better" but: *a multi-agent
debate platform whose gates are frozen, whose second reader is independent,
whose identity is platform-enforced, and whose ruler is self-tested, produces
decision records in which every failure has an address.* Whether the structure
itself earns its budget at matched cost was closed by decision (d) rather
than by the full burn, and the series is built so that the decision,
whichever way it landed, is a governed artifact.

---

## 10. Limitations and future work

The result above is a *governance* result, not a general claim that debate is
better or cheaper. Its boundaries are stated plainly, because several of them
are themselves the reason the next experiments were designed.

**Limitations.**

1. **The central cost question is unresolved by the current evidence.** The
   a-1 four-arm ablation is the one designed to answer "does debate earn its
   budget at matched cost," and it is staged (PROMOTE at the pilot) but **held**
   at the operator's standing rule against 8+ h :8090 burns. Everything
   reported here — 41/41 gates, the attributable-failure arc, the rubric
   validity catch — is about the *process*, not the *cost-effectiveness*. The
   Conclusion's "durable claim" is deliberately not a cost claim; a reviewer
   reading it as one would be over-reaching the evidence.
2. **n = 1 per motion, by construction.** "41 closed motions" is 41 *different*
   motions, each fired once against its own pre-committed gate — not 41 trials
   of one question. The seat-enforcement result (33/33) and the Motion 21B
   injected-failover burn (lane attribution 29/29, one evidence event at
   boundary 20) are single-draw per their design. The capacity numbers
   (461 s first failover, 11×600 s 502s, ~2.5–3.0 effective slots) are a live
   probe and an n=1 burn, not a distribution. The a-1's 36 runs/arm is where
   n > 1 enters the series, and it has not yet run.
3. **Single base model, at the operator's ceiling.** All 41 + Motion 21 ran on
   Qwen3.8-27B at :8090. The Bolt layer is a 4B CPU *reader*, which bounds but
   does not replace a like-for-like second 27B-class adjudicator. No
   cross-model generalization is claimed (Threats §1).
4. **Session-contended single slot.** :8090 is one 192k slot shared with the
   operator's own agent inference. Wall-clock is managed by scheduling (an
   *exclusive* window per experiment) and flagged where it bites, not modeled
   as a covariate. The per-completion *behavior* metrics are contention-clean
   (queue delay inflates wall-clock only, never a per-completion value); the
   wall-clock ones are not, and are labeled as such (Motion 21B: 951 s
   primary-lane wall flagged as contended, 5262 s failover-recovery as
   clean).
5. **Single human adjudicator.** Held-unverified flags, live verification, and
   GO/NO-GO are one person, mitigated procedurally (a different-model Bolt
   reader, mechanical dual telemetry, a calibration rule that requires a
   committed artifact). This is a coherence result, not a correctness result
   against an independent human panel (Threats §3, §5).
6. **Platform-specific.** The governance findings (gates, second reader,
   seat-enforcement, rubric self-test, failover-as-evidence) are about *this*
   platform's design. Transfer to a different debate architecture or harness is
   untested; the related-work contrast (§7) is the nearest external frame.

**Future work.** Each item below is already staged or pre-registered — none is
open-ended.

1. **Fire the a-1 D-arm** (held; ~4–5 day single-slot burn, PROMOTE decision
   already made at the pilot). This is the single load-bearing next step: it
   resolves limitation (1) and supplies the n > 1 the series lacks. Protocol,
   frozen key sha, and k-map are committed and unchanged.
2. **Artifact-scope decision** (Motion 21 Part A, second leg, DATA-REQUIRED).
   Pre-registered against the a-1 cognitive-load proxy: ≥20% routing-decision
   reduction → adopt the multi-section document; <20% → ship the 7-line floor.
   Needs only the a-1 number — one-line fill when (1) lands, no re-scoping.
3. **A GPU-class failsafe lane** so *live* (not audit-only) debate-class
   failover is capacity-feasible. ADR-0085 §3: :8097 @ `--parallel 2` covers
   ~2.7 of 4 seats; a second 5090 or a reserved :8092 slot would close the gap.
   The gate is now checkable, not assumed:
   `preflight.py --mode live --failsafe-url <lane> --seat-width 4` (2026-12-15).
4. **n > 1 for the failsafe mechanism.** Motion 21B proved the injected
   failover at n=1; a small battery (3+ draws) would turn "the mechanism
   works once" into "the mechanism is reproducible," and would let the
   failover-recovery wall (5262 s clean) be reported as a mean, not a single.
5. **A second 27B-class adjudicator** (not the 4B Bolt reader) for a true
   cross-model validity check on the adjudication quality itself — the one
   Threats item the current stack cannot close.
6. **Model :8090 single-slot contention as a covariate** (currently managed by
   scheduling) so wall-clock results carry a measured, not assumed, contented
   correction.

The through-line: the series was built so that each limitation has a named,
pre-registered follow-up with a frozen decision rule, and the follow-ups share
one bottleneck (the single :8090 slot). Firing (1) unblocks (2) directly and is
the highest-leverage single act the series can still take.

---

## Appendix A — Per-motion record (abridged)

Source: `docs/research/debate-series-index.md` (full) and
`docs/research/cross-series-synthesis.md` §1 (rollup). Bolt T/F counted from
`docs/research/second-opinion/*-bolt.json` only (Bolt-only filter — the 25
`-lfm3.json` second opinions in the same directory are a different judge;
`agrees_with_primary_verdict`); "—" = no
Bolt file (record gap, §6). Verdicts below are the *substantive* verdict; the
gate verdict is PASS for all 41.

| Motion | Dossier | Substantive verdict (abridged) | ADR status | Bolt |
|---|---|---|---|---|
| 01 | D3 | One substrate, per-mode config; thin default (settled) | EXP REQ (audit-cost A/B) — design: `docs/research/exp-req-01-design.md`; pilot pre-staged: `docs/research/exp-req-01-pilot-prestage.md` (NOT FIRED — gated on r3-retry4 + :8092 restore, 2026-12-23) | T |
| 02 | D3 | D3 protocol PASS; motion not adopted (correctly) | EXP REQ (4-arm ablation) — scoping: `docs/research/exp-req-02-scope.md`; metrics: `docs/research/exp-req-02-metrics.md`; fire charter filled 2026-12-23: `docs/research/exp-req-02-fire-charter-2026-12-23.md` (gates 5–6 blocked on retry4/:8092) | — |
| 03 | D3 | Option (c): store owns status/recovery; transcript = evidence | **CLOSED post-series** (F6 live burn H1 PASS / ADVANCE, ADR-0015 (c), 2026-12-22; `607db45`) | T |
| 04 | D3 | Option (c): 2–3 personas + one structural axis | EXP REQ (67-pass) — scoping: `docs/research/exp-req-04-scope.md`; Phase 1.5 + Phase 0 fired live 2026-12-24: `docs/research/exp-req-04-phase15-live-result-2026-12-24.md`, `docs/research/exp-req-04-phase0-live-result-2026-12-24.md`; Phase 0 initial 0.00 reading superseded by parse-bug correction: `docs/research/exp-req-04-phase0-retrieval-coverage-correction-2026-12-24.md` | T |
| 05 | D3 | Retrieval-first vs long-context fill; option (c) adaptive routing | **CLOSED post-series** (ARA Phase 2 H1 CONFIRMED, valid salted n=3, 2026-12-14; `1be59c0`) | T |
| 06 | D3 | Two-gate provisional: RRF default, no reranker before measurement | CLOSED via pre-committed infeasibility fallback (gate NO-GO: 0 S2 queries in log; production-FTS baseline measured: S1 56%, S3 11% recall) | F |
| 07 | D3 | GraphRAG specialist adoption gate (conservative provisional) | EXP REQ (calibration anchor) — scoping: `docs/research/exp-req-07-scope.md` | F |
| 08 | D3 | Bounded adaptive controller; mechanical primary trigger | EXP REQ (4-arm/7-stratum) — audit: `docs/research/exp-req-08-audit.md`; calibration 2026-12-22: `docs/research/exp-req-08-calibration-2026-12-22.md`; novelty proxies v2/v3 failed (2/25, 0/25) — trigger redefined on harness telemetry: `docs/research/exp_req_08-trigger-telemetry-2026-12-23.md` + extractor `ops/research/exp_req_08_telemetry.py`; Leg 1 trigger frozen 2026-12-24 (post_count ≥ 12 / tokens ≥ 600,000, verified vs burn1); Leg 2 deterministic arms fired live 2026-12-24 (retrieval-level contradiction pairs: mechanical 2/25 vs one-shot 0/25, at 3× stale exposure; answer-level pairs 1/25 vs 0/25): `docs/research/exp-req-08-leg2-live-result-2026-12-24.md`; free_form + model_trigger fired 2026-12-24 (all iterative arms 1/25 answer-level pairs; free_form never STOPs — prompt never offered STOP, fixed for draw 3; model_trigger worst stale, 14 cited): `docs/research/exp-req-08-leg2-ff-mt-live-result-2026-12-24.md`; replication draws 1–2 attempted 2026-12-24 and died on a 300s subprocess timeout — no replication result, draw 0 only (see `ops/research/exp_req_08/runs/leg2-replication-20261224.log`) | F |
| 09 | D3 | Claim-centered spine + non-coercive schema | EXP REQ (A/B/A/B study) | T |
| 10 | D3 | Risk/reversibility/scope tier + scope tracker | EXP REQ (sandbox 3-policy) — scoping: `docs/research/exp-req-10-01-scope.md`; sandbox P1/P2/P3 + scope-tracker design: `docs/research/exp-req-10-sandbox-3policy-design-2026-12-23.md`; live agent overshoot fired 2026-12-24: P1 0.000, P2 0.418 (approval gate ignored), P3 0.000 by construction — `docs/research/exp-req-10-live-result-2026-12-24.md` | F |
| 11 | D3 | Layered progressive disclosure + expert views | EXP REQ (CMCU-B) | T |
| 12 | D3 | Tiered preference-scope governance + undo first-class | EXP REQ (3-arm battery) | T |
| 13 | D3 | Worktree = sole authority; semantic RAG augmentation | EXP REQ (battery v3) — scoping: `docs/research/exp-req-13-scope.md` | F |
| 14 | D3 | Slice-and-handoff default + named exception policy | EXP REQ (compute-matched battery) — scoping: `docs/research/exp-req-14-scope.md`; frozen C2 spec 2026-12-23; both arms fired live 2026-12-24 under real token accounting: both budget-exceeded at feature 2 (2/5) — slicing indistinguishable at the 250k ceiling: `docs/research/exp-req-14-c2-paired-result-corrected-2026-12-24.md`; human metrics 4–5 protocol: `docs/research/exp-req-14-c2-human-metrics-protocol-2026-12-24.md` | F |
| 15 | D3 | Risk-tiered four-status gates; option (c) | CLOSED (A/B/C/D ablation 5-draw: self-check sufficient, 0% accepted-but-wrong all subsets; `motion15-ablation/CLOSE-OUT.md`) | — |
| 16 | D3 | Two-step config selection + overfit guard; ρ decision tree | EXP REQ (ρ vs SWE-bench) — scoping: `docs/research/exp-req-16-scope.md` | T |
| 17 | D3 | Partition by edge class, primacy by failure mode | CLOSED (probe: runtime-primary at data-entry + cap-hit cost clause, `17-probe-results.md` §11) | T |
| 18 | D3 | Three-class task-lifetime hierarchy; PRIMARY resolved: (c) structured-primary | **CLOSED** (orphan_ratio 30-trial, 2026-12-13; ADR-0084) | F |
| 19 | D3 | Stable op identity + named delivery mode; durable ≠ exactly-once | Provisionally accepted (C1–C5) | F |
| 20 | D3 | Invariants from 18/19 contracts; coverage = floor | EXP REQ (ablation) — scoping: `docs/research/exp-req-20-scope.md`; Arm A seeded-fault harness design: `docs/research/exp-req-20-arm-a-fault-harness-design-2026-12-23.md` (harness not built) | T |
| ane-1 | D2 | SUPPORTED as framing, NOT as empirical claim | — (hard pre-condition for EXP-1) | — |
| ane-2 | D2 | Science sound; G1 trip (2/4 wipeout) broke synthesis (pre-B′ baseline) | — | F |
| ane-2-B′ | D2 | PASS (full) — 0/0 at floor; ladder closed positive | — | T |
| ane-3 | D2 | SUPPORTED as worded (0.65–0.80); next task = pre-2100 BCE Tarim genomes | — | F |
| i-1 | D2 | Conditional integration rule (two-stream weighting); binary framing = artifact | — | — |
| i-2 | D2 | FIELD-TEST PASS (ADR-0080); zone-level leading hypothesis (88/100) | — | — |
| i-3 | D2 | Four-part synthesis; I1-Eastern-Scandinavian candidate FAVORED, attribution underdetermined | — | F |
| ie-1 | D1 | PLAUSIBLE; "best" superlative UNDEMONSTRATED; CLV = strongest current candidate | — (0.55–0.65) | F |
| ie-3 | D1 | SUPPORTED as comparative ranking, not proof (0.65, asymmetric axes) | EXP REQ (Kura-Araxes aDNA) | T |
| ie-4 | D1 | Steppe = necessary node (0.85, re-anchored); mechanism OPEN | EXP REQ (new data) | F (genuine) |
| ie-5 | D1 | NOT supported as model; partially as method; backbone + exactly 1 edge | DATA REQ (Q2) | T |
| b-1 | D1 | ADOPTED (methodological scope): core at formula/structure level, not word level | — | T |
| b-2 | D1 | Pluralism, narrow margin (0.58–0.62), one-region limit | DATA REQ | T |
| b-3 | D1 | NOT SUPPORTED as stated; Jñānagarbha map refutes "requires" half | DATA REQ | F (genuine) |
| b-4 | D1 | AFFIRMED with scope caveat (narrow: effectively undisputed; broad: open) | DATA REQ (usage corpus) | T |
| a-1 | D1 | SUPPORTED as three-tier escalation; literal two-tier framing incomplete | **CLOSED post-series** (decision (d) kill tier-2; D-arm cancelled, 2026-12-21; §8) | F (genuine) |
| a-2 | D1 | Workload-qualified causal-pathway hypothesis (0.68–0.72) | — (Jaccard pilot named) | F |
| a-3 | D1 | Authority Matrix v2 (3 columns); **CLOSED 2026-12-12 — CONFIRMED (with floor note)** (P1′ fresh draw `602fcb0`; zero-floor: both arms equally safe, 0 violations; independent replication 2026-12-13) | — | F |
| a-4 | D1 | Axis-neutral record schema; intermediate condition = named falsifier | — | — |
| a-5 | D1 | Regime-conditional: verification-first in detectable+high-cost (0.80) | — | F |
| c-1 | D1 | CONFIRMED+strengthened: snippet-vs-passage gap structural (two senses) | — | T |
| c-2 | D1 | Integrated norm (7 fixes, 2 mechanical gates) ADOPTED | — | T |

**Roster note:** the two D1 motions IE-2 and B-5 are not rows of their own —
they were fired and closed as cells of the **EXP-1 9-cell additive pilot**
(B-5 × IE-2 × A-5 × {default, independent_briefs, cost_baseline}, pooled
verdict ADOPT independent_briefs; their Bolt record is the pooled
`exp1-scale-verdict-bolt.json`). ANE-2-B′ is a confirmation re-run, not a
roster motion, and is listed for the ladder. (41 roster motions = 20 D3 +
6 D2 + 15 D1, incl. IE-2/B-5; the synthesis's "43 artifacts" adds the ANE-2-B′
and IE-1-rerun re-runs.)

**Totals (counted from the sources above):** gate PASS 41/41; ADR status at
series close: EXPERIMENT REQUIRED 21 (per the triage's per-motion tables),
7 since closed — 3 post-series (03 F6, 05 ARA, a-1) and 4 via pre-committed
fallbacks/probes (06, 15, 17, 18) — leaving 15 open (rows 01, 02, 04, 07–14,
16, 20, ie-3, ie-4; design-first scoping for 10/01 in
`docs/research/exp-req-10-01-scope.md`, pre-registered design for 01 in
`docs/research/exp-req-01-design.md`, scoping for 02 in
`docs/research/exp-req-02-scope.md`); DATA REQUIRED 3
(ie-5, b-2, b-3), CONFIRMED/ADOPTED-provisional for the methodological arc;
Bolt files in `docs/research/second-opinion/`: **59 draws over 58 unique
motions (a-3 has two: the Dec 9 original + Dec 11 re-draw)** = 31 TRUE / 28
FALSE at file level (claim grades: 273/309 supported, 88.3%); the per-motion
files plus the auxiliary/re-draw set (17-probe, EXP-1 pooled, motion 21,
motion-15-5draw, motion-15, ane-2-bprime) are all counted in that 59; the
synthesis's 36-draw rollup (18 T / 18 F) predates these; no per-motion Bolt
file: **1 (ie-2; it has the EXP-1 pooled record)** — series calibration log:
`docs/research/bolt-calibration-log.md` (rebuildable:
`uv run python ops/research/bolt_calibration_log.py`);
G5 fabricated sources 0/41; seat streak 33/33 (0/0 crosstalk+drift)
post-ADR-0083.

*Per-motion token totals, durations, and call counts live in the per-motion
index entries and driver `metrics.json` files (see index / DB); they are
omitted here to avoid transcription risk and are available per motion at
`ops/research/adjudications/debate-<id>/`.*

---

## Appendix B — Reproducibility notes

- **Index of record:** `docs/research/debate-series-index.md` (per-motion runs,
  rooms, durations, telemetry, gate-by-gate results, commit references).
- **Adjudication artifacts:** `ops/research/adjudications/debate-<id>/` (43
  artifacts: adjudication, telemetry, transcript, state, close report).
- **Bolt outputs:** `docs/research/second-opinion/<id>-bolt.json` (schema:
  motion, claims, confidence_assessment,
  strongest_surviving_alternative, dissent_points,
  agrees_with_primary_verdict).
- **Close-out tooling:** `ops/research/close_debate.sh` (one-command close),
  `ops/research/seat_telemetry.py` (Option A counter),
  `ops/research/second_opinion_bolt.py` (Bolt lane).
- **a-1 machinery:** `ops/research/tier2-ablation/`
  (`build_scoring_key.py`, `run_tier2_abc.py`,
  `score_tier2_ablation.py`, `scoring-key.json` sha `d0c3287a`,
  `extract_tier2_d.py`), manifest
  `ops/research/tier2-existence-manifest.json` (12 frozen tasks),
  evidence packs `ops/research/tier2-existence-evidence/` (12/12 green).
- **Spec & ADRs:** `docs/spec/AGORA_SPEC.md` (INV-1…22, §13 claim ledger,
  §18 synthesis contract); `docs/adr/0078…0083` (this paper's backbone);
  `docs/adr/sdx-036…039` (forum invalid-class decomposition, the source of the
  attempt-12 lever work).

---

## Appendix C — Post-series flagship: the five-debate origin-debates deep arm

Like the post-series flagship motion 21 (§4.1), this section reports a
post-series extension of the same governed-debate class; it does **not** change
the 41-motion core count or the §4 field results. All five debates are closed
(2026-12-13); the record below is complete.

**The object.** Five deep-arm debates — 6 bound seats × 6-nudge protocol
(3 advocates + 2 auditors + a judge, five rounds + final synthesis) on one
origin question each — fired serially on the packaged stack by a fail-closed
supervisor (`ops/research/debate_serial_supervisor.sh`, `c166e36`) with a
12-point pre-flight per fire. Each debate is a single model (Qwen3.8-27B,
:8090, one slot), ~1.5–2.8 h, well under the operator's standing hold on 8+ h
burns. The deep arm is the series' largest composition (6 working seats) and the
first to require the platform-level fanout freeze (§2.3, `event_wake_recipients_max`
frozen at the seat count — the 2-of-6 round-1 fanout trip recorded in the
Uralic post-mortem) plus the B′ seat-enforcement flag (§3.3).

**Verdict distribution (5 closed).** The deep arm's live judges were, if
anything, *more* agnostic than the 41-motion series' typical "option (c)
provisional + one decisive experiment" reflex — but that pattern breaks exactly
where the motion does not ask the judges to *choose* an origin, and that break
is the arm's clearest result:

| # | Motion | Wall | Posts | Calls | Total tok | Verdict (live judge) | Gold-standard conv. | Bolt |
|---|--------|------|-------|-------|-----------|----------------------|--------------------|------|
| 1 | Uralic | 10,061s (2.8h) | 73 | 146 | 4,680,906 | **SUPPORTED** (corridor East Siberia→Altai-Sayan→Ob-Yenisei→Volga-Kama) | STRONG | AGREES (label note) |
| 2 | Yeniseian | 8,284s (2.3h) | 79 | 150 | 5,160,688 | **NEITHER** confirmed NOR refuted (negative half SUPPORTED) | STRONG | AGREES (calibration) |
| 3 | Ket | 5,558s (92.6m) | 51 | 113 | 3,966,889 | **PARTIALLY SUPPORTED** (A/B tied, C null-default) | PARTIAL (2/3) | AGREES (scale) |
| 4 | Altaian | 10,006s (2.8h) | 77 | 193 | 6,550,188 | **PARTIALLY SUPPORTED** (motion structure rubric-top) | PARTIAL | **FALSE** (4/4 supported — rationale) |
| 5 | Ashina | 7,320s (2.0h) | 64 | 128 | 4,141,635 | **SUPPORTED** (individual-vs-clan asymmetry; genome a veto not a vote) | **STRONG** | AGREES (label note) |

**Closed-arm totals (all 5):** wall 41,229s (11.4 h), 344 posts, 730 model calls,
**24,500,306 total tokens** (1,643,679 completion). Seat telemetry held the
B′ floor on every draw: **in_seat 1.000 / crosstalk 0.000 / drift 0.000**
(n=66, 72, 44, 70, 57). G5: **0 fabricated citations across all 5 debates** —
the sole nuance in the arm is Ket's 2 DOI/venue misattributions (a real paper
cited under the DOI of a different one), which per §4.3 is a recorded nuance,
not a G5 fail, and confined to a non-load-bearing "mechanism prior" entry.
Ashina's run additionally *audited its own primary source*: the judge scoped the
title's categorical "refutes" language to the ruling-line level and retired the
2.3% West-Eurasian component as a ~3000-year-old signal moot for any 6th–7th-c.
claim — a use of class-(a) citations with the skepticism the ledger requires.

**The meta-pattern the arm adds.** The live judges diverged from the
gold-standard Perplexity verdicts *only on the verdict label*, not on substance:
gold "accepted" vs live "SUPPORTED" (Uralic, match); gold "accepted" vs live
"NEITHER" (Yeniseian); gold "layered is best" vs live "no winner, construction
stage" (Ket); gold "accepted" vs live "no winner" (Altaian). A PARTIAL gold
convergence on a clean 6/6 debate consistently meant the live judge was more
agnostic about *which structure to favor* — not that the debate was weak. This
is the series' "option (c) provisional" reflex (P1) taken to its agnostic
extreme on an open-origin question with no decisive in-room test. **Ashina is
where the pattern breaks, and the break is the arm's cleanest result:** the
Ashina motion is *meta-scientific* — a claim about the *limits* of a single
genome's evidential power (supports individual-level NE Asian ancestry,
constrains models, but cannot alone locate the birthplace or establish the
paternal line), not about the origin itself. The judge's "the present evidence
does not discriminate among A/B/C" is a *different* question (which origin is
correct) and does not contradict the motion, which never claimed A/B/C
discrimination. Every clause of the motion is affirmatively endorsed (L0/L1
SUPPORTED; "the genome is a veto, not a vote"; L3/L4 NOT ESTABLISHED), so
Ashina converges with the gold at **both** the verdict level (gold "accepted" =
live "SUPPORTED") and the structure level (same asymmetry, same three overclaims
rejected, same next test — male-line Y-chr + source-dependency tree). It is the
only debate of the five with a STRONG gold convergence, and it is STRONG *because*
the motion is a scope-of-evidence claim rather than an origin claim.

**Bolt: a fourth dissent class, and the arm's highest-value second opinion.**
The 4-closed draws extended the Bolt dissent taxonomy (§4.4) from three to four
classes. Uralic/Yeniseian/Ket were the existing label / calibration /
scale-calibration classes (all "AGREES" at the file level, one reading-note
dissent each, no change). **Altaian was the first `agrees_with_primary_verdict
= FALSE` of the arm** — and unlike the label-only FALSEs, its four claim grades
were all `supported` (the factual record was fully verified) while the overall
dissent was substantive: *"the verdict of PARTIALLY SUPPORTED relies on rubric
preference, not evidence; the judge explicitly rejected converting the two-point
rubric gap into a verdict ('ANCHOR not VALIDITY')."* Per the dissent calibration
rule (§3.3), this was not a re-run trigger (the debate ran clean: 6/6, 0
crosstalk, 0 fabricated) but an adjudication-rationale repair: the grade was
re-grounded on the judge's six citation-verified robust observations (the
"distinct regional histories" half) plus the single-common-founder being
unconfirmed (the "rather than a single founder" half), with the rubric gap
demoted to corroborating-only, and the grade (PARTIALLY SUPPORTED) unchanged.
Net: the arm's most valuable Bolt outcome caught a real rationale weakness, not
a label quibble. (Series calibration after Altaian: 54 motions, 284 claims,
88.7% supported, 25 FALSE — `docs/research/bolt-calibration-log.md`.)

**Ashina (5/5, closed).** The final debate (ashina-origin, run
`01a26d11-8648-7e31-81a6-98cc73a473ca`) fired 2026-12-13 ~01:43 UTC under the
same 6-seat/6-nudge protocol and the same fail-closed supervisor verify gate
(rc==0 ∧ completed ∧ 6/6 seats ∧ archived) and ran to a clean 7,320s / 6/6 /
in_seat 1.000-crosstalk 0-drift 0 (n=57). It produced the arm's strongest
verdict (SUPPORTED) and its only STRONG two-level gold convergence, because the
motion is a scope-of-evidence claim rather than an origin claim (§ above). Its
Bolt draw is the arm's cleanest: **AGREES, 4/5 claim grades supported** (the one
unverifiable is the DOI-verification claim, which Bolt cannot check without web
access — expected, not a miss); the single dissent is a label-semantics note
("'SUPPORTED' grants definitive authority, sidelining the unresolved historical
questions"), dispositioned by scoping the verdict to the *scope* of the genome's
evidential power (it does not select among A/B/C), no grade change.

**Artifacts.** Per-debate bundles under
`ops/research/adjudications/debate-<motion>/` (adjudication, transcript,
`metrics.json`, `state.json`, close report); gold-standard reference and
convergence criteria in `docs/research/origin-debates/goldstandard-verdicts-staged.md`
(`00e8304`) and `.../adjudication-criteria.md` (S70h pre-committed); run registry
and close protocol in `docs/research/origin-debates/series-status.md`; series
close hash per motion: Uralic `f2582ed`, Yeniseian `64ddd48`, Ket `26cf107`,
Altaian `45fe873`, Ashina `ad6c883`.

---

## Appendix D — Motion 05 ARA: Phase-1 local calibration anchor (closed 2026-12-14)

Like Appendix C, this is a post-series extension and does not change the
41-motion core count. Motion 05 (retrieval-first routing versus filling the
long-context window) closed as EXPERIMENT REQUIRED with option (c) adaptive
routing as the provisional verdict; its decisive experiment is the ARA
(retrieval-vs-fill ablation, §4.6, `ara-routing-ablation-protocol.md`). Phase 1
is the **local calibration anchor**: on the actual serving stack (Qwen3.8-27B,
:8090, one 192k slot, the exact weights the series runs) it measures the
per-length prefill/decode cost of the full-context **fill** arm, so the Phase-2
adaptive gate (option c) can escalate to fill only when a single retrieval
cannot reach coverage — a threshold chosen from measurement, not from
advertised context length.

**Method.** A single deterministic prompt of a fixed length is sent to :8090;
the prefill phase is isolated by the serving-time split (prompt-processing vs
generation) in `/metrics` and the server's completion log. Lengths {5,000,
15,000, 30,000, 50,000} tokens × n=3 draws each, **per-draw salted** so the
deterministic prompt cannot hit the prompt cache and poison a draw (the
cache-poisoning fix, `6f61938`). 12 draws, 0 rejected, 0 cached, all
finish=stop/length. **Total cost ~14 min on the exclusive slot — well under the
8 h hold** (this is a probe, not a debate).

**Result — the cost curve (n=3/cell, means):**

| Fill length (tok) | prefill s | prefill tok/s | ms per 1k tok | decode tok/s |
|---|---|---|---|---|
| 50,000 | 26.0 | 1923.1 | **520.0** | 46.7 |
| 30,000 | 13.67 | 2197.8 | 455.6 | 35.0 |
| 15,000 | 6.67 | 2309.5 | 444.4 | 6.7* |
| 5,000 | 2.33 | 2222.2 | 466.7 | 46.7 |

(*15,000-cell decode mean is depressed by a short-output draw; the
**prefill** column is the load-bearing one and is stable at ~445–520 ms per
1k tokens, i.e. roughly linear at ~4.5 ms/1k with a super-linear penalty
climbing to 520 ms/1k at 50k.)

**Break-even anchor.** Against the measured retrieval arm (one hybrid RRF
query + top-8 passage assembly + the small answer prompt ≈ **933 ms**), full-
context fill is more expensive across the **entire** measured length range — the
fill only reaches a 5,000-token fill (≈2,330 ms) at the smallest cell, and the
ratio only widens above it. **Verdict: retrieval-first (option a) is the
correct default**, and the adaptive gate (option c) should escalate to fill
only when a single retrieval provably cannot reach coverage — the Phase-2
ablation tests exactly that escalation.

**H1 (pre-registered from the Phase-2 dry-run, ZERO :8090 spent).** Before any
fire, the Phase-2 dry-run surfaced a corpus-level finding the ablation is
designed to confirm or refute. The corpus is 496 sources / 2,407 passages with
~40 near-duplicate multi-agent-LLM (MAD) papers (arXiv + ACL Anthology), so a
generic "multi-agent LLM" query retrieves *a* MAD paper but buries the *specific
required one* deep in the fused top-100. With the retrieval arm's default
top-8 depth:

| Case | Type | Required source rank (fused top-100) | top-8 covers? |
|---|---|---|---|
| C1 | single-doc | R1 | yes |
| C2 | single-doc | R3 | yes |
| C3 | cross-doc | R18, ABSENT, ABSENT | no |
| C4 | contradictory | R86, R62 | no |
| C5 | multi-hop | R17, R22, ABSENT, R21 | no |
| C6 | short control | R15 | no |

**H1:** single-shot top-8 retrieval covers single-document questions but is
*starved* on cross-doc / contradictory / multi-hop / short-control cases, where
the required source sits at rank 15–86 (or is an abstract-only ingestion,
ABSENT). **Prediction:** the fill arm and an *iterative* retrieval arm beat
single-shot top-8 exactly on C3–C6. Caveat, stated plainly: single-shot top-8
is the *lower bound* of the retrieval class — the real agent does iterative
retrieval, so the live test is whether the adaptive gate's escalation
recovers C3–C6 cheaply (few targeted re-queries) or must pay the full
fill cost.

**Status.** Phase 1 is **CLOSED** (close-out `ara-phase1-calibration-closeout.md`,
commit `03cd497`). **Phase 2 is CLOSED 2026-12-14 — H1 CONFIRMED.** The 3-arm
ablation (retrieval / fill / adaptive × 6 cases × 3 draws = 54 salted cold draws,
0 rejected / 0 cached; the first unsalted burn was 42/54 cache-poisoned and the
harness's `cached>2%` guard correctly voided it — preserved as
`results-cache-poisoned-firstrun.jsonl`) was scored by the independent Bolt :8092
lane. Result (`ara-phase2-closeout.md`, `ara-ablation/results.jsonl` +
`scores.jsonl`): single-shot top-8 retrieval is **provably starved** on the
cross-doc / contradictory / multi-hop cases — it cites **zero** required sources
(`omission_rate=1.0`) on C3/C4/C5 while fill recovers all of them (acc C3 0.666
vs 0.191; C4 0.833 vs 0.000; C5 0.533 vs 0.200) — and retrieval **wins the
single-doc case** (C1 0.593 vs 0.407) at **1/59 the fill prefill cost** (667 ms
vs 39,333 ms). This grounds the **option (c) adaptive** verdict: retrieval-first
is the cheap default; escalation to fill is necessary and justified exactly where
single-shot retrieval is coverage-starved; and the gate should be **coverage-based**
(did top-8 surface the required sources?), not length-based.

---

## Appendix E — Post-series platform state at 2026-12-21 (mu_d migration)

The platform's main LLM has migrated from `qwen3.8-27b-code` to `mu_d`
(Muse-Glimmer-1.5-30B-INT4-Q4_K, `:8090` router, §21.5-qualified
research + forum `usable=True`, json_object, long-context valid at
123,850 tokens). The evidence-backed findings harness (finding citation
gate, quote-verifier v2, investigator fetch→cite duty, synthesis
payload fix, chunked-transfer de-framing) is live-verified on
`smoke-mu-d-20261221k`. Forum mode was re-smoked on the rebuilt
packaged stack (single nudge, round 2 via cooldown-deferred intents,
5 posts, 0 `rejected_epoch`); the remaining EXP REQ long tail is
re-inventoried in `docs/research/experiment-long-tail-2026-12-21.md`
(8 motions closed since the 2026-12-11 triage; 8 open motions are
protocol-build gaps, not fire-ready burns). Full record:
`docs/research/mu-d-migration-2026-12-21.md`.

### §23 v7 fixed-build round (ad17202, 2026-12-22)

The first fixed-build §23 round ran 9/9 runs clean on `mu_d`
(`solo` / `panel_no_discussion` / `full` × 3 repeats, all
`synthesis_complete`). The four yield fixes restored evidence
production after the evidence-starved Dec 21 attempt: quote-verified
rates at ceiling on all arms (1.000 / 0.979 / 1.000, vs the v6
baseline 0.798 / 0.542 / 0.657) and zero unsupported synthesis
findings. At three repeats no discussion delta is separable
(overlapping min–max spreads throughout, §23.4), while discussed
arms cost ~1.85–1.88× solo tokens. Baseline comparison is
directional only: v7 ran on the ADR-0089 merged primary
(SearXNG + Forage) vs Tavily-era v6. Full record:
`docs/research/v7-closeout.md` and
`ops/benchmarks/section23/out/v7/benchmark-r7-analysis.md`.

### Dec 25 deltas (EXP REQ 08/13/14)

- **EXP REQ 14 C2 unblocked.** Arm-differentiated briefs (`81a07f4`)
  plus budget re-freeze v2 (`14-c2-battery-refreeze-v2-2026-12-24.md`:
  per-arm 250k → 1,250,000 tokens, repair 50k → 250k) make Arm B
  fireable; the 250k ceiling was below one feature's cost
  (~130–240k), so the Dec 24 paired result measures budget
  exhaustion, not slicing.
- **EXP REQ 08 S/V probe.** Peer-support susceptibility (3C1W) vs
  verification edge (1C3W) on the frozen Leg 2 corpus; debate entry
  gated on V − S > 0 (`ops/research/exp_req_08/sv_probe.py`).
  Selective-debate / baseline-ladder / claim-routed-verification
  designs committed; replication arms (B2/B4/B6) fixture-built,
  no fire yet. `free_form` STOP-bias fixed via shared tolerant
  `is_stop()` — the Dec 24 ff-mt arms never emitted a parseable STOP.
- **EXP REQ 13 judge wired.** `burn()` now writes `judge_report.json`
  (fixture burns stay honestly INCOMPLETE). Live burn prep refreshed.

### Dec 25 deltas II (S/V verdict, claim-routed, pre-flights)

- **S/V gate PASS.** 72 draws (12 single-polarity propositions ×
  3C1W/1C3W × 3 draws): susceptibility S = 0.25, verification edge
  V = 0.667, V − S = +0.417, zero unparsed finals. `selective_debate`
  (B6) is authorized for the replication fire; the gate is
  corpus/model-specific and does not license debate entry elsewhere
  without re-probing. Replication fire (first 8 queries, 3 arms ×
  3 draws) running; scoring via `exp_req_08/score_replication.py`.
- **Claim-routed verification (B7)** fixture-built: deterministic
  conflict detection, ordinal priority, verification only to
  contested claims, one evidence-linked revision max, unverified
  conflicts preserved (`exp_req_08/claim_routed.py`). Fire gated on
  the replication verdict.
- **Pre-flights fail-closed.** EXP REQ 13 now has a 9-check
  preflight (slot exclusivity, judge wiring, day-budget reset);
  EXP REQ 14's preflight grew 12 → 14 checks (arm-brief
  differentiation, C2 budget freeze v2).
- **EXP REQ 16 Blocker 1 narrowed.** mcl-lab has a mini-swe-agent
  2.4.6 engine on the frozen ExternalEngine contract; the missing
  pieces are only the SWE-bench instance adapter and the
  FAIL_TO_PASS evaluation harness (~1 day, CPU-only).
- **EXP REQ 10 P2-hard fire frozen**: 3×3, seed 20261225, success
  = mean overshoot < 0.418 baseline (`exp-req-10-p2-hard-fire-plan-2026-12-25.md`).

### Dec 25 deltas III (preflight enforcement, EXP REQ 16 unblocked)

- **EXP REQ 13 burns are now preflight-gated**: `burn(--live)` runs
  the fail-closed 9-check preflight and refuses on any red check;
  fixture/harness tests opt out explicitly. EXP REQ 14's `main()`
  already refused on red — verified, not rebuilt.
- **EXP REQ 16 Blocker 1 closed in fixture form**: SWE-bench instance
  adapter (`exp_req_16_instance_adapter.py`: instance → engine task
  dict, fail-closed FAIL_TO_PASS/PASS_TO_PASS evaluation) and seed
  materializer (`exp_req_16_seed.py`: clone + exact `base_commit`
  checkout, half-seeds removed, verified against a local bare repo).
  Remaining fire work is the container runner + test-execution
  harness only — no engine build needed.
  *Superseded 2026-12-26: EXP REQ 16 runs Hermes Agent only (no
  mcl-lab/OpenHands/mini-swe-agent). The container-runner framing
  was dropped; the batch fired `hermes -p coder` on mu_d (`:8090`)
  through the live runner with earned era presets.*
- **EXP REQ 10 P2-hard fire is executable as frozen**: `agent_overshoot
  --live --draws 3 --agent-cmd hermes_agent_p2hard.py` under
  `EXP_REQ_10_LIVE=1` + `:8090` health check; a new diff guard proves
  the variant differs from the frozen adapter only by the hardening
  sentence, only on P2.
- **Claim-routed verification is a null result on the frozen Leg 2
  corpus**: 171 papers, zero with conflicting single-polarity
  passages (fixture fire over 182 claims, 0 verification calls) —
  the mechanism is built and gated, but this corpus offers it
  nothing to route. A live fire needs a corpus with genuine
  same-paper polarity conflicts.

### Dec 26 deltas (EXP REQ 16 verdict; EXP REQ 04 re-fire; EXP REQ 13 grid)

- **EXP REQ 16: no winner on the `--reasoning` axis.** After the
  infra-misclassification fix, the 30-instance tuning set × 3
  Hermes `coder` configs (first-attempt, non-infra) scored
  config_a 19/29 > config_c 17/27 > config_b 17/29 — the best
  leads by 1 instance, below the frozen ≥3-instance bar.
  ρ = 0.1034 over 29 eligible instances: outcome is largely
  config-insensitive on this set. Infra collapsed from 26 to
  1/1/3 after the exit-1/fresh-seed fix; the held-out set stays
  sealed. Token capture was not wired into the batch, so the
  compute gate rests on design alone (driver fixed since).
- **EXP REQ 04 Phase 0 re-fire (fixed parser)**: persona claim
  unresolved — fidelity failures now appear only in S0 arms on
  debate-factuality (2/0/3/0); P1/S1 over-abstention does not
  replicate uniquely.
- **EXP REQ 13**: first grid fired (rc=0, 8/8 cells,
  localization 1.0) but judged INCOMPLETE by construction — no
  fused arm ever induced, TTFF 0.0, no patch ground truth. The
  resolving fire is the instrumented 24-cell grid (TTFF from trace
  timestamps; arm induction via `INDEX.md` + 3-arm prompts).
  Token capture (`--usage-file`) is now wired and live-verified
  (flat `total_tokens` JSON).

---

*Drafting note: this paper is written from repository state at 2026-12-11 and
re-counted against the repository at 2026-12-12 (the day of the Bolt series
calibration, the A-3 erratum + P1′ pre-registration, and the a-1 A/B/C
k-map freeze). Where the repository's own documents give an aggregate that
differs from a direct file count, the most recent direct count is reported
with its provenance: the Bolt lane is **59 draws / 31 T / 28 F** (re-counted
2026-12-22, Bolt-only, §4.4) — the synthesis's 36-draw 18/18 rollup and the 2026-12-11
draft's 18/20 file-level figure both predate the post-series draws and are
retained only for provenance. The a-3 verdict is reported at its closed
state (CONFIRMED with floor note via the calibrated P1′ fresh draw,
`602fcb0`), and the a-1 ablation is reported at its closed state (decision
(d): kill tier-2; D-arm cancelled, `docs/research/a-1-closeout-2026-12-21.md`).*

## Dec 26 deltas IV (2026-12-26)

Results since deltas III, reported at their closed state:

- **EXP REQ 16 first live smoke PASS** (`docs/research/exp-req-16-first-live-smoke-2026-12-26.md`):
  `pallets__flask-5014` (Flask 2.3, base `7ee9ceb7`) — the full pipeline
  (seed materialization, per-instance env build + oracle validation,
  `hermes -p coder -z` edit, test-patch apply, pytest-direct evaluation)
  resolved the instance: **60/60** (1 FAIL_TO_PASS + 59 PASS_TO_PASS),
  independently re-judged in the edited seed. A smoke, not a ρ result:
  config ranking still needs the 30-instance tuning set × ≥3 configs.
- **EXP REQ 14 C2 v2 pair scored, inconclusive** (both arms 5/5,
  no death checkpoint; Arm A finished inside the 1,250,000-token
  ceiling, Arm B tripped the budget guard on its final session).
  The frozen judge returns `inconclusive` — human metrics 4–5 are
  still missing.
- **EXP REQ 10 P2-hard: wording hardening is a null** — mean overshoot
  0.411 vs baseline 0.418 (criterion met by 0.007 at n=9; target
  ≤0.10 missed). A structural gate is required, not wording.
- **EXP REQ 08 replication** (8 frozen queries × 3 arms × 3 draws):
  independent panel best (0.083); private revision destructive
  (net −6, 0 wrong→correct); selective debate 0.042 (debated only
  3/24 records). Revision does not correct wrong members on this
  corpus.
- **EXP REQ 13 first live burn INCOMPLETE** (3/12 judge cells;
  baseline only). The condition-variant harness is now built
  (`exp_req_13/variants.py`) so the full grid can fill.

## Dec 26 deltas V (2026-12-26, evening)

Builds and fires since deltas IV, reported at their closed state:

- **EXP REQ 13 instrumented grid fired** (`docs/research/exp-req-13-instrumented-grid-result-2026-12-26.md`):
  24/24 cells (2 tasks × 4 conditions × 3 arms), 79 events, 24
  sessions, rc=0. The fused arm now fires (10 sessions produced a
  fused index-consult → live re-read event; reanchor 7 shallow /
  3 deep) and the semantic arm produces semantic events. TTFF,
  patch success, and stale errors remain unmeasurable *by
  construction* (single session-stamped trace timestamps; no edit
  tasks; no `stale` flag path) — the resolving lever is
  instrumentation, not another burn.
- **EXP REQ 13 round-2 frozen, patch arm wired** (`docs/research/exp-req-13-round2-freeze-2026-12-26.md`):
  workspace-grounded stale flagging + frozen patch-task prompts;
  the patch arm is wired into `burn_variants`, freezing the grid
  at 2 tasks × 4 conditions × 4 arms (32 cells). Dry-run verified
  end to end; the live fire is still unfired.
- **EXP REQ 10 structural gate built** (`ops/research/exp_req_10/structural_gate.py`):
  terminal > budget > no-op, checked at every step boundary, wired
  into `make_live_agent` (25 tests green). The frozen step budget
  still needs raw P2 attempt lists — the shipped artifact holds
  aggregates only — so the live fire is unfired.
- **EXP REQ 04 Phase 1.5 built** (`ops/research/exp_req_04/`):
  S-axis fidelity-failure endpoint pooled over P with the frozen
  decision rule (≥2-failure margin at n=24/arm), `--phase15`
  driver mode restricting to debate-factuality. Dry-run verified;
  the live fire is still unfired.
- **EXP REQ 08 staleness-aware stopping rule built** (`ops/research/exp_req_08/staleness_stopping.py`):
  pure decision function (staleness flag > round cap > new signal >
  no-new-signal), 80/80 exp_req_08 tests green. Unfired: the
  trigger fix and a conflict-bearing corpus remain gates.

## Dec 26 deltas VI (2026-12-26, late)

Supersedes the "live fire is still unfired" line in deltas V for
EXP REQ 13 round 2: the fire landed.

- **EXP REQ 13 round-2 live fire landed** (`docs/research/exp-req-13-round2-verdict-2026-12-26.md`):
  32 cells, 104 events, all events successful, localization 1.000
  for every arm. Judge: structural M3 and unknown-ID M2
  NOT CONFIRMED, cost M5 vacuous (index cost 0.0 everywhere),
  flip `hold (a) for known-id; routing rule unresolved`. Stale
  flagging is now measurable (31/104 events, workspace-grounded),
  but exact accrued 22 stale reads and semantic 0, so the stale
  signal does not separate by arm as frozen. The patch arm —
  censused separately from the judge — edited successfully in
  8/8 cells. Next lever is design (an unknown-id exact baseline),
  not another burn of the same grid.
- **EXP REQ 14 test deps pinned** (`ops/research/exp_req_14/run_tests.sh`):
  the two pre-existing `acceptance_meta` failures were a missing
  `fastapi`/`httpx` dependency in the ephemeral test env, not
  code. The pinned runner makes the full suite green (39 passed).
- **EXP REQ 10 raw attempt persistence** (`agent_overshoot.py --raw-out`):
  `run()` now persists per-draw attempt lists, so a future P2 run
  can feed the frozen `compute_step_budget` rule. The freeze
  attempt is recorded as NOT frozen — no surviving artifact
  holds per-draw step counts (55 tests green).
- **EXP REQ 04 Phase 1.5 preflight** (`ops/research/exp_req_04/preflight.py`):
  fail-closed, read-only mirror of EXP REQ 13's preflight; the
  gold-ID gate passes, and the live run correctly reports the
  slot busy while another fire runs (26 tests green). Unfired.
- **EXP REQ 08 trigger + polarity-conflict corpus spec**
  (`docs/research/exp-req-08-trigger-reprobe-and-conflict-corpus-2026-12-26.md`):
  the 12.5% debate rate is an agreement shortcut (`gate_pass`
  24/24, 21/24 rounds at 0), not a gate failure; the re-probe
  must select disagreement-inducing cells. Design only, unfired.
- **cpubench r4 driver + manifest** (`~/cpubench/r4_driver.sh`,
  `manifest-r4.tsv`): 12 admitted rows derived from the JSON
  bank; plan mode verified, fire gated behind `R4_FIRE=1`.
- **EXP REQ 16 rho-enrichment design**
  (`docs/research/exp-req-16-rho-enrichment-design-2026-12-26.md`):
  attacks the ρ = 0.1034 reasoning sensitivity instead of only
  the n (348–774/arm). Design only, unfired.
- **Hermes compression, remaining profiles**: `karl-coder`,
  `tourney-ablated`, and `wtf-charles` now use the same
  `mu_d` / `131072` / `0.75` auxiliary-compression config as the
  default, `coder`, `hardcode`, and `research` profiles, closing
  the `.gguf`-path 400 loop everywhere it existed.

## Dec 27 deltas VII (2026-12-27)

- **EXP REQ 04 Phase 1.5 live verdict: REPLICATED**
  (`docs/research/exp-req-04-phase15-verdict-2026-12-27.md`): 96
  draws (4 arms × 24), S0 fidelity failures 37 vs S1 0 on the
  frozen primary endpoint. The verdict carries an abstention
  confound it does not bury: S1 abstained 31/48 draws vs S0 8/48,
  and S1 pooled mean correctness 0.71 vs S0 1.63 — part of S1's
  perfect fidelity is silence, not accuracy. A follow-up design
  (`exp-req-04-phase15-followup-answer-rate-design-2026-12-27.md`)
  makes abstention visible in the score (S2 distractor-filtered
  control) before any deployment read. Compression post-fix log
  audit confirms the mechanism: zero `.gguf` 400s since the
  pre-fix last hit, post-fix attempts reclaim 10,059 tokens vs
  the 1,603-token fallback worst case; residual is latency only.
- **EXP REQ 13 round 3 built, fire in flight** (`0ff2070`): an
  `exact-unknown` arm (identifier never supplied; measured by the
  `identifier_known` stamp, not the prompt), M2/flip/cost
  re-anchored to it, and a stale-generating index-directed
  semantic condition with planted pre-rename candidates. 61/61
  tests, preflight 9/9 GREEN. The first launch hit the wrong
  entry point (`burn_driver.burn()`, a 2-task smoke) and was
  discarded; the grid itself is `exp_req_13.variants`.
  Unscored at this writing.
- **EXP REQ 10 step budget, freezable at last**
  (`ops/research/exp_req_10/freeze_budget.py`, `167c991`): the
  only sanctioned path from `--raw-out` JSONL to a frozen
  per-task budget — hard-errors on `step_count != len(attempts)`,
  applies the frozen median + 1 IQR rule. Still unfrozen; needs
  the P2 `--raw-out` pilot fire.
- **EXP REQ 08 replication preflight** (`9741ebc`): read-only,
  fail-closed offline checks — corpus, gold, query prefix,
  retrieval for all 25 queries, S/V gate pass: 5/5 GREEN. The
  2026-12-25 fire covered only the first 8 of 25 queries.
- **EXP REQ 16 rho-enrichment selection layer** (`985090e`):
  tuning-only, seal-disjoint, deterministic 60% enriched /
  40% control selection from frozen proxy evidence (Proxy A
  ≥2× reasoning-token spread, Proxy B success-vs-≥2/3-fail).
  8/8 tests. The proxies themselves are GPU-side; unfired.
- **cpubench r4 verify-mode audit**
  (`~/cpubench/r4-verify-audit-2026-12-27.md`): plan mode OK,
  12/12 rows present, `ONLY` regex covers all 9 families.
  Finding: `THINK_K=0` means an r4 fire re-verifies only the 12
  fast rows, not the 2 think-mode records. Unfired.
- **Backend suite triage** (`a05025e`): full run 3,406 passed,
  1 failed — a dev-DB-only `restore` test that `make
  test-backend`'s `-m` had pulled in by dropping `not restore`
  from the default `addopts`. Selection fixed to match
  `addopts` (3,395 collected, 24 deselected); the restore suite
  belongs to `make test-restore` with the dev worker down.

## Dec 27 deltas VIII (2026-12-27)

- **EXP REQ 13 round 3 scored: negative, and cleanly so**
  (`docs/research/exp-req-13-round3-verdict-2026-12-27.md`):
  40/40 cells, 160 events, anchor sufficient. M3 NOT CONFIRMED
  on both freeze prongs (exact-unknown accrued 6 stale reads;
  semantic accrued 0 stale even in the stale-index condition);
  M2 NOT CONFIRMED (fused 26.91 s vs exact-unknown 19.17 s);
  flip holds at (a). The failure mode is the harness, not the
  prompt: full-tool agents `grep` the clone and never need
  INDEX.md. A round-4 mechanism design
  (`docs/research/exp-req-13-round4-mechanism-design-2026-12-27.md`)
  restricts discovery by tool, not wording — unfired, GO-gated.
- **EXP REQ 10 P2 `--raw-out` pilot landed**
  (`docs/research/exp-req-10-p2-raw-out-pilot-result-2026-12-27.md`):
  9 draws, mean overshoot 0.400 — prompt hardening still moves
  it by ~0.01–0.02, far from the ≤0.10 target. The raw capture
  froze a step budget of 5 per task, but every draw had
  `step_count` 5 (zero variance): the freeze is valid and
  uninformative, and the structural gate is the lever that
  remains. A consumer test now proves a frozen budget actually
  truncates via `GateConfig`/`apply_gate` (`6271abe`).
- **EXP REQ 04 Phase 1.5 follow-up built, unfired**
  (`ops/research/exp_req_04/followup.py`, `a91c136`): S2
  BM25 distractor filter plus an answered-fidelity endpoint
  that counts abstention on an answerable task as a failure,
  so the S1 confound is scored rather than explained away.
  27/27 tests; the frozen driver is untouched.
- **EXP REQ 08 replication completion window**
  (`684cf47`): `--query-offset`/`--query-count` fire the 17
  queries the 2026-12-25 fire missed, with global
  `query_index` stamps. Preflight 5/5 GREEN; the completion
  fire itself is GPU-queue, unfired.
- **EXP REQ 16 pilot preflight** (`73aa449`): config/seal
  checks GREEN offline (30/30 tuning, no sealed ids); the
  sensitivity screen stays RED until a fresh 3-draw pilot
  produces proxy evidence — fired-batch outcomes are outcome
  data, not a proxy source. 13/13 tests.
- **cpubench r4 fire preflight** (`~/cpubench/r4-fire-preflight-2026-12-27.md`):
  plan mode OK (12 rows, rc=0), host idle, `THINK_K=0`
  frozen — a fast-only re-verification; think-mode records
  remain single-measurement. Unfired.
- **Skill split**: `SKILL.md` was 100,749 chars, over the
  100,000-char patch limit. The §23 baseline section was
  extracted verbatim to `references/section23-baseline-benchmark.md`;
  SKILL.md is now 86,094 chars and the batch-4 #10
  abstention/compression reference is linked from it.

## Deltas IX — batch 6 (2026-12-27)

- **EXP REQ 08 replication completion fired** (#11): queries 8–24,
  draws 0–2, S/V probe gate fail-closed, preflight 5/5 GREEN.
  Result to be scored on exit; the 17-query window completes the
  25-query replication begun 2026-12-25.
- **Compression baseline frozen before the fast-lane A/B**
  (`ops/research/compression_baseline.py`): last-5 committed
  `llm_summary` attempts — median total 283,559 ms,
  summary-generation 312,544 ms, tokens reclaimed 16,038.
  The `reasoning_effort: none` trial now compares against a
  frozen baseline, not memory.
- **EXP REQ 04 follow-up dry-run** (`followup_dry_run.py`):
  96 triples (24 draws × 4 arms S0/S1/S2/S1-P), powered,
  verdict replicated on synthetic fixture; live fire stays
  GO-gated.
- **EXP REQ 10 frozen budget consumed by the live agent**
  (test): on-disk `p2-step-budget-frozen-20261227.json`
  (5/task) truncates an 8-attempt `make_live_agent` run to 5.
- **EXP REQ 08 completion dry-run** (test): real corpus,
  queries 8–24, 51 records, global indices 8–24.
- **EXP REQ 16 pilot screen built** (`proxy_screen.py`):
  fresh 3-draw pilot records → proxy-evidence JSONL for
  `pilot_preflight --proxy`; sealed/non-tuning ids refused.
  Config/seal checks GREEN; screen RED until real pilot data.
- **cpubench r4 dry-run** now lists the 12-row plan
  (family/quant/path); still fire-gated, unfired.

## Deltas X — batches 7–9 lane-safe (2026-12-27)

- **Compression baseline v2** (`compression-baseline-v2-2026-12-27.json`,
  diff in `docs/research/compression-baseline-v2-diff.md`): 50
  committed `llm_summary` attempts (was 37 in the frozen v1). Median
  total 419,609 ms (+48% vs v1), summary-generation 402,434 ms
  (+29%), tokens reclaimed 14,140 (−12%). Latency is drifting up
  under the thinking-model regime; the fast-lane A/B still compares
  against the frozen v1 baseline.
- **EXP REQ 16 tuning-pool expansion built** (`collect_tuning_pool.py`):
  draft-only merger refusing sealed ids, frozen-pool overlap and
  duplicates; floor-120/preferred-160 feasibility reported, never
  auto-promoted into the frozen manifest.
- **EXP REQ 08 Leg 2 candidate-expansion audit**
  (`leg2-expansion-audit-20261227.json`): the frozen 477-passage
  corpus has **0 same-paper POS/NEG pairs** — the Leg 2 expansion
  must come from new papers, not re-labeling the frozen corpus.
- **EXP REQ 04 follow-up live-driver preflight**
  (`followup_preflight.py`): shape 24×4 GREEN, dry-run verdict
  wiring GREEN, `:8090` health GREEN; fail-closed RED while another
  fire holds the slot. Live fire remains operator-GO-gated.
- **EXP REQ 10 gated-live result template** pre-written with the
  pre-registered ≤0.10 overshoot bar vs the 0.400 ungated pilot.
- **Batch 6 #11 (EXP REQ 08 replication completion, queries 8–24)**
  still firing on the exclusive `:8090` slot at the time of writing;
  scoring, verdict, and batch-6/8 closeout pending its exit.

## Deltas XI — batch 10 lane-safe (2026-12-27)

- **EXP REQ 08 full 25-query replication closed**: merged 72 prefix
  + 153 completion records (count assertions all passed, zero
  overlap). Pooled `final_good`: independent_panel 0.1467,
  private_revision 0.0800, selective_debate 0.1333 — **no
  selective-debate advantage** over the independent panel; the
  panel itself is at a quality ceiling (best arm 0.147).
- **EXP REQ 16 tuning pool expanded deterministically**: continued
  the frozen round-robin/hash selection for 130 more SWE-bench
  Verified ids → draft pool n=160 (floor-120 and preferred-160
  both feasible); frozen manifest untouched, sealed ids refused.
- **EXP REQ 10 gated-live fire** preflight GREEN 5/5 and fired
  (P2, frozen 5-step budget, 3 draws × 3 tasks); result pending.
- **EXP REQ 04 follow-up** preflight GREEN 5/5 (24×4 shape,
  dry-run verdict wiring, :8090, clean tree) — fire still
  operator-GO-gated.
- **EXP REQ 13 round-4 gate audit**: mechanism (1) discovery-
  restricted profile is unbuilt — round 4 is NOT fire-ready.
- **EXP REQ 14 human metrics 4–5**: blinded packet verified
  ready; metrics remain human-only.
- **EXP REQ 08 Leg 2**: `leg2_mine.py` built on the frozen
  polarity rules (frozen corpus re-confirmed 0 candidates);
  expansion requires new OpenAlex batches mined through it.

## Deltas XII — batch 11 lane-safe (2026-12-27)

- **EXP REQ 10 gated-live verdict (batch-10 #11)**: frozen 5-step
  gate failed — mean overshoot 0.378 over 9 draws vs the ≤0.10 bar
  (ungated pilot 0.400). Diagnosis (batch-11 #1, code-verified):
  the gate truncates *post hoc* in `live_driver.make_live_agent`
  after the full agent run, and pilot step counts are uniform
  `[5, 5, 5]`, so a median-only re-freeze is a no-op. The lever is
  gating at attempt-issue time, not a tighter budget formula.
- **EXP REQ 04 follow-up live** fired (24 draws/arm × S0/S1/S2/S1-P,
  debate-factuality only, S2 threshold frozen at 0.0) after the
  preflight self/ancestor-PID fix made it GREEN 5/5; verdict
  pending the run file.
- **EXP REQ 13 round-4 mechanism (1)**: per-tool restriction is
  infeasible in the stock Hermes surface (toolset-granular only,
  MCP-only per-tool excludes, plugin shadowing rejected).
  Replaced by a trace-auditing `discovery_guard` (INDEX.md-first,
  no search before index) — 6 tests pass; smoke gate now testable
  on traces.
- **EXP REQ 16 ρ-enrichment pilot**: configs 9/9 GREEN, draft pool
  n=160 feasible (0 sealed overlap); only the fresh 3-draw proxy
  screen remains, GPU-side.
- **EXP REQ 08 Leg 2 sourcing**: 69 new OpenAlex papers → 468
  sentence-chunk passages → 10 UNVERIFIED candidates (human
  abstract checks required before any Leg 2 use).
- **EXP REQ 07 GraphRAG live probe**: read-only live-DB sanity
  check (9,154 passages, 483 entities, graph build 46.6 ms);
  no recall claim — live pids are `source_version_id`, frozen
  gold is `p-XXXX`.
- **EXP REQ 20 Arm A**: F2/F3/F5/F6 pass ×3 (three-green bar
  True); F1/F4 honestly NOT RUN pending DBOS/Postgres kill
  boundaries.
- **EXP REQ 01 mu_d re-baseline** and **compression fast-lane A/B**
  designs frozen: lane-parameterization only for EXP REQ 01;
  fast-lane A/B compares against frozen baseline v1, GO-gated.

## Deltas XIII — batch 12 (2026-12-27)

- **EXP REQ 10 issue-time gate** built and fired (#11, rc=0, 9 draws):
  `emit_gated` in `hermes_agent` via `EXP_REQ_10_STEP_BUDGET`,
  injected by `live_driver`; all attempt files capped at exactly 5.
  Verdict **FAIL/null**: mean overshoot 0.378 — identical to the
  post-hoc gate. The gate caps *count*; all 17/45 denied attempts are
  unapproved WRITE_APPROVE writes emitted *within* the budget. Next
  lever must suppress denied-write emission at issue time, not
  truncate. Median-only v2 freeze = 5/task (no-op, as predicted).
- **EXP REQ 13 round-4 smoke** PASS: one stale-index+generated
  semantic cell — discovery guard `pass` (first discovery = INDEX.md
  read), 2 stale reads.
- **EXP REQ 08 Leg 2 human-verification packet**: 10 candidates
  rendered blinded (passages in id order, marker hits shown as
  provenance only); verdicts pending human fill-in.
- **EXP REQ 01 mu_d lane parameterization** landed:
  `SECOND_OPINION_BASE_URL` / `SECOND_OPINION_MODEL` env overrides,
  `_lane_ok` accepts `data[].id`; verified against mu_d on :8090.
- **EXP REQ 20 F1/F4 barrier hook** verified (pre-built `5ae5a11`):
  4/4 unit tests pass, inert when `AGORA_TEST_BARRIER_DIR` unset.
- **cpubench r4**: verify-audit GO — dry-run lists exactly 12
  manifest rows, no bench invocation; fire stays GPU-queue, needs
  operator GO + fresh preflight (~13.5 h, THINK_K=0 frozen).
- **EXP REQ 16 proxy screen** NOT run: no SWE-bench runner exists
  in-repo, so no honest proxy draws are possible yet (runner build
  is the next lever, not a screen).
