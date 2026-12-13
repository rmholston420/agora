# Origin-debates series — final handoff (COMPLETE)

*Written 2026-12-12 during the chain; finalized 2026-12-13 after all 5 deep-arm
debates closed and pushed. This is the durable record for the series close, the
F-2 process finding, and the held GPU work. Supersedes all in-chat notes.*

## Series state (5 deep-arm debates, 6 seats × 6 nudges) — ALL CLOSED

| # | motion | verdict (judge) | gold conv | Bolt | close |
|---|--------|-----------------|-----------|------|-------|
| 1 | uralic-origin | **SUPPORTED** | STRONG | AGREES (1 label note) | `f2582ed` |
| 2 | yeniseian-origin | **NEITHER confirmed NOR refuted** (neg claim SUPPORTED) | STRONG | AGREES (1 epistemic-calibration dissent) | `64ddd48` |
| 3 | ket-origin | **PARTIALLY SUPPORTED** (core holds; layered-B not favored) | PARTIAL (2/3) | AGREES (1 scale-calibration dissent) | `26cf107` |
| 4 | altaian-origin | **PARTIALLY SUPPORTED** (re-grounded) | PARTIAL | **FALSE** (4/4 supported; rationale dissent) | `45fe873`/`aca0e84` |
| 5 | ashina-origin | **SUPPORTED** (meta-scientific scope: individual-vs-clan asymmetry; genome a veto not a vote) | **STRONG** (first clean two-level convergence) | AGREES (4/5, 1 unverifiable; label note) | `ad6c883` |

**Totals (5 closed):** wall 41,229s (11.4h), 344 posts, 730 calls,
24,500,306 total tokens. Telemetry floor held on every draw: in_seat 1.0,
crosstalk 0, drift 0. G5: 0 fabricated DOIs across all five (Altaian and
Ashina were the cleanest passes — every cited DOI verified, correctly
characterized; Ket carried 2 venue/DOI misattributions, both
mismatch-nuance class, none fabricated).

## Findings (durable)

1. **Convergence pattern confirmed + broken once.** Live judges ran more
   agnostic than the gold-standard Perplexity verdicts on 4 of 5 (label
   only, never substance). Ashina is the deliberate **break**: its motion was
   meta-scientific (a claim about the genome's evidential *limits*, not the
   origin itself), so the judge's "no winner among A/B/C" does not contradict
   the motion — first clean two-level (verdict + structure) gold convergence
   of the series. Lesson: a precisely-scoped meta-claim is the highest-yield
   motion shape for a clean convergence.
2. **F-2 process finding (driver, 1/5, benign).** Yeniseian only: the judge
   posted a full adjudication, then ~5 min later "I yield. The session is
   complete.", so the FINAL (6th) nudge found a socially-closed judge that did
   not re-engage. Ket and Ashina held for the FINAL nudge (F-2 absent).
   **Fixed post-series in `e5d2f89`** (prompt-level, single-variable,
   `debate_arms.DEEP_NUDGES[5]`: FINAL synthesis now MANDATORY AND DISTINCT
   FROM ANY EARLIER ADJUDICATION; an earlier yield has satisfied nothing).
   Takes effect on the next deep-arm run; the 5 completed debates are
   unaffected.
3. **Bolt calibration (55 motions after Ashina):** 88.6% claim grades
   supported; 45.5% overall FALSE (noisy dissenter — use for fact-auditing,
   not verdict agreement). Four dissent classes now documented
   (label-semantics, epistemic-calibration, scale-calibration, rationale).
   The Altaian rationale dissent was the first substantive one: it correctly
   attacked the verdict's *evidential basis* (rubric gap ≠ evidence) while
   fully agreeing on the record (4/4). Resolution: re-ground the grade on the
   judge's six citation-verified observations + single-founder-unconfirmed;
   rubric gap demoted to corroborating-only. Grade unchanged.
4. **Bolt dissent rule (held):** a gate-trip FALSE is actionable only with
   (a) code-level attribution, (b) committed fix, (c) named re-test. All four
   origin-arm dissents closed under this rule (Altaian with re-grounding;
   the other three as no-code-change reading-notes).

## HELD GPU work (do NOT fire without explicit user OK — all exceed the 8h threshold)
- **a-1 D-arm** (~30 h). Pre-flight dry-run passed.
- **a-1 A/B/C arms** (~2.7–3 d). k-map frozen; needs D first.

## CLOSED after this handoff (2026-12-13)
- **Motion 18 30-trial round — COMPLETE (30/30).** Verdict **(c) structured-primary**;
  pooled orphan ratio 0.2813; graceful-stop orphans +3.2pp vs hard-kill.
  Results `052ea9b`, closeout + ADR-0084 `32818d7`.
- **ADR-0084 (client disconnect cancels the run) — IMPLEMENTED** in
  `launch_debate.sh` (stop-on-disconnect watchdog; `b16f57e`+`8882f77`).
  The M18 harness opts into `AGORA_DEBATE_DETACHED=1` to preserve the frozen
  orphan measurement.

## USER standing rules (in force)
- NO 8h+ GPU burns (use :8090 freely otherwise; 12-pt pre-flight before ≥1h burns).
- Qwen3.8-27B abliterated variants: downloaded, NOT tested — test only on OK.
- Inkling-2-Mini as :8090 primary: downloaded, 132K staged — no launch/test until OK.
- All repos in ~/dev. `~/llama.cpp` stays put (live build tree).

## Per-close protocol (already in the skill, restated for durability)
1. `bash ops/research/close_debate.sh <motion> <run-id> <room-id>` → telemetry + G5 scan.
2. Read the judge's final synthesis (DB chronology if ordering unclear — watch for
   the F-2 pattern where the judge yields BEFORE the FINAL nudge delivers).
3. Score against the pre-committed `adjudication-criteria.md` (S70h).
4. Gold-standard convergence grade vs `goldstandard-verdicts-staged.md`.
5. Bolt on :8092 (parallel-safe), classify the dissent, append the Bolt block.
6. G5: verify every cited DOI via Crossref (three classes — real / mismatch-nuance /
   fabricated; only fabricated fails). Count self-corrections.
7. Rebuild `bolt-calibration-log.md` (abs paths from backend/).
8. Commit + push + update `series-status.md` row (record the close hash in a follow-up).

## Series artifacts
- `docs/research/origin-debates/series-status.md` — full table + totals (committed `ad6c883`).
- `docs/research/paper/main.md` Appendix C — deep arm as post-series flagship,
  5/5 finalized (committed `4029634`).
- Per-motion: `ops/research/adjudications/debate-<motion>/` (adjudication,
  transcript, metrics) + `docs/research/second-opinion/<motion>-bolt.json`.
- `docs/research/bolt-calibration-log.md` — 55 motions (rebuildable via
  `ops/research/bolt_calibration_log.py`).
- Skill: `~/.hermes/skills/agora-development/references/debate-series-ops.md`
  (close protocol, G5 DOI classes, F-2 pattern, 4 Bolt dissent classes).
