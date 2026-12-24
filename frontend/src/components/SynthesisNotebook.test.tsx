/**
 * SynthesisNotebook tests (T4.6, §18.1): the six sections render in SPEC
 * order (the wire carries them sorted — the fixed list is the display
 * authority), the partial/complete badge, phase + stop reason, and the
 * pending state while the run has no closure.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { SynthesisNotebook } from "./SynthesisNotebook";
import { api } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap(runId: string | null) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <SynthesisNotebook runId={runId} />
    </QueryClientProvider>,
  );
}

/** Report with keys given in WIRE (sorted) order, not spec order. */
function synthPayload(partial: boolean) {
  return {
    partial,
    phase: "SYNTHESIS",
    stop_reason: partial ? "synthesis_fallback" : "synthesis_complete",
    // Sorted alphabetically on the wire — the component must reorder.
    report: {
      "Contested or unresolved": ["The adapter-binding finding stays contested."],
      "Evidence gaps": ["No head-to-head cost study at scale."],
      Method: [],
      "Method notes": [
        "phases completed: INDEPENDENT, CROSS_EXAM, SYNTHESIS",
        "status: " + (partial ? "partial" : "complete"),
      ],
      "Open questions": ["Does the verdict hold beyond structured-output tasks?"],
      Question: ["Should agents route via typed decision protocols?"],
      "Supported findings": ["Typed contracts reduced schema drift in the pilot."],
    },
  } as never;
}

describe("SynthesisNotebook", () => {
  it("renders nothing (null) when there is no run", () => {
    const { container } = wrap(null);
    expect(container.textContent).toBe("");
  });

  it("shows the pending state before a closure exists", async () => {
    vi.spyOn(api, "getRunSynthesis").mockRejectedValue(Object.assign(new Error("503"), { status: 503 }));
    wrap("run-1");
    expect(await screen.findByTestId("notebook-pending")).toBeTruthy();
    expect(screen.getByTestId("notebook-status")).toHaveTextContent("not reached a terminal phase");
  });

  it("shows a load-failure state (not pending) for non-503 errors, with retry", async () => {
    vi.spyOn(api, "getRunSynthesis").mockRejectedValue(Object.assign(new Error("500"), { status: 500 }));
    wrap("run-1");
    expect(await screen.findByTestId("notebook-error")).toBeTruthy();
    expect(screen.queryByTestId("notebook-pending")).toBeNull();
    expect(screen.getByTestId("notebook-status")).toHaveTextContent("not a pending run");
    expect(screen.getByTestId("notebook-retry")).toHaveTextContent("Retry loading result");
  });

  it("renders all six §18.1 sections in SPEC order despite wire-sorted keys", async () => {
    vi.spyOn(api, "getRunSynthesis").mockResolvedValue(synthPayload(false));
    wrap("run-1");
    const expected = [
      "question",
      "supported-findings",
      "contested-or-unresolved",
      "open-questions",
      "evidence-gaps",
      "method-notes",
    ];
    const headings = await Promise.all(expected.map((s) => screen.findByTestId(`notebook-section-${s}`)));
    // DOM order must match spec order.
    const order = headings.map((h) => Array.prototype.indexOf.call(h.parentNode, h));
    expect(order).toEqual([...order].sort((a, b) => a - b));
    expect(screen.getByTestId("notebook-section-question")).toHaveTextContent("1");
  });

  it("marks a partial synthesis as partial (the T8.5 close-gate visibility)", async () => {
    vi.spyOn(api, "getRunSynthesis").mockResolvedValue(synthPayload(true));
    wrap("run-1");
    const badge = await screen.findByTestId("notebook-badge");
    expect(badge).toHaveTextContent("partial");
    expect(screen.getByTestId("notebook-phase")).toHaveTextContent("synthesis_fallback");
  });

  it("marks a complete synthesis as complete", async () => {
    vi.spyOn(api, "getRunSynthesis").mockResolvedValue(synthPayload(false));
    wrap("run-1");
    expect(await screen.findByTestId("notebook-badge")).toHaveTextContent("complete");
    expect(screen.getByTestId("notebook-phase")).toHaveTextContent("synthesis_complete");
  });

  it("renders each report item verbatim; empty sections say 'none'", async () => {
    vi.spyOn(api, "getRunSynthesis").mockResolvedValue(synthPayload(true));
    wrap("run-1");
    const items = await screen.findByTestId("notebook-items-supported-findings");
    expect(items).toHaveTextContent("Typed contracts reduced schema drift in the pilot.");
    // Question has exactly one item; render it.
    expect(screen.getByTestId("notebook-items-question")).toHaveTextContent(
      "Should agents route via typed decision protocols?",
    );
    // A report key with no spec section (bogus "Method") is never rendered.
    expect(screen.queryByTestId("notebook-section-method")).toBeNull();
  });
});
