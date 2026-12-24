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
 * bounded pages; `id` = `room_seq` (room-local, strictly increasing).
 * The cursor is contiguous by construction: only `seq == lastSeq + 1`
 * applies. Any jump — even by one — is a gap: the cursor does NOT advance
 * and the skipped seqs are NOT marked seen, so a later delivery of the
 * missing event is not rejected as a duplicate. The caller re-reads from
 * the anchor (last contiguous seq) and replays.
 */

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

/** Reducer state. `lastSeq` is the contiguous cursor — nothing below it
 * is outstanding, nothing above it has been applied. */
export interface StreamState {
  /** Highest contiguous `room_seq` applied so far (the reconnect cursor). */
  lastSeq: number;
  /** Resync signals issued so far (diagnostics / observability). */
  resyncs: number;
}

export type FrameOutcome = {
  state: StreamState;
  action: StreamAction;
  /** True when the frame's event is new to the client (apply to cache). */
  apply: boolean;
};

/** Fresh stream state for a room (no events seen yet). */
export function newStreamState(): StreamState {
  return { lastSeq: 0, resyncs: 0 };
}

/** Stream state for a client that already has history up to `lastSeq`. */
export function resumedStreamState(lastSeq: number): StreamState {
  return { lastSeq, resyncs: 0 };
}

/**
 * Advance the stream over one frame.
 *
 * - `seq <= lastSeq`: duplicate (already applied) — never re-applied.
 * - `seq == lastSeq + 1`: new and contiguous; apply and advance.
 * - `seq > lastSeq + 1`: gap — resync from `lastSeq`; the cursor and
 *   applied set are untouched so the missing frames replay cleanly.
 */
export function feedFrame(st: StreamState, frame: WireFrame): FrameOutcome {
  const seq = frame.room_seq;

  if (seq <= st.lastSeq) {
    return { state: st, action: { kind: "duplicate", seq }, apply: false };
  }

  if (seq > st.lastSeq + 1) {
    return {
      state: { ...st, resyncs: st.resyncs + 1 },
      action: { kind: "resync", anchor: st.lastSeq, reason: "gap" },
      apply: false,
    };
  }

  return {
    state: { lastSeq: seq, resyncs: st.resyncs },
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
