# ADR-0013: Activity = grouped room events; repair detail lives in the inspector

**Date:** 2026-11-21
**Status:** Accepted (T4.4)

## Context

T4.4 (spec §17.2 / §20.4) needs two surfaces:

1. **Activity timeline** (`/rooms/:id/activity`) — filter agent/category/
   outcome, group by activation.
2. **Activation inspector** (`/activations/:id`) — exact request, manifest,
   attempt/repair details, raw escaped output, actions/tools/events.

Two spec ambiguities had to be resolved:

- §7.5 lists `model.requested` / `model.responded` / `model.output_invalid`
  event types, but **no code path emits them** (the attempt recorder is
  "accounting rows only", §6.2/§10.6 — every physical attempt is persisted
  in `model_calls`, but nothing appends room events from the recorder).
  Synthesizing room events for each attempt would break the gap-free
  `room_seq` contract and double the persistence surface.
- The activity acceptance requires a 5,000-event fixture to stay virtualized
  (<200 rows mounted). A virtualization library was an option.

## Decision

1. **Activity timeline = existing room events, grouped by `activation_id`.**
   The events already carry `activation_id` on the wire (§16.3 envelope).
   No new events, no new persistence. Filtering (agent handle via
   `GET /api/activations?room_id=`, category = event-type prefix, outcome =
   activation state) and grouping are pure client-side math
   (`frontend/src/lib/activity.ts`), so they are unit-testable without a
   server.
2. **Repair visibility lives in the inspector, not as synthetic events.**
   `GET /api/activations/{id}` returns every physical `model_calls` row
   (outcome + `raw_response`) for the activation — the invalid-output
   repair (`invalid_output → invalid_output → ok`) is visible exactly as
   the recorder persisted it. This is the §17.2 "attempt/repair details"
   surface and the §10.2 "stored content, not reconstruction" rule.
3. **Dependency-free virtualization.** `lib/virtual.ts` is pure windowing
   math (`computeWindow`: start/end/offsetY/totalHeight for a fixed row
   height); `components/VirtualList.tsx` is the ~40-line DOM wrapper
   (rAF-throttled scroll). The acceptance test drives both the math and
   the real rendered DOM (React SSR of `VirtualList` with 5,000 items →
   ~23 rows mounted, not 5,000).
4. **Activity data path: bounded REST replay backfill + live stream.**
   The SSE stream starts at the room snapshot seq, so the timeline first
   pages the full history via `GET /api/rooms/{id}/events` (500/page,
   `after_seq` cursor) into the same seq-deduped room cache the stream
   writes (`upsertRoomEvent`), then the stream keeps it live. Overlap is
   idempotent by construction.

## Consequences

- The §7.5 `model.*` event types remain catalog entries with no emitters;
  the inspector is their observable substitute (attempt accounting is
  strictly more detailed: raw output + usage per physical attempt).
- `GET /api/activations` is a list endpoint with `room_id/agent_id/state`
  filters and limit clamped to 500 (§16.2); unknown room/agent → 404
  machine errors like every other read route.
- Inspector raw output renders as escaped text in `<pre>` (React text
  escaping) — no `dangerouslySetInnerHTML`, per §17.3.
