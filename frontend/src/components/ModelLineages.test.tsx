/**
 * ADR-SDX-002 — declared model lineage (spec §21.5): the read-only list of
 * declared identity per profile version, labeled DECLARED (not verified),
 * the count, the empty state, and the error note.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { ModelLineages } from "./ModelLineages";
import { api, ApiError } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(createElement(ModelLineages), { wrapper });
}

const lineageItems = [
    {
      profile_id: "pr1",
      profile_name: "Qwen 3.8 27B",
      profile_version_id: "pv1",
      profile_version: 3,
      family: "qwen3.8",
      weights_id: "qwen3.8-27b-q4_k_m",
      quant: "Q4_K_M",
      runtime: "llama.cpp",
      system_prompt_hash: "abcdef123456",
      sampling_class: "standard",
      fingerprint: "fp-1",
      declared: true,
    },
    {
      profile_id: "pr2",
      profile_name: "Bolt E4B",
      profile_version_id: "pv2",
      profile_version: 1,
      family: "nemotron",
      weights_id: "bolt-e4b",
      quant: "Q8",
      runtime: "llama.cpp",
      system_prompt_hash: null,
      sampling_class: "standard",
      fingerprint: "fp-2",
      declared: true,
    },
  ];
const lineages = { count: 2, total: 2, items: lineageItems } as never;

describe("ModelLineages (ADR-SDX-002)", () => {
  it("renders each lineage row: name, version, family, quant/runtime, fingerprint", async () => {
    vi.spyOn(api, "getModelLineages").mockResolvedValue(lineages);
    wrap();
    await screen.findByTestId("lineages-list");
    expect(screen.getByTestId("lineages-count").textContent).toContain("2 declared");
    const row = screen.getByTestId("lineage-pv1");
    expect(row.textContent).toContain("Qwen 3.8 27B");
    expect(row.textContent).toContain("v3");
    expect(screen.getByTestId("lineage-pv1-family").textContent).toBe("qwen3.8");
    expect(row.textContent).toContain("Q4_K_M · llama.cpp");
    expect(screen.getByTestId("lineage-pv1-fingerprint").textContent).toContain("fp-1");
    // the DECLARED badge is present (ADR-SDX-002: declared, not verified)
    expect(screen.getByTestId("lineage-pv1-badge").textContent).toContain("DECLARED");
  });

  it("does not render a system-prompt hash when it is null", async () => {
    vi.spyOn(api, "getModelLineages").mockResolvedValue(lineages);
    wrap();
    await screen.findByTestId("lineage-pv2");
    expect(screen.getByTestId("lineage-pv2").textContent).not.toContain("sys ");
  });

  it("shows the empty state when no lineage is declared", async () => {
    vi.spyOn(api, "getModelLineages").mockResolvedValue({ count: 0, total: 0, items: [] } as never);
    wrap();
    await screen.findByTestId("lineages-empty");
    expect(screen.queryByTestId("lineages-list")).toBeNull();
  });

  it("labels the newest-tail view when the page is limited", async () => {
    vi.spyOn(api, "getModelLineages").mockResolvedValue({ count: 2, total: 1535, items: lineageItems } as never);
    wrap();
    await screen.findByText("1535 declared");
    expect(screen.getByTestId("lineages-count").textContent).toContain("1535 declared");
    expect(screen.getByTestId("lineages-limited").textContent).toContain("showing newest 2");
  });

  it("shows an error note on failure", async () => {
    vi.spyOn(api, "getModelLineages").mockRejectedValue(new ApiError(500, "internal", "boom"));
    wrap();
    const note = await screen.findByTestId("lineages-note");
    expect(note.textContent).toContain("boom");
  });
});
