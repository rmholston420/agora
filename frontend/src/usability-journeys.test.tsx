/**
 * U24 usability journeys: the acceptance outcomes as one deterministic,
 * fake-fixture suite. Each test is a task a first-time operator can
 * complete from the UI alone — semantic queries only (roles, labels,
 * testids), no CSS-class or pixel assertions. CI runs this via
 * `pnpm test` (vitest); live suites stay explicitly authorized elsewhere.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { Models } from "./routes/Models";
import { RoomWizard } from "./routes/RoomWizard";
import { RoomDetail } from "./routes/RoomDetail";
import { VirtualList } from "./components/VirtualList";
import { api } from "./api/client";
import { useUiStore } from "./stores/ui";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  localStorage.clear();
  useUiStore.getState().setExpertMode(false);
});
beforeEach(() => localStorage.clear());

function renderWith(path: string, element: ReactNode, route: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(
    createElement(
      MemoryRouter,
      { initialEntries: [path] },
      createElement(Routes, null, createElement(Route, { path: route, element })),
    ),
    { wrapper },
  );
}

const agents = [
  { id: "a1", handle: "inv-1", display_name: "Inv 1", default_role: "investigator" },
  { id: "a2", handle: "aud-1", display_name: "Aud 1", default_role: "auditor" },
  { id: "a3", handle: "syn-1", display_name: "Syn 1", default_role: "synthesizer" },
] as never[];

describe("usability journeys (U24)", () => {
  it("first-use setup: create a profile in the browser, no API or ID typing", async () => {
    vi.spyOn(api, "createModelProfile").mockResolvedValue({ id: "p9", name: "fake-1" } as never);
    vi.spyOn(api, "listProfiles").mockResolvedValue([]);
    renderWith("/models", createElement(Models), "/models");
    fireEvent.change(screen.getByTestId("profile-name"), { target: { value: "fake-1" } });
    fireEvent.change(screen.getByTestId("profile-model-id"), { target: { value: "fake-model" } });
    fireEvent.click(screen.getByTestId("create-profile"));
    expect(await screen.findByTestId("create-profile-success")).toHaveTextContent("fake-1");
  });

  it("failed launch recovery: a 500 keeps the error visible and the draft editable", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    vi.spyOn(api, "createRoom").mockRejectedValue(Object.assign(new Error("boom"), { status: 500 }));
    renderWith("/rooms/new", createElement(RoomWizard), "/rooms/new");
    fireEvent.change(screen.getByTestId("room-title"), { target: { value: "My question" } });
    await waitFor(() =>
      expect(screen.getByTestId("member-agent-0").querySelectorAll("option")).toHaveLength(4),
    );
    fireEvent.change(screen.getByTestId("member-agent-0"), { target: { value: "a1" } });
    fireEvent.change(screen.getByTestId("member-agent-1"), { target: { value: "a2" } });
    fireEvent.change(screen.getByTestId("member-agent-2"), { target: { value: "a3" } });
    fireEvent.click(screen.getByTestId("create-room"));
    const err = await screen.findByTestId("create-error");
    expect(err.getAttribute("role")).toBe("alert");
    expect(err.textContent).toMatch(/server reported an error \(500\)/);
    expect(screen.getByTestId("room-title")).toHaveValue("My question");
  });

  it("completed-result reload: a finished run is reachable after the room goes idle", async () => {
    const idleRoom = {
      id: "room-1", title: "T", topic: "Q", mode: "debate", status: "idle",
      control_epoch: 1, last_seq: 0, snapshot_seq: 0, active_run_id: null,
      step_permit: null, members: [], frame: { question: "Q", scope: "s" },
      frame_by: "operator", created_at: "2026-11-23T10:00:00Z", updated_at: "2026-11-23T10:00:00Z",
    } as never;
    vi.spyOn(api, "getRoom").mockResolvedValue(idleRoom);
    vi.spyOn(api, "listRoomRuns").mockResolvedValue([
      { id: "run-old", room_id: "room-1", state: "completed", phase: "synthesis", round: 3, kind: "debate", started_at: null, ended_at: null, stop_reason: null, created_at: "2026-11-23T10:00:00Z" },
    ] as never);
    vi.spyOn(api, "getRun").mockResolvedValue({ id: "run-old", room_id: "room-1", state: "completed", phase: "synthesis", round: 3 } as never);
    vi.spyOn(api, "getGlobalState").mockResolvedValue({ scheduling_hold: false, kill_generation: 0, thermal_hold: false });
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "room-1", threads: [] });
    vi.spyOn(api, "listClaims").mockResolvedValue({ room_id: "room-1", items: [], next_cursor: null, has_more: false });
    vi.spyOn(api, "listAgents").mockResolvedValue([]);
    vi.spyOn(api, "getRunSummary").mockResolvedValue({ run_id: "run-old", phase: "synthesis", round: 3 } as never);
    vi.spyOn(api, "getRunSynthesis").mockResolvedValue({ partial: true, phase: "SYNTHESIS", stop_reason: "synthesis_fallback", report: { Question: ["q?"] } } as never);
    renderWith("/rooms/room-1/notebook", createElement(RoomDetail), "/rooms/:roomId/*");
    await screen.findByTestId("notebook");
    expect(screen.queryByTestId("notebook-empty")).toBeNull();
  });

  it("evidence navigation: the /evidence deep link opens the claim ledger in plain mode", async () => {
    vi.spyOn(api, "getRoom").mockResolvedValue({
      id: "room-1", title: "T", topic: "Q", mode: "debate", status: "running",
      control_epoch: 1, last_seq: 0, snapshot_seq: 0, active_run_id: "run-1",
      step_permit: null, members: [], frame: { question: "Q", scope: "s" },
      frame_by: "operator", created_at: "2026-11-23T10:00:00Z", updated_at: "2026-11-23T10:00:00Z",
    } as never);
    vi.spyOn(api, "listRoomRuns").mockResolvedValue([]);
    vi.spyOn(api, "getRun").mockResolvedValue({ id: "run-1", room_id: "room-1", state: "running", phase: "forum", round: 1 } as never);
    vi.spyOn(api, "getGlobalState").mockResolvedValue({ scheduling_hold: false, kill_generation: 0, thermal_hold: false });
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "room-1", threads: [] });
    vi.spyOn(api, "listClaims").mockResolvedValue({ room_id: "room-1", items: [], next_cursor: null, has_more: false });
    vi.spyOn(api, "listAgents").mockResolvedValue([]);
    vi.spyOn(api, "getRunSummary").mockResolvedValue({ run_id: "run-1", phase: "forum", round: 1 } as never);
    renderWith("/rooms/room-1/evidence", createElement(RoomDetail), "/rooms/:roomId/*");
    expect(await screen.findByTestId("claim-list")).toBeTruthy();
  });

  it("keyboard operation: a virtual list is navigable without a pointer", async () => {
    const items = Array.from({ length: 200 }, (_, i) => `row-${i}`);
    render(
      createElement(VirtualList<string>, {
        items,
        rowHeight: 20,
        height: 100,
        overscan: 0,
        keyFor: (item: string) => item,
        renderRow: (item: string) => createElement("span", { "data-testid": item }, item),
        testId: "journey-list",
      }),
    );
    const list = screen.getByTestId("journey-list");
    expect(list.getAttribute("role")).toBe("region");
    fireEvent.keyDown(list, { key: "End" });
    expect(screen.getByTestId("journey-list-position")).toHaveTextContent("Row 196 of 200");
    fireEvent.keyDown(list, { key: "Home" });
    expect(screen.getByTestId("journey-list-position")).toHaveTextContent("Row 1 of 200");
  });
});
