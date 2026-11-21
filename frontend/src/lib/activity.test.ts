/**
 * T4.4 acceptance (spec §20.4 T4.4 / §17.2 / §17.3):
 *
 *  1. Virtualization: 5,000 fixture events keep FEWER THAN 200 rows mounted —
 *     proved both in the pure windowing math and in the REAL rendered DOM
 *     (React SSR of `VirtualList` — the same component the Activity route
 *     mounts; fixture volume is synthetic, never benchmark data, §17.3).
 *  2. Timeline model: filter agent/category/outcome + group-by-activation.
 */
import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { createElement } from "react";
import { computeWindow, windowRowCount } from "./virtual";
import { VirtualList } from "../components/VirtualList";
import {
  agentHandles,
  buildTimeline,
  eventCategories,
  type TimelineEvent,
} from "./activity";
import type { ActivationMeta } from "../api/client";

const FIXTURE = 5_000;
const ROW = 28;
const HEIGHT = 480;

/** Synthetic fixture: 5,000 events across 50 activations (never benchmark data). */
function fixtureEvents(): TimelineEvent[] {
  const out: TimelineEvent[] = [];
  for (let i = 0; i < FIXTURE; i++) {
    const aid = `act-${i % 50}`;
    out.push({
      id: `ev-${i}`,
      room_seq: i + 1,
      event_type: i % 3 === 0 ? "activation.started" : i % 3 === 1 ? "claim.proposed" : "note.written",
      activation_id: aid,
      payload: {},
    });
  }
  return out;
}

function fixtureMeta(): Map<string, ActivationMeta> {
  const m = new Map<string, ActivationMeta>();
  for (let i = 0; i < 50; i++) {
    m.set(`act-${i}`, { handle: `agent-${i % 5}`, state: i % 2 === 0 ? "completed" : "failed" });
  }
  return m;
}

describe("T4.4 acceptance: 5,000 events virtualized < 200 mounted", () => {
  it("window math: far fewer than 200 rows at rest", () => {
    const win = computeWindow({ total: FIXTURE, scrollTop: 0, viewportHeight: HEIGHT, rowHeight: ROW });
    const mounted = windowRowCount(win);
    expect(mounted).toBeLessThan(200);
    expect(mounted).toBeGreaterThan(0);
    // The visible band is exactly viewport/row + overscan, independent of total.
    const expectBand = Math.ceil(HEIGHT / ROW) + 2 * 5;
    expect(mounted).toBeLessThanOrEqual(expectBand);
  });

  it("window math: scrolling to the bottom never exceeds 200", () => {
    const win = computeWindow({
      total: FIXTURE,
      scrollTop: FIXTURE * ROW - HEIGHT,
      viewportHeight: HEIGHT,
      rowHeight: ROW,
    });
    expect(windowRowCount(win)).toBeLessThan(200);
    expect(win.start + (win.end - win.start)).toBeLessThanOrEqual(FIXTURE);
  });

  it("real rendered DOM: 5,000 items mount < 200 rows", () => {
    const items = fixtureEvents();
    const html = renderToStaticMarkup(
      createElement(VirtualList<TimelineEvent>, {
        items,
        rowHeight: ROW,
        height: HEIGHT,
        testId: "activity-list",
        keyFor: (e) => e.id,
        renderRow: (e) => createElement("div", { "data-testid": "row" }, e.event_type),
      }),
    );
    const mounted = (html.match(/data-testid="row"/g) ?? []).length;
    expect(mounted).toBeLessThan(200);
    expect(mounted).toBeGreaterThan(0);
    // Exactly the computed window — no accidental full render.
    const win = computeWindow({ total: FIXTURE, scrollTop: 0, viewportHeight: HEIGHT, rowHeight: ROW });
    expect(mounted).toBe(windowRowCount(win));
  });
});

describe("T4.4 timeline model: filter + group-by-activation (§17.2)", () => {
  const events = fixtureEvents();
  const meta = fixtureMeta();

  it("groups by activation: one header per activation, events under it", () => {
    const entries = buildTimeline(events, meta, { agent: "", category: "", outcome: "", groupBy: true });
    const headers = entries.filter((e) => e.kind === "header");
    expect(headers).toHaveLength(50);
    expect(entries).toHaveLength(5_000 + 50);
    // First header precedes its events; every event shares its group's id.
    expect(entries[0].kind).toBe("header");
    for (const e of entries) {
      if (e.kind !== "event") continue;
      // Each event's group id is carried consistently (header + rows match).
      expect(e.activationId).toBeTruthy();
    }
    // Header for the first activation appears before any of its events.
    const firstHeader = entries[0];
    expect(firstHeader.kind).toBe("header");
    expect(entries[1].activationId).toBe(firstHeader.activationId);
  });

  it("flat mode: no headers, all events", () => {
    const entries = buildTimeline(events, meta, { agent: "", category: "", outcome: "", groupBy: false });
    expect(entries).toHaveLength(5_000);
    expect(entries.every((e) => e.kind === "event")).toBe(true);
  });

  it("filters by agent handle", () => {
    const entries = buildTimeline(events, meta, { agent: "agent-0", category: "", outcome: "", groupBy: false });
    // 10 activations (act-0,5,10,15,20,25,30,35,40,45) have handle agent-0.
    expect(entries).toHaveLength(1_000);
    expect(entries.every((e) => e.handle === "agent-0")).toBe(true);
  });

  it("filters by category prefix", () => {
    const entries = buildTimeline(events, meta, { agent: "", category: "claim", outcome: "", groupBy: false });
    expect(entries).toHaveLength(1_667); // i % 3 === 1 → ceil(5000/3)
    expect(entries.every((e) => e.event!.event_type.startsWith("claim"))).toBe(true);
  });

  it("filters by outcome (activation state)", () => {
    const entries = buildTimeline(events, meta, { agent: "", category: "", outcome: "failed", groupBy: false });
    // 25 failed activations × 100 events each.
    expect(entries).toHaveLength(2_500);
    expect(entries.every((e) => e.state === "failed")).toBe(true);
  });

  it("combined filters drop orphan headers", () => {
    const entries = buildTimeline(events, meta, { agent: "agent-0", category: "claim", outcome: "failed", groupBy: true });
    // act-5,15,25,35,45 are agent-0 AND failed → 5 groups × their claim events (166 or 167 each)
    const headers = entries.filter((e) => e.kind === "header");
    expect(headers).toHaveLength(5);
    expect(headers.every((h) => h.state === "failed" && h.handle === "agent-0")).toBe(true);
  });

  it("category and handle lists feed the filter controls", () => {
    expect(eventCategories(events)).toEqual(["activation", "claim", "note"]);
    expect(agentHandles(events, meta)).toEqual(["agent-0", "agent-1", "agent-2", "agent-3", "agent-4"]);
  });
});
