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
});
