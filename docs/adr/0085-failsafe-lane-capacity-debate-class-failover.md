# ADR-0085: Failsafe-lane capacity is a first-order design property for debate-class failover

- **Status**: Accepted
- **Date**: 2026-12-15
- **Evidence**: Motion 21 Part B live n=1 (`ops/research/adjudications/debate-21/21-part-b-lane-log.jsonl`), probe 2026-12-15 (serial vs 4-concurrent at `--parallel 2`, :8093 scratch)

## Context

ADR-0041's failover-as-evidence-event design assumed a failsafe lane could pick up a
seat's traffic transparently. Motion 21 Part B's injected-failover burn proved the
**mechanism** (lane attribution 29/29, single evidence event at boundary=20) but
exposed the **capacity** gap: after injection, the 4-seat debate on the LFM3 :8097
failsafe lane produced 1 success (461s) then 11 completions hitting the 600s
per-call ceiling (502), 12 `http_error` model_calls, 15 dead activations.

Root cause, quantified by live probe (LFM3-1.7B QAD-Q4, 16 CPU threads, 500-out
debate-length turns):

| configuration | per-request wall | 4-request total | effective slots |
|---|---|---|---|
| `--parallel 1` (current :8097) | 16.4s (30.6 tok/s) | 65.6s (queue-serialized) | 1.0 |
| `--parallel 2` (probe) | 24.4s worst-case | **24.4s** | **2.69** |

At seat-width 4 the current lane serializes 4 concurrent turns behind one slot;
461s = 4-way queue + long turns + single decode stream. The 600s ceiling is then
unavoidable for debate-class completions.

## Decision

1. **Failsafe-lane capacity >= seat-width is a pre-flight gate for debate-class
   failover.** A failsafe lane that cannot serve `seat_width` concurrent
   completions within the platform per-call timeout (`AGORA_MODEL_TIMEOUT_S`,
   600s) must not be designated for debate-class failover. Pre-flight should
   measure per-request wall at seat-width concurrency and require
   `worst_wall * seat_width <= AGORA_MODEL_TIMEOUT_S * safety(0.5)`.

2. **`:8097` LFM3 lane: raise `--parallel` from 1 to 2** (immediate, low-risk).
   Measured 2.69 effective slots at `--parallel 2` on 16 threads / 4-core-class
   CPU; RAM headroom verified (QAD-Q4 1.1GB + 2x KV at 131k ctx ~ 2x0.2GB, well
   under 64GB). This halves the worst-case failover queue wall (65.6s -> 24.4s
   for 4 turns at 500-out) and brings 4-seat failover under the ceiling for
   debate-length turns. `--parallel 4` was NOT probed (thread over-subscription
   risk at 16 threads); if needed later, re-probe at `--threads 32`.

3. **No current lane is debate-class failover-capable at seat-width 4 with margin.**
   :8097 @ `--parallel 2` covers ~2.7 seats; :8091 Groot (8 tok/s) disqualifies
   outright. Until a GPU-class failsafe lane exists, debate-class failover should
   default to **audit-only** (failover records the evidence event and the failed
   arm is re-fired on the primary lane after recovery) rather than live
   continuation, OR the debate must run at seat-width <= 2 when the failsafe
   lane is :8097.

## Consequences

- :8097 service unit gets `--parallel 2` (one-line change, restart ~90s model load). DONE 2026-12-15 (verified `n_slots = 2` live).
- `launch_debate.sh` / pre-flight gains a failsafe-capacity check when
  `AGORA_DEBATE_SEAT_ENFORCE=1` and a failsafe endpoint is designated. **DONE
  2026-12-15, `ops/research/preflight.py`** (standalone + importable): the
  §1 numeric gate is a measured probe — `failsafe_capacity()` fires
  `seat_width` concurrent debate-length completions at the failsafe lane and
  REDs on `worst_wall * seat_width > timeout_s * safety(0.5)` OR
  `effective_slots < seat_width` (the "no margin" §3 case). The mode lever is
  fail-closed: `audit_only` (default) needs no capacity; `--mode live` requires
  the measured gate. Live-verified 2026-12-15: audit_only → GREEN (no burn);
  `--mode live --failsafe-url :8097 --seat-width 4` → RED (effective_slots
  ~2.5–3.0 < 4, no margin); a mismatched seat-PVID/worker endpoint → RED
  (endpoint-equality, also now launcher point 11b). This turns the Motion 21B
  mid-burn 502 storm into a pre-fire RED.
- Motion 21's "provisionally accepted" verdict stands: the mechanism is proven;
  the capacity constraint is now an explicit, checkable property rather than an
  implicit assumption.
- If a GPU-class failsafe lane is ever added (e.g. a second 5090 or a shared
  :8092 slot reserved for failover), re-run this measurement at seat-width 4
  via `preflight.py --mode live --failsafe-url <lane> --seat-width 4`.

## Alternatives considered

- **Audit-only failover by default** — chosen as the debate-class default (3)
  because it is the only option that cannot silently degrade a live debate.
- **`--parallel 4` on :8097** — not probed; thread over-subscription at 16
  threads likely degrades per-request wall below the 2-slot gain. Re-probe
  before adopting.
- **Reserve a :8092 Bolt slot for failover** — Bolt is the fact-auditor lane and
  is already the designated dissenter; overloading it with debate-completion
  traffic would compromise the calibration baseline (83-motion log).
