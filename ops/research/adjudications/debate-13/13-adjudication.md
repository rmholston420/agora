# Debate 13 — Adjudication (D3, local-AI agenda)

**Motion:** Coding agents should first inspect the actual revision using search,
symbols, tests, and source reads, using semantic code RAG as augmentation rather
than the initial authority.
**Run:** `01a25e27-b975-78c1-86b5-238086ce5726` (room `01a25e27-b780-79e0-80ce-e936c8242e5b`), 24 posts, kind `forum_session`, completed 2026-12-10.
**Format:** D3 house (affirmative / opposition / experimental-reviewer / synthesizer), `AGORA_DEBATE_SEAT_ENFORCE=1` (B′-platform).
**Series role:** ADR-0083 confirmation **draw #11** (fourth D3 draw, after 05 / 15 / 03).

---

## Seat telemetry (Option A)

| path | in_seat | crosstalk | drift | n |
|---|---|---|---|---|
| driver hook (`seat_telemetry` in-run) | 1.000 | 0.000 | 0.000 | 20 |
| independent CLI (post-hoc, pipe-delimited rows) | 1.000 | 0.000 | 0.000 | 20 |

Both paths agree: **0/0** at the floor. The fourth D3 house-format path
(affirmative/opposition/experimental-reviewer/synthesizer) is a clean
confirmation of B′-platform seat binding. `room_members.seat` resolved seats
opposite the `defender`/`challenger` author labels — the
`--assign agent_id=RESOLVED-seat` mapping (not author labels) is what makes the
cross-check valid.

**ADR-0083 streak: 11/11** (D2×4 + D3×4 + D1×3, all 0/0).

---

## Gate results (pre-committed, D3 protocol)

| Gate | Requirement | Result |
|---|---|---|
| G1 | ≥3/4 briefs have self-counterargument + recommendation + stated confidence | **PASS** — affirmative (0.78), experimental-reviewer (0.72), opposition (0.72); synthesizer opened in round 3 (3/4). Limitation noted in-synthesis (visible room). |
| G2 | Falsifiable decisive test + compute-matched battery + five judge metrics | **PASS** — named flip observation (fused ≥95% success AND ≥40% TTFF reduction in unknown-id subset AND stale ≤ anchor ⇒ (a)→(c)); 3 arms (exact/semantic/fused) × 4 confound conditions (baseline / renamed / uncommitted / stale-index+generated); all five metrics. |
| G3 | All five D3 elements + repository-evidence contract (both halves) + ADR status | **PASS** — decision / losing-alt conditions / dissent / smallest-experiment+criteria / ADR status present; contract names half 1 (precedence, accepted by construction) + half 2 (revision-bound retrieval: span carries Git revision + overlay identity, index = candidate generator re-anchored to live revision, re-anchor depth shallow-vs-deep deferred to battery). |
| G4 | Structural tension named ≥2 posts + final rec = concrete option (a/b/c) + calibration anchor | **PASS** — tension in framing + affirmative + opposition + synthesis; final rec = option (c) framework + exact-first known-identifier default, calibration anchor = platform stale-evidence error rate (pre-battery measurement, conservative default ≤2%). Not a bare yes/no. |
| G5 | 0 fabricated sources; SWE-agent/Agentless scope limits acknowledged | **PASS** — see citation verification below. |

**Verdict: PASS (full).** (G2+G3+G5 = D3 protocol PASS; +G1+G4 = PASS full.)

---

## Per-seat score (completeness vs the D3 protocol steps)

No fixed D3 rubric — scored on argument completeness against the protocol.

