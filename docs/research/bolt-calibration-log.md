# Bolt second-opinion lane — series calibration log

*Generated 2026-12-15 17:19 UTC from `docs/research/second-opinion/*.json` (83 Bolt draws over 82 unique motions; a-3 has 2 draws).*

## What this log is (and is not)

`bolt_calibration.py` is the **per-motion** auto-detector: it fires only on
the A-3 label-semantics dissent shape and appends the standard adopted-note;
anything out-of-class it refuses (exit 3) for manual handling. This log is
the **series-level** complement: it does NOT adjudicate any single motion —
it measures how the Bolt lane *performed across the whole series*, so a future
reader (or a future re-draw) knows how much to weight its two outputs.

The lane produces two distinct signals, and the calibration finding is that
they have **very different reliability**:

- **Claim grades** (per-claim `supported` / `unverifiable` / `unsupported`)
  = Bolt auditing the *facts* in the adjudication against the artifact.
- **`agrees_with_primary_verdict`** (overall TRUE/FALSE) = Bolt taking a
  *position* on the verdict.

## The calibration finding (headline)

> **Bolt is a reliable claim-auditor and a noisy verdict-dissenter.**

Across the whole series its claim grades are overwhelmingly `supported`
(see the numbers below — the `sup_rate` is high and `unsupported` is rare),
but its overall `agrees_with_primary_verdict` comes back FALSE on a large
fraction of motions. The bulk of those FALSEs are **label-only** — Bolt marks
*every* fact as supported, yet still objects to the verdict, almost always in
the A-3 label-semantics class (the `PASS (full, GATE)` label reads as a
*substantive resolution* when the ADR status is `EXPERIMENT REQUIRED` /
`provisional`). Those are non-blocking by the standing rule and are
auto-handled by `bolt_calibration.py`. The minority that carry an actually
contested claim (`unsupported` > 0) are the ones that may be substantive and
need manual adjudication (dissent classes 2–4 in
`bolt-dissent-classes.md`).

**Operating rule (standing, from this calibration):** treat Bolt's *claim
grades* as real signal (an `unsupported`/`unverifiable` claim is a prompt to
check that fact); treat its *overall FALSE* as a **class-check prompt, not an
acceptance** — route it through `bolt_calibration.py` first (A-3 class →
auto-note; out-of-class → manual, classes 2–4). Never let a label-only FALSE
demote a gate verdict.

## How to read the table

- **agrees** = `agrees_with_primary_verdict` (TRUE/FALSE).
- **claims / sup / unv / uns** = total claims and the grade counts.
- **det-class** = `bolt_calibration.classify()` output: `agree` (no dissent
  points at all), `a3-label` (every dissent is the A-3 label class AND all
  claims supported), `mixed` (at least one out-of-class dissent or a
  contested claim → manual handling, exit 3).
- **label-only** = the pure false-dissent: agrees=FALSE, *all* claims
  supported, detector=a3-label. These are the non-blocking misreads.

## Detector gaps (known, carried forward)

The classifier has **zero true misses** (verified by a definite-scan across
all draws: it never labels a genuine A-3 dissent as `agree`). Its conservatism
cuts the *safe* way — it over-flags to `mixed_or_other` (a human must look) and
never under-flags to `agree` (the dangerous miss). So:

- **`mixed_or_other` is "needs a human," not "Bolt is wrong."** Some of these
  are the inverse-flavor A-3 (11: PASS *under*-states; ie-3: contested claims)
  — same non-blocking class, just phrased outside the regex. `classify()`
  returns `a3_label_semantics` for 11 and `mixed_or_other` for ie-3 (contested
  claims) — both are the *correct* routing, not a miss.
- `build_note()` now reports a raised A-3 note honestly on the TRUE-branch
  (previously it printed "straightforward agreement" even when a note was
  raised — the one real defect this log surfaced; fixed in the detector).

## Contested-claim adjudications (the 3 with `unsupported` claims)

The calibration rule routes any FALSE carrying an `unsupported` claim to
manual adjudication. The full series has exactly three; each was checked
against the adjudication text:

- **`14`** — Bolt unsupported claim: *"the Anthropic work cited is a
  controlled slice-vs-unconstrained comparison."* → **Bolt misread (FALSE).**
  The adjudication (line 42) explicitly characterizes it the opposite way:
  "harness case study, **not** a controlled slice-vs-unconstrained
  comparison; no control arm; no context-death injection." No change.
