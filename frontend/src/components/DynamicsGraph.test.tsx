/**
 * SDX S3 (T3.6) — the interaction graph component: deterministic SVG layout
 * (nodes/edges/legend from the `/dynamics/graph` payload), the empty state,
 * the feature-flag-off note (503), and a real load failure.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { DynamicsGraph } from "./DynamicsGraph";
import { api } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const graph = {
  room_id: "r1",
  nodes: [
    { id: "a1", handle: "inv-1", display_name: "Inv 1", family: "alpha", role: "investigator", community: 0 },
    { id: "a2", handle: "inv-2", display_name: "Inv 2", family: "alpha", role: "steward", community: 0 },
    { id: "a3", handle: "crit-1", display_name: "Crit 1", family: "beta", role: "critic", community: null },
  ],
  edges: [
    { src: "a1", dst: "a2", type: "reply", weight: 3 },
    { src: "a2", dst: "a3", type: "reaction", weight: 1 },
  ],
  communities: [["a1", "a2"]],
} as never;

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(createElement(DynamicsGraph, { roomId: "r1" }), { wrapper });
}

describe("DynamicsGraph (T3.6)", () => {
  it("renders one node + one edge per graph entry, with the family legend", async () => {
    vi.spyOn(api, "getDynamicsGraph").mockResolvedValue(graph);
    wrap();
    await screen.findByTestId("dynamics-graph-svg");
    // Three nodes, two edges, deterministic count line.
    expect(screen.getByTestId("dynamics-node-a1")).toBeTruthy();
    expect(screen.getByTestId("dynamics-node-a2")).toBeTruthy();
    expect(screen.getByTestId("dynamics-node-a3")).toBeTruthy();
    expect(screen.getByTestId("dynamics-edge-0")).toBeTruthy();
    expect(screen.getByTestId("dynamics-edge-1")).toBeTruthy();
    expect(screen.getByTestId("dynamics-graph-count").textContent).toBe("3 agents · 2 interactions");
    // Legend shows both families + the single community.
    const legend = screen.getByTestId("dynamics-legend");
    expect(legend.textContent).toContain("alpha");
    expect(legend.textContent).toContain("beta");
    expect(legend.textContent).toContain("1 community");
  });

  it("renders the empty state for a room with no interactions", async () => {
    const empty = {
      room_id: "r1",
      nodes: [],
      edges: [],
      communities: [],
    } as never;
    vi.spyOn(api, "getDynamicsGraph").mockResolvedValue(empty);
    wrap();
    await screen.findByTestId("dynamics-graph-empty");
    expect(screen.getByTestId("dynamics-graph-empty").textContent).toMatch(/no interactions/i);
    expect(screen.queryByTestId("dynamics-graph-svg")).toBeNull();
  });

  it("shows a muted note (not an error) when the feature flag is off (503)", async () => {
    const err = new Error("social dynamics not enabled");
    (err as { status?: number }).status = 503;
    vi.spyOn(api, "getDynamicsGraph").mockRejectedValue(err);
    wrap();
    await waitFor(() => expect(screen.getByTestId("dynamics-graph-note")).toBeTruthy());
    // House errors rule: a non-404 failure surfaces the real reason.
    expect(screen.getByTestId("dynamics-graph-note").textContent).toMatch(/not enabled/);
  });

  it("does not fetch until a roomId is provided", async () => {
    const spy = vi.spyOn(api, "getDynamicsGraph").mockResolvedValue(graph);
    render(createElement(DynamicsGraph, { roomId: "" }), {
      wrapper: ({ children }: { children: ReactNode }) => {
        const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        return createElement(QueryClientProvider, { client: qc }, children);
      },
    });
    expect(spy).not.toHaveBeenCalled();
  });
});