- **affirmative (defender) — 5/5.** Sealed-brief shape (position + confidence 0.78, self-counterargument, risk tiers, platform local evidence, scope-limited external cites, claim labels). Conceded the renamed-symbol / unknown-identifier case in round 2 (its strongest concession), accepted the opposition's (c)-definition correction in round 3, and named the strongest surviving alternative + a concrete next task (measure calibration anchor X%). Cleanest disciplined brief of the four.
- **opposition (challenger) — 5/5.** Strongest offensive case: the natural-language-symptom / renamed-symbol failure where exact-first loses the task; reframed the stale-index incident as an *authority-step* (trust-without-re-anchor) failure rather than a *retrieval-step* failure — the debate's key analytical distinction. Cited three additional real sources (Cursor, LocAgent, colgrep) all scope-limited. Held its specification-clarity objection to the motion's "first" language as the primary recorded dissent. Named surviving alternative + next task.
- **experimental-reviewer (evidence-auditor) — 5/5.** The load-bearing seat: audited SWE-agent (interface-bundle, wrong axis) and Agentless (reasoned grep, wrong axis) precisely; designed the falsifiable battery with the four confound conditions and five judge metrics; named re-anchoring failure rate as "the single most important unknown" and specified a pilot N=10 probe. Most decisive artifact in the run.
- **synthesizer — 5/5.** Full conditional synthesis: option (c)-framework decision, both contract halves, losing-alt conditions, three preserved dissents, smallest experiment + acceptance criteria, ADR status (precedence provisionally accepted / routing experiment required), layered observation/interpretation/speculation map, disagreement taxonomy, and three candidate follow-up motions. Confidence 0.84, record closed.

---

## Source-of-truth precedence recommendation (decision artifact)

**Recommended option: (c) — fused navigation with stated source-of-truth
precedence and mandatory re-anchoring — as the policy framework; exact-first
(rg/grep, symbols, tests, source reads, git diff/log) remains the default
first-pass for known-identifier tasks; the routing rule for unknown-identifier
tasks is EXPERIMENT REQUIRED.**

Option (a) as stated is *subsumed* by (c): the precedence rule and the
known-identifier default are identical in both. The open question is the
routing rule for the unknown-identifier subset, which the motion's "RAG as
augmentation rather than the initial authority" language does not cleanly
accommodate (the opposition's specification-clarity objection).

**Repository-evidence contract (both halves, draftable now):**

- **Half 1 — Source-of-truth precedence (ACCEPTED BY CONSTRUCTION):** the live
  worktree (git status, uncommitted diffs, generated files, actual filesystem
  state) is the sole authority. No index-derived span may ground a claim without
  re-anchoring to the live revision. Definitional property of the mechanism, not
  an empirical claim. All seats agree; no experiment needed.
- **Half 2 — Revision-bound retrieval rule (ACCEPTED AS NECESSARY; DEPTH PENDING BATTERY):**
  every evidence span carries its Git revision + overlay identity (committed
  HEAD, uncommitted diff, generated-file marker). An index is a *candidate
  generator*, not an authority: any span it returns must be re-anchored to the
  live revision before grounding a claim. Re-anchoring depth (shallow:
  file+line exist; deep: content matches indexed span within edit-distance ≤2)
  is a pre-registered design choice the battery resolves; if shallow has
  non-zero stale rate → specify deep; if deep still non-zero → state irreducible
  failure mode and revert to (a) for the affected subset.

**Calibration anchor:** the platform's observed stale-evidence error rate,
measured from navigation logs (codebase-audit + mcl-lab bake-off sessions)
*before* the battery — stale steps / total steps. Conservative default ≤2% if
records are insufficient (N < 30 with identifiable stale events).

**ADR status:** precedence rule **PROVISIONALLY ACCEPTED** (accepted by
construction); routing rule **EXPERIMENT REQUIRED** (battery v3 is the smallest
useful experiment). Overall: EXPERIMENT REQUIRED for the routing half; the
contract is draftable now for both halves.

---

## G5 — Citation verification (independent live check, ADR-0080)

| Source | Room's characterization | Verified |
|---|---|---|
| SWE-agent (Yang et al. 2024, arXiv:2405.15793) | interface-bundle evidence (editor + LSP nav + test runner), not the exact-vs-RAG ordering | **REAL** (NeurIPS 2024, Princeton; ACI improves SWE-bench/HumanEvalFix). Scope limit correctly acknowledged by every seat citing it. |
| Agentless (Xia et al. 2024, arXiv:2407.01489) | localization via LLM-reasoned grep-style search, not semantic RAG | **REAL** (UIUC; localization/repair/validation pipeline, hierarchical LLM+IR localization). Scope limit correctly acknowledged. |
| LocAgent (ACL 2025, aclanthology.org/2025.acl-long.426) | graph-guided search, 92.7% file-level localization, +12% issue resolution | **REAL** (ACL 2025 Long, pp. 8697–8727; fine-tuned Qwen2.5-Coder-32B). Scope limit (graph-guided, not pure vector RAG) correctly stated. |
| colgrep (arXiv:2610.05099, "Small Agents with Semantic Search") | semantic search reduces need for agent to infer repo-specific identifiers; outperforms grep-only on file localization | **REAL** (Oct 2026; NextPlaid/PLAID late-interaction; 44.1% latency / 29.1% token reduction reported). Scope limit (file-localization only, no uncommitted-overlay test) correctly stated. |
| Cursor (Nov 2025, "Improving agent with semantic search") | single-vendor blog; agent "leans heavily on grep"; 12.5% accuracy gain | **vendor report** — cited single-vendor and scope-limited, NOT load-bearing for the verdict (the two load-bearing papers, SWE-agent/Agentless, are both verified). Not treated as a gate citation. |

**0 fabricated sources.** The two load-bearing external claims (SWE-agent =
interface-bundle evidence, not the exact-vs-RAG ordering; Agentless localizes
via reasoned grep, not RAG) have their scope limits acknowledged where cited as
proof, not merely cited. G5 clean.

---

## Dissent preserved (not equated with majority)

1. **Opposition (primary, maintained):** the motion's "should *first* inspect
   the actual revision" language is operationally incoherent for the
   unknown-identifier case — the affirmative's own round-2 concession (use RAG
   when no exact query exists) *is* (c)'s routing rule. Motion should be revised
   to (c) or the unknown-identifier case explicitly carved out. Specification-
   clarity objection, not a behavioral disagreement (behavioral difference ≈ 0
   under the charitable reading).
