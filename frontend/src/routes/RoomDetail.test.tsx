/**
 * RoomDetail tests (T4.2 / T4.3 / T4.5): the room integration page — header
 * (title/mode/status/phase), members, frame, the live stream + event log,
 * the operator composer (§17.1 message/nudge), the §16.3 stream seeding, and
 * the room-not-found state. Sub-component data (forum/claims/agents) is
 * mocked at the API boundary so the page's wiring is what's under test.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { RoomDetail } from "./RoomDetail";
import { api } from "../api/client";
import { useUiStore } from "../stores/ui";
// The stream driver does a real relative fetch (invalid in jsdom); the SSE
// transport is covered by room-stream.test.ts / useRoomStream.test.ts. Stub it
// here so the PAGE wiring (header/members/composer/invalidation) is what's
// under test. The hook stays real — it just never opens a socket.
vi.mock("../api/room-stream", async (importOriginal) => {
  const mod = await importOriginal<object>();
  return { ...(mod as object), runRoomStream: vi.fn(async () => {}) };
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  useUiStore.getState().setExpertMode(false);
});

const room = {
  id: "room-1",
  title: "Typed decision protocols",
  topic: "Should agents route via typed decision protocols?",
  mode: "debate",
  status: "running",
  control_epoch: 1,
  last_seq: 10,
  snapshot_seq: 10,
  active_run_id: "run-1",
  step_permit: null,
  members: [
    { id: "m1", agent_id: "a1", protocol_role: "independent", initial_stance: "pro", handle: "inv-1" },
    { id: "m2", agent_id: "a2", protocol_role: "synthesizer", initial_stance: null, handle: "synth" },
  ],
  frame: { question: "Should agents route via typed decision protocols?", scope: "routing" },
  frame_by: "operator",
  created_at: "2026-11-23T10:00:00Z",
  updated_at: "2026-11-23T10:00:00Z",
} as object;

const run = {
  id: "run-1",
  room_id: "room-1",
  state: "active",
  phase: "CROSS_EXAM",
  round: 2,
  config_snapshot: {},
  budget: { max_activations: 10 },
  spent: { max_activations: 3 },
  reserved: { max_activations: 2 },
} as never;

const runSummary = {
  run_id: "run-1",
  room_id: "room-1",
  final: false,
  state: "active",
  phase: "CROSS_EXAM",
  stop_reason: null,
  started_at: "2026-11-23T10:00:00Z",
  ended_at: null,
  budget: { max_activations: 10 },
  spent: { max_activations: 3 },
  reserved: { max_activations: 2 },
  attempts: { total: 7, outcomes: { ok: 6, invalid_output: 1 } },
  tools: { accepted: 4, rejected: 1 },
  gpu: { available: false, sample_count: 0, peak_temp_c: null, thermal_holds: [] },
  thermal_hold_active: false,
  interrupted_usage: { ok: 6, invalid_output: 1 },
} as never;

function mockPage(over: { room?: object; runError?: boolean } = {}) {
  vi.spyOn(api, "getRoom").mockResolvedValue((over.room ?? room) as never);
  if (over.runError) vi.spyOn(api, "getRun").mockRejectedValue(new Error("404"));
  else vi.spyOn(api, "getRun").mockResolvedValue(run);
  vi.spyOn(api, "getGlobalState").mockResolvedValue({ scheduling_hold: false, kill_generation: 0, thermal_hold: false });
  vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "room-1", threads: [] });
  vi.spyOn(api, "listClaims").mockResolvedValue({ room_id: "room-1", items: [], next_cursor: null, has_more: false });
  vi.spyOn(api, "listAgents").mockResolvedValue([]);
  vi.spyOn(api, "getRunSummary").mockResolvedValue(runSummary);
}

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => createElement(QueryClientProvider, { client: qc }, children);
  // GUI redesign P4: these tests exercise the operator surfaces (frame JSON,
  // raw event stream), which live in Expert mode — opt in explicitly.
  useUiStore.getState().setExpertMode(true);
  const routes = createElement(
    MemoryRouter,
    { initialEntries: ["/rooms/room-1"] },
    createElement(Routes, null, createElement(Route, { path: "/rooms/:roomId", element: createElement(RoomDetail) })),
  );
  const { ...r } = render(routes, { wrapper });
  return { qc, ...r };
}

function wrapAt(path: string, expert = false) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => createElement(QueryClientProvider, { client: qc }, children);
  useUiStore.getState().setExpertMode(expert);
  const routes = createElement(
    MemoryRouter,
    { initialEntries: [path] },
    createElement(
      Routes,
      null,
      createElement(Route, { path: "/rooms/:roomId", element: createElement(RoomDetail) }),
      createElement(Route, { path: "/rooms/:roomId/*", element: createElement(RoomDetail) }),
    ),
  );
  return render(routes, { wrapper });
}

describe("RoomDetail", () => {
  it("renders the room header (title, mode, status, phase, run id)", async () => {
    mockPage();
    wrap();
    expect(await screen.findByText("Typed decision protocols")).toBeTruthy();
    expect(screen.getByTestId("room-mode")).toHaveTextContent("debate");
    expect(screen.getByTestId("room-detail-status")).toHaveTextContent("running");
    // The active run's phase/round surface once the run query resolves.
    expect(await screen.findByTestId("room-phase")).toHaveTextContent("CROSS_EXAM");
    expect(screen.getByTestId("room-run-id")).toHaveTextContent("run-1");
  });

  it("renders the members with role + stance", async () => {
    mockPage();
    wrap();
    // The <ul> renders before the room query resolves; wait for an actual
    // member (proof the members array landed from the room payload).
    expect(await screen.findByTestId("member-independent")).toHaveTextContent("inv-1");
    expect(screen.getByTestId("member-independent")).toHaveTextContent("pro");
    expect(screen.getByTestId("member-synthesizer")).toHaveTextContent("synth");
  });

  it("renders the frame JSON when a frame exists", async () => {
    mockPage();
    wrap();
    const frame = await screen.findByTestId("room-frame");
    expect(frame.textContent).toContain("typed decision protocols");
  });

  it("shows the waiting-for-events state before the stream has data", async () => {
    mockPage();
    wrap();
    await screen.findByTestId("event-log");
    // No stream events yet (we did not open a stream): the log says waiting.
    expect(screen.getByText(/waiting for events/)).toBeTruthy();
    // The stream status is surfaced.
    expect(screen.getByTestId("stream-status")).toBeTruthy();
  });

  it("renders the G6 run-summary card (live state, model-call/tool counts)", async () => {
    mockPage();
    wrap();
    const card = await screen.findByTestId("run-summary");
    expect(card).toHaveTextContent("Run summary");
    // Live (non-terminal) marker + acknowledged state.
    expect(card).toHaveTextContent("live");
    expect(screen.getByTestId("run-summary-state")).toHaveTextContent("active");
    // Model-call + tool counts from the ledger.
    expect(screen.getByTestId("run-summary-facts")).toHaveTextContent("model calls 7");
    expect(screen.getByTestId("run-summary-facts")).toHaveTextContent("1 invalid");
    expect(screen.getByTestId("run-summary-facts")).toHaveTextContent("4 accepted · 1 rejected");
    // GPU not sampled (no rows) — honest "not sampled", never fabricated.
    expect(screen.getByTestId("run-summary-facts")).toHaveTextContent("not sampled");
  });

  it("sends a message via the operator composer (roomCommand 'message')", async () => {
    mockPage();
    const command = vi.spyOn(api, "roomCommand").mockResolvedValue({} as never);
    wrap();
    const ta = await screen.findByTestId("composer-text");
    fireEvent.change(ta, { target: { value: "Please focus on cost." } });
    fireEvent.click(screen.getByTestId("composer-send"));
    await waitFor(() => expect(command).toHaveBeenCalledWith("room-1", "message", { message: "Please focus on cost." }));
    // Acknowledged state surfaces and the composer clears.
    await screen.findByTestId("composer-state");
    expect(screen.getByTestId("composer-text")).toHaveValue("");
  });

  it("U22: a double-click while a send is in flight issues one command, not two", async () => {
    mockPage();
    let resolve!: (v: never) => void;
    const command = vi.spyOn(api, "roomCommand").mockImplementation(() => new Promise((res) => { resolve = res; }));
    wrap();
    const ta = await screen.findByTestId("composer-text");
    fireEvent.change(ta, { target: { value: "Focus on cost." } });
    const sendBtn = screen.getByTestId("composer-send");
    fireEvent.click(sendBtn);
    fireEvent.click(sendBtn); // second click before the first resolves
    await waitFor(() => expect(command).toHaveBeenCalledTimes(1));
    expect(sendBtn).toBeDisabled();
    resolve({} as never);
    await screen.findByTestId("composer-state");
  });

  it("disables nudge when there is no active run", async () => {
    mockPage({ room: { ...room, active_run_id: null } });
    wrap();
    await screen.findByTestId("composer-text");
    expect(screen.getByTestId("composer-nudge")).toBeDisabled();
    // ...and the run id shows none.
    expect(screen.getByTestId("room-run-id")).toHaveTextContent("none");
  });

  it("shows a not-found alert when the room fetch fails", async () => {
    vi.spyOn(api, "getRoom").mockRejectedValue(Object.assign(new Error("404"), { status: 404 }));
    wrap();
    expect(await screen.findByRole("alert")).toHaveTextContent("Discussion not found");
  });

  it("GUI redesign P4: the plain view hides operator surfaces but keeps forum/composer", async () => {
    mockPage();
    wrap(); // expert mode ON from the harness…
    useUiStore.getState().setExpertMode(false); // …now switch to plain
    await screen.findByTestId("room-detail-status");
    // The plain (non-technical) view keeps the human surfaces…
    expect(screen.getByTestId("room-members")).toBeTruthy();
    expect(screen.getByTestId("forum")).toBeTruthy();
    expect(screen.getByTestId("composer-text")).toBeTruthy();
    // …and hides the operator-jargon internals (no rerender needed — the
    // store subscription updates the page in place).
    await waitFor(() => expect(screen.queryByTestId("event-log")).toBeNull());
    expect(screen.queryByTestId("room-frame")).toBeNull();
    expect(screen.queryByTestId("run-summary")).toBeNull();
  });

  it("U05: with no active run, the newest historical run's result is recoverable", async () => {
    vi.spyOn(api, "getRoom").mockResolvedValue({ ...room, active_run_id: null, status: "idle" } as never);
    vi.spyOn(api, "listRoomRuns").mockResolvedValue([
      { id: "run-old", room_id: "room-1", state: "completed", phase: "DONE", round: 3, kind: "research_protocol", started_at: null, ended_at: null, stop_reason: null, created_at: "2026-11-23T10:00:00Z" },
    ] as never);
    vi.spyOn(api, "getRunSummary").mockResolvedValue(runSummary);
    vi.spyOn(api, "getGlobalState").mockResolvedValue({ scheduling_hold: false, kill_generation: 0, thermal_hold: false });
    vi.spyOn(api, "listThreads").mockResolvedValue({ room_id: "room-1", threads: [] });
    vi.spyOn(api, "listClaims").mockResolvedValue({ room_id: "room-1", items: [], next_cursor: null, has_more: false });
    vi.spyOn(api, "listAgents").mockResolvedValue([]);
    wrapAt("/rooms/room-1/notebook");
    // SynthesisNotebook mounts for run-old (its synthesis fetch is left
    // unmocked, so it shows pending/error — the point is the run is chosen).
    await waitFor(() => expect(screen.queryByTestId("notebook-empty")).toBeNull());
  });

  it("U25: /evidence in plain mode exposes the claim ledger, and /notebook opens results", async () => {
    mockPage();
    vi.spyOn(api, "getRunSynthesis").mockResolvedValue({ partial: true, phase: "SYNTHESIS", stop_reason: "synthesis_fallback", report: { Question: ["q?"] } } as never);
    wrapAt("/rooms/room-1/evidence"); // plain mode (expert=false)
    expect(await screen.findByTestId("room-view")).toHaveAttribute("data-view", "evidence");
    expect(await screen.findByTestId("claim-list")).toBeTruthy();
    cleanup();
    wrapAt("/rooms/room-1/notebook");
    expect(await screen.findByTestId("room-view")).toHaveAttribute("data-view", "notebook");
    expect(await screen.findByTestId("notebook")).toBeTruthy();
  });

  it("U07: governance panels live on Dynamics only; overview keeps forum/composer", async () => {
    mockPage();
    vi.spyOn(api, "getRoom").mockResolvedValue({ ...room, mode: "open_forum" } as never);
    wrapAt("/rooms/room-1");
    await screen.findByTestId("composer-text");
    expect(screen.queryByTestId("sdx-norms")).toBeNull();
    expect(screen.queryByTestId("sdx-norms-loading")).toBeNull();
    cleanup();
    wrapAt("/rooms/room-1/dynamics");
    await screen.findByTestId("room-view");
    await waitFor(() => expect(screen.queryByTestId("sdx-norms-loading")).not.toBeNull());
    expect(screen.queryByTestId("composer-text")).toBeNull();
  });

  it("U25: plain overview keeps the ledger hidden (deep link is what reveals it)", async () => {
    mockPage();
    wrapAt("/rooms/room-1");
    await screen.findByTestId("room-detail-status");
    expect(screen.getByTestId("room-view")).toHaveAttribute("data-view", "overview");
    expect(screen.queryByTestId("claim-list")).toBeNull();
  });
});