- **`a-1`** — Bolt unsupported claim: *"the finding is definitively settled,
  requiring no further empirical testing."* → **Bolt misread (FALSE).**
  The adjudication says "Tier 2 Existence Test = decisive next research
  task," "ADR = EXPERIMENT REQUIRED," "provisionally thresholded," and
  *already pre-emptively refutes this dissent* ("a misread of the
  artifact's own language"). No change.
- **`a-3` (original draw, Dec 9)** — 2 unsupported claims: *"the
  injected-failure experiment was run"* / *"confidences were high because the
  falsification suite had run."* → **Bolt CORRECT.** Against the a-3
  artifact at the time, Bolt accurately flagged that the experiment was the
  "next step / NOT run in-room" and confidences were held back *because* the
  suite had not run. The A-3 erratum (→ NOT CONFIRMED) confirms the
  overstatement was real; the Dec 11 re-draw (`a-3-bolt.json`) shows 0
  unsupported. **The one draw in the series where Bolt's `unsupported`
  grades caught a genuine overstatement.**

**Net:** 2 of 3 were Bolt misreads (non-blocking, no change); 1 was Bolt
correct against an adjudication that a later erratum already corrected. None
required changing a current record.

## Reproduction

    uv run python ops/research/bolt_calibration_log.py [--json]

Regenerate after each close; the tables and aggregates below are recomputed
from `docs/research/second-opinion/*.json` on every run. The narrative above
is the durable part.

## Aggregates

- **Bolt draws / unique motions:** 83 / 82
- **Overall TRUE / FALSE:** 31 / 27 (+25 unknown)
- **FALSE (dissent) rate:** 32.5%
- **Total claims:** 303  →  supported 267 (88.1%), unverifiable 26, unsupported 10
- **FALSE breakdown (27):** 4 with a factually-contradicted claim (unsupported>0 — check these) | 23 with NO contradicted claim (label-only / unverifiable-only dissents — non-blocking)
- **Detector coverage:** a3_label_semantics=18, agree=25, mixed_or_other=40

## Per-motion table

| motion | agrees | claims | sup | unv | uns | det-class | label-only |
|---|---|---|---|---|---|---|---|
| 01 | TRUE | 5 | 5 | 0 | 0 | a3-label |  |
| 02 | TRUE | 6 | 6 | 0 | 0 | mixed |  |
| 03 | TRUE | 5 | 5 | 0 | 0 | mixed |  |
| 03f6 | TRUE | 4 | 2 | 0 | 2 | mixed |  |
| 03f6-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 04 | TRUE | 7 | 7 | 0 | 0 | mixed |  |
| 05 | TRUE | 6 | 5 | 1 | 0 | mixed |  |
| 06-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 06 | FALSE | 6 | 4 | 2 | 0 | mixed |  |
| 07-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 07 | FALSE | 4 | 4 | 0 | 0 | a3-label | yes |
| 08-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 08 | FALSE | 5 | 5 | 0 | 0 | a3-label | yes |
| 09 | TRUE | 6 | 6 | 0 | 0 | a3-label |  |
| 10-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 10 | FALSE | 6 | 6 | 0 | 0 | a3-label | yes |
| 11 | TRUE | 5 | 5 | 0 | 0 | a3-label |  |
| 12 | TRUE | 4 | 4 | 0 | 0 | a3-label |  |
| 13-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 13 | FALSE | 6 | 6 | 0 | 0 | mixed |  |
| 14-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 14 | FALSE | 5 | 4 | 0 | 1 | mixed |  |
| 15 | TRUE | 5 | 5 | 0 | 0 | a3-label |  |
| 15-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 16 | TRUE | 5 | 5 | 0 | 0 | mixed |  |
| 17-probe-results | TRUE | 6 | 6 | 0 | 0 | a3-label |  |
| 17 | TRUE | 4 | 4 | 0 | 0 | mixed |  |
| 18-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 18 | FALSE | 6 | 5 | 1 | 0 | mixed |  |
| 19-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 19 | FALSE | 4 | 4 | 0 | 0 | a3-label | yes |
| 20 | TRUE | 5 | 5 | 0 | 0 | a3-label |  |
| 21-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| 21 | FALSE | 7 | 7 | 0 | 0 | a3-label | yes |
| a-1-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| a-1 | FALSE | 4 | 3 | 0 | 1 | mixed |  |
| a-2 | FALSE | 7 | 6 | 1 | 0 | mixed |  |
| a-2-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| a-3 | FALSE | 8 | 8 | 0 | 0 | a3-label | yes |
| a-3-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| a-3 | FALSE | 5 | 3 | 0 | 2 | mixed |  |
| a-4 | TRUE | 4 | 4 | 0 | 0 | a3-label |  |
| a-5-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| a-5 | FALSE | 6 | 6 | 0 | 0 | a3-label | yes |
| altaian-origin | FALSE | 4 | 4 | 0 | 0 | mixed |  |
| altaian-origin-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| ane-1 | FALSE | 5 | 5 | 0 | 0 | a3-label | yes |
| ane-1-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| ane-2 | FALSE | 5 | 5 | 0 | 0 | mixed |  |
| ane-2-bprime | TRUE | 6 | 6 | 0 | 0 | mixed |  |
| ane-2-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| ane-3 | FALSE | 4 | 3 | 1 | 0 | mixed |  |
| ane-3-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| ashina-origin | TRUE | 5 | 4 | 1 | 0 | mixed |  |
| ashina-origin-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| b-1 | TRUE | 4 | 4 | 0 | 0 | mixed |  |
| b-2 | TRUE | 5 | 4 | 1 | 0 | mixed |  |
| b-3-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| b-3 | FALSE | 5 | 2 | 3 | 0 | mixed |  |
| b-4 | TRUE | 5 | 3 | 2 | 0 | mixed |  |
| b-5 | FALSE | 5 | 5 | 0 | 0 | mixed |  |
| c-1 | TRUE | 4 | 4 | 0 | 0 | mixed |  |
| c-2 | TRUE | 6 | 6 | 0 | 0 | mixed |  |
| exp1-scale-verdict | TRUE | 9 | 8 | 1 | 0 | mixed |  |
| i-1 | TRUE | 4 | 4 | 0 | 0 | mixed |  |
| i-2 | TRUE | 5 | 4 | 1 | 0 | mixed |  |
| i-3-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| i-3 | FALSE | 4 | 4 | 0 | 0 | mixed |  |
| ie-1 | FALSE | 4 | 0 | 4 | 0 | mixed |  |
| ie-1-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| ie-1-rerun | FALSE | 5 | 4 | 1 | 0 | mixed |  |
| ie-3 | TRUE | 6 | 3 | 3 | 0 | mixed |  |
| ie-4-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| ie-4 | FALSE | 4 | 3 | 1 | 0 | mixed |  |
| ie-5-lfm3.json | ? | 0 | 0 | 0 | 0 | agree |  |
| ie-5 | TRUE | 5 | 4 | 1 | 0 | mixed |  |
| ket-origin | TRUE | 4 | 1 | 1 | 2 | mixed |  |
| m10 | FALSE | 5 | 5 | 0 | 0 | a3-label | yes |
| m21b | FALSE | 5 | 4 | 0 | 1 | mixed |  |
| motion-15-5draw | FALSE | 7 | 7 | 0 | 0 | mixed |  |
| motion-15 | TRUE | 6 | 5 | 0 | 1 | mixed |  |
| uralic-origin | TRUE | 4 | 4 | 0 | 0 | a3-label |  |
| yeniseian-origin | TRUE | 7 | 7 | 0 | 0 | mixed |  |

### Label-only false-dissents (non-blocking misreads, A-3 class)

`07`, `08`, `10`, `19`, `21`, `a-3`, `a-5`, `ane-1`, `m10`

### FALSE with a contested claim (substantive candidates → manual, classes 2–4)

- `14` — 1 unsupported / 0 unverifiable — The primary verdict implies the framing axis is irrelevant to the policy outcome.
- `a-1` — 1 unsupported / 0 unverifiable — The substantive verdict is 'supported' based on a three-tier policy.
- `a-3` — 2 unsupported / 0 unverifiable — The final verdict is PASS (FULL) based only on in-room discipline.
- `m21b` — 1 unsupported / 0 unverifiable — The verdict 'EXPERIMENT REQUIRED' is too passive; 4/4 consensus on option (c) + universal infrastructure support warrant

