/**
 * Room stream driver (T4.1, spec §16.3) — the pure async core of
 * `useRoomStream`, extracted so the §16.3 guarantees are unit-testable
 * without React, jsdom SSE, or a server: tests inject a scripted
 * `openStream`.
 *
 * Server contract (`api/rooms.py::room_stream`): frames are
 * `id: <room_seq>\nevent: <type>\ndata: <envelope>\n\n`; the cursor comes
 * from `after_seq` (422 "cursor is in the future" ⇒ recreated stream); a
 * slow consumer's stream is simply ended (step 8) ⇒ cursor-based reconnect
 * with backoff.
 */
import type { RoomEvent } from "./events";
import {
  emptyRoomEventCache,
  type RoomEventCache,
} from "./room-cache";
import {
  feedFrame,
  resumedStreamState,
  type StreamState,
} from "./stream-state";

export type StreamStatus = "idle" | "connecting" | "live" | "resyncing" | "reconnecting";

export interface ParsedFrame {
  id: string | null;
  event: string | null;
  data: string;
}

/**
 * Parse an SSE byte stream into complete frames (wire format). `: ...`
 * comment lines (heartbeats) are ignored; a blank line ends a frame.
 *
 * Node 18+ `ReadableStream` is async-iterable at runtime; the DOM lib types
 * do not declare `Symbol.asyncIterator` on it, hence the narrowing cast.
 */
export async function* readSseFrames(
  body: ReadableStream<Uint8Array> | AsyncIterable<Uint8Array>,
): AsyncGenerator<ParsedFrame> {
  const stream = body as AsyncIterable<Uint8Array>;
  const decoder = new TextDecoder();
  let buf = "";
  let frame: ParsedFrame = { id: null, event: null, data: "" };
  const flush = function* (): Generator<ParsedFrame> {
    if (frame.id !== null || frame.event !== null || frame.data.length > 0) {
      yield frame;
      frame = { id: null, event: null, data: "" };
    }
  };
  for await (const chunk of stream) {
    buf += decoder.decode(chunk, { stream: true });
    let nl: number;
    while ((nl = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, nl).replace(/\r$/, "");
      buf = buf.slice(nl + 1);
      if (line === "") {
        yield* flush();
        continue;
      }
      if (line.startsWith(":")) continue; // heartbeat / comment
      const colon = line.indexOf(":");
      const field = colon === -1 ? line : line.slice(0, colon);
      const value = colon === -1 ? "" : line.slice(colon + 1).replace(/^ /, "");
      if (field === "id") frame.id = value;
      else if (field === "event") frame.event = value;
      else if (field === "data") frame.data += value;
    }
  }
}

export type StreamOpener = (
  url: string,
  signal: AbortSignal,
) => Promise<Response | null> | Response | null;

const defaultOpenStream: StreamOpener = (url, signal) => fetch(url, { signal });

const BACKOFF_BASE_MS = 400;
const BACKOFF_MAX_MS = 10_000;

const streamUrl = (roomId: string, afterSeq: number): string =>
  `/api/rooms/${encodeURIComponent(roomId)}/stream?after_seq=${afterSeq}`;

/** Sinks: where new events / cache replacements / observability go. */
export interface RoomStreamSinks {
  /** Apply a NEW event to the room cache (dedup already done upstream). */
  applyEvent: (ev: RoomEvent) => void;
  /** Recreated stream: replace the room cache wholesale. */
  replaceCache: (cache: RoomEventCache) => void;
  /** Per-event callback (the hook wires the named-handler dispatch). */
  onEvent?: (ev: RoomEvent) => void;
  onStatus?: (status: StreamStatus, lastSeq: number, resyncs: number) => void;
}

export interface RunRoomStreamOptions {
  openStream?: StreamOpener;
  sleep?: (ms: number) => Promise<void>;
  /** Max reconnect attempts before giving up (tests bound this). */
  maxReconnects?: number;
}

/**
 * Drive one room stream to completion (until `signal` aborts):
 *  - catch-up + live frames folded through the `stream-state` reducer;
 *  - new events applied to the sinks, duplicates dropped by construction;
 *  - **gap** (a frame jumps ahead of the contiguous cursor): reconnect at
 *    the last contiguous seq — the server's authoritative replay re-fills
 *    the gap, and the cache upsert dedups whatever already landed;
 *  - **recreated stream** (server 422: cursor in the future): reset state,
 *    replace the cache, reconnect from live;
 *  - **stream ended** (slow-consumer, §16.3 step 8) or transport error:
 *    backoff, reconnect from the current cursor.
 */
