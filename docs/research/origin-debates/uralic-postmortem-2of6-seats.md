# Post-mortem: Uralic origin-debate 2/6-seat degradation + fix

Date: 2026-12-12
Series: 5 deep-arm origin debates (Uralic → Yeniseian → Ket → Altaian → Ashina)
Commits: `c3deaa8` (fix), `e98c7e3` (ceiling)
Status: FIXED — Uralic re-fired healthy at `01a26b05-bfe9-7659-84ac-97b19546f328`

## Symptom

First deep-arm fire of the origin series (Uralic, 6 seats × 6 nudges) degraded
to **2/6 seats activated** after ~30 min: only `advocate-a` + `advocate-b` ever
ran, in a thin mutual-reply loop. The other 4 seats (advocate-c,
linguistics-auditor, archaeogenetics-auditor, judge) never produced an
activation. The run was killed (a ~2h burn on a non-spec 2-way artifact).

## Root cause — TWO interacting caps, not one

The first diagnosis ("`AGORA_ROOM_MAX_CONCURRENT=2` is too low") was
**necessary but not sufficient**. The full mechanism has two parts:

### Cap 1 (PRIMARY): `event_wake_recipients_max = 3`

`backend/src/agora/runtime/social_scheduler.py` — when a nudge posts an
attention-derive intent, `_recipients()` selects the eligible agents and caps
the **scheduled-inference** wake fan-out at
`policy.event_wake_recipients_max` (default **3**, `social_scheduler.py:295`).
Agents beyond the cap still get a wake row, but as **passive notification only
— no scheduled inference**.

With 6 seats and cap 3, the round-1 nudge could only ever schedule inference
for the first 3 recipients (advocate-a, advocate-b, + one of the rest). The
other 3 seats' wakes were passive → no activation → the 2 that did run looped
in a 2-way exchange.

Why the 4-seat 33/33 streak never hit this: with 4 seats, cap 3 still left only
1 seat passive, and that passive seat was re-derivered within a few nudge
cycles (each seat reply re-derives recipients), so all 4 converged quickly.
At 6 seats, 3 are passive simultaneously, and the demand-driven queue never
re-survived all three before the 2 active seats reached round quiescence —
so the run stalled at 2.

### Cap 2 (SECONDARY): `AGORA_ROOM_MAX_CONCURRENT = 2`

The per-room activation slot cap (Pydantic `settings.py:61`, default **2**,
worker env `<unset>`). Even when all 6 seats *had* wakes, only 2 activations
ran concurrently; the rest queued. This throttles throughput — with 6 seats it
serializes ~2 seats at a time, so a full round takes ~50 min.

## The fix

### Cap 1 → `c3deaa8` (driver-side, the real fix)

`ops/research/debate_session.py::_freeze_ceilings()` now passes
`event_wake_recipients_max = 6` into the room's frozen policy-version
**only for the `deep` arm**. The default / independent_briefs arms never set
it (byte-identical to every prior launch → the 33/33 streak is protected).
Docker-cp'd into the API container at fire time — **no worker recreate
needed**.

### Cap 2 → committed to `deploy/compose.app.yaml`, applied but not recreate-needed

`AGORA_ROOM_MAX_CONCURRENT: "6"` added to the worker `environment:` block
(inline literal, recreate-proof per ADR-0082). **Deliberately NOT activated by
recreate** — see the decision below.

## Key decision: NO worker recreate (room cap stays 2)

`:8090` is `--parallel 1` (single 192k slot). All 6 activations serialize at
the LLM layer **regardless** of the room cap — the room cap only gates how many
the scheduler *claims* per pass, not how many :8090 *decodes*. So
`room cap=6` saves **zero** wall time for a `--parallel 1` GPU: it just lets
the scheduler claim 6 pending wakes into queued activations at once instead of
2 (a bookkeeping nicety, not a throughput gain).

Recreating the production worker mid-series is the ADR-0082 salvage-lever trap
(inline `${VAR}` in compose shadows `env_file` on recreate → live levers drop
to `false`). For zero wall-time benefit, that risk is not worth it.

**Decision:** keep room cap=2 (worker env as-is). The committed compose
`AGORA_ROOM_MAX_CONCURRENT: "6"` stays **dormant** — a later efficiency
improvement if :8090 ever moves to `--parallel >1`, at which point it would
let 6 activations run concurrently. No action required for the current series.

## Pacing → ceiling bump `e98c7e3`

Measured at cap-2 with the fanout fix: **round 1 alone = ~50 min** (6 seats
serialize 2-at-a-time through the single :8090 slot). 6 rounds + final
synthesis projects **~5.5–6 h** with context growth. The deep arm's original
wall ceiling was 14400 s (4 h), set on a 2–3 min/seat assumption — it would
have breached mid-round-3.

Bumped `DEEP_WALL_S` default **14400 → 25200 s (7 h)**. 7 h < 8 h, so the
worst-case burn stays within the no-8 h+ GPU-hold rule. Deep token ceiling
(8 M) and activation ceiling (200) unchanged; round 1 burned only ~41 K
completion tokens, so the 8 M token ceiling is not the binding constraint.

## Verification of the re-fire

Within 4 min of re-fire (run `01a26b05-…`), **all 6 seats had round-1 wakes**
(advocate-a/b already activated, the other 4 each with 3 pending wakes) —
vs. 2/6 before. `current_policy_version_id` set (fanout=6 + 7 h frozen).
Driver alive, run active. Root cause closed.

## Durable lesson (general)

For a **fan-out room** (N seats > `event_wake_recipients_max`), the wake
fan-out cap is the binding constraint on *whether* every seat gets a
scheduled-inference wake in a round — not the room concurrency cap. When
scaling seat count, raise `event_wake_recipients_max` to ≥ seat count
first; the room cap only matters once the GPU can actually run >1 activation
concurrently.

## Do-not-repeat checklist

- [x] Committed evidence (`results-p1prime.jsonl`) is byte-identical to HEAD —
      a stale A-3 background-completion notification fired for the already-
      committed `602fcb0` run; no re-run was needed and none corrupted anything.
- [x] A-3 scratch residue (`scratch-logs/`, 52 K, untracked) left untracked —
      ephemeral fault-signal files, not evidence.
