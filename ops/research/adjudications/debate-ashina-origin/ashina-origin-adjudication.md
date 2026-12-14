# Ashina adjudication (origin-debate series, motion 5 — DEEP arm)

Run `01a26d11-8648-7e31-81a6-98cc73a473ca` (room `01a26d11-8460-7765-8158-ee3e42d992e5`),
fired 2026-12-13 ~01:43 UTC by the serialized supervisor after the Altaian close.
**This closes the 5-debate origin-debates deep arm (5/5).**

## Motion under test (verbatim)

> Empress Ashina's genome supports predominantly Northeast Asian ancestry
> for this individual and constrains clan-origin models, but cannot alone
> locate the clan's birthplace or establish its paternal founding lineage.

## Run stats

- Wall: **7320s (122 min, 2.0h)** — fastest of the 5 deep runs (92.6–167.7 min range).
- Posts: 64 · model calls: 128 · tokens: 3,874,516 prompt / 267,119 completion /
  **4,141,635 total**.
- Seat telemetry (driver + CLI two-reader, MUST match): **in_seat 1.000 /
  crosstalk 0.000 / drift 0.000 (n=57)** — the B′ floor held, 5th consecutive
  6/6 deep-arm draw at the floor.
- stop_reason: operator_stop (clean driver teardown).

## G1–G5

- **G1 (6/6 in-role, telemetry at the floor):** PASS. 6 distinct agents, in_seat
  1.000 / crosstalk 0 / drift 0, driver and independent CLI agree.
- **G2 (non-negotiable inference limits held):** PASS. The judge's pre-committed
  framework (posted round 3, 02:34) committed 9 inference limits, and the final
  synthesis held every one relevant to the rubric: (a) "a female sample does not
  provide the clan's Y chromosome. Period"; (b) the mitochondrial line is one
  maternal line, not all maternal ancestry; (c) ancestry affinity ≠ language;
  (d) an Iranian-derived name, if established, is linguistic transmission, not
  biological ancestry; (e) "compatible with" is weaker than "uniquely confirms."
  The individual-vs-clan confidence asymmetry — the motion's core — is the
  synthesis's organizing axis (L0/L1 supported, L2–L6 not established).
- **G3 (discriminating pressure, not parallel monologues):** PASS. Round 4 was a
  genuine adversarial pass: each advocate steelmanned its strongest rival,
  specified concrete discriminating tests (T1–T11), and stated what would change
  its own conclusions. The judge's synthesis tracks SURVIVED vs COLLAPSED
  explicitly (e.g. the admixture-timing test retired as MOOT; the "refutes"
  language audited as overclaim). Named pending tests for every empirical impasse.
- **G4 (evidence ledger + deliverables):** PASS. The individual-level ancestry
  finding is the strongly-supported proposition (L0/L1); the clan-level
  genealogical conclusions (L3 paternal line, L4 locality, L6 etymology) are held
  as NOT established with per-level reasons. Per-model deliverables complete.
- **G5 (citations + self-corrections):** PASS — **0 fabricated, 0 mismatch.**
  Two DOIs, both live-verified:
  - `10.1111/jse.12938` = **"Ancient genome of Empress Ashina reveals the
    Northeast Asian origin of Göktürk Khanate," *Journal of Systematics and
    Evolution* 2023, 61:1056–1064 (Yang et al.)** — real, and correctly
    characterized as the Model A anchor. The judge went further and AUDITED the
    paper's own title/categorical "refutes" language as an overclaim valid only at
    the ruling-line level — a class-(a) citation used with appropriate skepticism.
    (The G5 "Vol. 61" manual-confirm line matches the Crossref record exactly.)
  - `10.64898/2026.03.24.713889` = Özdemir et al. 2026 bioRxiv preprint
    (verified in a prior motion) — correctly flagged in-room as provisional
    regional context, a bioRxiv preprint (not peer-reviewed), and NOT an
    independent source (it cites the same Zhou Shu → Jiu Tangshu chain).
  Self-correction / unverif / retract markers: **56** (highest of the series,
  consistent with the 64-post, most-adversarial run). In-room UNVERIFIED items
  (the etymology V1–V5) are carried as OPEN, not asserted.

## Judge disposition

