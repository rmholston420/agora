/**
 * Agent detail (§17.1 `/agents/:id`): the read surface (facts, instruction
 * version + sha, tool permissions), the edit form (display name, instructions
 * — a change creates a NEW immutable version, §16.2 — enabled, profile
 * version with the bounded search combobox), the dirty/save gating, the CAS
 * `expected_version` wiring (only for instruction edits), and the error path.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AgentDetail } from "./AgentDetail";
import { api, ApiError } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap(initial: string = "/agents/a1") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(
    createElement(
      MemoryRouter,
      { initialEntries: [initial] },
      createElement(
        Routes,
        null,
        createElement(Route, { path: "/agents/:agentId", element: createElement(AgentDetail) }),
      ),
    ),
    { wrapper },
  );
}

const AGENT = {
  id: "a1",
  handle: "inv-one",
  display_name: "Inv One",
  default_role: "investigator",
  enabled: true,
  current_instruction_version: 3,
  instruction_sha256: "abcdef0123456789",
  profile_version_id: "pv-old",
  tool_permissions: { search: true, read: true },
} as never;

const PROFILES = [
  {
    id: "p1",
    name: "alpha-q4",
    current_version_id: "pv-1",
  },
  {
    id: "p2",
    name: "beta-q5",
    current_version_id: "pv-2",
  },
] as never;

describe("AgentDetail", () => {
  it("renders the agent facts: role, enabled, instruction version + sha, permissions", async () => {
    vi.spyOn(api, "getAgent").mockResolvedValue(AGENT);
    vi.spyOn(api, "listProfiles").mockResolvedValue([] as never);
    wrap();
    await screen.findByRole("heading", { level: 1, name: /inv-one/ });
    expect(screen.getByTestId("agent-enabled").textContent).toBe("yes");
    const facts = screen.getByTestId("agent-facts");
    expect(facts.textContent).toContain("abcdef012345"); // sha truncated to 12
    expect(facts.textContent).toContain("investigator");
    expect(screen.getByTestId("agent-permissions").textContent).toContain('"search": true');
  });

  it("shows the error surface when the agent is not found", async () => {
    vi.spyOn(api, "getAgent").mockRejectedValue(new ApiError(404, "not_found", "agent not found"));
    vi.spyOn(api, "listProfiles").mockResolvedValue([] as never);
    wrap();
    const err = await screen.findByTestId("agent-detail-error");
    expect(err.textContent).toContain("Agent not found");
    expect(screen.getByTestId("back-to-agents")).toBeInTheDocument();
  });

  it("keeps save disabled until dirty, and patches with the dirty fields only", async () => {
    const user = userEvent.setup();
    const patch = vi.spyOn(api, "patchAgent").mockResolvedValue(AGENT);
    vi.spyOn(api, "getAgent").mockResolvedValue(AGENT);
    vi.spyOn(api, "listProfiles").mockResolvedValue(PROFILES);
    wrap();
    await screen.findByTestId("agent-detail");
    const btn = screen.getByTestId("agent-save") as HTMLButtonElement;
    expect(btn.disabled).toBe(true); // not dirty yet

    // display name only -> no CAS guard (expected_version stays null)
    const input = screen.getByTestId("agent-display-name") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "Inv Two" } });
    expect((screen.getByTestId("agent-save") as HTMLButtonElement).disabled).toBe(false);
    await user.click(screen.getByTestId("agent-save"));
    expect(patch).toHaveBeenCalledWith(
      "a1",
      expect.objectContaining({ display_name: "Inv Two", expected_version: null }),
    );
    expect(await screen.findByTestId("agent-patch-ok")).toBeInTheDocument();
  });

  it("sends the CAS expected_version for an instruction edit only", async () => {
    const user = userEvent.setup();
    const patch = vi.spyOn(api, "patchAgent").mockResolvedValue(AGENT);
    vi.spyOn(api, "getAgent").mockResolvedValue(AGENT);
    vi.spyOn(api, "listProfiles").mockResolvedValue(PROFILES);
    wrap();
    await screen.findByTestId("agent-detail");
    // instruction change -> expected_version = current (3)
    await user.type(screen.getByTestId("agent-instructions"), "stay on charter");
    await user.click(screen.getByTestId("agent-save"));
    expect(patch).toHaveBeenCalledWith(
      "a1",
      expect.objectContaining({ instructions: "stay on charter", expected_version: 3 }),
    );
  });

  it("filters the profile combobox by search and picks a profile version", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getAgent").mockResolvedValue(AGENT);
    vi.spyOn(api, "listProfiles").mockResolvedValue(PROFILES);
    wrap();
    await screen.findByTestId("agent-detail");
    const select = screen.getByTestId("agent-profile-select") as HTMLSelectElement;
    // wait for the profiles query (first paint has only "(unchanged)")
    await within(select).findAllByRole("option", { name: /alpha-q4/ });
    // 2 profiles × 2 options each (current + id) + unchanged + selected pv-old
    expect(within(select).getAllByRole("option")).toHaveLength(5);
    await user.type(screen.getByTestId("agent-profile-search"), "beta");
    // only the beta profile's two options + unchanged (the selected pv-old is
    // not kept visible until the operator actually picks a new version)
    const opts = within(select).getAllByRole("option") as HTMLSelectElement[];
    expect(opts.map((o) => o.value)).toContain("pv-2");
    expect(opts.map((o) => o.value)).not.toContain("pv-1");
    // picking a version keeps it visible even when the search filters it out
    await user.clear(screen.getByTestId("agent-profile-search") as HTMLInputElement);
    await user.selectOptions(screen.getByTestId("agent-profile-select"), "pv-2");
    await user.type(screen.getByTestId("agent-profile-search"), "nomatch");
    const filtered = within(select).getAllByRole("option") as HTMLSelectElement[];
    expect(filtered.map((o) => o.value)).toContain("pv-2");
  });

  it("surfaces a CAS conflict with reload guidance and keeps the draft", async () => {
    const user = userEvent.setup();
    const patch = vi
      .spyOn(api, "patchAgent")
      .mockRejectedValue(new ApiError(409, "conflict", "instruction version changed (3 -> 4)"));
    vi.spyOn(api, "getAgent").mockResolvedValue(AGENT);
    vi.spyOn(api, "listProfiles").mockResolvedValue([] as never);
    wrap();
    await screen.findByTestId("agent-detail");
    await user.type(screen.getByTestId("agent-instructions"), "my edit");
    await user.click(screen.getByTestId("agent-save"));
    // U20: the CAS guard is actually sent (expected_version from the loaded
    // agent), and a 409 renders actionable conflict guidance, not raw text.
    expect(patch).toHaveBeenCalledWith(
      "a1",
      expect.objectContaining({ instructions: "my edit", expected_version: AGENT.current_instruction_version }),
    );
    const conflict = await screen.findByTestId("agent-version-conflict");
    expect(conflict.textContent).toMatch(/changed by someone else/);
    expect(screen.queryByTestId("agent-patch-error")).toBeNull();
    // draft preserved until the operator explicitly discards it
    expect((screen.getByTestId("agent-instructions") as HTMLTextAreaElement).value).toBe("my edit");
    await user.click(screen.getByTestId("agent-reload-latest"));
    expect((screen.getByTestId("agent-instructions") as HTMLTextAreaElement).value).toBe("");
    expect(screen.queryByTestId("agent-version-conflict")).toBeNull();
  });
});
