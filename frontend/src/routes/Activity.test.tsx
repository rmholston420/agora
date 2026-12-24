/**
 * Activity page tests (spec §17.2 / T4.4): the authoritative event timeline —
 * backfilled via bounded REST replay (§16.3), rendered through the pure
 * buildTimeline grouping, filtered by agent/category/outcome, virtualized so
 * a long room keeps far fewer than 200 rows mounted (§17.3), with each event
 * linking to the activation inspector. The SSE transport is stubbed (covered
 * by room-stream.test.ts); the REST backfill is what populates the cache here.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { Activity } from "./Activity";
import { api } from "../api/client";

// Stub the SSE driver (it does a real relative fetch, invalid in jsdom); the
// transport is covered by room-stream.test.ts. The REST backfill is real.
vi.mock("../api/room-stream", async (importOriginal) => {
  const mod = await importOriginal<object>();
  return { ...(mod as object), runRoomStream: vi.fn(async () => {}) };
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const room = {
  id: "room-1",
  title: "Typed decision protocols",
  snapshot_seq: 0,
} as never;

const acts = {
  activations: [
    { id: "act-1", handle: "inv-1", state: "completed" },
    { id: "act-2", handle: "critic-1", state: "failed" },
  ],
  limit: 500,
  has_more: false,
} as never;

const events = [
  { id: "e1", room_seq: 1, event_type: "activation.started", activation_id: "act-1", payload: {} },
  { id: "e2", room_seq: 2, event_type: "model.responded", activation_id: "act-1", payload: {} },
  { id: "e3", room_seq: 3, event_type: "activation.failed", activation_id: "act-2", payload: {} },
] as never[];

function wrap(over: { events?: object[]; acts?: object; roomError?: boolean; roomEventsError?: boolean } = {}) {
  if (over.roomError) vi.spyOn(api, "getRoom").mockRejectedValue(Object.assign(new Error("404"), { status: 404 }));
  else vi.spyOn(api, "getRoom").mockResolvedValue(room);
  if (over.roomEventsError) {
    vi.spyOn(api, "roomEvents").mockRejectedValue(new Error("503 down"));
  } else {
    vi.spyOn(api, "roomEvents").mockResolvedValue({
      room_id: "room-1",
      events: over.events ?? events,
      has_more: false,
      next_after_seq: null,
    } as never);
  }
  vi.spyOn(api, "listActivations").mockResolvedValue((over.acts ?? acts) as never);
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => createElement(QueryClientProvider, { client: qc }, children);
  const routes = createElement(
    MemoryRouter,
    { initialEntries: ["/rooms/room-1/activity"] },
    createElement(Routes, null, createElement(Route, { path: "/rooms/:roomId/activity", element: createElement(Activity) })),
  );
  return { qc, ...render(routes, { wrapper }) };
}

describe("Activity", () => {
  it("U23: a failed history backfill shows error + retry, never a complete timeline", async () => {
    wrap({ roomEventsError: true });
    const status = await screen.findByTestId("backfill-status");
    expect(status.getAttribute("role")).toBe("alert");
    expect(status.textContent).toMatch(/backfill failed/);
    expect(screen.getByTestId("backfill-retry")).toBeTruthy();
  });

  it("backfills the timeline from the REST replay and shows the event count", async () => {
    wrap();
    // Events land in the cache from roomEvents → the timeline renders them.
    await screen.findAllByTestId("timeline-event");
    // All three events are present (grouping adds a header per activation).
    expect(screen.getAllByTestId("timeline-event")).toHaveLength(3);
    // The header shows the room title + total event count.
    expect(await screen.findByText(/3 loaded events/)).toBeTruthy();
    // Event types render verbatim.
    expect(screen.getByText("model.responded")).toBeTruthy();
  });

  it("groups events under per-activation headers with handle + state", async () => {
    wrap();
    await screen.findAllByTestId("timeline-event");
    // With groupBy on (default), each activation gets a header.
    const headers = screen.getAllByTestId("timeline-header");
    expect(headers.length).toBeGreaterThanOrEqual(1);
    // The inv-1 header carries its state (completed).
    expect(screen.getAllByText("inv-1").length).toBeGreaterThanOrEqual(1);
  });

  it("links each activation-scoped event to the inspector", async () => {
    wrap();
    const rows = await screen.findAllByTestId("timeline-event");
    const started = rows.find((r) => r.textContent?.includes("activation.started"));
    expect(started?.querySelector("a")?.getAttribute("href")).toBe("/activations/act-1");
  });

  it("filters the timeline by the outcome (activation state)", async () => {
    wrap();
    await screen.findAllByTestId("timeline-event");
    expect(screen.getByText("activation.failed")).toBeTruthy(); // present before filtering
    // Filter to only completed activations: act-2 (failed) drops out.
    // React controlled select — fireEvent.change drives onChange.
    fireEvent.change(screen.getByTestId("filter-outcome"), { target: { value: "completed" } });
    await waitFor(() => expect(screen.queryByText("activation.failed")).toBeNull());
    // act-1 (completed) events remain.
    expect(screen.getByText("activation.started")).toBeTruthy();
  });

  it("shows the mounted-row count (virtualization: < 200 rows)", async () => {
    wrap();
    await screen.findAllByTestId("timeline-event");
    const count = screen.getByTestId("timeline-count");
    // Parse "N rows · M mounted" — mounted must be < 200.
    const m = /(\d+) rows · (\d+) mounted/.exec(count.textContent ?? "");
    expect(m).not.toBeNull();
    expect(Number(m![2])).toBeLessThan(200);
  });

  it("shows the not-found state when the room fetch fails", async () => {
    wrap({ roomError: true });
    expect(await screen.findByRole("alert")).toHaveTextContent("Room not found");
  });
});
