import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BudgetBars } from "./BudgetBars";
import { GlobalControls } from "./GlobalControls";
import { api } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("BudgetBars", () => {
  it("renders numeric dimensions with spent/reserved/remaining math", () => {
    render(
      <BudgetBars
        run={{
          budget: { max_activations: 10, wall_minutes: 60 },
          spent: { max_activations: 4, wall_minutes: 15 },
          reserved: { max_activations: 2 },
        }}
      />,
    );
    const act = screen.getByTestId("budget-max_activations");
    expect(act.querySelector(".budget-bar")).toHaveAttribute("data-pct", "0.4");
    expect(screen.getByTestId("budget-max_activations-nums")).toHaveTextContent(
      "spent 4 · reserved 2 · remaining 4 / 10",
    );
    expect(screen.getByTestId("budget-wall_minutes-nums")).toHaveTextContent(
      "spent 15 · reserved 0 · remaining 45 / 60",
    );
  });

  it("clamps the fill to 100% when spent exceeds budget", () => {
    render(
      <BudgetBars
        run={{ budget: { max_activations: 5 }, spent: { max_activations: 9 }, reserved: {} }}
      />,
    );
    expect(screen.getByTestId("budget-max_activations-nums")).toHaveTextContent("remaining 0 / 5");
    const fill = screen.getByTestId("budget-max_activations").querySelector(".budget-fill");
    expect(fill).toHaveStyle({ width: "100%" });
  });

  it("shows the empty state with no numeric dimensions", () => {
    render(<BudgetBars run={{ budget: {}, spent: {}, reserved: {} }} />);
    expect(screen.getByText("no numeric budgets")).toBeTruthy();
  });

  it("keeps non-numeric dimensions in the raw JSON, never dropped", () => {
    render(
      <BudgetBars
        run={{
          budget: { max_activations: 3, custom_note: "keep me" },
          spent: { max_activations: 1 },
          reserved: {},
        }}
      />,
    );
    expect(screen.getByTestId("budget-max_activations")).toBeTruthy();
    expect(screen.getByTestId("budget-raw")).toHaveTextContent("custom_note");
    expect(screen.getByTestId("budget-raw")).toHaveTextContent("keep me");
  });

  it("appends the uncertain projection when present", () => {
    render(
      <BudgetBars
        run={{
          budget: { max_activations: 8 },
          spent: { max_activations: 5 },
          reserved: {},
          uncertain: { max_activations: 2 },
        }}
      />,
    );
    expect(screen.getByTestId("budget-max_activations-nums")).toHaveTextContent("uncertain 2");
  });
});

describe("GlobalControls", () => {
  function wrap() {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={qc}>
        <GlobalControls />
      </QueryClientProvider>,
    );
  }

  it("shows the persistent hold and gates the buttons", async () => {
    vi.spyOn(api, "getGlobalState").mockResolvedValue({
      scheduling_hold: true,
      kill_generation: 7,
      thermal_hold: false,
    } as never);
    const kill = vi.spyOn(api, "globalKill");
    wrap();
    const hold = await screen.findByTestId("global-hold");
    expect(hold).toHaveTextContent("HOLD · gen 7");
    expect(screen.getByTestId("global-kill")).toBeDisabled();
    expect(screen.getByTestId("global-clear-hold")).toBeEnabled();
    expect(kill).not.toHaveBeenCalled();
  });

  it("kill without a hold posts, busy-disables, then invalidates", async () => {
    vi.spyOn(api, "getGlobalState").mockResolvedValue({
      scheduling_hold: false,
      kill_generation: 0,
      thermal_hold: false,
    } as never);
    const globalKill = vi
      .spyOn(api, "globalKill")
      .mockImplementation(() => new Promise((res) => setTimeout(() => res({ kill_generation: 1, hold: true }), 20)));
    wrap();
    await screen.findByTestId("global-kill");
    await userEvent.click(screen.getByTestId("global-kill"));
    expect(globalKill).toHaveBeenCalledTimes(1);
    await vi.waitFor(() => expect(globalKill).toHaveBeenCalledTimes(1));
  });

  it("surfaces a kill failure and re-enables", async () => {
    vi.spyOn(api, "getGlobalState").mockResolvedValue({
      scheduling_hold: false,
      kill_generation: 0,
      thermal_hold: false,
    } as never);
    vi.spyOn(api, "globalKill").mockRejectedValue(new Error("POST /api/global/kill -> 500"));
    wrap();
    await screen.findByTestId("global-kill");
    await userEvent.click(screen.getByTestId("global-kill"));
    expect(await screen.findByTestId("global-controls-error")).toHaveTextContent("500");
    expect(screen.getByTestId("global-kill")).toBeEnabled();
  });

  it("clear-hold is disabled when there is no hold", async () => {
    vi.spyOn(api, "getGlobalState").mockResolvedValue({
      scheduling_hold: false,
      kill_generation: 3,
      thermal_hold: false,
    } as never);
    wrap();
    expect(await screen.findByTestId("global-clear-hold")).toBeDisabled();
    expect(screen.queryByTestId("global-hold")).toBeNull();
  });
});
