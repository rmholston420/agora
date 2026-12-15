/**
 * SDX S2 (T2.x) — stances toward a target: the stance list (position chip,
 * confidence, sealed vs public visibility, revision history), the empty
 * state, and the error note.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { SdxStances } from "./SdxStances";
import { api, ApiError } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(createElement(SdxStances, { targetKind: "proposal_version", targetId: "pv1", roomId: "r1" }), { wrapper });
}

const stances = {
  target: { kind: "proposal_version", id: "pv1" },
  stances: [
    {
      stance_id: "s1",
      agent_id: "agent-a",
      target: { kind: "proposal_version", id: "pv1" },
      role_context: "dissenter",
      position: "oppose",
      confidence: 0.7,
      rationale: "under-specified",
      evidence_refs: ["e1", "e2"],
      visibility: "public",
      created_at: "2026-12-01T00:00:00Z",
      ballot_id: null,
      revealed_at: null,
      revisions: [
        {
          id: "r1",
          revision: 1,
          position: "neutral",
          confidence: 0.5,
          rationale: "waiting for more data",
          created_at: "2026-11-30T00:00:00Z",
        },
      ],
    },
    {
      stance_id: "s2",
      agent_id: "agent-b",
      target: { kind: "proposal_version", id: "pv1" },
      role_context: null,
      position: "support",
      confidence: 0.9,
      rationale: null,
      evidence_refs: [],
      visibility: "sealed",
      created_at: "2026-12-01T00:00:00Z",
      ballot_id: "b1",
      revealed_at: null,
      revisions: [],
    },
  ],
} as never;

describe("SdxStances (T2.x)", () => {
  it("renders each stance: agent, position, confidence, role, evidence, revisions", async () => {
    vi.spyOn(api, "getSdxStances").mockResolvedValue(stances);
    wrap();
    await screen.findByTestId("sdx-stances-list");
    expect(screen.getByTestId("sdx-stances-count").textContent).toContain("2");
    expect(screen.getByTestId("sdx-stance-s1").textContent).toContain("agent-a");
    expect(screen.getByTestId("sdx-stance-s1").textContent).toContain("oppose");
    expect(screen.getByTestId("sdx-stance-s1").textContent).toContain("0.70");
    expect(screen.getByTestId("sdx-stance-s1").textContent).toContain("dissenter");
    expect(screen.getByTestId("sdx-stance-s1").textContent).toContain("2 evidence");
    expect(screen.getByTestId("sdx-stance-s1").textContent).toContain("1 revision");
  });

  it("expands the revision history", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getSdxStances").mockResolvedValue(stances);
    wrap();
    await screen.findByTestId("sdx-stance-s1-revisions");
    await user.click(screen.getByTestId("sdx-stance-s1-revisions"));
    const rev = await screen.findByText(/waiting for more data/);
    expect(rev).toBeTruthy();
  });

  it("marks an un-revealed sealed stance as sealed (not its rationale)", async () => {
    vi.spyOn(api, "getSdxStances").mockResolvedValue(stances);
    wrap();
    await screen.findByTestId("sdx-stance-s2-sealed");
    expect(screen.getByTestId("sdx-stance-s2-sealed").textContent).toContain("sealed");
  });

  it("shows the empty state when no stances exist", async () => {
    vi.spyOn(api, "getSdxStances").mockResolvedValue({ target: { kind: "proposal_version", id: "pv1" }, stances: [] } as never);
    wrap();
    await screen.findByTestId("sdx-stances-empty");
    expect(screen.queryByTestId("sdx-stances-list")).toBeNull();
  });

  it("shows an error note on failure", async () => {
    vi.spyOn(api, "getSdxStances").mockRejectedValue(new ApiError(500, "internal", "boom"));
    wrap();
    const note = await screen.findByTestId("sdx-stances-note");
    expect(note.textContent).toContain("boom");
  });
});
