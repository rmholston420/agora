# EXP REQ 13 round-4 mechanism design — 2026-12-27

Status: design only, unfired. Gate: operator GO required before any
round-4 fire (harness restriction changes the instrument; judge stays
frozen). Round-3 verdict: `docs/research/exp-req-13-round3-verdict-2026-12-27.md`.

## Why round 3 could not confirm M3

Round 3 gave semantic a stale-generating prompt ("Start from INDEX.md…
take its candidate") and planted pre-rename candidates in `_INDEX_STALE`.
Semantic still accrued **0 stale reads in all 32 cells**, including
`stale-index+generated`. Cause is structural, not prompt wording: the
harness runs `hermes -p coder` sessions with full tool access. An agent
that can `grep -rn` the whole clone never needs INDEX.md, so the planted
stale candidate is never read. The prompt asked for index-first
discovery; nothing made index-first discovery *necessary*. Fused
accrued 5/7 stale in the stale condition because its prompt fuses the
index with search — search hits the stale generated copy first.

## Mechanism: discovery-restricted harness

Round 4 runs the grid through a restricted harness variant:

1. **Tool restriction, not prompt.** A dedicated coder-profile variant
   for round 4 that disallows search/grep tools for the *discovery*
   phase: the agent may read `INDEX.md` and read files by path only.
   First file access must come from INDEX.md. (If profile-level tool
   restriction proves unworkable in a smoke cell, fall back to
   mechanism (c) below — do not weaken the restriction silently.)
2. **Workspace unchanged.** Same 4 conditions, same `_INDEX_CURRENT` /
   `_INDEX_STALE` plants, same 2 tasks, same 5 arms. Only the harness
   capability changes.
3. **Judge frozen.** `judge.py` from round 3 (`0ff2070`) is reused
   verbatim: M2 on `exact-unknown` TTFF-unknown, M3 = exact-unknown
   zero-stale all conditions + semantic & fused positive stale in
   `stale-index+generated` only, cost delta on `exact-unknown`,
   flip baseline `exact-unknown`. "Stale read" keeps its current
   `mark_stale` definition.
4. **Smoke gate.** One `stale-index+generated` semantic cell must show
   ≥1 stale read before the full 40-cell grid fires; if it does not,
   stop and fix the mechanism, do not burn the grid.

## Fallback mechanism (c): decoy-first search

If (1) is unworkable, plant stale *generated* copies that outrank the
current file in search results (e.g. `docs/generated/<target>.md`
with the old path, named so `grep` hits it before the source). This
tests whether search-first agents fall for stale artifacts — a
different question from index trust, so M3's freeze must be re-worded
to match and re-frozen before firing. Prefer (1); (c) only with a
fresh freeze note.

## What round 4 can and cannot show

Can: whether index-first discovery (when forced) produces stale reads
for semantic and whether fused still pays the TTFF/stale cost.
Cannot: anything about unrestricted agents — round 3 already answered
that (they ignore the index). A round-4 M3 confirmation is a claim
about *index-trusting* navigation, and must be reported as such.
