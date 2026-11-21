/**
 * `useRoomStream` (T4.1) — the AGENTS.md-named surface for consuming room
 * events. A thin React adapter over the pure `runRoomStream` driver
 * (`room-stream.ts`): owns the TanStack Query room cache and the
 * named-handler dispatch, and surfaces status/cursor observability.
 *
 * Server state lives in the query cache (AGENTS.md) — `roomEventsKey(roomId)`
 * holds the `RoomEventCache` (events upserted by `room_seq`, so duplicates
 * and resync replays can never double-insert).
 */
import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  dispatchEvent,
  type EventHandlers,
  type RoomEvent,
} from "./events";
import {
  emptyRoomEventCache,
  roomEventsKey,
  upsertRoomEvent,
  type RoomEventCache,
} from "./room-cache";
import {
  runRoomStream,
  type StreamOpener,
  type StreamStatus,
} from "./room-stream";

export interface UseRoomStreamOptions {
  /** Subscribe immediately (default true). */
  enabled?: boolean;
  /** Reconnect cursor (default 0 = live-only; a seq replays from there). */
  initialAfterSeq?: number;
  /** Named handlers per event type (`events.ts`). */
  handlers?: EventHandlers;
  /** Injected stream opener (tests). */
  openStream?: StreamOpener;
  /** Injected sleep for backoff (tests). */
  sleep?: (ms: number) => Promise<void>;
}

export interface UseRoomStreamResult {
  status: StreamStatus;
  /** Contiguous highest `room_seq` applied (the reconnect cursor). */
  lastSeq: number;
  /** Resyncs issued by gap detection (observability). */
  resyncs: number;
}

export function useRoomStream(
  roomId: string | null,
  opts: UseRoomStreamOptions = {},
): UseRoomStreamResult {
  const { enabled = true, initialAfterSeq = 0, handlers, openStream, sleep } = opts;
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<StreamStatus>("idle");
  const [lastSeq, setLastSeq] = useState(0);
  const [resyncs, setResyncs] = useState(0);

  // Handler identity changes every render; keep the driver's dispatch reading
  // the latest map without restarting the stream.
  const handlersRef = useRef<EventHandlers | undefined>(handlers);
  handlersRef.current = handlers;

  useEffect(() => {
    if (!roomId || !enabled) {
      setStatus("idle");
      return;
    }
    const ctrl = new AbortController();
    // Read-then-write (not the updater overload): this hook is the sole
    // writer of the room cache and the driver serializes upserts, so the
    // two-step form is equivalent and sidesteps the updater typing.
    const setCache = (updater: (old: RoomEventCache | undefined) => RoomEventCache): void => {
      const old = queryClient.getQueryData<RoomEventCache>(roomEventsKey(roomId));
      queryClient.setQueryData(roomEventsKey(roomId), updater(old));
    };
    void runRoomStream(
      roomId,
      initialAfterSeq,
      {
        applyEvent: (ev: RoomEvent) =>
          setCache((old) => upsertRoomEvent(old ?? emptyRoomEventCache(roomId), ev).cache),
        replaceCache: (cache: RoomEventCache) => setCache(() => cache),
        onEvent: (ev) => {
          if (handlersRef.current) dispatchEvent(handlersRef.current, ev);
        },
        onStatus: (s, seq, res) => {
          setStatus(s);
          setLastSeq(seq);
          setResyncs(res);
        },
      },
      ctrl.signal,
      { openStream, sleep },
    );
    return () => ctrl.abort();
  }, [roomId, enabled, initialAfterSeq, queryClient, openStream, sleep]);

  return { status, lastSeq, resyncs };
}

export { roomEventsKey, roomSnapshotKey } from "./room-cache";
export type { RoomEventCache } from "./room-cache";
