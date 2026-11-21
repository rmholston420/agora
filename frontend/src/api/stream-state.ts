/**
 * Pure stream state machine (T4.1, spec §16.3 steps 4–8).
 *
 * Consumes one SSE frame at a time and decides what is new, what is a
 * duplicate, and when the stream must be re-synced from the authoritative
 * event table (gap or stream recreation). No I/O, no clock: the hook
 * (`useRoomStream`) is a thin adapter over this reducer, so the
 * gap/duplicate/recreated-stream guarantees are unit-testable without a
 * server or a browser.
 *
 * Server contract (`api/rooms.py::room_stream`): frames arrive in ordered
 * bounded pages; `id` = `room_seq` (room-local, strictly increasing). The
 * server never emits a *future* seq relative to the table, but a client may
 * miss frames (network blip, reconnect before catch-up) — that is the gap
 * case. A re-delivery of an already-seen seq is the duplicate case
 * (§16.3 step 4 dedups on `room_seq`).
 */

/**
 * How far ahead of the contiguous cursor a frame may arrive without being
 * treated as a gap. Bounded: catch-up pages are 50 frames (STREAM_PAGE), so
 * a page cannot run more than a page ahead of the cursor it was built from.
 */
export const REORDER_WINDOW = 64;

/** One wire event (`data:` of an SSE frame). `room_seq` is the cursor. */
export interface WireFrame {
  id: string;
  room_seq: number;
  event_type: string;
  actor_type?: string;
  payload: unknown;
}

export type StreamAction =
  | { kind: "none" }
  /** The frame was new and applied; the cursor advanced to `seq`. */
  | { kind: "applied"; seq: number }
  /** The frame was a duplicate (seq <= cursor) — never re-applied. */
  | { kind: "duplicate"; seq: number }
  /** A seq gap: re-read from `anchor` (the last contiguous seq). */
  | { kind: "resync"; anchor: number; reason: "gap" };

/** Reducer state. `seen` is the in-window id set (dedup within the window). */
export interface StreamState {
  /** Highest `room_seq` applied so far (the reconnect cursor). */
  lastSeq: number;
  /** Resync signals issued so far (diagnostics / observability). */
  resyncs: number;
  /** In-window seen ids (bounds duplicate detection for late pages). */
  seen: Set<number>;
}

export type FrameOutcome = {
  state: StreamState;
  action: StreamAction;
  /** True when the frame's event is new to the client (apply to cache). */
  apply: boolean;
};

/**
 * Slide `seen` so it covers `(lastSeq - REORDER_WINDOW, lastSeq]`.
 */
function seenWindow(lastSeq: number): Set<number> {
  const s = new Set<number>();
  for (let i = Math.max(1, lastSeq - REORDER_WINDOW + 1); i <= lastSeq; i++) s.add(i);
  return s;
}

/** Fresh stream state for a room (no events seen yet). */
export function newStreamState(): StreamState {
  return { lastSeq: 0, resyncs: 0, seen: seenWindow(0) };
}

/** Stream state for a client that already has history up to `lastSeq`. */
export function resumedStreamState(lastSeq: number): StreamState {
  return { lastSeq, resyncs: 0, seen: seenWindow(lastSeq) };
}

/**
 * Advance the stream over one frame.
 *
 * - `seq <= lastSeq`: duplicate (already applied or past the cursor).
 * - `lastSeq < seq <= lastSeq + REORDER_WINDOW`: new; apply and advance.
 *   Pages are ordered, so an in-window arrival is always contiguous or a
 *   re-delivery of an early page — the `seen` set keeps the latter a
 *   duplicate, never a double-apply.
 * - `seq > lastSeq + REORDER_WINDOW`: gap (missed frames) or a recreated
 *   stream whose history was wiped — resync from `lastSeq` (or 0).
 */
export function feedFrame(st: StreamState, frame: WireFrame): FrameOutcome {
  const seq = frame.room_seq;

  if (seq <= st.lastSeq) {
    return { state: st, action: { kind: "duplicate", seq }, apply: false };
  }

  if (seq - st.lastSeq > REORDER_WINDOW) {
    return {
      state: { ...st, resyncs: st.resyncs + 1 },
      action: { kind: "resync", anchor: st.lastSeq, reason: "gap" },
      apply: false,
    };
  }

  const seen = new Set(st.seen);
  if (seq - st.lastSeq > 1) {
    // In-window headroom: mark the skipped ids as seen so a late page
    // covering them dedups instead of re-applying.
    for (let i = st.lastSeq + 1; i < seq; i++) seen.add(i);
  }
  seen.add(seq);
  for (const id of [...seen]) if (id < seq - REORDER_WINDOW + 1) seen.delete(id);

  return {
    state: { lastSeq: seq, resyncs: st.resyncs, seen },
    action: { kind: "applied", seq },
    apply: true,
  };
}

/**
 * Fold a whole catch-up page (ordered ascending) into the state. Returns the
 * final state plus the frames the caller should apply to its cache: every
 * frame newer than the entry cursor. A resync aborts the page (the caller
 * re-reads from the anchor and replays).
 */
export function feedPage(
  st: StreamState,
  frames: readonly WireFrame[],
): { state: StreamState; applied: WireFrame[]; resync: StreamAction | null } {
  let cur = st;
  const applied: WireFrame[] = [];
  for (const f of frames) {
    const out = feedFrame(cur, f);
    if (out.action.kind === "resync") {
      // The prefix (below the gap) is still new and valid — keep it for the
      // caller (cache upsert dedups); the replay after the gap re-delivers it
      // harmlessly.
      return { state: out.state, applied, resync: out.action };
    }
    if (out.action.kind === "applied") applied.push(f);
    cur = out.state;
  }
  return { state: cur, applied, resync: null };
}
