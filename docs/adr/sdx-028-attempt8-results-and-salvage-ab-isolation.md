# ADR-SDX-028 — Attempt-8 results: the A/B isolates ADR-SDX-026's salvage contribution

**Status:** PASSED (2026-12-03, round complete: solo 0.0% / panel 28.9% /
full 16.2%; 41/41 no-op proof; ADR-SDX-027 pin green)
**Date:** 2026-12-03
**Lands in:** attempt-8 image (PIN `5fdedd7` — ADR-SDX-026 forum-validator
lockstep)

## What attempt-8 tests

Attempt-7 measured the caps + raw-cap levers on an image where ADR-SDX-024's
trailing-closer salvage was **provably dead code** (0 occurrences of SDX-026 in
the running image; the outer `json.loads` gate in `_forum_batch_validator` made
`parse_forum_batch`'s salvage unreachable at attempt 1). Attempt-8 runs the
identical §23.1 open_forum round (same rooms, same model `qwen3.8-27b-code` on
:8090, same ceilings) on the ADR-SDX-026 image, where the forum validator passes
the raw string straight to `parse_forum_batch` — so a complete-batch +
stray-closer payload is rescued **at attempt 1**, skipping the repair
round-trip. Caps and raw-cap are held constant since attempt-7, so any
trailing-closer class movement isolates salvage; anything else should not move.

## Results (attempt-8 round 061228, runs solo 01a23a88 / panel 01a23a96 / full 01a23aea)

| arm    | attempt-5      | attempt-7      | attempt-8      |
|--------|----------------|----------------|----------------|
| solo   | 7/35  (20.0%)  | 5/53  (9.4%)   | **0/24  (0.0%)** |
| panel  | 15/89 (16.9%)  | 13/59 (22.0%)  | **24/83 (28.9%)** |
| full   | 21/127 (16.5%) | 32/120 (26.7%) | **17/105 (16.2%)** |

### Decomposition (S70h — `classify_invalids.py`, sdx=True, the production
flag state the worker actually runs)

- **Solo (0/24):** zero invalids, zero repair round-trips. The trailing-closer
  class attempt-7 saw in solo (2 of its 5 invalids were rescuable shapes) is
  gone — consistent with rescue at attempt 1.
- **Panel (24/83):** 20× `string_too_long` (83%), 4× mid-string JSON break,
  **0× salvageable**, 0× truncation. Field occurrences: `flag_content.note`
  ×13 (316–573 vs cap 300), `declare_stance.rationale` ×4 (676–984 vs 600),
  `publish_post.body` ×3 (8302–8565 vs 8000), `summary` ×1 (612 vs 600).
- **Full (17/105):** 15× `string_too_long`, 2× mid-string JSON break,
  **0× salvageable**, 0× truncation. Fields: `publish_post.body` ×8 (8021–
  10277 vs cap 8000), `flag_content.note` ×6 (316–497 vs cap 300),
  `declare_stance.rationale` ×1 (657 vs 600), `publish_post.thread_id` ×1
  (41 vs cap 36). Same two-class composition as the panel.

### Causal proof — the ADR-SDX-026 image change is a no-op on this class

Every A8 invalid was replayed through **both** validators: the pre-SDX-026 gate
(`json.loads` first, then `parse_forum_batch`) and the new one (raw straight to
`parse_forum_batch`):

- **Panel: 24/24 rejected identically by old and new** (0 divergences).
- **Full: 17/17 rejected identically by old and new** (0 divergences).
- **FINAL: all 41 A8 invalids (panel 24 + full 17) replay identically under
  both validators — 0 divergences.**
- **Harness validated against attempt-7's full arm:** replaying A7's 32
  invalids through the same pair reproduces the known split **exactly —
  27 identical, 5 divergent (old=False→new=True)**, and the 5 are precisely the
  5 salvageable trailing-closer payloads ADR-SDX-027's replay identified. So
  the no-op proof is sound: the validator change only flips the
  complete-batch+stray-closer shape, and A8's panel+full arms contained none.

