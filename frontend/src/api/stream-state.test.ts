/**
 * stream-state reducer tests (T4.1, §16.3 steps 4–8): the gap / duplicate /
 * recreated-stream guarantees that the live SSE hook relies on. Pure — no
 * server, no browser.
 *
 * The cursor is contiguous: only seq == lastSeq + 1 applies. Any jump is a
 * gap (resync, cursor untouched), so a missing event that arrives late is
 * applied on replay rather than rejected as a duplicate.
 */
import { describe, expect, it } from "vitest";
import {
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
  it("starts at seq 0 with no resyncs", () => {
    const st = newStreamState();
    expect(st.lastSeq).toBe(0);
    expect(st.resyncs).toBe(0);
  });

  it("resumed state starts at the history cursor", () => {
    const st = resumedStreamState(100);
    expect(st.lastSeq).toBe(100);
    expect(st.resyncs).toBe(0);
  });
});

describe("feedFrame — duplicate case (§16.3 step 4 dedup on room_seq)", () => {
  it("a frame at or below the cursor is a duplicate and never re-applied", () => {
    const st: StreamState = { lastSeq: 5, resyncs: 0 };
    const same = feedFrame(st, frame(5));
    expect(same.action.kind).toBe("duplicate");
    expect(same.apply).toBe(false);
    const older = feedFrame(st, frame(3));
    expect(older.action.kind).toBe("duplicate");
    expect(older.apply).toBe(false);
  });

  it("duplicates do not mutate state (resync count stable)", () => {
    const st: StreamState = { lastSeq: 5, resyncs: 2 };
    const out = feedFrame(st, frame(2));
    expect(out.state.resyncs).toBe(2);
    expect(out.state).toBe(st); // no new object for a no-op
  });
});

describe("feedFrame — contiguous new frame", () => {
  it("contiguous next seq applies and advances the cursor", () => {
    const st = newStreamState();
    const out = feedFrame(st, frame(1));
    expect(out.action).toEqual({ kind: "applied", seq: 1 });
    expect(out.apply).toBe(true);
    expect(out.state.lastSeq).toBe(1);
  });

  it("a jump of even one resyncs instead of skipping ahead", () => {
    // 1..4 never arrive, 5 does: the cursor must NOT advance to 5, and
    // 1..4 must NOT be marked seen — a late page covering them replays.
    const st = newStreamState();
    const out = feedFrame(st, frame(5));
    expect(out.action.kind).toBe("resync");
    expect((out.action as ResyncAction).anchor).toBe(0);
    expect(out.apply).toBe(false);
    expect(out.state.lastSeq).toBe(0);
    const replay = feedPage(out.state, [frame(1), frame(2), frame(3), frame(4), frame(5)]);
    expect(replay.resync).toBeNull();
    expect(replay.applied.map((f) => f.room_seq)).toEqual([1, 2, 3, 4, 5]);
  });
});

describe("feedFrame — gap / recreated stream (§16.3 resync)", () => {
  it("a large jump resyncs from the anchor, never applies", () => {
    const st = newStreamState();
    const out = feedFrame(st, frame(200));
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
      const out = feedFrame(st, frame(200));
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
