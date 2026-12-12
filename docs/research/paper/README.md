# The Agora 41-Motion Field Study — paper package

Submission-ready draft of:

> **Evidence-Governed Multi-Agent Debate as a Tier-2 Decision Engine:
> A 41-Motion Field Study of the Agora Platform**

## Contents

- `main.md` — the paper (~7.5k words). Written in clean Markdown because no
  LaTeX toolchain (`pdflatex`/`latexmk`) is present on this host; the document
  is structured `.tex`-ready (stable section numbering, table-first evidence,
  footnote-style path citations) so a converter (`pandoc -f markdown -t latex`)
  or a hand port to a journal template is mechanical.

## Status

- Drafted 2026-11 (final §8 update 2026-12-11 with the a-1 pilot outcome:
  27.50 tok/s, 99% extraction, R5 no-rubric-flaw, PROMOTE); **committed** at
  `4ae0f00`. Full D-arm run staged and HELD (operator GPU hold).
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

- 7 roster motions lack a per-motion Bolt second opinion (record gap;
  §4.4 / §6.6).
- The a-1 four-arm ablation is **in flight** (pilot burning :8090); the paper
  reports the frozen design and pre-declared decision matrix (§8), not a
  result.

## Suggested next steps (not done here)

1. Convert to the target venue's LaTeX template once the toolchain is
   available.
2. Add the a-1 pilot readout (R1–R5) as a note when the pilot completes.
3. Optionally run the Bolt pass on the 7 ungraded motions and update §4.4.
