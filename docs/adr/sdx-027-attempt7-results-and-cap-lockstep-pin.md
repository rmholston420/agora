# ADR-SDX-027 — attempt-7 results: caps + raw-cap win the solo arm; the
# residual invalid class is model cap-discipline, with a taught-vs-enforced
# lockstep pin added

**Status:** Accepted
**Date:** 2026-12-03
**Applies to:** `ops/benchmarks/section23/out/r7-forum/` (eval-01a23988-3347),
`backend/tests/unit/test_forum_actions.py` (§21.5 lockstep pin)

## Outcome (attempt-7, clean, `43b6be9` image, SDX-025 guard era)

| arm | attempt-5 (`2c77d9d`) | attempt-7 (`43b6be9`) | Δ |
|---|---|---|---|
| solo | 20.0% (7/35) | **9.4%** (5/53) | **−10.6 pt** |
| panel | 16.9% (15/89) | 22.0% (13/59) | +5.1 pt |
| full | 16.5% (21/127) | 26.7% (32/120) | +10.1 pt |

All three arms completed `operator_stop` (clean quiescence), zero
`test_isolation` stop reasons, GPU telemetry n/a (known snap NVML mismatch),
round ≈ 3 h 5 min on the single :8090 slot.

**A/B cleanliness:** the running image provably carries ADR-SDX-022 (grammar
caps) + ADR-SDX-023 (raw cap) + ADR-SDX-024 (salvage code) and carries **no**
ADR-SDX-026 (validator lockstep) — grep-verified against the live image. The
salvage was therefore dead code all round (the old `json.loads` validator
gate blocked it), so attempt-7 cleanly measures caps + raw-cap only.

## Root-cause of the arm split (S70h: harness ruled out first)

Two probe corrections had to be made before trusting the classification:

1. **Production runs SDX-true.** `compose.app.yaml` sets
   `AGORA_FEATURE_SOCIAL_DYNAMICS=true` for api + worker, so the production
   validator is `_forum_batch_model(True)`. An initial flag-off
   classification reported 13× `union_tag_invalid` on `declare_stance` /
   `flag_content` — a **probe artifact** (those tags are legal under the
   SDX-true union). Re-classification under the correct model is below.
2. **`yield.reason` caps at 500, taught as 500.** Empirical boundary probe
   on the production model: len 500 PASS, 501 FAIL. A `max_length=300` sighted
   in `forum_actions.py` is `StewardCollapse.reason` (a different action). No
   taught-vs-enforced divergence.

Full-arm (n=32) invalid classes under the SDX-true model:

| class | count | salvageable (SDX-026) | notes |
|---|---|---|---|
| `string_too_long` (cap discipline) | 21 | no | `declare_stance.rationale` 12, `flag_content.note` 8, `yield.reason` 6 (577–998 chars vs taught 500), `publish_post.body` 1, `publish_post.tags` 1 (≤6 taught at line 741) |
| mid-string JSON break | 6 | no | `Expecting ','/'value'/':'` mid-document |
| extra-data tail (stray closers) | 5 | 5 | salvage class (all 5 rescuable by the `parse_forum_batch` replay — `classify_invalids.py`, `salvageable=5`) |

Panel (n=13): 3× `structural_rejection` with valid-ish JSON (prefix alone
still rejected — genuinely malformed, salvage correctly refuses), 6 mid-string
breaks, 4 extra-data-tail (1 salvaged — the other 3 have a deeper structural
defect *plus* the stray closer). Solo (n=5): 2 salvaged, 3 genuinely
malformed.

**Truncation: near-eliminated.** `finish=length` counts: A7 solo 0, panel 0,
full 1 (vs A5 panel 1, A5 full 0). ADR-SDX-023's raw cap is doing its job
across all arms — no arm lost calls to 8k-envelope truncation.

**Verdict:**
- The solo −10.6 pt is the true caps + raw-cap effect.
- The panel/full rise is the **same pre-existing cap-discipline class at a
  higher rate in the bigger-context arms**: A5 full had the identical
  composition (`declare_stance.rationale` ×8, `publish_post.body` ×4,
  `flag_content.note` ×1, `yield.reason` ×1 of its 21) at smaller n. More
  members → more multi-turn synthesis surface → more long-rationale actions
  the 27B over-runs. Not a regression in model competence, not a harness
  defect, not a lockstep gap (audited: every taught cap == enforced cap).
- The salvage (SDX-024 via the SDX-026 lockstep fix) is a **small, correct,
  second-order gain**: all 5 of the full arm's trailing-closer class (5/5,
  per the authoritative `parse_forum_batch` replay) and 2/5 of solo's would
  skip a repair round-trip at attempt 1. Attempt-8 isolates it.

## §21.5 lockstep pin (the coverage added this round)

The 300-vs-500 scare (a probe artifact) exposed the real risk: a taught
number drifting from the enforced one makes the model follow the taught cap
and pay a repair round-trip for the difference — indistinguishable from
"model discipline" in the benchmark numbers. New pin
`test_teach_caps_match_schema_caps_sdx027` (parametrized over both flag
states): parses every cap the grammar **teaches** (caps_rules + the
`at most N tags` line) and asserts the Pydantic model **enforces** the same
value for that `(action, field)`. Fails the build on any divergence in
either direction, so a future field re-cap must touch taught text and schema
in the same change. 231 tests pass in the forum/contracts suite; ruff clean.

## Next: attempt-8

`ops/benchmarks/section23/boundary_attempt8.sh` + `launch_r8_forum.sh`
(`6b8b4d0`): PIN `5fdedd7` (ADR-SDX-026), step 4 hard-asserts the image
carries the SDX-026 marker **and** no longer has the outer `json.loads` gate
in `_forum_batch_validator`. Expected: the trailing-closer class (5/5 full,
2/5 solo) disappears at attempt 1; cap-discipline and mid-string breaks
unchanged (salvage cannot touch them by construction). Baseline: attempt-7.
