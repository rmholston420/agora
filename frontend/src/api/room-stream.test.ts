/**
 * T4.1 acceptance — Vitest gap / duplicate / recreated-stream tests (spec
 * §16.3). The pure `stream-state` reducer and the `runRoomStream` driver are
 * exercised with scripted frames / a scripted `openStream`; no server, no
 * browser SSE, no React.
 */
import { describe, expect, it } from "vitest";
import {
  feedFrame,
  feedPage,
  newStreamState,
  resumedStreamState,
  type WireFrame,
} from "../api/stream-state";
import {
  emptyRoomEventCache,
  orderedEvents,
  resyncRoomEventCache,
  upsertRoomEvent,
} from "../api/room-cache";
import { dispatchEvent, EVENT_TYPES, type RoomEvent } from "../api/events";
import { readSseFrames, runRoomStream, type StreamOpener } from "../api/room-stream";

const frame = (seq: number, type = "note.written", n = seq): WireFrame => ({
  id: `id-${seq}`,
  room_seq: seq,
  event_type: type,
  payload: { n },
});

// --- duplicate ---------------------------------------------------------------

describe("duplicate", () => {
  it("never re-applies a frame at or below the cursor", () => {
    let st = newStreamState();
    for (let s = 1; s <= 5; s++) st = feedFrame(st, frame(s)).state;
    // Re-delivery of seq 3 (a page tail the client already applied):
    const out = feedFrame(st, frame(3));
    expect(out.action).toEqual({ kind: "duplicate", seq: 3 });
    expect(out.apply).toBe(false);
    expect(out.state.lastSeq).toBe(5);
  });

  it("cache upsert returns the same cache for a duplicate seq", () => {
    const cache = emptyRoomEventCache("room-1");
    const { cache: c1 } = upsertRoomEvent(cache, { id: "a", room_seq: 1, event_type: "x", payload: {} });
    const { added, cache: c2 } = upsertRoomEvent(c1, { id: "a2", room_seq: 1, event_type: "y", payload: {} });
    expect(added).toBe(false);
    expect(c2).toBe(c1);
    expect(orderedEvents(c2)).toHaveLength(1);
  });
});

// --- gap ----------------------------------------------------------------------

describe("gap", () => {
  it("resyncs when a frame jumps ahead of the contiguous cursor", () => {
    let st = newStreamState();
    for (let s = 1; s <= 10; s++) st = feedFrame(st, frame(s)).state;
    const jumped = feedFrame(st, frame(12));
    expect(jumped.action).toEqual({
      kind: "resync",
      anchor: 10,
      reason: "gap",
    });
    expect(jumped.apply).toBe(false);
    expect(jumped.state.lastSeq).toBe(10);
    expect(jumped.state.resyncs).toBe(1);
  });

  it("applies only the contiguous next frame", () => {
    let st = newStreamState();
    for (let s = 1; s <= 10; s++) st = feedFrame(st, frame(s)).state;
    const next = feedFrame(st, frame(11));
    expect(next.action.kind).toBe("applied");
    expect(next.state.lastSeq).toBe(11);
  });

  it("driver: a gap reconnects at the last contiguous seq and the replay refills", async () => {
    const applied: number[] = [];
    const statuses: string[] = [];
    let replayed = false;
    const openStream: StreamOpener = (url) => {
      const after = Number(new URL(`http://x${url}`).searchParams.get("after_seq") ?? "0");
      if (after === 0) {
        return sseResponse([frame(1), frame(2), frame(3), frame(100)]); // gap at 100
      }
      if (after === 3) {
        // The authoritative replay after the gap: 4..6.
        replayed = true;
        return sseResponse([frame(4), frame(5), frame(6)]);
      }
      // After the replay stream ends (step 8), the transport is down.
      return null;
    };
    void replayed;
    const p = runRoomStream("room-1", 0, {
      applyEvent: (ev) => applied.push(ev.room_seq),
      replaceCache: () => {},
      onStatus: (s) => statuses.push(s),
    }, new AbortController().signal, { openStream, sleep: async () => {}, maxReconnects: 3 });
    await p;
    expect(applied).toEqual([1, 2, 3, 4, 5, 6]); // no 100, gap refilled 4..6
    expect(statuses).toContain("resyncing");
  });
});

// --- recreated stream ---------------------------------------------------------