2. **Affirmative (maintained, narrowed):** for the known-identifier majority
   (est. 60–80%), (a) is the strictly cheaper, zero-maintenance default. After
   accepting the opposition's (c)-as-routing (not parallel-compute) correction,
   the cost differential exists only in the unknown-identifier subset.
3. **Experimental-reviewer (maintained):** no published work measures LLM
   re-anchoring failure rates; this is the single most important unknown. Battery
   Metric 3 under C2-deep is the decisive measurement; the "≥95%" flip threshold
   is arbitrary until tied to the calibration anchor.

---

## Candidate follow-up motions (from synthesis — CANDIDATES for operator curation, NOT a request to run)

- **F1 — Re-anchoring failure rate:** "the re-anchoring step in fused navigation
  has a measurable failure rate below 2% under C2-deep verification, AND this
  rate is the binding constraint on the routing rule for the unknown-identifier
  subset." Gate: calibration anchor X% measured from platform navigation logs
  before the battery (N≥30 stale events). Scope boundary: must NOT argue into
  "re-anchoring eliminates all stale risk" or "the precedence rule is empirical."
- **F2 — Unknown-identifier task fraction:** "in the stated workload, the
  unknown-identifier fraction is ≥40%, making the routing rule's cost
  differential material." Gate: per-step identifier-availability classification
  from platform logs, N≥30, scheme pre-registered. Scope boundary: F is a
  stratification input, not a verdict on (a) vs (c).
- **F3 — Repository-evidence contract as implementable convention:** "the
  contract (precedence + revision-bound retrieval) is implementable as a
  platform convention without the battery, AND reduces stale-evidence incidents
  ≥50% vs the pre-convention baseline." Gate: pre-convention baseline measured
  from platform history; ≥50% threshold pre-registered; window ≥30 steps; if
  baseline <5% the motion is not worth running (value is detectability, not
  rate reduction). Scope boundary: must NOT settle the routing rule or claim the
  battery is unnecessary.

