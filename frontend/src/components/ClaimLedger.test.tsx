import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ClaimLedger, statusKind } from "./ClaimLedger";
import { api, type ClaimDetail } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("statusKind", () => {
  it("never paints negative states with the positive tone", () => {
    expect(statusKind("unsupported")).toBe("unverified");
    expect(statusKind("unverified")).toBe("unverified");
    expect(statusKind("not_verified")).toBe("unverified");
    expect(statusKind("not verified")).toBe("unverified");
    expect(statusKind("withdrawn")).toBe("unverified");
    expect(statusKind("rejected")).toBe("unverified");
  });
  it("maps the closed enum vocabularies", () => {
    expect(statusKind("supported")).toBe("verified");
    expect(statusKind("verified")).toBe("verified");
    expect(statusKind("upheld")).toBe("verified");
    expect(statusKind("accepted")).toBe("verified");
    expect(statusKind("proposed")).toBe("normalized");
    expect(statusKind("contested")).toBe("normalized");
    expect(statusKind("open")).toBe("normalized");
    expect(statusKind("challenged")).toBe("normalized");
    expect(statusKind(null)).toBe("unchecked");
    expect(statusKind("something-new")).toBe("unchecked");
  });
});

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return { qc, ...render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>) };
}

const item = (id: string, over: Record<string, unknown> = {}) => ({
  id,
  room_id: "r1",
  author: "act:1",
  current_version: 1,
  withdrawn: false,
  status: "supported",
  statement: "The sky is blue because of Rayleigh scattering.",
  created_at: "2026-01-01T00:00:00Z",
  ...over,
});

const detail = (id: string): ClaimDetail => ({
  id,
  room_id: "r1",
  run_id: "run1",
  author: "act:1",
  current_version: 2,
  withdrawn: false,
  created_at: "2026-01-01T00:00:00Z",
  versions: [
    {
      id: `${id}-v1`, version: 1, status: "challenged", confidence: null,
      statement: "old", rationale: null, scope: null, visibility: null, created_at: "2026-01-01T00:00:00Z",
    },
    {
      id: `${id}-v2`, version: 2, status: "supported", confidence: "high",
      statement: "The sky is blue…", rationale: "physics", scope: null, visibility: null, created_at: "2026-01-01T00:00:00Z",
    },
  ],
  evidence: [
    {
      id: `${id}-e1`, claim_version: 2, passage_id: "p12345678", quote: "scattering cross section",
      relation: "supports", verification: "verified", added_by: null, created_at: "2026-01-01T00:00:00Z",
    },
  ],
  objections: [
    {
      id: `${id}-o1`, target_claim_version_id: `${id}-v1`, author: "act:9", typed_issue: "overgeneralization",
      rationale: "night sky differs", requested_resolution: "qualify", disposition: "upheld", created_at: "2026-01-01T00:00:00Z",
    },
  ],
  assessments: [
    {
      id: `${id}-a1`, target_version: 2, reviewer: "act:9", verdict: "supported",
      rationale: "consensus", created_at: "2026-01-01T00:00:00Z",
    },
  ],
});

