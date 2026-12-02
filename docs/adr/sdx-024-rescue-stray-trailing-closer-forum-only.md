# ADR-SDX-024 — rescue the "complete batch + stray trailing closer" corruption (forum path only)

**Status:** Accepted
**Date:** 2026-12-02
**Applies to:** `salvage_batch` (`agora/core/actions.py`), gated forum-only via `parse_forum_batch`

## Context

While preparing the attempt-6/attempt-7 levers, I analyzed the **genuine**
`json_corruption` class from attempt-5 — the 17 invalids that are NOT the
20k recorder-cap artifact (ADR-SDX-023) and NOT schema rejections. Reading
*where* each breaks (not just the class label) showed they are mechanical,
not mid-document quote breaks:

- **15/17: `Extra data` at the final char** — the model emits a **complete,
  valid** batch (`..."}]}`) and then one stray trailing `}` (or a short run
  of closers).
- **2/17: `Expecting ',' delimiter` at end** — a dropped final `}` (already
  rescued by `_balance_brackets`).

So 88% of the "corruption" is the model writing a perfectly good batch plus
one extra brace. The engine dropped all 15 because `_balance_brackets`
explicitly refuses the extra-closer direction (an extra closer counts as a
real break) and there was no parse-first-value candidate. `salvage_batch`
rescued only the 2 missing-bracket cases (3/17).

## Decision

Add `_salvage_trailing_closers`: parse the **first complete JSON value** via
`json.JSONDecoder().raw_decode`; if the only trailing data is a pure run of
bracket closers (`{ } [ ]`, no other tokens), the batch the model intended is
that first value — return it. Conservative by construction:

- A genuine second document after the batch would put `{`, `"`, or other
  tokens in the trailing run → the repair **refuses** (it can never silently
  truncate a real batch to its prefix).
- Acceptance is NOT this helper alone: the candidate is validated through the
  FULL model (`model_validate`), the final arbiter (a first value that is not
  a valid batch is discarded).

**Forum path only, via an explicit flag.** `salvage_batch` gains
`allow_trailing_closers: bool = False`. The default is OFF so the **research
contract** (`test_salvage_refuses_mid_document_extra_close`: "an EXTRA closer
with nothing open: a real mid-document break, not a tail fumble — must not be
'fixed' by guessing") stays byte-for-byte intact. `parse_forum_batch` opts in
with `allow_trailing_closers=True`. The justification for the asymmetry is
evidence: 16/17 genuine attempt-5 *forum* corruptions are exactly this shape,
and a forum model emits exactly one batch (no multi-batch stream to confuse
the "drop the tail" repair with). The research path has no such evidence and a
deliberate older conservatism, so it is left closed.

## Evidence

On the real attempt-5 payloads (solo + panel + full), replaying the 17
genuine corruptions through the **production** `parse_forum_batch(sdx=True)`:

- before: **3/17** rescued (only the `_balance_brackets` cases)
- after: **16/17** rescued (the stray-closer cases + the existing cases)

The one remaining non-rescued case is a true truncation (the first complete
value itself is not a full batch) — correctly left to the repair loop.

Impact (directional): attempt-5's full arm was 16.5% (21/127); ~13 of those
21 are stray-closer cases this rescue would recover mechanically, so the full
arm would have measured materially lower. This is the lever AFTER the caps
line (ADR-SDX-022); it lands in **attempt-7**, keeping attempt-6 a clean
measurement of the caps line on the `a82260c` image.

## Consequences

- `salvage_batch` gains a keyword-only flag; every existing caller (research
  `salvage_action_batch`, the policy path) is unchanged and keeps refusing the
  stray-closer shape (contract pin preserved).
- The forum path rescues more of what the model intended; no constraint is
  relaxed and no content is fabricated (Pydantic is the final arbiter).
- Must be in the rebuilt image at the attempt-7 boundary (the launcher runs
  the eval verbs from `agora-app-api`, not the host tree).

## Regression pins

`tests/unit/test_forum_actions.py`:
- `test_forum_salvage_repairs_trailing_stray_closer` — through the production
  `parse_forum_batch`: a complete batch + stray `}` (and a stray `]}` run) is
  rescued.
- `test_forum_salvage_trailing_does_not_swallow_second_doc` — a genuine second
  JSON value after the batch is refused (`structural_rejection`).
- `test_research_path_still_refuses_trailing_closer` — the same shape is
  refused by the default (research) flag and rescued only with the explicit
  opt-in; restates the contract against the flag-gated engine.
