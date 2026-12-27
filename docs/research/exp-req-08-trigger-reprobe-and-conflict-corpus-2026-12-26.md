# EXP REQ 08 — debate-trigger re-probe + polarity-conflict corpus spec (2026-12-26)

Design only, unfired. Closes the two fire gates named in
`docs/research/exp-req-08-staleness-aware-stopping-design-2026-12-26.md`
before any Leg 2 / staleness-stopping burn. Builds on
`ops/research/exp_req_08/replication_arms.py::selective_debate` and
`sv_probe.py`; no driver code changes in this item.

## 1. What the trigger actually is (measured)

`selective_debate` runs a 3-member independent panel, then debates
(one challenge pass + evidence-linked revisions) **iff the members'
cited-passage sets disagree** (`len({tuple(s["cited"])}) > 1`);
unanimity stops at round 0 with zero debate tokens. In
`runs/replication-2026-12-25.json`: 24 selective_debate records,
`debate_rounds` 0 × 21, 1 × 3 — the 12.5% figure. The gate
(`gate_pass`, the S/V probe in `sv_probe.py`) passed 24/24, so the
12.5% is a *disagreement-rate* problem, not a gate problem: the
trigger measures panel variance, not whether a debate would help.

## 2. Trigger re-probe design

Purpose: decide whether disagreement is a signal (distinct,
gold-plausible citation sets) or noise (arbitrary subset choice on
unambiguous evidence), and whether a better trigger exists.

- **Corpus**: the frozen Leg 2 corpus (171 papers) and its frozen
  query set — no new queries, so the re-probe is comparable to the
  replication.
- **Draws**: 8 panel draws per query (vs 3 in the replication),
  members=3, same `_member_prompt`. Sequential on :8090, salted
  prompts per draw (prefix-cache poisoning rule).
- **Record per draw**: per-member cited sets + `score_answer`
  goodness; aggregate per query: disagreement rate, set-diversity
  (distinct cited sets / 3), whether the modal set is gold-good,
  and whether *any* member's set is gold-good while the modal set
  is not (debate-upside signal).
- **Pass bar (pre-registered)**: the trigger is usable iff
  ≥30% of queries show disagreement on ≥2/8 draws AND, on
  disagreed queries, a non-modal gold-good set exists in ≥25% of
  draws (debates would have something to recover). Below the bar,
  the stopping rule is evaluated against a *replacement* trigger:
  debate iff the evidence set contains ≥2 passages whose polarity
  on the query differs (needs §3 corpus) — i.e. trigger on corpus
  conflict, not panel noise.
- **Deliverable**: a `trigger-probe` JSON (same shape as
  `runs/replication-2026-12-25.json` plus the aggregates above)
  and a one-line verdict in a follow-on note. No verdict from
  fixture or dry-run data.

## 3. Polarity-conflict corpus spec (real, not synthetic)

`conflict_corpus.py` is explicitly synthetic (6 claims, hand-made).
A real corpus must supply genuine same-paper polarity conflicts
for the claim-routed fire (B7) and for the replacement trigger.

- **Unit**: one paper → ≥2 passages asserting *opposite polarity*
  on the same fingerprint (e.g. supports vs refutes the same
  intervention claim). Single-paper, single-polarity pairs do not
  count; shared-source opposing verdicts do not count (they are
  the `f-adherence` non-conflict class).
- **Scale**: ≥25 conflict papers, ≥2 conflict passages each,
  plus ≥25 single-polarity control papers. (25 matches the
  replication's n=25 query scale.)
- **Provenance**: every passage carries `paper_id`, `year`,
  `passage_id` in the `exp_req_08` evidence shape; conflicts are
  human-verified against the source text (two independent
  polarity labels, disagreements adjudicated and logged) —
  model-only polarity labels are not acceptable, because the
  corpus's purpose is to test polarity handling.
- **Staleness hooks**: ≥5 conflict papers also carry a superseded
  or retracted passage, so the staleness stopping rule can be
  exercised on the same corpus (flag set:
  `superseded` / `retracted` / `version-mismatch`).
- **Freeze**: corpus + polarity labels committed under
  `ops/research/exp_req_08/corpus/` with a SHA-256 manifest;
  no edits after the Leg 2 pre-flight passes.

## 4. Fire gates (unchanged)

Trigger re-probe (§2) verdict + frozen conflict corpus (§3) +
≥1 h pre-flight (`leg2_preflight.py` extended for the new corpus)
+ exclusive :8090. Until all four hold, the staleness-stopping
rule (`staleness_stopping.py`) stays unfired.
