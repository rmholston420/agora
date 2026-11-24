/**
 * Activation inspector tests (spec §17.2 / T4.4): the EXACT persisted context
 * (stored content, never a reconstruction — §10.2), the physical model
 * attempts with the invalid→invalid→ok repair chain visible, tool calls,
 * action outcomes (the §18.2 rejection / result_ref surface), and the room
 * events the activation produced. §17.3: all payloads render escaped via
 * <pre> — no dangerouslySetInnerHTML.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ActivationDetail } from "./ActivationDetail";
import { api, type ActivationDetail as ActivationDetailPayload } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap(id: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return {
    qc,
    ...render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/activations/" + id]}>
          <Routes>
            <Route path="/activations/:activationId" element={<ActivationDetail />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    ),
  };
}

function bundle(d: number, repair: number) {
  return {
    id: `cb-${d}-${repair}`,
    decision_number: d,
    repair_number: repair,
    messages: [{ role: "system", content: "You are a debate agent." }],
    request_settings: { temperature: 0.2, max_tokens: 4096 },
    manifest: { retained: 12, truncated: 0 },
    content_hash: "deadbeefcafe1234567890",
    renderer_version: "ctx-3",
    token_count: 2048,
    token_estimate: null,
    created_at: "2026-11-23T10:00:00Z",
  };
}

function call(attempt: number, outcome: string, raw: string | null) {
  return {
    id: `mc-${attempt}`,
    logical_key: `dec:2:attempt:${attempt}`,
    attempt,
    request_id: `req-${attempt}`,
    context_bundle_id: "cb-2-0",
    outcome,
    usage: { input_tokens: 2048, output_tokens: 128 },
    finish_reason: outcome === "ok" ? "stop" : null,
    raw_response: raw,
    started_at: "2026-11-23T10:00:01Z",
    ended_at: "2026-11-23T10:00:03Z",
  };
}

function basePayload(over: Partial<ActivationDetailPayload> = {}): ActivationDetailPayload {
  return {
    activation: {
      id: "act-1",
      room_id: "room-1",
      run_id: "run-1",
      agent_id: "agent-1",
      handle: "deb-inv-1",
      epoch: 3,
      phase_generation: 4,
      state: "completed",
      decision_counter: 2,
      model_calls: 3,
      context_bundles: 2,
      error: null,
      started_at: "2026-11-23T10:00:00Z",
      ended_at: "2026-11-23T10:00:05Z",
      created_at: "2026-11-23T10:00:00Z",
    },
    run: { id: "run-1", state: "active", phase: "CROSS_EXAM", phase_generation: 4, round: 2 },
    context_bundles: [bundle(2, 0), bundle(2, 1)],
    model_calls: [call(1, "invalid_output", "{not json"), call(2, "invalid_output", "still not json"), call(3, "ok", '{"type":"assess"}')],
    tool_calls: [
      {
        id: "tc-1",
        logical_key: "dec:2:tool:web_search:1",
        attempt: 1,
        decision_number: 2,
        tool_name: "web_search",
        args: { query: "typed decision protocol" },
        authorization: "authorized",
        denial_reason: null,
        result: { hits: [] },
        refs: null,
        outcome: "ok",
      },
    ],
    action_outcomes: [
      {
        id: "ao-1",
        decision_number: 1,
        action_key: "act:2:1:submit_synthesis:0",
        input_hash: "abc123",
        state: "rejected",
        machine_reason: "validation_error",
        result_ref: "unresolvable_claim_ref,unsupported_finding",
      },
    ],
    events: [
      { id: "ev-1", room_seq: 100, event_type: "agent_state", actor_type: "agent", actor_id: "agent-1", payload: {}, created_at: "2026-11-23T10:00:00Z" },
    ],
    ...over,
  } as never;
}

describe("ActivationDetail", () => {
  it("renders the header (handle, state, epoch/gen/decision) and run line", async () => {
    vi.spyOn(api, "getActivation").mockResolvedValue(basePayload());
    wrap("act-1");
    expect(await screen.findByTestId("act-handle")).toHaveTextContent("deb-inv-1");
    expect(screen.getByTestId("act-state")).toHaveTextContent("completed");
    expect(screen.getByTestId("act-state").closest("header")).toHaveTextContent("epoch 3");
    expect(screen.getByText(/run-1 \(active, phase CROSS_EXAM/)).toBeTruthy();
  });

  it("shows the error alert when the activation has one", async () => {
    vi.spyOn(api, "getActivation").mockResolvedValue(
      basePayload({ activation: { ...basePayload().activation, error: "inference gate timeout" } } as never),
    );
    wrap("act-1");
    expect(await screen.findByTestId("act-error")).toHaveTextContent("inference gate timeout");
  });

  it("renders every context bundle with its decision + repair label", async () => {
    vi.spyOn(api, "getActivation").mockResolvedValue(basePayload());
    wrap("act-1");
    const first = await screen.findByTestId("ctx-2-0");
    expect(first).toHaveTextContent("d2");
    const repair = screen.getByTestId("ctx-2-1");
    expect(repair).toHaveTextContent("repair r1");
  });

  it("renders the exact stored context verbatim (messages + request settings + manifest)", async () => {
    vi.spyOn(api, "getActivation").mockResolvedValue(basePayload());
    wrap("act-1");
    await screen.findByTestId("ctx-2-0");
    const first = screen.getByTestId("ctx-2-0");
    expect(first.querySelector('[data-testid="ctx-messages"]')?.textContent).toContain("You are a debate agent.");
    expect(first.querySelector('[data-testid="ctx-settings"]')?.textContent).toContain("max_tokens");
    expect(first.querySelector('[data-testid="ctx-manifest"]')?.textContent).toContain("retained");
  });

  it("shows the full repair chain: invalid → invalid → ok, with raw output", async () => {
    vi.spyOn(api, "getActivation").mockResolvedValue(basePayload());
    wrap("act-1");
    const a1 = await screen.findByTestId("call-1-outcome");
    expect(a1).toHaveTextContent("invalid_output");
    expect(screen.getByTestId("call-2-outcome")).toHaveTextContent("invalid_output");
    expect(screen.getByTestId("call-3-outcome")).toHaveTextContent("ok");
    // The raw (escaped) output of the first failed attempt is shown.
    expect(screen.getByTestId("call-1-raw")).toHaveTextContent("{not json");
    // The header aggregates the repair counts.
    expect(screen.getByText(/repair: 2/)).toBeTruthy();
  });

  it("renders tool calls with outcome, args and result", async () => {
    vi.spyOn(api, "getActivation").mockResolvedValue(basePayload());
    wrap("act-1");
    const tc = await screen.findByTestId("tool-2-1");
    expect(screen.getByTestId("tool-2-1-outcome")).toHaveTextContent("ok");
    expect(tc.querySelector('[data-testid="tool-2-1-args"]')?.textContent).toContain("typed decision protocol");
    expect(tc.querySelector('[data-testid="tool-2-1-result"]')?.textContent).toContain("hits");
  });

  it("renders action outcomes including the §18.2 rejection with its result_ref", async () => {
    vi.spyOn(api, "getActivation").mockResolvedValue(basePayload());
    wrap("act-1");
    const ao = await screen.findByTestId("action-act:2:1:submit_synthesis:0");
    expect(ao).toHaveTextContent("rejected");
    expect(ao).toHaveTextContent("validation_error");
    expect(ao).toHaveTextContent("unresolvable_claim_ref,unsupported_finding");
  });

  it("renders the room events this activation produced", async () => {
    vi.spyOn(api, "getActivation").mockResolvedValue(basePayload());
    wrap("act-1");
    expect(await screen.findByTestId("act-event-agent_state")).toHaveTextContent("agent_state");
  });

  it("renders empty states for sections with no data", async () => {
    const empty = basePayload();
    vi.spyOn(api, "getActivation").mockResolvedValue({
      ...empty,
      context_bundles: [],
      model_calls: [],
      tool_calls: [],
      action_outcomes: [],
      events: [],
    } as never);
    wrap("act-1");
    expect(await screen.findByTestId("ctx-empty")).toHaveTextContent("no exact context persisted");
    expect(screen.getByTestId("attempts-empty")).toBeTruthy();
    expect(screen.getByTestId("tools-empty")).toBeTruthy();
    expect(screen.getByTestId("actions-empty")).toBeTruthy();
    expect(screen.getByTestId("events-empty")).toBeTruthy();
  });

  it("shows a not-found alert + back link when the fetch fails", async () => {
    vi.spyOn(api, "getActivation").mockRejectedValue(Object.assign(new Error("404"), { status: 404 }));
    wrap("nope");
    expect(await screen.findByRole("alert")).toHaveTextContent("Activation not found");
    expect(screen.getByTestId("back-to-rooms")).toBeTruthy();
  });
});