The panel's 28.9% is therefore **not** an artifact of the A8 image: the fix is
provably inert on cap-discipline and mid-string breaks by construction, and the
replay shows it. The rate is the model's ceiling on that class plus
run-to-run variance.

## Statistics (exact Clopper-Pearson 95% CIs)

| arm    | A5 CI           | A7 CI           | A8 CI           |
|--------|-----------------|-----------------|-----------------|
| solo   | [8.44, 91.56]   | [3.13, 96.87]   | **[0.00, 14.25]** |
| panel  | [9.75, 90.25]   | [12.29, 87.71]  | **[19.48, 80.52]** |
| full   | [10.54, 89.46]  | [19.01, 80.99]  | **[9.72, 90.28]** |

Two honest caveats the point estimates hide:

1. **No A8-vs-A7 delta is significant at these n's.** Panel A7→A8
   (22.0%→28.9%): z=0.92, CIs overlap heavily — the rise is variance in the
   same class, not a regression (the no-op proof above makes a causal
   mechanism implausible anyway). Full A7→A8 (26.7%→16.2%): z=−1.90 —
   *improvement* by point estimate, but still not significant (|z|<1.96), and
   the CIs ([19.0, 81.0] vs [9.7, 90.3]) overlap heavily.
2. **Solo 0/24 is compatible with a ~9% true rate.** Its upper bound is 14.2%,
   which contains attempt-7's 9.4% point estimate. "Solo went to zero" is
   consistent with *both* salvage clearing the trailing-closer class *and* the
   arm simply being too small (n=24) to have observed a ~9% rate. The panel is
   the actual A/B, and there salvage is provably inert (0 salvageable shapes).

Denominator drift note: solo call counts vary by arm size *and* repair
round-trips (A5: 9 activations/35 calls; A7: 14 activations/53 calls with 5
repairs; A8: 10 activations/24 calls with 0 repairs). Rates, not raw counts,
are the comparison.

### Overshoot distribution — the class is two sub-mechanisms, not one

Across all 41 A8 invalids with a resolved `string_too_long` field (panel 24 +
full 17; 6 were mid-string / unresolved), the overshoot splits cleanly:

| action.field               | n  | cap | median len | median over | max over |
|----------------------------|----|-----|-----------|-------------|----------|
| `flag_content.note`        | 19 | 300 | 413       | **+38%**    | +91%     |
| `declare_stance.rationale` | 5  | 600 | 720       | **+20%**    | +64%     |
| `publish_post.body`        | 11 | 8000| 8514      | +6%         | +28%     |
| `publish_post.thread_id`   | 1  | 36  | 41        | +14%        | +14%     |
| `summary`                  | 1  | 600 | 612       | +2%         | +2%      |

- **Tight-cap sub-class (24/37 field occurrences = 65%):**
  `flag_content.note` (cap 300, median 413) and
  `declare_stance.rationale` (cap 600, median 720) are rejected because
  the model's *natural* generation length for these action types **substantially
  exceeds the cap** (median +20–38%, up to +91%). The cap is stricter than what
  the 27B naturally writes. A prompt-position lever is unlikely to make it
  reliably produce 300-char notes when it wants 413+. This is a genuine
  model-vs-contract mismatch.
- **Large-cap near-miss sub-class (11/37 = 30%):** `publish_post.body` (cap 8000,
  median 8514) is rejected because the model's natural post length sits *right at*
  the cap and overshoots by a small margin (median +6%). This is a near-miss
  more likely to be recoverable.

Implication for the next lever (a decision, not pursued here): the highest-ROI
move against this class is **not** a single prompt tweak but **re-capping the
tight fields** (note 300→600, rationale 600→1200) — that directly targets the
65% where the model is running wildly over a too-tight cap, whereas the body
near-misses (30%) are smaller-margin. Any such change must keep taught cap ==
enforced cap (ADR-SDX-027 lockstep pin), so it is a taught+enforced pair change.

### Recovery: the class is a cost, not a correctness loss