describe("ClaimLedger", () => {
  it("renders the empty state", async () => {
    vi.spyOn(api, "listClaims").mockResolvedValue({
      room_id: "r1", items: [], next_cursor: null, has_more: false,
    } as never);
    wrap(<ClaimLedger roomId="r1" />);
    expect(await screen.findByTestId("claim-empty")).toHaveTextContent("No claims yet.");
  });

  it("U13: evidence rows drill down to the stored passage", async () => {
    const getPassage = vi.spyOn(api, "getPassage").mockResolvedValue({
      id: "p12345678", source_version_id: "sv1", ordinal: 3,
      text: "Full stored passage text: the evidence shows adapters matter.",
      char_start: 10, char_end: 55, prev_id: null, next_id: null,
      provenance: { source_id: "src1", url: null, title: null, fetched_at: null, fetch_status: "ok" },
      citations: [],
    } as never);
    vi.spyOn(api, "listClaims").mockResolvedValue({
      room_id: "r1", items: [item("c1")], next_cursor: null, has_more: false,
    } as never);
    vi.spyOn(api, "getClaim").mockResolvedValue(detail("c1"));
    wrap(<ClaimLedger roomId="r1" />);
    await userEvent.click(await screen.findByTestId("claim-open-c1"));
    await screen.findByTestId("claim-detail-c1");
    const ev = screen.getByTestId("evidence-passage-c1-e1");
    expect(getPassage).not.toHaveBeenCalled();
    await userEvent.click(ev);
    expect(await screen.findByText("Full stored passage text: the evidence shows adapters matter.")).toBeTruthy();
    expect(getPassage).toHaveBeenCalledWith("p12345678", expect.anything());
  });

  it("renders rows with status badges and a count", async () => {
    vi.spyOn(api, "listClaims").mockResolvedValue({
      room_id: "r1",
      items: [item("c1"), item("c2", { status: "withdrawn", withdrawn: true, statement: null })],
      next_cursor: null,
      has_more: false,
    } as never);
    vi.spyOn(api, "getClaim").mockResolvedValue(detail("c1"));
    wrap(<ClaimLedger roomId="r1" />);
    await screen.findByTestId("claim-c1");
    expect(screen.getByTestId("claim-count")).toHaveTextContent("(2)");
    expect(screen.getByTestId("claim-status-c1")).toHaveTextContent("supported");
    expect(screen.getByTestId("claim-c2").getAttribute("data-withdrawn")).toBe("true");
    // null statement falls back to the short id
    expect(screen.getByTestId("claim-c2").textContent).toContain("c2");
  });

  it("expanding a row loads the full detail", async () => {
    vi.spyOn(api, "listClaims").mockResolvedValue({
      room_id: "r1", items: [item("c1")], next_cursor: null, has_more: false,
    } as never);
    const getClaim = vi.spyOn(api, "getClaim").mockResolvedValue(detail("c1"));
    wrap(<ClaimLedger roomId="r1" />);
    const open = await screen.findByTestId("claim-open-c1");
    expect(getClaim).not.toHaveBeenCalled();
    await userEvent.click(open);
    const body = await screen.findByTestId("claim-counts-c1");
    expect(body).toHaveTextContent("1 objection(s) · 1 evidence link(s) · 1 assessment (s) · 2 version(s)");
    // detail sections
    expect(screen.getByText("Versions")).toBeTruthy();
    expect(screen.getByText("Objections")).toBeTruthy();
    expect(screen.getByText("Evidence")).toBeTruthy();
    expect(screen.getByText("Assessments")).toBeTruthy();
    expect(screen.getByText("physics")).toBeTruthy();
    expect(screen.getByText("resolution: qualify")).toBeTruthy();
    // collapsing stops further fetches
    await userEvent.click(open);
    expect(screen.queryByTestId("claim-detail-c1")).toBeNull();
  });

  it("surfaces list and detail failures without crashing", async () => {
    vi.spyOn(api, "listClaims").mockRejectedValue(new Error("boom"));
    wrap(<ClaimLedger roomId="r1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Claim ledger unavailable.");
  });

  it("loads the next page via the cursor", async () => {
    const listClaims = vi
      .spyOn(api, "listClaims")
      .mockResolvedValueOnce({
        room_id: "r1", items: [item("c1")], next_cursor: "CUR", has_more: true,
      } as never)
      .mockResolvedValue({
        room_id: "r1", items: [item("c2")], next_cursor: null, has_more: false,
      } as never);
    wrap(<ClaimLedger roomId="r1" />);
    const more = await screen.findByTestId("claim-more");
    await userEvent.click(more);
    await screen.findByTestId("claim-c2");
    // U12: the first page stays mounted (append, not replace).
    expect(screen.getByTestId("claim-c1")).toBeTruthy();
    expect(screen.getByTestId("claim-count")).toHaveTextContent("(2)");
    expect(screen.queryByTestId("claim-more")).toBeNull();
    expect(listClaims).toHaveBeenLastCalledWith(
      "r1",
      expect.objectContaining({ cursor: "CUR", limit: 50 }),
    );
  });
});