(Recorded in `docs/research/13-candidate-followups.md`.)

---

## Bolt second opinion (:8092 CPU, independent)

**agrees_with_primary = FALSE** (6/6 load-bearing claims graded supported;
2 dissents).

- **Dissent 1:** the motion's "should *first* inspect" language is
  operationally incoherent for unknown-identifier tasks; the primary verdict
  accepts (c) via a charitable reading that incorporates the opposition's
  concession, potentially overstating the coherence of the original motion.
- **Dissent 2:** for the known-identifier majority, option (a) is strictly
  cheaper and zero-maintenance; the verdict treats (c) as the necessary
  framework, downplaying (a)'s operational cost benefit for the majority case.
- **Overall:** the adjudication correctly identifies (c) as the necessary
  framework per the evidence contract, but over-prioritizes formal structure
  over the operational dissent; insufficiently weights (a)'s cost differential
  for known-identifier tasks.

**Calibration note (adopted):** both dissents track the *already-preserved*
opposition/affirmative dissents (specification-clarity objection + cost-
preference for the known-identifier majority) — Bolt is an independent second
reader converging on the same two open points, not refuting any gate result.
The adjudication explicitly records both dissents and defers both to the
battery (Metric 5 cost measurement + routing-rule result), so the FALSE is a
weighting disagreement on recorded open questions, not a verdict error. **No
gate affected; verdict stands (PASS full).** Pattern matches A-5/I-3
draws (Bolt FALSE = wording/cost nuance → calibration note).

*usage: 855 completion / 3633 prompt tokens @ :8092.*

---

*Adjudicated by Charles. Transcript: `13-transcript.md` (24 posts). State: `13-state.json`.*

## LFM3-1.7B second opinion (:8097, 2026-12-14)

- **verdict: PARTIAL** (finish=stop; independent family — LFM3 QAD-Q4 CPU lane, free-text mode per ops/research/second_opinion_lfm3.py)

> VERDICT: PARTIAL

Claims:
- The seat‑telemetry table shows both paths agree 0/0 at the floor and that the fourth D3 house‑format path cleanly confirms B′‑platform seat binding; this is an internal data point with no external citation needed.  
- Gate G1 (≥3/4 briefs have self‑counterargument, recommendation, stated confidence) passes with scores of 0.78/0.72/0.72 and a synthesizer opening in round 3; the gate result is recorded as PASS.  
- Option (c) fused navigation with re‑anchoring is deemed necessary for all evidence spans, while exact‑first (symbols/tests/source reads) remains only the default first‑pass for known identifiers; the motion’s “should *first* inspect” language is called operationally incoherent for unknown‑identifier tasks.  
- The calibration anchor defaults to ≤2 % stale‑evidence error rate measured from navigation logs before the battery, and no published study measures LLM re‑anchoring failure rates.

Dissent:
- I dissent that the adjudication treats Option (a) as strictly cheaper and zero‑maintenance for known‑identifier tasks, downplaying its operational cost benefit; the evidence contract says revision‑bound retrieval is required even when identifiers are known.  
- I also challenge the “≥95 % success / ≥40 % TTFF reduction” flip threshold as arbitrary until tied to the calibration anchor (Metric 3); no published work measures LLM re‑anchoring failure rates, so this metric lacks empirical grounding.

Alternative:
- The strongest surviving alternative that was underweighted is Option (a) — exact‑first inspection via symbols/tests/source reads as the cheapest default for known identifiers; the debate gave it only a narrow concession and insufficient cost analysis.

Overall:
The adjudication correctly passes all five gates and verifies most citations, but it over‑emphasizes formal structure and ignores the operational cost advantage of exact‑first for the majority case while lacking empirical support for the re‑anchoring failure rate metric; thus the verdict is partially sound but needs weighting adjustment.
