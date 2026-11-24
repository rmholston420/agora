/**
 * stream-state reducer tests (T4.1, §16.3 steps 4–8): the gap / duplicate /
 * recreated-stream guarantees that the live SSE hook relies on. Pure — no
 * server, no browser.
 */
import { describe, expect, it } from "vitest";
import {
  REORDER_WINDOW,
  feedFrame,
  feedPage,
  newStreamState,
  resumedStreamState,
  type StreamAction,
  type StreamState,
  type WireFrame,
} from "./stream-state";

type ResyncAction = Extract<StreamAction, { kind: "resync" }>;

function frame(seq: number, event_type = "run.started"): WireFrame {
  return { id: `evt-${seq}`, room_seq: seq, event_type, payload: {} };
}

describe("newStreamState / resumedStreamState", () => {
  it("starts at seq 0 with an empty in-window set", () => {
    const st = newStreamState();
    expect(st.lastSeq).toBe(0);
    expect(st.resyncs).toBe(0);
    expect(st.seen.size).toBe(0);
  });

  it("resumed state pre-seeds the window around the history cursor", () => {
    const st = resumedStreamState(100);
    expect(st.lastSeq).toBe(100);
    // Window is (100 - 64 + 1, 100] = 37..100: 36 just outside, 37 in.
    expect(st.seen.has(97)).toBe(true);
    expect(st.seen.has(100)).toBe(true);
    expect(st.seen.has(37)).toBe(true);
    expect(st.seen.has(36)).toBe(false);
  });
});

describe("feedFrame — duplicate case (§16.3 step 4 dedup on room_seq)", () => {
  it("a frame at or below the cursor is a duplicate and never re-applied", () => {
    const st: StreamState = { lastSeq: 5, resyncs: 0, seen: new Set([5]) };
    const same = feedFrame(st, frame(5));
    expect(same.action.kind).toBe("duplicate");
    expect(same.apply).toBe(false);
    const older = feedFrame(st, frame(3));
    expect(older.action.kind).toBe("duplicate");
    expect(older.apply).toBe(false);
  });

  it("duplicates do not mutate state (resync count stable)", () => {
    const st: StreamState = { lastSeq: 5, resyncs: 2, seen: new Set() };
    const out = feedFrame(st, frame(2));
    expect(out.state.resyncs).toBe(2);
    expect(out.state).toBe(st); // no new object for a no-op
  });
});

describe("feedFrame — in-window new frame", () => {
  it("contiguous next seq applies and advances the cursor", () => {
    const st = newStreamState();
    const out = feedFrame(st, frame(1));
    expect(out.action).toEqual({ kind: "applied", seq: 1 });
    expect(out.apply).toBe(true);
    expect(out.state.lastSeq).toBe(1);
    expect(out.state.seen.has(1)).toBe(true);
  });

  it("an in-window head-start (skipped ids) applies and marks the holes seen", () => {
    // 1..4 never arrive, 5 does: apply, and 1..4 become seen so a late page
    // covering them dedups instead of re-applying.
    const st = newStreamState();
    expect(REORDER_WINDOW).toBeGreaterThanOrEqual(5);
    const out = feedFrame(st, frame(5));
    expect(out.action.kind).toBe("applied");
    expect(out.state.lastSeq).toBe(5);
    for (const hole of [1, 2, 3, 4]) expect(out.state.seen.has(hole)).toBe(true);
    // A late page covering the holes is now a duplicate.
    const late = feedFrame(out.state, frame(2));
    expect(late.action.kind).toBe("duplicate");
    expect(late.apply).toBe(false);
  });

  it("sliding the window drops ids that leave it", () => {
    let st = newStreamState();
    // Jump the cursor by the full window: in-window by the > boundary (not a gap).
    const jump = REORDER_WINDOW;
    st = feedFrame(st, frame(jump)).state;
    expect(st.seen.has(jump)).toBe(true);
    // Id 1 is still in-window after exactly one jump (prune threshold = 1).
    expect(st.seen.has(1)).toBe(true);
    // One more contiguous frame slides the window: threshold becomes 2.
    st = feedFrame(st, frame(jump + 1)).state;
    expect(st.seen.has(1)).toBe(false);
    expect(st.seen.has(2)).toBe(true);
    expect(st.seen.has(jump + 1)).toBe(true);
  });
});

