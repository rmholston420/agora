# Origin-debates series — post-series handoff (WIP)

*Written 2026-12-12 during the chain, before Altaian/Ashina close. This is the
durable record for the series close + the held GPU work. Read this at the series
close; it supersedes any in-chat notes.*

## Series state (5 deep-arm debates, 6 seats × 6 nudges)

| # | motion | verdict (judge) | gold conv | Bolt | close |
|---|--------|-----------------|-----------|------|-------|
| 1 | uralic-origin | **SUPPORTED** | STRONG | AGREES (1 reading-note) | `f2582ed` |
| 2 | yeniseian-origin | **NEITHER confirmed NOR refuted** (neg claim SUPPORTED) | STRONG | AGREES (1 calibration dissent) | `64ddd48` |
| 3 | ket-origin | **PARTIALLY SUPPORTED** (core holds; layered-B not favored) | PARTIAL (2/3) | AGREES (1 scale-calibration) | `26cf107` |
| 4 | altaian-origin | *in progress* (run `01a26c78-ca29`) | — | — | — |
| 5 | ashina-origin | *queued* (fires after Altaian VERIFY OK) | — | — | — |

## Expected convergence pattern (verified across 1–3)
Live judges run **more agnostic** than the gold-standard Perplexity verdicts.
When a clean 6/6 debate yields a PARTIAL convergence grade, first check whether
the unmet criterion is the gold standard's *favored-structure* demand (the live
judge refused to name a winner / favored model) — that is NOT a quality failure.
Only a divergence on a SUBSTANTIVE claim (wrong overclaim accepted, fabricated
citation, seat crosstalk) is a real problem.

## Bolt lane calibration (53 draws)
- Claim grades = reliable fact-auditor signal (~88.6% supported).
- `agrees_with_primary_verdict` overall = noisy dissenter (~45% FALSE).
- The three dissent classes seen so far (label-semantics, calibration,
  scale-calibration) are all reading-notes on the VERDICT LABEL, not A-3 artifacts,
  and none required a verdict change. The Bolt calibration rule (code-level
  attribution + committed fix + named re-test) correctly gates all three to "close
  without code change."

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

## HELD GPU work (do NOT fire without explicit user OK — all exceed the 8h threshold)
- **Motion 18 30-trial round** (~8.7 h). Fire-ready.
- **a-1 D-arm** (~30 h). Pre-flight dry-run passed.
- **a-1 A/B/C arms** (~2.7–3 d). k-map frozen; needs D first.

## USER standing rules (in force throughout)
- NO 8h+ GPU burns (use :8090 freely otherwise).
- Qwen3.8-27B abliterated variants: downloaded, NOT tested — test only on OK.
- Inkling-2-Mini as :8090 primary: downloaded, 132K staged — no launch/test until OK.
- All repos in ~/dev. `~/llama.cpp` stays put (live build tree).

## Post-series deliverables (do these after Ashina closes)
1. Close Altaian + Ashina (protocol above).
2. Full series summary: 5 verdicts, convergence grades, Bolt tally, the
   "live judges more agnostic than gold" finding, F-2 process finding.
3. **F-2 fix** (driver closure heuristic): treat judge-yield as closure-blocking
   until the FINAL nudge is delivered + a judge response observed. This is the one
   genuine code fix deferred from the series — do it post-series (no mid-run edits).
4. Re-run `bolt_calibration_log.py` final + commit.
5. Paper integration: the 5 origin-debate results belong in
   `docs/research/paper/main.md` (field-results section) when the user wants the
   paper updated.
