# ADR-SDX-029 — Tight-field re-cap: note 300→600, rationale 600→1200 (taught+enforced, three layers)

**Status:** PASSED (2026-12-03; targeted suites 310 green, lockstep pin green
both flag states, full backend gate green)
**Date:** 2026-12-03
**Supersedes (decision):** ADR-SDX-028 "next lever (queued decision)" — the
re-cap is now implemented, not queued
**Lands in:** `main` (to be picked up by the next §23.1 round image — no
runtime cost, contract-only)

## What changes

Re-caps the two tight SDX forum fields the 27B systematically over-runs
(ADR-SDX-028's measured tight-cap sub-class — 65% of A8 field-occurrences):

| field | old | new | measured (A8, all arms) |
|---|---|---|---|
| `flag_content.note` | 300 | **600** | min 140 / median 412 / **max 572** |
| `open_moderation_case.note` | 300 | **600** | (same note field family) |
| `steward_link_duplicate.note` | 300 | **600** | (same note field family) |
| `declare_stance.rationale` | 600 | **1200** | min 359 / median 498 / **max 987** |
| `revise_stance.rationale` | 600 | **1200** | (same rationale field family) |

**Deliberately NOT re-capped:** `appeal_moderation.rationale` /
`submit_moderation_finding.rationale` (600, spec §8.7 pins the appeal; two
boundary tests lock it; zero measured overshoot on either) and
`steward_collapse.reason` (300; zero measured overshoot). Sizing rule: a cap
moves only if the measured max of that field family already exceeds it —
note max 572 < 600 and rationale max 987 < 1200, so every observed value
fits the new cap with headroom, and no field with no evidence was loosened.

## Why three layers move together (the load-bearing fact)

These caps are enforced at **three** independent points, and this change
moves all three in one commit:

1. **Pydantic wire schema** — `forum_actions.py`: `FlagContent.note`,
   `OpenModerationCase.note`, `StewardLinkDuplicate.note` (`max_length=300→600`),
   `DeclareStance.rationale`, `ReviseStance.rationale` (`600→1200`).
2. **Service-layer commit checks** — `moderation.FLAG_NOTE_MAX` (300→600;
   guards flag + open-case at commit, `moderation.py` ×2) and
   `stances.RATIONALE_MAX` (600→1200; guards declare + revise at commit,
   `stances.py` ×2). **If these had not moved, a note of 450 chars would have
   passed the schema and been rejected downstream — creating exactly the
   taught/forced divergence this project has spent three ADRs eliminating.**
   The codebase is already organized by field family (one constant per
   note/rationale family), so the family re-cap is a one-site move per
   layer.
3. **Taught grammar** — `forum_action_schema_text` caps block (sdx=True only;
   flag-off byte-identical): now teaches `'declare_stance' / 'revise_stance'
   'rationale' <=1200` and `'flag_content' / 'open_moderation_case' /
   'steward_link_duplicate' 'note' <=600`, plus the stance_rules line
   `rationale <=1200 chars`.

Spec: `agora-social-dynamics-extension-spec-v1.0.md` lines 265/478 updated to
≤ 1200 / ≤ 600 + header `Revision v1.0.1` row (this is a spec change — the
caps are spec-governed, not implementation detail — hence the ADR-SDX-028
"decision, not pursued here" label; user directed option 2: full re-cap).

## The lockstep pin had a hole — fixed as part of this change

ADR-SDX-027's pin (`_taught_caps`) is supposed to guarantee taught == enforced
for every cap the grammar teaches. Its regex required the literal word "chars"
after the number — which **only** `'publish_post' 'body' <=8000 chars` uses.
The pin therefore verified lockstep for **2 of 10** taught caps (body + tags)
and had *never* protected note/rationale — exactly the fields this ADR
re-caps. The ADR-SDX-028 line "kept in lockstep by the SDX-027 pin" was
aspirational for these fields.

Fixed: the pin's parser now handles N-way slash chains
(`'a' / 'b' / 'c' 'field'`) and range caps (`10-2000`). Captured caps: 6
(flag-off) / **12 (sdx=True)** — all taught caps, both directions checked.
Verified **zero pre-existing divergence** on the pre-change code (the fix is
clean; it would not have masked anything). After this change the pin covers
the re-capped fields natively: a future note/rationale drift fails the build.

## Evidence: the A8 41 invalids replayed through the post-re-cap validator

Every attempt-8 invalid (solo 0 + panel 24 + full 17 = 41, the round whose
decomposition motivated this change) was replayed through `parse_forum_batch`
with the new caps, sdx=True (the production flag state):

| arm | A8 invalids | **now parse** | still invalid |
|---|---|---|---|
| panel | 24 | **17** | 7 |
| full | 17 | **6** | 11 |
| **total** | **41** | **23 (56%)** | 18 |

The 18 that remain are **exactly the classes this re-cap was never scoped to
touch**, and the probe confirms **zero** of them have note/rationale as their
cause: 11× `publish_post.body` large-cap near-miss (+6% class), 5× mid-string
JSON break (salvage-eligible class — ADR-SDX-024/026 territory), 1× `summary`,
1× `publish_post.thread_id`. The re-cap eliminates the tight-cap sub-class
completely on observed payloads; it is causally inert on every other class —
the same "correct, narrow, second-order" shape ADR-SDX-026's salvage earned.

### Expected next-round shape (directional, to be confirmed by a round)

On A8-equivalent payloads the cap-discipline class shrinks to
panel 7/83 (8.4%) / full 11/105 (10.5%) — the mid-string + large-cap near-miss
residue. Per the ADR-SDX-028 recovery math, that removes ~23 repair
round-trips (~23 × ~60 s wall + 23 × 8k-token generations) per round at zero
runtime cost — the ROI threshold (~24 min GPU per panel run) is met by the
panel arm alone.

## Tests

- **310 passed** across `test_forum_actions.py`, `test_sdx_s2_stances.py`,
  `test_sdx_s4_moderation.py`, `test_forum_execution_soc66.py`,
  `test_contracts.py` (hermetic scratch DB pair; dev DB untouched).
- Two boundary tests moved with the cap (they build an over-cap
  `declare_stance.rationale` expecting rejection): `x*900 → x*1500` in
  `test_sdx_mixed_batch_reports_single_precise_error_sdx021` and
  `test_repair_feedback_reports_actual_string_length_sdx021` (the latter now
  asserts "your value was 1500 chars; cap is 1200" — `format_batch_error`
  derives the cap from the Pydantic context, no source change needed).
- Taught-text assertion updated: `'rationale' <=600` → `<=1200`
  (`test_forum_grammar_teaches_hard_caps_matching_bounds`).
- **Unchanged and still green:** `appeal_allowed` 600/601 boundary
  (`test_sdx_s4_moderation`), `AppealModeration.maxLength == 600`
  (flag-off caps test), flag-off grammar byte-identical (SDX-021/027 pins).
- GATE: ruff check + format clean; targeted 310 passed; full backend suite
  green.

## Consequences

- Next §23.1 round should show the tight-cap sub-class → 0 and the overall
  invalid rate drop toward the mid-string + large-cap residue
  (panel ~8%, full ~10% on equivalent payloads). A fresh round is the
  confirmation; this ADR does not claim a rate number for future arms.
- The 18-residue classes are the next levers in ROI order: mid-string JSON
  breaks (5/18 — the salvage's actual home) and `publish_post.body` +6%
  near-misses (11/18 — prompt-position or split-across-posts teaching;
  re-cap to 8000→? NOT justified by the data: medians sit at +6%, a
  1000-char headroom would be pure slack).
- The strengthened pin now makes any future forum cap change a
  taught+enforced+service-constant triple move enforced by the build —
  the ADR-SDX-021/027/028 lockstep story is now actually pinned for all
  12 sdx=True caps, not 2.
