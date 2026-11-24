/**
 * Room event cache tests (T4.1, §17.3): the pure upsert-by-seq that makes
 * re-delivery and resync replay impossible to double-insert, and the
 * resync reconciliation that keeps lower history and clears the rest.
 */
import { describe, expect, it } from "vitest";
import type { RoomEvent } from "./events";
import {
  emptyRoomEventCache,
  orderedEvents,
  resyncRoomEventCache,
  upsertRoomEvent,
} from "./room-cache";

function evt(seq: number, event_type = "post.created"): RoomEvent {
  return { id: `evt-${seq}`, room_seq: seq, event_type, payload: { seq } };
}

describe("upsertRoomEvent", () => {
  it("adds a new seq and returns added=true", () => {
    const cache = emptyRoomEventCache("room-1");
    const { added, cache: next } = upsertRoomEvent(cache, evt(1));
    expect(added).toBe(true);
    expect(next.bySeq.size).toBe(1);
    expect(next.lastSeq).toBe(1);
    // The original cache is not mutated (immutability for React Query).
    expect(cache.bySeq.size).toBe(0);
  });

  it("a duplicate re-delivery returns added=false and the SAME cache", () => {
    const cache = emptyRoomEventCache("room-1");
    const first = upsertRoomEvent(cache, evt(1));
    const dup = upsertRoomEvent(first.cache, evt(1));
    expect(dup.added).toBe(false);
    expect(dup.cache).toBe(first.cache); // no new object
  });

  it("lastSeq tracks the highest seq even when arrivals are out of order", () => {
    const cache = emptyRoomEventCache("room-1");
    let cur = upsertRoomEvent(cache, evt(3)).cache;
    cur = upsertRoomEvent(cur, evt(1)).cache;
    cur = upsertRoomEvent(cur, evt(2)).cache;
    expect(cur.lastSeq).toBe(3);
    expect(cur.bySeq.size).toBe(3);
  });
});

describe("orderedEvents", () => {
  it("renders in room_seq order regardless of insertion order", () => {
    const cache = emptyRoomEventCache("room-1");
    let cur = upsertRoomEvent(cache, evt(3)).cache;
    cur = upsertRoomEvent(cur, evt(1)).cache;
    cur = upsertRoomEvent(cur, evt(2)).cache;
    expect(orderedEvents(cur).map((e) => e.seq)).toEqual([1, 2, 3]);
  });
});

describe("resyncRoomEventCache", () => {
  it("drops everything at or above the anchor, keeping lower history", () => {
    const cache = emptyRoomEventCache("room-1");
    let cur = cache;
    for (const s of [1, 2, 3, 4, 5]) cur = upsertRoomEvent(cur, evt(s)).cache;
    const next = resyncRoomEventCache(cur, 3);
    // 1,2 kept; 3,4,5 dropped (the authoritative replay re-delivers >= 3).
    expect([...next.bySeq.keys()].sort()).toEqual([1, 2]);
    expect(next.lastSeq).toBe(2);
  });

  it("anchor === 0 (recreated stream) clears the whole cache", () => {
    const cache = emptyRoomEventCache("room-1");
    let cur = cache;
    for (const s of [1, 2, 3]) cur = upsertRoomEvent(cur, evt(s)).cache;
    const next = resyncRoomEventCache(cur, 0);
    expect(next.bySeq.size).toBe(0);
    expect(next.lastSeq).toBe(0);
  });

  it("keeps lower history when the anchor is above the highest cached seq", () => {
    // Nothing cached is at/above 99, so nothing is dropped; the replay from
    // 99 only re-delivers >= 99. The cursor stays at the highest retained seq.
    const cache = emptyRoomEventCache("room-1");
    let cur = cache;
    for (const s of [1, 2]) cur = upsertRoomEvent(cur, evt(s)).cache;
    const next = resyncRoomEventCache(cur, 99);
    expect([...next.bySeq.keys()].sort()).toEqual([1, 2]);
    expect(next.lastSeq).toBe(2);
  });
});
