# The Agora 41-Motion Field Study — paper package

Submission-ready draft of:

> **Evidence-Governed Multi-Agent Debate as a Tier-2 Decision Engine:
> A 41-Motion Field Study of the Agora Platform**

## Contents

- `main.md` — the paper (~8.1k words). Written in clean Markdown because no
  LaTeX toolchain (`pdflatex`/`latexmk`) is present on this host; the document
  is structured `.tex`-ready (stable section numbering, table-first evidence,
  footnote-style path citations) so a converter (`pandoc -f markdown -t latex`)
  or a hand port to a journal template is mechanical.
- `main.html` — self-contained, render-ready copy (dark-mode + print CSS,
  tables rendered). Rebuild with `python3 -c` + `python-markdown`
  (extensions `extra,tables,toc,sane_lists,fenced_code`) over `main.md`; no
  external assets.

## Status

- Drafted 2026-11; §8 updated 2026-12-11 with the a-1 pilot outcome
  (27.50 tok/s, 99% extraction, R5 no-rubric-flaw, PROMOTE); **committed** at
  `4ae0f00`. **Re-counted against repository state 2026-12-12:** the Bolt
  series calibration (50 draws / 26 T / 24 F, claim-auditor finding), the
  A-3 erratum (NOT CONFIRMED at the frozen strict-< P1; P1′ pre-registered),
  the record-gap re-count (7 → 1 motion, ie-2), and the a-1 A/B/C k-map
  freeze (k 5→57) are all reflected; a-1 is reported as staged-and-held (not
  in-flight). Full D-arm run staged and HELD (operator hold on 8+ h :8090
  burns).
- **Submittability pass 2026-12-24:** §4.4 calibration summary re-counted
  against the 59-draw log (28 FALSE, **4** contested — m21b adjudicated
  accepted-in-part, correcting the stale "3" in both the paper and the
  calibration-log narrative); `main.html` rebuilt rendered via
  `build_paper.py` (previous copy was raw markdown, Dec 12 status).
- **Submittability pass 2026-12-25:** motion-08 row corrected against
  the run files — mechanical 2/25 is *retrieval-level* (answer-level
  1/25, matching the ff/mt arms), and replication draws 1–2 died on a
  300s subprocess timeout (no replication result; draw 0 only).
  `main.html` rebuilt via `build_paper.py` (1-line diff).
- No file outside `docs/research/paper/` was touched by the draft.

## Provenance discipline

- Every quantitative claim carries a path citation to the file it was read
  from (`docs/research/debate-series-index.md`,
  `docs/research/cross-series-synthesis.md`,
  `docs/research/second-opinion/*.json`, `docs/adr/0078–0083`,
  `docs/research/tier2-existence-*`, `ops/research/close_debate.sh`, etc.).
- Aggregates that differ between the repo's own documents (Bolt T/F:
  "~25/11" prose vs 18/18 rollup vs 18/20 file-level; triage "16" vs 15-row
  Class B table) are all reported with provenance rather than silently
  reconciled.
- Numbers requiring DB queries (per-motion token totals) are marked
  "see index / DB", never invented.
- Related work cites only works known to exist (Du et al. 2023,
  Liang et al. 2023, Wang et al. 2023, Smit et al. 2024); none are
  [VERIFY]-flagged.

## Known gaps flagged in the paper itself

- **1** roster motion lacks a per-motion Bolt second opinion (ie-2; it has the
  EXP-1 pooled record) — record gap, §4.4. (The 2026-12-11 draft's 7-motion
  gap is closed for all but ie-2 by the post-series draws.)
- The a-1 four-arm ablation is **staged and held** (pilot PROMOTE; the full
  D-arm is a ~1.3 d / 8+ h burn under the standing operator hold); the paper
  reports the frozen design, the pilot readout (R1–R5), the frozen A/B/C
  k-map, and the pre-declared decision matrix (§8), not a full-run result.

## Suggested next steps (not done here)

1. Convert to the target venue's LaTeX template once the toolchain is
   available (`main.html` is the interim render-ready artifact).
2. Update §8 with the a-1 D-arm full-run result when the operator releases
   the hold (the paper currently reports design + pilot).
3. Optionally run the Bolt pass on ie-2 and close the last record gap.