describe("recreated stream", () => {
  it("driver: a 422 (cursor in the future) resets state and cache, reconnects from 0", async () => {
    const replaced: number[] = [];
    const applied: number[] = [];
    const calls: number[] = [];
    const openStream: StreamOpener = (url) => {
      const after = Number(new URL(`http://x${url}`).searchParams.get("after_seq") ?? "0");
      calls.push(after);
      if (after === 77) {
        // Simulated 422: cursor in the future.
        return new Response(JSON.stringify({ code: "validation", message: "future cursor" }), {
          status: 422,
          headers: { "content-type": "application/json" },
        });
      }
      if (after === 0) return sseResponse([frame(1, EVENT_TYPES.ROOM_CREATED), frame(2)]);
      return null; // after the fresh stream ends, the transport is down
    };
    const ctrl = new AbortController();
    const p = runRoomStream("room-9", 77, {
      applyEvent: (ev) => applied.push(ev.room_seq),
      replaceCache: (c) => replaced.push(c.lastSeq),
    }, ctrl.signal, { openStream, sleep: async () => {}, maxReconnects: 1 });
    await p;
    expect(calls[0]).toBe(77);
    expect(calls[1]).toBe(0); // recreated: reconnect from live
    expect(replaced).toEqual([0]); // cache replaced with empty
    expect(applied).toEqual([1, 2]); // fresh history applied
  });

  it("resyncRoomEventCache(0) clears the cache entirely", () => {
    let cache = emptyRoomEventCache("r");
    cache = upsertRoomEvent(cache, { id: "a", room_seq: 1, event_type: "x", payload: {} }).cache;
    cache = upsertRoomEvent(cache, { id: "b", room_seq: 2, event_type: "x", payload: {} }).cache;
    const cleared = resyncRoomEventCache(cache, 0);
    expect(orderedEvents(cleared)).toHaveLength(0);
    expect(cleared.lastSeq).toBe(0);
  });
});

// --- ordered pages / reducer folding ------------------------------------------

describe("ordered catch-up pages", () => {
  it("feedPage applies a whole page in order", () => {
    const st = newStreamState();
    const { state, applied, resync } = feedPage(st, [frame(1), frame(2), frame(3)]);
    expect(resync).toBe(null);
    expect(applied.map((f) => f.room_seq)).toEqual([1, 2, 3]);
    expect(state.lastSeq).toBe(3);
  });

  it("feedPage applies the prefix, aborts on a gap, anchors at the last contiguous seq", () => {
    const st = newStreamState();
    const { state, applied, resync } = feedPage(st, [frame(1), frame(2), frame(200)]);
    expect(resync?.kind).toBe("resync");
    expect((resync as { anchor: number }).anchor).toBe(2);
    expect(applied.map((f) => f.room_seq)).toEqual([1, 2]);
    expect(state.lastSeq).toBe(2);
    expect(state.resyncs).toBe(1);
  });

  it("resumedStreamState dedups frames at or below the resumed cursor", () => {
    const st = resumedStreamState(50);
    expect(feedFrame(st, frame(50)).action.kind).toBe("duplicate");
    expect(feedFrame(st, frame(49)).action.kind).toBe("duplicate");
    expect(feedFrame(st, frame(51)).action.kind).toBe("applied");
  });
});

// --- SSE wire parsing ----------------------------------------------------------

const enc = new TextEncoder();
const sseFrame = (seq: number, type: string, payload: object): string =>
  `id: ${seq}\nevent: ${type}\ndata: ${JSON.stringify(payload)}\n\n`;

async function* chunksOf(s: string): AsyncGenerator<Uint8Array> {
  // Split mid-line to prove the parser buffers across chunks.
  for (let i = 0; i < s.length; i += 7) yield enc.encode(s.slice(i, i + 7));
}

function sseResponse(events: WireFrame[]): Response {
  const text = events
    .map((e) => sseFrame(e.room_seq, e.event_type, (e.payload as object | undefined) ?? {}))
    .join("");
  // Node 18+ has `ReadableStream.from`; the DOM lib TS may not declare it,
  // so build the stream from a pull source and assert the iterable shape.
  const it = chunksOf(text);
  const rs = new ReadableStream<Uint8Array>({
    async pull(controller) {
      const r = await it.next();
      if (r.done) controller.close();
      else controller.enqueue(r.value);
    },
  });
  return new Response(rs as unknown as BodyInit, {
    headers: { "content-type": "text/event-stream" },
  });
}

