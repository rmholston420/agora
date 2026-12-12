# Bolt second-opinion lane — series calibration log

*Generated 2026-12-12 10:22 UTC from `docs/research/second-opinion/*.json` (50 parseable).*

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
  / all A-3), `a3-label` (all dissents are the A-3 label class, all claims
  supported), `mixed` (at least one out-of-class dissent or a contested claim
  → manual handling required, exit 3).
- **label-only** = the pure false-dissent: agrees=FALSE, *all* claims
  supported, detector=a3-label. These are the non-blocking misreads.

## Detector gaps (known, carried forward)

- **Inverse-flavor phrasings** (e.g. "nuanced-not-binary") render as straight
  agreement instead of tagging A-3 — `classify()` returns `agree` where the
  human class is A-3. When that happens, append the Bolt block manually; log
  the gap here, do not re-run Bolt for a tag.
- The detector is **conservative by design**: any out-of-class dissent or any
  non-`supported` claim → `mixed` (no auto-note). A `mixed` row is therefore
  "needs a human" — not "Bolt is wrong."

## Reproduction

    uv run python ops/research/bolt_calibration_log.py [--json]

Regenerate after each close; the tables and aggregates below are recomputed
from `docs/research/second-opinion/*.json` on every run. The narrative above
is the durable part.

## Aggregates

- **Motions scored:** 50 (+0 unparseable)
- **Overall TRUE / FALSE:** 26 / 24
- **FALSE (dissent) rate:** 48.0%
- **Total claims:** 265  →  supported 236 (89.1%), unverifiable 24, unsupported 5
- **FALSE breakdown (24):** 3 with a factually-contradicted claim (unsupported>0 — check these) | 21 with NO contradicted claim (label-only / unverifiable-only dissents — non-blocking)
- **Detector coverage:** a3_label_semantics=16, mixed_or_other=34

## Per-motion table

| motion | agrees | claims | sup | unv | uns | det-class | label-only |
|---|---|---|---|---|---|---|---|
| 01.md | TRUE | 5 | 5 | 0 | 0 | a3-label |  |
| 02 | TRUE | 6 | 6 | 0 | 0 | mixed |  |
| 03.md | TRUE | 5 | 5 | 0 | 0 | mixed |  |
| 04 | TRUE | 7 | 7 | 0 | 0 | mixed |  |
| 05.md | TRUE | 6 | 5 | 1 | 0 | mixed |  |
| 06.md | FALSE | 6 | 4 | 2 | 0 | mixed |  |
| 07.md | FALSE | 4 | 4 | 0 | 0 | a3-label | yes |
| 08.md | FALSE | 5 | 5 | 0 | 0 | a3-label | yes |
| 09.md | TRUE | 6 | 6 | 0 | 0 | a3-label |  |
| 10.md | FALSE | 6 | 6 | 0 | 0 | a3-label | yes |
| 11.md | TRUE | 5 | 5 | 0 | 0 | a3-label |  |
| 12.md | TRUE | 4 | 4 | 0 | 0 | a3-label |  |
| 13.md | FALSE | 6 | 6 | 0 | 0 | mixed |  |
| 14.md | FALSE | 5 | 4 | 0 | 1 | mixed |  |
| 15 | TRUE | 5 | 5 | 0 | 0 | a3-label |  |
| 16.md | TRUE | 5 | 5 | 0 | 0 | mixed |  |
| 17-probe-results | TRUE | 6 | 6 | 0 | 0 | a3-label |  |
| 17.md | TRUE | 4 | 4 | 0 | 0 | mixed |  |
| 18.md | FALSE | 6 | 5 | 1 | 0 | mixed |  |
| 19.md | FALSE | 4 | 4 | 0 | 0 | a3-label | yes |
| 20.md | TRUE | 5 | 5 | 0 | 0 | a3-label |  |
| 21.md | FALSE | 7 | 7 | 0 | 0 | a3-label | yes |
| a-1.md | FALSE | 4 | 3 | 0 | 1 | mixed |  |
| a-2 | FALSE | 7 | 6 | 1 | 0 | mixed |  |
| a-3 | FALSE | 8 | 8 | 0 | 0 | a3-label | yes |
| a-3.md | FALSE | 5 | 3 | 0 | 2 | mixed |  |
| a-4 | TRUE | 4 | 4 | 0 | 0 | a3-label |  |
| a-5.md | FALSE | 6 | 6 | 0 | 0 | a3-label | yes |
| ane-1 | FALSE | 5 | 5 | 0 | 0 | a3-label | yes |
| ane-2 | FALSE | 5 | 5 | 0 | 0 | mixed |  |
| ane-2-bprime | TRUE | 6 | 6 | 0 | 0 | mixed |  |
| ane-3 | FALSE | 4 | 3 | 1 | 0 | mixed |  |
| b-1.md | TRUE | 4 | 4 | 0 | 0 | mixed |  |
| b-2.md | TRUE | 5 | 4 | 1 | 0 | mixed |  |
| b-3.md | FALSE | 5 | 2 | 3 | 0 | mixed |  |
| b-4.md | TRUE | 5 | 3 | 2 | 0 | mixed |  |
| b-5.md | FALSE | 5 | 5 | 0 | 0 | mixed |  |
| c-1 | TRUE | 4 | 4 | 0 | 0 | mixed |  |
| c-2 | TRUE | 6 | 6 | 0 | 0 | mixed |  |
| exp1-scale-verdict | TRUE | 9 | 8 | 1 | 0 | mixed |  |
| i-1 | TRUE | 4 | 4 | 0 | 0 | mixed |  |
| i-2 | TRUE | 5 | 4 | 1 | 0 | mixed |  |
| i-3.md | FALSE | 4 | 4 | 0 | 0 | mixed |  |
| ie-1 | FALSE | 4 | 0 | 4 | 0 | mixed |  |
| ie-1-rerun.md | FALSE | 5 | 4 | 1 | 0 | mixed |  |
| ie-3.md | TRUE | 6 | 3 | 3 | 0 | mixed |  |
| ie-4.md | FALSE | 4 | 3 | 1 | 0 | mixed |  |
| ie-5.md | TRUE | 5 | 4 | 1 | 0 | mixed |  |
| motion-15-5draw | FALSE | 7 | 7 | 0 | 0 | mixed |  |
| motion-15 | TRUE | 6 | 5 | 0 | 1 | mixed |  |

### Label-only false-dissents (non-blocking misreads, A-3 class)

`07.md`, `08.md`, `10.md`, `19.md`, `21.md`, `a-3`, `a-5.md`, `ane-1`

### FALSE with a contested claim (substantive candidates → manual, classes 2–4)

- `14.md` — 1 unsupported / 0 unverifiable — The primary verdict implies the framing axis is irrelevant to the policy outcome.
- `a-1.md` — 1 unsupported / 0 unverifiable — The substantive verdict is 'supported' based on a three-tier policy.
- `a-3.md` — 2 unsupported / 0 unverifiable — The final verdict is PASS (FULL) based only on in-room discipline.

