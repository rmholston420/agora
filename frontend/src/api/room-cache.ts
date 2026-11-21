/**
 * Room event cache mapping (T4.1) — TanStack Query is the source of truth
 * for server state (AGENTS.md). The stream hook appends events into a per-room
 * query cache via this module; the map is a pure upsert-by-seq so a
 * re-delivery (duplicate frame) or a resync replay can never double-insert.
 */
import type { RoomEvent } from "./events";

export const roomEventsKey = (roomId: string): readonly ["room", string, "events"] => [
  "room",
  roomId,
  "events",
];

export const roomSnapshotKey = (roomId: string): readonly ["room", string, "snapshot"] => [
  "room",
  roomId,
  "snapshot",
];

/** One event in the cache (wire shape + local ordering). */
export interface CachedRoomEvent extends RoomEvent {
  /** Room-local sequence — the dedup key. */
  seq: number;
}

export interface RoomEventCache {
  roomId: string;
  /** Contiguous highest seq present in the cache (reconnect cursor). */
  lastSeq: number;
  /** Events keyed by seq (insertion order preserved for rendering). */
  bySeq: Map<number, CachedRoomEvent>;
}

export function emptyRoomEventCache(roomId: string): RoomEventCache {
  return { roomId, lastSeq: 0, bySeq: new Map() };
}

/**
 * Upsert one event. Returns `{ added, cache }` — `added` is true only when
 * the seq was new (a duplicate re-delivery returns the same cache). Ordering
 * is by `room_seq`, not arrival order, so an out-of-order page tail still
 * lands in the right slot.
 */
export function upsertRoomEvent(
  cache: RoomEventCache,
  event: RoomEvent,
): { added: boolean; cache: RoomEventCache } {
  const seq = event.room_seq;
  if (cache.bySeq.has(seq)) {
    return { added: false, cache };
  }
  const bySeq = new Map(cache.bySeq);
  bySeq.set(seq, { ...event, seq });
  const next: RoomEventCache = {
    ...cache,
    bySeq,
    lastSeq: Math.max(cache.lastSeq, seq),
  };
  return { added: true, cache: next };
}

/** Events in seq order (stable render order). */
export function orderedEvents(cache: RoomEventCache): CachedRoomEvent[] {
  return [...cache.bySeq.values()].sort((a, b) => a.seq - b.seq);
}

/**
 * Reconcile the cache after a resync: drop everything at or above `anchor`
 * (the authoritative replay will re-deliver it), keeping lower history.
 * `anchor === 0` (recreated stream) clears the whole cache.
 */
export function resyncRoomEventCache(
  cache: RoomEventCache,
  anchor: number,
): RoomEventCache {
  const bySeq = new Map(
    [...cache.bySeq.entries()].filter(([seq]) => seq < anchor),
  );
  let lastSeq = anchor - 1;
  if (bySeq.size > 0) {
    lastSeq = Math.max(...bySeq.keys());
  }
  return { ...cache, bySeq, lastSeq: Math.max(0, lastSeq) };
}
