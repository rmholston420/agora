# EXP REQ 07 — corpus snapshot measurement (2026-12-23)

Read-only snapshot of the purpose-built EXP REQ 08 corpus
(`docs/research/exp-req-08-corpus/passages.jsonl`), used here
as a *measurement example* for the 07 anchor tooling. This is
not the production library; the 07 anchor still needs the
production corpus identified (see exp-req-07-scope.md).

## Snapshot

- docs: 477 (457 distinct papers)
- words: 92,372 · chars: 649,936 · approx tokens (~4 chars):
  **162,484**
- distinct venues: 225
- capitalized-phrase mentions (entity-density proxy): 898
  (1.9/doc)

## Decision rule applied

Corpus <80K tokens → (c) specialist gate confirmed a priori.
**162K tokens falls in the 80K–120K+ full-comparison regime**
— the anchor does not collapse (a) vs (c) for a corpus of
this size; the stratified query comparison is required.

## Tooling note

Snapshot = word/char counts + venue/paper distinct counts +
capitalized-phrase proxy. A production version needs a real
tokenizer and a structural stratification classifier (named-entity
count, hop depth, corpus-wide language presence, quantifier
type) over the query log — still blocked on the query-log
provenance decision (real / session-history / declared-synthetic).
