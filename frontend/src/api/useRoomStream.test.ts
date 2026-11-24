/**
 * useRoomStream tests (T4.1): the React adapter over the pure runRoomStream
 * driver. Verifies the wiring the driver test cannot see — events land in the
 * TanStack Query room cache (upserted by room_seq, deduped), the
 * status/lastSeq/resyncs observability surface, and named-handler dispatch.
 * No server, no browser SSE — the stream opener is injected.
 */
import { describe, expect, it, vi } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { useRoomStream, roomEventsKey } from "./useRoomStream";
import { orderedEvents, type RoomEventCache } from "./room-cache";
import { EVENT_TYPES, type EventHandlers } from "./events";
import type { StreamOpener } from "./room-stream";
import type { WireFrame } from "./stream-state";

const frame = (seq: number, type: string = EVENT_TYPES.NOTE_WRITTEN, n = seq): WireFrame => ({
  id: `id-${seq}`,
  room_seq: seq,
  event_type: type,
  payload: { n },
});

function sseResponse(events: WireFrame[]): Response {
  const enc = new TextEncoder();
  const text = events
    .map((e) => `id: ${e.room_seq}\nevent: ${e.event_type}\ndata: ${JSON.stringify(e.payload)}\n\n`)
    .join("");
  const it = (async function* () {
    for (let i = 0; i < text.length; i += 7) yield enc.encode(text.slice(i, i + 7));
  })();
  const rs = new ReadableStream<Uint8Array>({
    async pull(controller) {
      const r = await it.next();
      if (r.done) controller.close();
      else controller.enqueue(r.value);
    },
  });
  return new Response(rs as unknown as BodyInit, { headers: { "content-type": "text/event-stream" } });
}

function qc() {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function hookOpts(openStream: StreamOpener, extra?: { handlers?: EventHandlers; roomId?: string | null; enabled?: boolean }) {
  // `?? "room-1"` would collapse an explicit null (the not-subscribed case)
  // into the default — use `in` to tell "absent" from "null".
  const roomId = extra && "roomId" in extra ? (extra.roomId as string | null) : "room-1";
  return {
    roomId,
    openStream,
    sleep: async () => {},
    ...(extra?.handlers ? { handlers: extra.handlers } : {}),
    ...(extra?.enabled !== undefined ? { enabled: extra.enabled } : {}),
  };
}

function renderStream(opts: ReturnType<typeof hookOpts>) {
  const client = qc();
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client }, children);
  return { client, ...renderHook(() => useRoomStream(opts.roomId, opts), { wrapper }) };
}

describe("useRoomStream", () => {
  it("stays idle and opens no stream when roomId is null", () => {
    const openStream = vi.fn();
    const { result } = renderStream(hookOpts(openStream, { roomId: null }));
    expect(result.current.status).toBe("idle");
    expect(result.current.lastSeq).toBe(0);
    expect(openStream).not.toHaveBeenCalled();
  });

  it("stays idle when disabled", () => {
    const openStream = vi.fn();
    const { result } = renderStream(hookOpts(openStream, { enabled: false }));
    expect(result.current.status).toBe("idle");
    expect(openStream).not.toHaveBeenCalled();
  });

  it("applies events into the query room cache, deduped by room_seq", async () => {
    // seq 2 is delivered twice (a redelivery the cache must collapse).
    const openStream: StreamOpener = (url) => {
      const after = Number(new URL(`http://x${url}`).searchParams.get("after_seq") ?? "0");
      if (after === 0) return sseResponse([frame(1), frame(2), frame(2), frame(3)]);
      return null; // transport down after the live stream ends (test contract)
    };
    const { client, result } = renderStream(hookOpts(openStream));
    await waitFor(() => expect(orderedEvents(client.getQueryData<RoomEventCache>(roomEventsKey("room-1"))!).length).toBe(3));
    // The cache holds exactly one event per seq.
    const cache = client.getQueryData<RoomEventCache>(roomEventsKey("room-1"))!;
    expect([...cache.bySeq.keys()]).toEqual([1, 2, 3]);
    expect(result.current.lastSeq).toBe(3);
  });

  it("surfaces named-handler dispatch for each applied event", async () => {
    const seen: string[] = [];
    const openStream: StreamOpener = (url) => {
      const after = Number(new URL(`http://x${url}`).searchParams.get("after_seq") ?? "0");
      if (after === 0)
        return sseResponse([frame(1, EVENT_TYPES.CLAIM_PROPOSED), frame(2, EVENT_TYPES.NOTE_WRITTEN)]);
      return null; // transport down after the live stream ends (test contract)
    };
    const handlers: EventHandlers = {
      [EVENT_TYPES.CLAIM_PROPOSED]: () => seen.push("claim"),
      [EVENT_TYPES.NOTE_WRITTEN]: () => seen.push("note"),
    };
    const { result } = renderStream(hookOpts(openStream, { handlers }));
    await waitFor(() => expect(result.current.lastSeq).toBe(2));
    expect(seen).toEqual(["claim", "note"]);
  });

  it("resyncs on a gap: replaces the cache and reports resyncs>0", async () => {
    const openStream: StreamOpener = (url) => {
      const after = Number(new URL(`http://x${url}`).searchParams.get("after_seq") ?? "0");
      if (after === 0) return sseResponse([frame(1), frame(2), frame(100)]); // gap
      if (after === 2) return sseResponse([frame(3), frame(4)]); // authoritative replay
      return null; // transport down after replay
    };
    const { client, result } = renderStream(hookOpts(openStream));
    await waitFor(() => expect(result.current.resyncs).toBeGreaterThan(0));
    await waitFor(() => expect(orderedEvents(client.getQueryData<RoomEventCache>(roomEventsKey("room-1"))!).length).toBe(4));
    const cache = client.getQueryData<RoomEventCache>(roomEventsKey("room-1"))!;
    // The gap event (100) never lands; the replay refilled 3 and 4.
    expect([...cache.bySeq.keys()]).toEqual([1, 2, 3, 4]);
    expect(result.current.lastSeq).toBe(4);
  });
});
