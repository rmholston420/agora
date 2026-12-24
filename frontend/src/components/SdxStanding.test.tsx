/**
 * SDX S5 (T5.1) — the standing surface: the per-agent table (axes as counts
 * + rates WITH sample sizes, no composite — spec §14.5), the "—" rendering
 * for no-sample axes (spec §5.4), the flag-off muted note (422), the §9.3
 * A/B report toggle, and the operator rating form (never-shown-to-agents
 * disclaimer, spec §9.2).
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { SdxStanding } from "./SdxStanding";
import { api, ApiError } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const standingPage = {
  room_id: "r1",
  count: 2,
  agents: [
    {
      agent_id: "a1",
      agent_name: "Inv One",
      formula_version: "sdx-stand-v1",
      window_start: "2026-11-01T00:00:00Z",
      window_end: "2026-11-15T00:00:00Z",
      axes: {
        evidence_yield: { count: 5, total: 10, rate: 0.5, value: 0.5 },
        critique_yield: { count: 0, total: 0, rate: null, value: null },
        question_yield: { count: 1, total: 4, rate: 0.25, value: 0.25 },
        calibration: null,
        peer_usefulness: { count: 3, total: 9, rate: 0.33, value: 0.33 },
        reliability: { count: 18, total: 20, rate: 0.9, value: 0.9 },
        restraint: { count: 2, total: 6, rate: 0.33, value: 0.33 },
      },
      sample_sizes: {
        evidence_yield: 10,
        critique_yield: 0,
        question_yield: 4,
        calibration: 0,
        peer_usefulness: 9,
        reliability: 20,
        restraint: 6,
      },
    },
    {
      agent_id: "a2",
      agent_name: "Crit Two",
      formula_version: "sdx-stand-v1",
      window_start: "2026-11-01T00:00:00Z",
      window_end: "2026-11-15T00:00:00Z",
      axes: {
        evidence_yield: { count: 0, total: 3, rate: 0.0, value: 0.0 },
        critique_yield: null,
        question_yield: null,
        calibration: null,
        peer_usefulness: null,
        reliability: null,
        restraint: null,
      },
      sample_sizes: {
        evidence_yield: 3,
        critique_yield: 0,
        question_yield: 0,
        calibration: 0,
        peer_usefulness: 0,
        reliability: 0,
        restraint: 0,
      },
    },
  ],
} as never;

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(createElement(SdxStanding, { roomId: "r1" }), { wrapper });
}

describe("SdxStanding (T5.1)", () => {
  it("U14: standing detail opens from a named keyboard-operable expand button", async () => {
    vi.spyOn(api, "getSdxStanding").mockResolvedValue(standingPage);
    wrap();
    const btn = await screen.findByTestId("sdx-standing-expand-a1");
    expect(btn.tagName).toBe("BUTTON");
    expect(btn).toHaveAttribute("aria-expanded", "false");
    expect(btn).toHaveAccessibleName(/Show details for/);
    fireEvent.click(btn);
    expect(btn).toHaveAttribute("aria-expanded", "true");
  });

  it("renders one row per agent with axes as rate + count/total + sample size", async () => {
    vi.spyOn(api, "getSdxStanding").mockResolvedValue(standingPage);
    wrap();
    const row = await screen.findByTestId("sdx-standing-agent-a1");
    const cell = within(row).getByTestId("sdx-standing-a1-evidence_yield");
    expect(cell.textContent).toContain("0.50");
    expect(cell.textContent).toContain("5/10");
    expect(cell.textContent).toContain("n=10");
    // The plain-language tooltip (spec §14.6) is on the header.
    const header = screen.getByText("evidence yield");
    expect(header.getAttribute("title")).toContain("cited as evidence");
    // Count line: 2 agents, no composite score.
    expect(screen.getByTestId("sdx-standing-count").textContent).toContain("2 agents");
  });

  it("renders '—' for a no-sample axis, never 0.00 (spec §5.4: no effect)", async () => {
    vi.spyOn(api, "getSdxStanding").mockResolvedValue(standingPage);
    wrap();
    const row = await screen.findByTestId("sdx-standing-agent-a2");
    const cell = within(row).getByTestId("sdx-standing-a2-critique_yield");
    expect(cell.textContent).toBe("—");
    // A real zero-sample with a rate of 0.0 (evidence_yield a2) DOES render 0.00.
    const zero = within(row).getByTestId("sdx-standing-a2-evidence_yield");
    expect(zero.textContent).toContain("0.00");
    expect(zero.textContent).toContain("0/3");
  });

  it("shows an empty state when there are no snapshots yet", async () => {
    vi.spyOn(api, "getSdxStanding").mockResolvedValue({
      room_id: "r1",
      count: 0,
      agents: [],
    } as never);
    wrap();
    await screen.findByTestId("sdx-standing-empty");
    expect(screen.queryByTestId("sdx-standing-table")).toBeNull();
  });

  it("renders a muted note (not an error) when the flag is off (422)", async () => {
    vi.spyOn(api, "getSdxStanding").mockRejectedValue(
      new ApiError(422, "validation_error", "SDX is not enabled on this deployment"),
    );
    wrap();
    const note = await screen.findByTestId("sdx-standing-note");
    expect(note.textContent).toContain("SDX is not enabled");
  });

  it("loads and renders the A/B report on toggle (Markdown)", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getSdxStanding").mockResolvedValue(standingPage);
    vi.spyOn(api, "getSdxEvalReport").mockResolvedValue({
      room_id: "r1",
      markdown: "# SDX intervention A/B report — room `r1`\n\n**No significance claim**: sessions per arm (0/0) < 3 (min_sessions_per_arm).",
    } as never);
    wrap();
    await screen.findByTestId("sdx-standing-agent-a1");
    await user.click(screen.getByTestId("sdx-eval-toggle"));
    const report = await screen.findByTestId("sdx-eval-report");
    expect(report.textContent).toContain("No significance claim");
  });

  it("records an operator rating via the form (with idempotency key) and confirms", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getSdxStanding").mockResolvedValue(standingPage);
    const rateSpy = vi
      .spyOn(api, "rateSdxContent")
      .mockResolvedValue({ rating: "useful" } as never);
    wrap();
    await screen.findByTestId("sdx-standing-agent-a1");
    await user.type(screen.getByTestId("sdx-rating-target"), "44444444-5555-6666-7777-888888888888");
    // Default select is "somewhat"; pick "useful" explicitly.
    await user.selectOptions(screen.getByTestId("sdx-rating-value"), "useful");
    await user.click(screen.getByTestId("sdx-rating-submit"));
    const confirmed = await screen.findByTestId("sdx-rating-confirmed");
    expect(confirmed.textContent).toContain("never shown to agents");
    expect(rateSpy).toHaveBeenCalledWith({
      room_id: "r1",
      target_kind: "post",
      target_id: "44444444-5555-6666-7777-888888888888",
      rating: "useful",
    });
  });

  it("disables the rating submit without a target id", async () => {
    vi.spyOn(api, "getSdxStanding").mockResolvedValue(standingPage);
    wrap();
    await screen.findByTestId("sdx-standing-agent-a1");
    const btn = screen.getByTestId("sdx-rating-submit");
    expect((btn as HTMLButtonElement).disabled).toBe(true);
  });
});