describe("SSE wire parsing", () => {
  it("parses frames split across chunk boundaries and skips heartbeats", async () => {
    const text =
      ": heartbeat\n\n" +
      sseFrame(1, EVENT_TYPES.ROOM_CREATED, { id: "e1", payload: { t: 1 } }) +
      "id: 2\nevent: " +
      EVENT_TYPES.NOTE_WRITTEN +
      "\ndata: {\"id\":\"e2\",\"payload\":{\"t\":2}}\n\n" +
      ": heartbeat\n\n";
    const frames = [];
    for await (const f of readSseFrames(chunksOf(text))) frames.push(f);
    expect(frames).toHaveLength(2);
    expect(frames[0]).toEqual({ id: "1", event: EVENT_TYPES.ROOM_CREATED, data: '{"id":"e1","payload":{"t":1}}' });
    expect(frames[1].id).toBe("2");
    expect(frames[1].event).toBe(EVENT_TYPES.NOTE_WRITTEN);
  });
});

// --- runRoomStream driver (A12: transport rejections + malformed frames) ------

describe("runRoomStream transport resilience", () => {
  const sinks = () => {
    const applied: RoomEvent[] = [];
    const statuses: string[] = [];
    return {
      applied,
      statuses,
      sink: {
        applyEvent: (ev: RoomEvent) => applied.push(ev),
        replaceCache: () => undefined,
        onStatus: (s: string) => statuses.push(s),
      },
    };
  };

  it("reconnects when the opener rejects instead of escaping", async () => {
    const { applied, statuses, sink } = sinks();
    let calls = 0;
    const openStream: StreamOpener = async () => {
      calls += 1;
      if (calls === 2) return sseResponse([frame(1, EVENT_TYPES.ROOM_CREATED)]);
      // First call and every later one: transport down. The attempt counter
      // resets on an applied frame, so only repeated failures exhaust the
      // reconnect budget — exactly the bound this test exercises.
      throw new Error("network down");
    };
    await runRoomStream("room-1", 0, sink, new AbortController().signal, {
      openStream,
      sleep: async () => undefined,
      maxReconnects: 2,
    });
    expect(calls).toBeGreaterThanOrEqual(3);
    expect(applied.map((e) => e.room_seq)).toEqual([1]);
    expect(statuses).toContain("reconnecting");
  });

  it("skips malformed frames without advancing the cursor", async () => {
    const { applied, sink } = sinks();
    const text =
      sseFrame(1, EVENT_TYPES.ROOM_CREATED, { id: "e1", payload: { t: 1 } }) +
      `id: 2\nevent: ${EVENT_TYPES.NOTE_WRITTEN}\ndata: {not json\n\n` +
      sseFrame(2, EVENT_TYPES.NOTE_WRITTEN, { id: "e2", payload: { t: 2 } });
    const it = chunksOf(text);
    const rs = new ReadableStream<Uint8Array>({
      async pull(controller) {
        const r = await it.next();
        if (r.done) controller.close();
        else controller.enqueue(r.value);
      },
    });
    await runRoomStream(
      "room-1",
      0,
      sink,
      new AbortController().signal,
      { openStream: async () => new Response(rs as unknown as BodyInit), sleep: async () => undefined, maxReconnects: 0 },
    );
    expect(applied.map((e) => e.room_seq)).toEqual([1, 2]);
  });
});

describe("named handlers", () => {
  it("dispatches to the named slot and falls back to default", () => {
    const seen: string[] = [];
    const handled = dispatchEvent(
      {
        [EVENT_TYPES.CLAIM_PROPOSED]: () => seen.push("claim"),
        default: () => seen.push("default"),
      },
      { id: "x", room_seq: 1, event_type: EVENT_TYPES.CLAIM_PROPOSED, payload: {} },
    );
    expect(handled).toBe(true);
    expect(seen).toEqual(["claim"]);
    const handled2 = dispatchEvent(
      { [EVENT_TYPES.CLAIM_PROPOSED]: () => seen.push("claim"), default: () => seen.push("default") },
      { id: "y", room_seq: 2, event_type: "totally.new.event", payload: {} },
    );
    expect(handled2).toBe(true);
    expect(seen).toEqual(["claim", "default"]);
    const handled3 = dispatchEvent({}, { id: "z", room_seq: 3, event_type: "nope", payload: {} });
    expect(handled3).toBe(false);
  });
});