describe("feedFrame — gap / recreated stream (§16.3 resync)", () => {
  it("a jump beyond the reorder window resyncs from the anchor, never applies", () => {
    const st = newStreamState();
    const out = feedFrame(st, frame(REORDER_WINDOW + 1));
    expect(out.action.kind).toBe("resync");
    const resync = out.action as ResyncAction; // narrowed: kind === "resync"
    expect(resync.reason).toBe("gap");
    expect(resync.anchor).toBe(0);
    expect(out.apply).toBe(false);
    expect(out.state.resyncs).toBe(1);
  });

  it("repeated gaps accumulate resync diagnostics without advancing the cursor", () => {
    let st = newStreamState();
    for (let i = 0; i < 3; i++) {
      const out = feedFrame(st, frame(REORDER_WINDOW + 1));
      expect(out.state.lastSeq).toBe(0); // cursor never advances on a gap
      st = out.state;
    }
    expect(st.resyncs).toBe(3);
  });

  it("a recreated stream (history wiped, low seq re-emitted) is a duplicate, not a crash", () => {
    const st = resumedStreamState(500);
    // Server recreated the stream; seq restarted at 1. 1 <= 500 → duplicate.
    // The client keeps its cursor until the next genuine gap triggers resync.
    const out = feedFrame(st, frame(1));
    expect(out.action.kind).toBe("duplicate");
    expect(out.apply).toBe(false);
  });
});

describe("feedPage — catch-up pages", () => {
  it("folds an ordered page and returns only the new frames to apply", () => {
    const st = resumedStreamState(10);
    const out = feedPage(st, [frame(11), frame(12), frame(13)]);
    expect(out.resync).toBeNull();
    expect(out.applied.map((f) => f.room_seq)).toEqual([11, 12, 13]);
    expect(out.state.lastSeq).toBe(13);
  });

  it("skips duplicate frames inside a page (re-delivery of an early page)", () => {
    const st = resumedStreamState(9);
    const out = feedPage(st, [frame(9), frame(10), frame(11)]);
    expect(out.resync).toBeNull();
    expect(out.applied.map((f) => f.room_seq)).toEqual([10, 11]);
  });

  it("aborts on a mid-page gap, keeping the valid prefix for the caller", () => {
    const st = resumedStreamState(10);
    const out = feedPage(st, [frame(11), frame(100)]);
    expect(out.resync?.kind).toBe("resync");
    expect((out.resync as ResyncAction).anchor).toBe(11); // resume from the last contiguous seq
    // The prefix below the gap stays valid for the cache upsert (dedup-safe).
    expect(out.applied.map((f) => f.room_seq)).toEqual([11]);
  });

  it("an empty page is a no-op", () => {
    const st = newStreamState();
    const out = feedPage(st, []);
    expect(out.applied).toEqual([]);
    expect(out.resync).toBeNull();
    expect(out.state.lastSeq).toBe(0);
  });

  it("replay after resync never double-applies the prefix (upstream dedup contract)", () => {
    const st = resumedStreamState(10);
    const page = feedPage(st, [frame(11), frame(100)]);
    expect(page.resync).not.toBeNull();
    // Replay from anchor 11: 11 is now a duplicate (cursor advanced to 11).
    const replay = feedPage(page.state, [frame(11), frame(12)]);
    expect(replay.resync).toBeNull();
    expect(replay.applied.map((f) => f.room_seq)).toEqual([12]); // only the NEW one
  });
});
