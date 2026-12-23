# ADR-0004: RoomDetail exposes `step_permit`

**Date:** 2026-11-20 (T2.4)
**Status:** Accepted

`RoomDetail` (GET /api/rooms/{id}) now carries `step_permit` (JSONB
passthrough of `Room.step_permit`, default `None`). The command surface
(`POST .../commands/step` → 200 with `step_permit_id`) and the room detail
must agree on the live permit so clients can reconcile step state without a
separate command-status round-trip. Additive and backward compatible
(field defaults to `None`; no strict body-equality tests depended on the
old shape).