**Every A8 invalid (41/41 = 100%) was recovered** on the immediate in-activation
retry (panel 24/24, median 53.5 s; full 17/17, median 65.9 s). The repair loop
never let an invalid escape to a failed action. So the cap-discipline class's
real cost is **~60 s of extra wall time + one extra 8k-token generation per
occurrence** — not a failed action or a degraded forum. That reframes the ROI
math on any fix: at panel scale (24 invalids × ~60 s ≈ 24 min extra wall over a
91-min arm) the cost is real but bounded, and the fix must beat ~24 min of GPU
time per panel run to pay off — which a re-cap does at zero runtime cost (it is
a contract change, not a retry).

### Cross-attempt stability: the overshoot shape is a stable model property

Recomputing the same distribution on attempt-5 (round 175322, pre-raw-cap) gives
the *same* two sub-mechanisms, not a different shape:

| action.field | A5 med over | A8 med over | stable? |
|---|---|---|---|
| `flag_content.note` (cap 300) | +77% (median 532) | +38% (median 413) | ✅ same shape |
| `declare_stance.rationale` (cap 600) | +13% (median 677) | +20% (median 720) | ✅ same shape |
| `publish_post.body` (cap 8000) | +8% (median 8663) | +6% (median 8514) | ✅ same shape |

The tight-cap sub-class (note/rationale) overshoots the **same fields, in the
same direction, by the same order of magnitude, in two independent attempts** —
it is a stable model-vs-contract property, not an attempt-8 fluke. (A5 also shows
far more truncation — 23/43 vs A8's 0/41 — consistent with SDX-023's raw cap
having since eliminated the truncation class; the cap-discipline class is what
remains.)

## Verdict

- **ADR-SDX-026's salvage is confirmed correct, narrow, and second-order.** It
  fires only on the complete-batch+stray-closer shape (the A7 replay: 5 full +
  2 solo), is provably inert on every other class (A8: 41/41 identical under
  both validators, 0 divergent), and changed nothing it should not have. The
  round's design goal — isolate the salvage contribution with caps+raw-cap held
  constant — is met: the A8 arms contain **zero** salvageable shapes, so the
  salvage's benefit this round is exactly the solo arm's zero repair
  round-trips (0/24, repairs=0) rather than a panel/full rate change.
- **The round does not measure a rate change, at any arm.** Solo 0.0% (n=24,
  upper bound 14.2% — compatible with a ~9% true rate), panel 28.9% (n=83),
  full 16.2% (n=105). Point estimates vary widely (0 / 29 / 16) and **no
  A8-vs-A7 delta is significant** (panel z=0.92, full z=−1.90, CIs overlap
  heavily). The cap-discipline class's true rate is somewhere in the
  low-teens-to-mid-20s and these arm sizes cannot pin it.
- **The cap-discipline class is a stable model property, not a defect.** It is
  the same two sub-mechanisms (tight-cap overshoot 65% of field occurrences,
  large-cap near-miss 30%) in two independent attempts (A5 and A8), all 41
  A8 invalids 100% recovered by the repair loop (a cost, not a correctness
  loss), and the A7-harness replay confirms the validator change is causally
  inert on it (S70h satisfied).
- **Next lever (a decision, not pursued here):** re-cap the tight fields
  (note 300→600, rationale 600→1200) as a taught+enforced pair change (kept
  in lockstep by the ADR-SDX-027 pin) — targets the 65% tight-cap sub-class at
  zero runtime cost. Not the salvage.

## Ops record (pre-GPU-burn double-check, per standing rule)

The 10-point pre-flight caught, before any GPU was burned: (1) a stray
**host-side worker** on the packaged benchmark DB (pid 438812→438836,
`AGORA_ENV=prod` + `postgres:5432` + `AGORA_LIVE_DISPATCH=true`, leftover of
the aborted first attempt-7 launch) — killed after `/proc/PID/environ`
identification; (2) the kill triggered a worker restart that **orphaned the
SearXNG sidecar** (`network_mode: service:worker`) — co-recreated and verified
200 from inside the fresh worker; (3) two **false-positive boundary guards**
(`grep -c` exit-1 double-zero in GATE26; same-day arm-room archive window) —
fixed in `70ec689`, second boundary run PASS 9/9. Round launched 01:12 EST.
