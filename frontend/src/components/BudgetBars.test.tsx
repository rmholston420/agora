/**
 * BudgetBars tests (T4.5 / T6.3, spec §17.2): the numeric budget dimensions
 * render as bars (fill = spent share), the remaining math, the T6.3 `uncertain`
 * projection (informational only — it does NOT change the bar math), and the
 * raw-JSON fallback for non-numeric / unknown dimensions (never dropped).
 */
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { BudgetBars } from "./BudgetBars";

const run = {
  budget: { max_activations: 10, max_model_calls: 100, custom_dimension: 5 },
  spent: { max_activations: 3, max_model_calls: 40 },
  reserved: { max_activations: 2, max_model_calls: 10 },
};

describe("BudgetBars", () => {
  it("renders one bar per numeric budget dimension (including custom ones)", () => {
    render(<BudgetBars run={run} />);
    expect(screen.getByTestId("budget-max_activations")).toBeTruthy();
    expect(screen.getByTestId("budget-max_model_calls")).toBeTruthy();
    // A numeric dimension not in BUDGET_DIMENSIONS still becomes a bar.
    expect(screen.getByTestId("budget-custom_dimension")).toBeTruthy();
    expect(screen.getByTestId("budget-bars").querySelectorAll("li")).toHaveLength(3);
  });

  it("computes remaining = budget - spent - reserved and the fill pct = spent/budget", () => {
    render(<BudgetBars run={run} />);
    const nums = screen.getByTestId("budget-max_activations-nums");
    // spent 3 · reserved 2 · remaining 10-3-2=5 / 10
    expect(nums).toHaveTextContent("spent 3 · reserved 2 · remaining 5 / 10");
    const bar = screen.getByTestId("budget-max_activations").querySelector(".budget-bar");
    expect(bar?.getAttribute("data-pct")).toBe((3 / 10).toString());
    // fill width is the rounded pct (30%).
    expect(
      (screen.getByTestId("budget-max_activations").querySelector(".budget-fill") as HTMLElement | null)?.style.width,
    ).toBe("30%");
  });

  it("clamps remaining at 0 and pct at 100% when spent exceeds budget", () => {
    render(<BudgetBars run={{ budget: { max_activations: 10 }, spent: { max_activations: 15 }, reserved: {} }} />);
    expect(screen.getByTestId("budget-max_activations-nums")).toHaveTextContent("remaining 0 / 10");
    const bar = screen.getByTestId("budget-max_activations").querySelector(".budget-bar");
    expect(bar?.getAttribute("data-pct")).toBe("1");
  });

  it("shows the T6.3 uncertain projection as informational only (does not change the bar math)", () => {
    render(
      <BudgetBars
        run={{
          budget: { max_model_calls: 100 },
          spent: { max_model_calls: 40 },
          reserved: { max_model_calls: 10 },
          uncertain: { max_model_calls: 7 },
        }}
      />,
    );
    const nums = screen.getByTestId("budget-max_model_calls-nums");
    // uncertain is APPENDED, not subtracted: remaining is still 50.
    expect(nums).toHaveTextContent("remaining 50 / 100");
    expect(nums).toHaveTextContent("uncertain 7");
  });

  it("non-numeric dimensions fall through to the raw JSON (never dropped)", () => {
    render(
      <BudgetBars
        run={{ budget: { max_activations: 10, note: "hard limit", flag: true }, spent: {}, reserved: {} }}
      />,
    );
    expect(screen.getByTestId("budget-max_activations")).toBeTruthy();
    const raw = screen.getByTestId("budget-raw").textContent;
    expect(raw).toContain("note");
    expect(raw).toContain("hard limit");
    expect(raw).toContain("flag");
  });

  it("shows the empty state when there are no numeric budgets (non-numeric still in raw JSON)", () => {
    render(<BudgetBars run={{ budget: { note: "text only" }, spent: {}, reserved: {} }} />);
    expect(screen.getByText("no numeric budgets")).toBeTruthy();
    // The non-numeric dimension is still displayed — in the raw JSON, never dropped.
    expect(screen.getByTestId("budget-raw").textContent).toContain("text only");
  });
});
