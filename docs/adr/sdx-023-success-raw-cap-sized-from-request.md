# ADR-SDX-023 — success-path raw cap sized from the request, not a flat 20000

**Status:** Accepted
**Date:** 2026-12-02
**Supersedes:** the flat `raw=resp.text[:20000]` in `LiveGateway.complete`

## Context

While measuring attempt-5's terminal arms (the ADR-SDX-022 before/after),
the `json_corruption` class came back dominant (solo 6/7, panel 9/15
invalids). Replaying those raws through the production salvage engine
found a harness defect, not a model property (S70h — rule out the
harness before blaming the build):

- `LiveGateway.complete` persists `raw_response = resp.text[:20000]`
  (a flat constant).
- The profile is `qwen3.8-27b-code` with `output_limit = 8000` tokens,
  and it is a **thinking model** — the envelope carries
  `reasoning_content` AND `content`, both drawn from that single 8000
  token budget. At ~4–8 chars/token (Qwen BPE, up to ~8 with JSON
  escaping), a legitimate response is routinely **32–65k chars**.
- **28 of 124** model_calls in attempt-5's two terminal arms were
  truncated at exactly 20000 chars.

Consequence: the live `invalid_output` outcome is still correct — the
validator runs on the full in-memory `result.content`
(`gateway.py` `self._validator(result.content or "")`), never on the
truncated raw — so the *counts* are real. But the **stored** raw no
longer parses offline, which destroys exactly the artifact the
before/after replay needs. Half of attempt-5's "json_corruption" was
this recorder cap, not mid-document quote breaks.

## Decision

Size the success-path raw cap from the request's real limit, with a
20k floor:

```python
def _success_raw_cap(req: ModelRequest) -> int:
    max_tokens = int(req.settings.get("max_tokens") or 0)
    return max(20_000, max_tokens * 8)
```

- `max_tokens * 8`: the 8000-token profile yields a 64k cap — above the
  observed 32–65k thinking envelopes with headroom.
- 20k floor: a request with no `max_tokens` (or a tiny one) keeps the
  legacy window; the cap never shrinks below what the old code stored.
- The failure path (`raw=resp.text[:2000]`) is unchanged — error bodies
  are short and already well under 2000.

`capability_live.py` has a sibling `[:20000]` cap on the §21.5
capability-probe path. It is intentionally **not** changed here: that
path returns short single-action probe responses, not the large
reasoning+content forum batches, so the flat cap is not binding there.
If a future probe starts to truncate, apply the same sizing there.

## Consequences

- Post-hoc invalid analysis becomes possible for thinking-model
  responses — the diff harness (`r7_invalids_diff.py`) can now replay
  the full envelope instead of a half-destroyed string.
- Stored raws grow (up to ~64k chars on the r7 path) for the minority of
  calls that actually that large; the column is unbounded `text`, so no
  schema change.
- The fix is CPU-only and touches only persisted diagnostic text — model
  behavior and the live outcome are unchanged. It must be in the
  **rebuilt image** at the attempt-6 boundary (the launcher runs the
  eval verbs from `agora-app-api`, not the host tree), so it lands with
  the `boundary_attempt6.sh` `compose up -d` co-recreate.

## Regression pins

`tests/integration/test_gateway.py`:
- `test_success_raw_cap_sized_from_max_tokens` — cap = 20k floor with no
  `max_tokens`, 64k at 8000, 20k floor at 100.
- `test_live_gateway_keeps_full_thinking_envelope` — a 40k body survives
  intact at `max_tokens=8000` and is truncated to the 20k floor without
  it (the before/after the SDX-022 replay was confounded by).
