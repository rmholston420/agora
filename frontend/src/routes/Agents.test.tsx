/**
 * Agents page tests (T4.2): the agent table, the creation form's validation
 * (handle regex, display name, and a model profile version are required — the
 * form defaults to the first profile's current version), and the mutation
 * (createAgent is called with the right payload; on success the form clears
 * and the list invalidates).
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { Agents } from "./Agents";
import { api } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const agents = [
  {
    id: "a1",
    handle: "investigator-1",
    display_name: "Investigator 1",
    default_role: "investigator",
    enabled: true,
    current_instruction_version: null,
  },
  {
    id: "a2",
    handle: "critic-1",
    display_name: "Critic 1",
    default_role: "critic",
    enabled: false,
    current_instruction_version: "v3",
  },
] as never[];

const profiles = [
  {
    id: "p1",
    name: "qwen3.8-27b",
    enabled: true,
    current_version: "2",
    current_version_id: "pv-2",
    current_config: { model_id: "qwen3.8-27b-code" },
  },
] as never[];

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  const routes = createElement(
    MemoryRouter,
    null,
    createElement(
      Routes,
      null,
      createElement(Route, { path: "/", element: createElement(Agents) }),
    ),
  );
  return { qc, ...render(routes, { wrapper }) };
}

describe("Agents", () => {
  it("renders one row per agent (handle, name, role, enabled)", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    vi.spyOn(api, "listProfiles").mockResolvedValue(profiles);
    wrap();
    expect(await screen.findByTestId("agent-investigator-1")).toHaveTextContent(
      "investigator-1",
    );
    // The agent-<handle> cell renders the handle (the display name is the next cell).
    expect(screen.getByTestId("agent-critic-1")).toHaveTextContent("critic-1");
    // The display name lands in the row too.
    expect(screen.getByTestId("agents-list").textContent).toContain("Critic 1");
    // enabled flag: yes / no
    expect(screen.getByTestId("agents-list").textContent).toContain("yes");
    expect(screen.getByTestId("agents-list").textContent).toContain("no");
  });

  it("shows the empty state when there are no agents", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue([]);
    vi.spyOn(api, "listProfiles").mockResolvedValue(profiles);
    wrap();
    expect(await screen.findByText("No agents yet.")).toBeTruthy();
  });

  it("disables Create until handle, display name, and a profile are all present", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    vi.spyOn(api, "listProfiles").mockResolvedValue(profiles);
    wrap();
    const btn = await screen.findByTestId("create-agent");
    expect(btn).toBeDisabled();
    // Fill only the handle — still invalid (no display name).
    fireEvent.change(screen.getByTestId("agent-handle"), {
      target: { value: "auditor-1" },
    });
    expect(btn).toBeDisabled();
    // Fill the display name — still invalid until a profile is explicitly
    // chosen (U01: no implicit first-profile default).
    fireEvent.change(screen.getByTestId("agent-display-name"), {
      target: { value: "Auditor 1" },
    });
    expect(btn).toBeDisabled();
    fireEvent.change(await screen.findByTestId("agent-profile"), {
      target: { value: "p1" },
    });
    expect(btn).toBeEnabled();
  });

  it("rejects a handle that violates the [a-z0-9][a-z0-9-_]{1,63} contract", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    vi.spyOn(api, "listProfiles").mockResolvedValue(profiles);
    wrap();
    const btn = await screen.findByTestId("create-agent");
    // Uppercase / leading dash are invalid.
    fireEvent.change(screen.getByTestId("agent-handle"), {
      target: { value: "Auditor" },
    });
    fireEvent.change(screen.getByTestId("agent-display-name"), {
      target: { value: "X" },
    });
    expect(btn).toBeDisabled();
    fireEvent.change(screen.getByTestId("agent-handle"), {
      target: { value: "-bad" },
    });
    expect(btn).toBeDisabled();
  });

  it("creates the agent with the profile's current version, then clears the form", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    vi.spyOn(api, "listProfiles").mockResolvedValue(profiles);
    const create = vi
      .spyOn(api, "createAgent")
      .mockResolvedValue({ id: "a3" } as never);
    wrap();
    const btn = await screen.findByTestId("create-agent");
    fireEvent.change(screen.getByTestId("agent-handle"), {
      target: { value: "auditor-1" },
    });
    fireEvent.change(screen.getByTestId("agent-display-name"), {
      target: { value: "Auditor 1" },
    });
    fireEvent.change(screen.getByTestId("agent-role"), {
      target: { value: "auditor" },
    });
    fireEvent.change(await screen.findByTestId("agent-profile"), {
      target: { value: "p1" },
    });
    fireEvent.click(btn);
    await waitFor(() =>
      expect(create).toHaveBeenCalledWith(
        expect.objectContaining({
          handle: "auditor-1",
          display_name: "Auditor 1",
          default_role: "auditor",
          profile_version_id: "pv-2",
        }),
      ),
    );
    // On success the form clears.
    await waitFor(() =>
      expect(screen.getByTestId("agent-handle")).toHaveValue(""),
    );
  });

  it("surfaces a creation error and keeps the form intact", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    vi.spyOn(api, "listProfiles").mockResolvedValue(profiles);
    vi.spyOn(api, "createAgent").mockRejectedValue(
      new Error("409: handle taken"),
    );
    wrap();
    const btn = await screen.findByTestId("create-agent");
    fireEvent.change(screen.getByTestId("agent-handle"), {
      target: { value: "investigator-1" },
    });
    fireEvent.change(screen.getByTestId("agent-display-name"), {
      target: { value: "Dup" },
    });
    fireEvent.change(await screen.findByTestId("agent-profile"), {
      target: { value: "p1" },
    });
    fireEvent.click(btn);
    expect(await screen.findByTestId("agent-error")).toHaveTextContent(
      "409: handle taken",
    );
    // The form is not cleared on failure.
    expect(screen.getByTestId("agent-handle")).toHaveValue("investigator-1");
  });

  it("U01: with no profiles, guides to the Models page instead of an API POST", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    vi.spyOn(api, "listProfiles").mockResolvedValue([]);
    wrap();
    expect(await screen.findByText(/No model profiles yet/)).toBeTruthy();
    expect(
      screen.getByText(/create the first profile on the Models page/),
    ).toHaveAttribute("href", "/models");
    expect(screen.queryByTestId("agent-profile")).toBeNull();
  });

  it("search narrows the agent list (client-side filter over the cached dump)", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    vi.spyOn(api, "listProfiles").mockResolvedValue(profiles);
    wrap();
    await screen.findByTestId("agent-investigator-1");
    // Type a partial handle → only matching rows remain mounted.
    fireEvent.change(screen.getByTestId("agent-search"), {
      target: { value: "critic" },
    });
    expect(await screen.findByTestId("agent-critic-1")).toBeTruthy();
    expect(screen.queryByTestId("agent-investigator-1")).toBeNull();
    // The count line reflects the filter.
    expect(screen.getByTestId("agents-count")).toHaveTextContent("1 of 2");
  });
});