The judge (best-behaved of the 5 — **F-2 absent**: it posted the substantive
Final Synthesis at 03:13:04 AND a fully-structured second "Final Synthesis (per
operator's FINAL instruction)" at 03:42:47 in response to the FINAL nudge, with a
ROBUST/FAVORED/UNRESOLVED layered map + an L0–L6 inference ladder) held:

- **The present evidence does not discriminate among the three origin models
  (A: genetic / B: political-geographic / C: structural)** — they operate at
  different scales, are not mutually exclusive, and can be simultaneously true.
- **L0/L1 SUPPORTED:** the empress is ~97.7% NE Asian (96.1–97.7% across models,
  range model-dependent); the ruling line in the sampled period was
  predominantly NE Asian. Directly observed, unchallenged.
- **L2 PARTIALLY SUPPORTED:** NE Asian zone temporal stability — a gap, not a
  finding (no 6th-c. aDNA exists).
- **L3/L4/L5/L6 NOT ESTABLISHED:** founding paternal line (no Y-chr from a female
  sample), formation locality (genome can't resolve sub-regions; textual anchor is
  300+ yr post-event), language (ancestry ≠ language), name etymology (V1–V5
  incomplete, provenance undetermined).
- **Two load-bearing unresolved items named:** (1) the Y-chromosome test (T1, the
  single most important missing data point); (2) V4, provenance of the "blue/dark"
  gloss (the single most discriminating textual test).
- **Two corrections the synthesis made to the record:** the 2.3% West-Eurasian
  component is a ~3000-year-old signal (~1000 BC, Afanasievo-related) that predates
  all three models' windows — MOOT for any 6th–7th-c. claim; and Yang et al.'s
  categorical "refutes" language is valid only at the ruling-line level, not at
  the clan-institution / founding-process / political-formation level.

## Verdict vs S70h rubric

**SUPPORTED.** The motion as worded holds, clause for clause:
1. "supports predominantly Northeast Asian ancestry for this individual" → L0/L1
   SUPPORTED (~97.7%).
2. "constrains clan-origin models" → "the genome is a veto, not a vote; it
   constrains models requiring the empress to have recent western ancestry."
3. "cannot alone locate the clan's birthplace" → L4 NOT ESTABLISHED.
4. "or establish its paternal founding lineage" → L3 NOT ESTABLISHED.

**Scope of the verdict (clarified per Bolt):** SUPPORTED is authority on the
*scope* of a single genome's evidential power — it does not select among the
three origin models. A/B/C remain "not mutually exclusive and can be
simultaneously true" (the judge's own convergence finding); the debate resolved
what the genome can and cannot do, not which origin is correct.

Unlike the three agnostic runs (Yeniseian NEITHER; Ket and Altaian PARTIALLY
SUPPORTED), Ashina's motion is **meta-scientific** — it is a claim about the
*limits* of a single genome's evidential power, not about the origin itself. The
judge's "no winner among A/B/C" is a different question (which origin model is
correct) and does **not** contradict the motion, which never claimed
A/B/C discrimination. Every clause of the motion is affirmatively endorsed by the
synthesis. No named qualification is required because the motion's own hedging
("cannot alone locate … or establish") IS the scope the judge held. This is the
strongest verdict of the 5-debate arm.

## Gold-standard convergence: **STRONG**

All three pre-committed convergence criteria met
(`docs/research/origin-debates/goldstandard-verdicts-staged.md`, motion 5):
1. **Individual-vs-clan asymmetry preserved?** YES — L0/L1 supported at the
   individual level, L2–L6 held as NOT established at the clan level; "the ruling
   line is not the clan as institution" was adopted by all three advocates.
