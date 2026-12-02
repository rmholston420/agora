# ADR-SDX-022 — The grammar teaches the hard length caps + §19.2 coverage note

**Date:** 2026-12-02
**Status:** Accepted — committed; full backend suite green (2972 passed). Live
validation lands in §23.1 r7 attempt-6 (the attempt-5 image is already baked at
`2c77d9d`, which predates this tree).

## Context

ADR-SDX-021 fixed the *repair feedback* for the r7 `invalid_output` residual
(tell the model the cap **after** it fails). The exact replay of all 68
attempt-4 batches through the production model (probe
`r7_too_long_exact.py`) decomposed the 46 `string_too_long` rejections:

| action | field | n | actual | cap | taught in grammar? |
|---|---|---|---|---|---|
| declare_stance | rationale | 34 | 601–1191 | 600 | yes — one buried sentence in the stance rules |
| publish_post | body | 6 | 8187–10367 | 8000 | **no** |
| yield | reason | 5 | 517–756 | 500 | **no** |
| flag_content | note | 1 | 326 | 300 | **no** |

Two findings:

1. **12/46 (26%) of the dominant failure class violated caps the model was
   never told exist.** The 27B writes an ~10k-char post body or a 756-char
   yield reason with no signal that 8000/500 are the limits.
2. **The 34× declare_stance rationale violations happened *despite* the cap
   being documented** — because it appears once, mid-way, in a ~1500-char wall
   of grammar. Attention to one sentence in one place is not teaching.

The model fails first and repairs second (ADR-SDX-021) on classes it could
have passed on the first try. Prevention beats repair: the model should be
told the caps up front, near the top, in one consolidated line.

## Fix 1 — consolidated HARD CAPS line in both grammars

