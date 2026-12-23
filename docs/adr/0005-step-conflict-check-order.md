# ADR-0005: step permit-in-flight check precedes the paused-status check

**Date:** 2026-11-20 (T2.4)
**Status:** Accepted

In `apply_step`, the live-permit/activation check (`409 control_conflict`)
runs BEFORE the `room.status == paused` check (`422`). Rationale (T-STEP-1,
§15.3): a concurrent step winner leaves the room `stepping` with a permit,
so the loser — serialized behind the room row lock — sees `stepping` +
permit; checking status first would hand the loser a 422 instead of the
deterministic 409 that signals "another step is in flight". At most one
stepped permit may exist at any time.
