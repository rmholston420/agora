/**
 * SDX S2 (T2.x) — the sealed-ballot reveal window: the seal open/close
 * timestamps, the sealed-stance count, and the revealed vs awaiting-reveal
 * state. A 404 (no sealed phase) is a muted note, not an error.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { SdxSealStatus } from "./SdxSealStatus";
import { api, ApiError } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(createElement(SdxSealStatus, { roomId: "r1", ballotId: "b1" }), { wrapper });
}

const revealed = {
  ballot_id: "b1",
  sealed_opens_at: "2026-12-01T00:00:00Z",
  sealed_closes_at: "2026-12-02T00:00:00Z",
  revealed_at: "2026-12-02T00:00:01Z",
  sealed_stance_count: 4,
} as never;

const pending = {
  ballot_id: "b1",
  sealed_opens_at: "2026-12-01T00:00:00Z",
  sealed_closes_at: "2026-12-02T00:00:00Z",
  revealed_at: null,
  sealed_stance_count: 1,
} as never;

describe("SdxSealStatus (T2.x)", () => {
  it("renders a revealed ballot: count, window, and revealed timestamp", async () => {
    vi.spyOn(api, "getSdxSealStatus").mockResolvedValue(revealed);
    wrap();
    const el = await screen.findByTestId("ballot-seal-status");
    expect(el.getAttribute("data-revealed")).toBe("true");
    expect(el.textContent).toContain("4 sealed stances");
    expect(el.textContent).toContain("revealed 2026-12-02T00:00:01Z");
    expect(screen.getByTestId("ballot-seal-revealed")).toBeTruthy();
  });

  it("renders an unrevealed ballot: single count, awaiting reveal", async () => {
    vi.spyOn(api, "getSdxSealStatus").mockResolvedValue(pending);
    wrap();
    const el = await screen.findByTestId("ballot-seal-status");
    expect(el.getAttribute("data-revealed")).toBe("false");
    expect(el.textContent).toContain("1 sealed stance");
    expect(screen.getByTestId("ballot-seal-pending").textContent).toContain("awaiting reveal");
  });

  it("shows a muted note (not an error) when the ballot has no sealed phase (404)", async () => {
    vi.spyOn(api, "getSdxSealStatus").mockRejectedValue(
      new ApiError(404, "not_found", "no sealed phase"),
    );
    wrap();
    const note = await screen.findByTestId("ballot-seal-note");
    expect(note.textContent).toContain("No sealed phase");
  });

  it("shows an error message for other failures", async () => {
    vi.spyOn(api, "getSdxSealStatus").mockRejectedValue(new ApiError(500, "internal", "boom"));
    wrap();
    const note = await screen.findByTestId("ballot-seal-note");
    expect(note.textContent).toContain("Seal status unavailable");
    expect(note.textContent).toContain("boom");
  });
});