export async function runRoomStream(
  roomId: string,
  initialAfterSeq: number,
  sinks: RoomStreamSinks,
  signal: AbortSignal,
  opts: RunRoomStreamOptions = {},
): Promise<void> {
  const {
    openStream = defaultOpenStream,
    sleep = (ms) => new Promise((r) => setTimeout(r, ms)),
    maxReconnects = Number.POSITIVE_INFINITY,
  } = opts;
  const state: StreamState = resumedStreamState(initialAfterSeq);
  let attempt = 0;

  const notify = (status: StreamStatus): void =>
    sinks.onStatus?.(status, state.lastSeq, state.resyncs);

  const backoffMs = (n: number): number =>
    Math.min(BACKOFF_BASE_MS * 2 ** (n - 1), BACKOFF_MAX_MS);

  /** Open a stream, converting opener rejections (fetch network errors)
   * into `undefined` so they are handled as transport errors with backoff
   * instead of escaping the reconnect machinery. */
  const openGuarded = async (url: string): Promise<Response | null | undefined> => {
    try {
      return await openStream(url, signal);
    } catch {
      return undefined;
    }
  };

  const handle = async (res: Response | null | undefined, afterSeq: number): Promise<void> => {
    if (signal.aborted) return;
    if (res === undefined) {
      // The opener itself rejected (network error, abort of the fetch):
      // transport error — backoff and reconnect from the current cursor.
      attempt += 1;
      notify("reconnecting");
      if (attempt > maxReconnects) return;
      await sleep(backoffMs(attempt));
      await handle(await openGuarded(streamUrl(roomId, afterSeq)), afterSeq);
      return;
    }
    if (res === null) {
      // Test-only contract: an injected opener returning null models a
      // permanently-down transport (real fetch throws or returns a Response).
      return;
    }
    if (!res.ok || !res.body) {
      if (res.status === 422) {
        // Recreated stream: cursor is in the future (room history re-based).
        // The room's event table is authoritative — reset and re-catch-up.
        Object.assign(state, resumedStreamState(0));
        sinks.replaceCache(emptyRoomEventCache(roomId));
        attempt += 1;
        notify("resyncing");
        if (attempt > maxReconnects) return;
        await handle(await openGuarded(streamUrl(roomId, 0)), 0);
        return;
      }
      // Transport / 5xx: cursor-based backoff reconnect.
      attempt += 1;
      notify("reconnecting");
      if (attempt > maxReconnects) return;
      await sleep(backoffMs(attempt));
      await handle(await openGuarded(streamUrl(roomId, afterSeq)), afterSeq);
      return;
    }
    attempt = 0;
    notify("live");
    try {
      for await (const frame of readSseFrames(res.body)) {
        if (signal.aborted) return;
        const seq = Number(frame.id);
        if (!Number.isFinite(seq) || frame.event === null) continue;
        if (!frame.data) continue; // no envelope — never advance the cursor on empty frames
        let payload: unknown;
        try {
          payload = JSON.parse(frame.data);
        } catch {
          // Malformed envelope: skip without feeding the reducer — a
          // synthesized empty payload must never advance the cursor.
          continue;
        }
        const p = payload as Record<string, unknown>;
        const event: RoomEvent = {
          id: String(p.id ?? ""),
          room_seq: seq,
          event_type: frame.event,
          actor_type: p.actor_type as string | undefined,
          actor_id: p.actor_id as string | undefined,
          run_id: (p.run_id as string | null | undefined) ?? null,
          activation_id: (p.activation_id as string | null | undefined) ?? null,
          payload: p.payload ?? p,
          created_at: p.created_at as string | undefined,
        };
        const out = feedFrame(state, event);
        Object.assign(state, out.state);
        if (out.action.kind === "applied") {
          sinks.applyEvent(event);
          sinks.onEvent?.(event);
          notify("live");
        } else if (out.action.kind === "resync") {
          // Gap: authoritative catch-up replay from the last contiguous seq.
          attempt += 1;
          notify("resyncing");
          if (attempt > maxReconnects) return;
          return handle(await openGuarded(streamUrl(roomId, out.action.anchor)), out.action.anchor);
        }
        // "duplicate": no-op by construction (never re-applied).
      }
    } catch {
      // Abort (resync / unmount) ends the loop; other errors fall through
      // to the backoff reconnect below.
    }
    if (signal.aborted) return;
    // Server ended the stream (slow-consumer, §16.3 step 8): cursor-based
    // reconnect with backoff.
    attempt += 1;
    notify("reconnecting");
    if (attempt > maxReconnects) return;
    await sleep(backoffMs(attempt));
    await handle(await openGuarded(streamUrl(roomId, state.lastSeq)), state.lastSeq);
  };

  await handle(await openGuarded(streamUrl(roomId, initialAfterSeq)), initialAfterSeq);
}
