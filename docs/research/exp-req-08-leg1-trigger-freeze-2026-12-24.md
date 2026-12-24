# EXP REQ 08 Leg 1 — trigger freeze (ADR amendment)

Date: 2026-12-24. Supersedes the retired embedding-proxy trigger
(passage–passage max-sim 0.92/0.95 and novelty v2/v3 thresholds;
see `exp-req-08-novelty-v2-v3-2026-12-23.md`). Follows the required
harness definition in that note, option 1 (deterministic rounds/tokens
budget). Parameters are frozen from burn `20261223-burn1` arm telemetry,
reproducible via `ops/research/exp-req-02/burn1_telemetry.py`.

## Evidence (burn1, 2026-12-23)

20 valid cells: 2 arms (`default`, `independent_briefs`) × 10 motions
(01, 03–08, 13–15). The 10 `single_agent` cells are excluded: they
exit rc=1 at room creation — `open_forum requires 3-6 members (got 1)`.
The single-agent arm is structurally unfireable in `open_forum` mode
and needs a dedicated single-seat room mode before any burn; it is
recorded as blocked, not dropped silently.

Telemetry (n=20):

- posts: median 12, range 4–17
- model calls: median 33, range 5–50
- total tokens: median 600,748, range 39,443–871,660
- ceiling_tokens: 5,000,000 on every cell — **no cell hit the token
  ceiling**. All runs terminated on the short-run activation cap
  (12 activations), not on budget.
- final_state: 19 `failed` (activation cap), 1 `completed`.

## Frozen trigger (Leg 1)

Expansion fires at the first of:

1. **post_count ≥ 12**, or
2. **total_tokens ≥ 600,000**.

Both thresholds are the burn1 medians (n=20, two arms). The trigger is
deterministic and readable from harness telemetry alone — no embedding
proxies, no model judgement. It fires roughly half of burn1-style runs
before the activation cap, which is the intended behaviour: expansion
must engage *before* the run exhausts its activation budget, not after.

## Explicitly not frozen

- **Source-diversity saturation.** Burn1 transcripts carry no
  structured citation telemetry (citations are prose), so "new cited
  venue/paper_id per round" cannot be measured from this burn. A
  diversity trigger requires structured citation capture in the
  harness first; it is a second trigger, not a replacement for this
  one. Leg 2 (stale 154 / contradictory 15 / derivative 20 /
  unanswerable 104, `exp-req-08-leg2-design-2026-12-23.md`) proceeds
  under the frozen budget trigger.
- Any embedding-similarity threshold. Retired permanently.

## Leg 2 gate

Leg 2 may fire only after Phase 1 lane gates clear (`:8092` restored,
retry5 `_complete` records banked) and with `AGORA_DEBATE_DETACHED=1`
per ADR-0084. This freeze does not authorise a burn.
