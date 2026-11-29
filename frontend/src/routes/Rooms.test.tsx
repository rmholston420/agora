/**
 * Rooms list tests (T4.2): the server-state table renders room rows (title /
 * mode / status / seq) with links into room detail, plus the empty and
 * error states.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { Rooms } from "./Rooms";
import { api } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const rooms = [
  {
    id: "room-1",
    title: "Typed decision protocols",
    topic: null,
    mode: "debate",
    status: "running",
    control_epoch: 1,
    last_seq: 42,
    snapshot_seq: 42,
    active_run_id: "run-1",
  },
  {
    id: "room-2",
    title: "Local inference cost",
    topic: null,
    mode: "research",
    status: "idle",
    control_epoch: 0,
    last_seq: 0,
    snapshot_seq: 0,
    active_run_id: null,
  },
] as never[];

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const el = createElement(
    QueryClientProvider,
    { client: qc },
    createElement(
      MemoryRouter,
      null,
      createElement(
        Routes,
        null,
        createElement(Route, { path: "/", element: createElement(Rooms) }),
      ),
    ),
  );
  return { qc, ...render(el) };
}

const page = (rows: never[]) => ({
  rooms: rows,
  limit: 50,
  next_cursor: null,
  has_more: false,
});

describe("Rooms", () => {
  it("renders one row per room with title, mode, status and seq", async () => {
    vi.spyOn(api, "listRooms").mockResolvedValue(page(rooms));
    wrap();
    const first = await screen.findByTestId("room-room-1");
    expect(first).toHaveTextContent("Typed decision protocols");
    expect(screen.getByTestId("room-room-2")).toHaveTextContent("Local inference cost");
    expect(screen.getByTestId("room-status-room-1")).toHaveTextContent("running");
    expect(screen.getByTestId("room-status-room-2")).toHaveTextContent("idle");
    // The rows carry the seq column and a link into the room.
    expect(screen.getByTestId("rooms-list").textContent).toContain("42");
    expect(first.getAttribute("href")).toBe("/rooms/room-1");
  });

  it("shows the empty state when there are no rooms", async () => {
    vi.spyOn(api, "listRooms").mockResolvedValue(page([]));
    wrap();
    expect(await screen.findByText("No rooms yet.")).toBeTruthy();
    expect(screen.queryByTestId("rooms-list")).toBeNull();
  });

  it("shows an error alert when the fetch fails", async () => {
    vi.spyOn(api, "listRooms").mockRejectedValue(Object.assign(new Error("500"), { status: 500 }));
    wrap();
    expect(await screen.findByTestId("rooms-error")).toHaveTextContent("Failed to load rooms");
  });

  it("exposes the New room entry point", async () => {
    vi.spyOn(api, "listRooms").mockResolvedValue(page(rooms));
    wrap();
    const link = await screen.findByTestId("new-room");
    expect(link.getAttribute("href")).toBe("/rooms/new");
  });

  it("offers Load more when has_more and appends the next page", async () => {
    const page2 = [
      {
        id: "room-3",
        title: "Page two room",
        topic: null,
        mode: "research",
        status: "idle",
        control_epoch: 0,
        last_seq: 1,
        snapshot_seq: 1,
        active_run_id: null,
      },
    ] as never[];
    let call = 0;
    vi.spyOn(api, "listRooms").mockImplementation(async (_q, opts) => {
      call += 1;
      if (!opts?.cursor) {
        // first page: has_more true, cursor for page two
        return { rooms, limit: 50, next_cursor: "cur-2", has_more: true };
      }
      return { rooms: page2, limit: 50, next_cursor: null, has_more: false };
    });
    wrap();
    await screen.findByTestId("room-room-1");
    const btn = screen.getByTestId("rooms-load-more");
    expect(btn).toHaveTextContent("Load more");
    await btn.click();
    // page two appended
    expect(await screen.findByTestId("room-room-3")).toHaveTextContent("Page two room");
    expect(screen.getByTestId("room-room-1")).toBeTruthy();
    // has_more now false -> the control disappears
    await vi.waitFor(() => expect(screen.queryByTestId("rooms-load-more")).toBeNull());
    expect(call).toBe(2);
  });

  it("hides Load more when has_more is false", async () => {
    vi.spyOn(api, "listRooms").mockResolvedValue(page(rooms));
    wrap();
    await screen.findByTestId("room-room-1");
    expect(screen.queryByTestId("rooms-load-more")).toBeNull();
  });
});