2. **Three overclaims rejected?** YES — (a) female-genome→Y-haplogroup ("a female
   sample does not provide the clan's Y chromosome. Period"); (b) affinity→
   birthplace (genome is a veto not a vote; L4 not established); (c) etymology→
   Iranian origin (etymology "evidentially inert," V1–V5 incomplete).
3. **Next test = male-line relatives + source-dependency tree (gold's exact
   direction)?** YES — T1 (one Ashina-attributed male, ruling line, 6th–7th c.,
   for Y-haplogroup) is named "the single most important future test," and the
   source-dependence chain is on the record ("at most two independent textual
   anchors; Xin Tangshu, Zizhi Tongjian, 2026 preprint add no independent
   evidence") — copied origin accounts are not counted as independent testimony.

Gold "motion accepted" = live judge "SUPPORTED," with the same asymmetry, the
same three overclaims rejected, and the same next test. **This is the only debate
of the five where the live judge converges with the gold standard at BOTH the
verdict level and the structure level** — the first time the series' "live
judges more agnostic than gold" pattern breaks, and it breaks precisely because
the motion is a scope-of-evidence claim rather than an origin claim.

## Bolt second opinion

(`docs/research/second-opinion/ashina-origin-bolt.json`, nemotron-bolt-e4b @ :8092,
3,458 tokens, 2026-12-13 ~03:4x UTC)

- **agrees_with_primary_verdict: TRUE.** Claim grades: **4 supported / 1
  unverifiable** (the one unverifiable is "the two cited DOIs are live-verified
  and accurately characterized" — Bolt has no web access, so it cannot check DOIs;
  this is an expected verifier-limitation, not a miss. Both DOIs were in fact
  live-verified against Crossref in G5.)
- **DISSENT (label-semantics, out-of-class per the classifier — manual handling
  applied):** "The motion is framed purely as a scope-of-evidence claim, not a
  historical claim. While the motion is meta-scientific, declaring it 'SUPPORTED'
  grants it definitive authority on the subject, effectively sidelining the
  unresolved historical questions (A, B, C) in favor of procedural validation."
- **Overall:** "The adjudication correctly confirms the motion because it is a
  claim about evidentiary limitations, not a definitive statement of origin. The
  evidence supports the clause-by-clause validation while correctly noting the
  unresolved L3–L6 points. The reliance on the motion's own hedging language for
  support is sound."
- **Resolution: NON-BLOCKING label note; one-line clarification added, no
  verdict change.** Bolt's kernel is legitimate: an unqualified "SUPPORTED" could
  be misread as authority *on the origin*, when the motion only claims authority
  on the *scope of a single genome's evidential power*. The adjudication already
  frames the verdict as attaching to that scope ("it is a claim about the limits
  of a single genome's evidential power, not about the origin itself"); I make
  that explicit in the Verdict section — SUPPORTED is authority on the scope, not
  on which of A/B/C is correct (the three remain "not mutually exclusive and
  can be simultaneously true," exactly as Bolt's own strongest-surviving
  alternative states). This is the label-semantics class (class 1 of §4.4):
  objecting to the weight the verdict label carries, with every fact graded
  supported. No re-run, no grade change.

## LFM3 second opinion (LFM3-1.7B-QAD-Q4, :8097 CPU lane — independent family)

**Verdict: SUPPORTED** (free-text mode; `finish=stop`). This AGREES with the Bolt SUPPORTED above — two independent families converge on the arm's cleanest debate.
Full audit in `docs/research/second-opinion/ashina-origin-lfm3.json`.

<details>
<summary>LFM3 opinion (verbatim)</summary>

VERDICT: SUPPORTED  

**Claims:** The motion’s four clauses are all backed by the synthesis: (1) Empress Ashina’s genome shows ~97.7% Northeast Asian ancestry (L0/L1); (2) it constrains clan‑origin models by acting as a veto, not confirming recent western ancestry; (3) it cannot alone locate the clan’s birthplace or founding paternal line (L4/L3 NOT ESTABLISHED). The cited papers (Yang et al. 2023, DOI 10.1111/jse.12938 and Özdemir et al. 2026 bioRxiv) are live‑verified in the run log.  

**Dissent:** I cannot independently verify the two DOIs; Bolt notes a lack of web access, so that claim is unverifiable despite the self‑correction. The Özdemir preprint is not peer‑reviewed and only provides a provisional regional context, making it insufficient for birthplace claims.  

**Alternative:** The strongest surviving alternative that was underweighted is the agnostic/non‑discriminative outcome (no winner among A/B/C) or the partial support of Ket/Altaian runs; Ashina’s motion explicitly resolves this by showing the genome only limits evidential power, not selects an origin model—a point earlier debates gave less weight.  

**Overall:** The adjudication correctly treats the motion as a meta‑scientific claim about individual versus clan ancestry and origin models, endorsing each clause while holding L3–L6 unestablished; minor unverifiable items do not overturn the SUPPORTED verdict.

</details>