`forum_action_schema_text()` and `action_schema_text()` each gain a single
**HARD LENGTH CAPS** line immediately after the type list: every bounded
string field named with its exact cap, plus the behavioral instruction ("if
an idea needs more room, split it across several posts/stances or trim it,
never exceed the limit").

- **Forum grammar (SDX):** `body ≤8000`, `yield.reason ≤500`, `revise_proposal
  rationale ≤2000`, `cast_ballot rationale 10-2000`, `write_note content
  ≤4000` (base) + `declare_stance rationale ≤600`, `flag_content`/
  `open_moderation_case note ≤300`, `appeal_moderation rationale 10-600`
  (SDX-only, in a conditional `caps_rules` fragment mirroring the existing
  `stance_rules`/`moderation_rules` pattern).
- **Research grammar:** `body ≤8000`, `yield.reason ≤500`, claim evidence
  quotes ≤600, subquestions ≤500.

**§21.5 lockstep preserved:** the caps line is built in the same single
function the §21.5 probe imports (`capability_tests.py` delegates to
`forum_action_schema_text(sdx=...)`), so probe + production + repair inherit
the identical text by construction. The flag-off grammar must not name SDX
actions (existing `test_schema_text_off_has_no_sdx_actions` — it caught this
on the first attempt: the shared caps line leaked `declare_stance` into the
flag-off grammar; the fix is the conditional split, not a test weakening).

**No drift:** the taught values equal the Pydantic bounds — pinned by
`test_forum_grammar_teaches_hard_caps_matching_bounds`, which reads the
actual `FieldInfo.metadata` `max_length` for every named field (metadata,
not the JSON schema, because `Yield.reason` is nullable and renders its
bound nested in `anyOf`) and asserts each appears in the grammar text.

## Fix 2 — §19.2 GPU-coverage note in the §23.3 report

ADR-0049's contract: "live reports must state missing coverage rather than
claim monitoring passed." The collector **already** fills `RunSnapshot.
gpu_samples`/`gpu_covered` per run (window-scoped `gpu_samples` query), but
`write_reports` never surfaced it — a report with zero samples read as
"monitoring passed". `export.gpu_coverage_note(snaps)` is a pure helper
wired into **both** report verbs (`evaluate` — the r7 path — and
`benchmark`): zero samples across all runs → explicit "NOT OBSERVED —
NVML unavailable in this runtime (ADR-0049); thermal monitoring was NOT
active"; partial → per-run `covered/samples (pct)` + count of zero-sample
runs. Four regression pins cover the degrade path (the state this host is
in), the observed path, the mixed path, and the empty-input path.

## #3 verification — the in-image collector is the right one (ADR-0049 scar)

ADR-0049's scar: a round once had to be fully re-exported because the
in-flight harness carried the pre-fix collector in memory. Before attempt-5
finishes, the committed `2c77d9d` pipeline was dry-run in-container against
attempt-4's three terminal runs (read-only `evaluate` verb, scratch output):
it reproduced the published baseline **exactly** — solo 25.0% / 52 calls /
1726s, panel 23.5% / 81 / 2952s, full 26.5% / 136 / 7089s. No re-export
surprise at the attempt-5 finish line; attempt-5's report will be written by
the `2c77d9d` image code (no GPU note — that ships with the attempt-6 image).

## Before/after measurement (attempt-5 final, 2026-12-02 16:59 UTC)

The diff harness (`r7_invalids_diff.py`) run on all THREE of attempt-5's
terminal arms gives the first clean full before/after. Attempt-5's image
is `2c77d9d` — it carries ADR-SDX-021 (flat union + length-aware repair
feedback) but NOT the caps line — so this isolates the repair-feedback
lever:

| arm | attempt-4 (2c77d9d-less) | attempt-5 (SDX-021) | Δ |
|---|---|---|---|
| solo | 25.0% (13/52) | **20.0%** (7/35) | −5.0 pts |
| panel | 23.5% (19/81) | **16.9%** (15/89) | −6.6 pts |
| full | 26.5% (36/136) | **16.5%** (21/127) | **−10.0 pts** |

The repair-feedback lever's effect is largest on the full arm (−10 pts —
the most invalid-prone arm). Class shift across the round: `string_too_long`
collapsed on solo (7→1) and the repair feedback is working (the model now
trims by the reported delta), but on the full arm `string_too_long` is still
the leading class (13/21): 8× `declare_stance.rationale` (673–881 vs cap 600),
4× `publish_post.body` (8051–8907 vs cap 8000), 1× `yield.reason` (632 vs 500)
— EXACTLY the fields and caps the ADR-SDX-022 caps line teaches. That is the
direct before/after attempt-6 will measure. `json_corruption` (solo 6, panel
9, full 8 = 23/43) is the class the caps line does NOT address; ADR-SDX-023
shows 6 of those are the 20k recorder-cap artifact (fixed for attempt-6's
analyzability), the rest are genuine mid-document breaks. The attempt-6 round
(caps line + raw-cap fix) is the next before/after: the full arm's 13
`string_too_long` violations are the target.

## Consequences

- attempt-6's `invalid_output` rate is the §23.3 before/after: ADR-SDX-021
  (repair feedback) + ADR-SDX-022 (prevention) stacked on the 23–27%
  attempt-4 baseline. 12/46 of the baseline residual is directly
  addressable by the caps line; the 34× declare_stance class is
  addressed by *placement* (top-of-grammar, consolidated) as much as by
  the 12/46 by new information.
- Grammar text length grew ~700 chars per action (one-time context cost per
  activation) — cheap against one failed model call (~15k tokens + a full
  repair round-trip on the single :8090 slot).
- No migration, no schema change, no wire-version bump. Flag-off and
  SDX-off paths remain byte-identical to before except for the base caps
  line (which only adds true information the model already violates).

## References

- exact replay: `~/.hermes/cache/scratch/r7_too_long_exact.py`
- grammar single-source: `core/forum_actions.py::forum_action_schema_text`,
  `core/actions.py::action_schema_text`; probe delegation:
  `llm/capability_tests.py`
- §19.2 note: `eval/export.py::gpu_coverage_note`, wired in `eval/run.py`
  (`cmd_evaluate` + `cmd_benchmark`)
- ADR-SDX-021 (repair feedback), ADR-0049 (GPU telemetry gap + re-export
  scar), ADR-SDX-018 (§21.5 lockstep precedent)
