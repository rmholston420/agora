/**
 * SDX S1 (T1.5) — the room role surface: the roster (active + pending, spec
 * §13), operator assign (spec §11.2), end (append + end), and the approved
 * rotation policies. Covers the roster render, the empty state, the 422
 * flag-off muted note, the assign form (gated on agent_id), the end action
 * (gated on reason), and the rotation-policy approve form (seed rule).
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { SdxRoles } from "./SdxRoles";
import { api, ApiError } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap(props: Partial<{ members: { agent_id: string; handle?: string | null }[] }> = {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(createElement(SdxRoles, { roomId: "r1", ...props }), { wrapper });
}

const roster = {
  room_id: "r1",
  active: [
    {
      id: "a1",
      agent_id: "agent-x",
      role_key: "dissenter",
      role_version: 1,
      starts_at: "2026-11-01T00:00:00Z",
      ends_at: null,
      assigned_by_kind: "operator",
      assigned_by_ref: "op-1",
      ended_reason: null,
      state: "active",
    },
  ],
  pending: [
    {
      id: "a2",
      agent_id: "agent-y",
      role_key: "scout",
      role_version: 1,
      starts_at: "2026-12-01T00:00:00Z",
      ends_at: null,
      assigned_by_kind: "rotation",
      assigned_by_ref: "pol-1",
      ended_reason: null,
      state: "pending",
    },
  ],
} as never;

const policies = {
  room_id: "r1",
  policies: [
    {
      id: "p1",
      room_id: "r1",
      role_key: "dissenter",
      version: 2,
      rule: { selector: "least_represented", seed: "s" },
      approved_by_operator_at: "2026-11-20T00:00:00Z",
      created_at: "2026-11-20T00:00:00Z",
    },
  ],
} as never;

describe("SdxRoles (T1.5)", () => {
  it("renders the roster: active + pending rows with role key, agent, and count", async () => {
    vi.spyOn(api, "getSdxRoles").mockResolvedValue(roster);
    vi.spyOn(api, "getSdxRotationPolicies").mockResolvedValue(policies);
    wrap();
    const count = await screen.findByTestId("sdx-role-count");
    expect(count.textContent).toContain("1 active");
    expect(count.textContent).toContain("1 pending");
    const row = screen.getByTestId("sdx-role-a1");
    expect(row.textContent).toContain("dissenter");
    expect(row.textContent).toContain("agent-x");
    // pending row renders its start time, not an end control
    expect(screen.getByTestId("sdx-role-a2").textContent).toContain("pending");
    expect(screen.queryByTestId("action-end-role-a2")).toBeNull();
  });

  it("shows the empty state when there are no assignments", async () => {
    vi.spyOn(api, "getSdxRoles").mockResolvedValue({ room_id: "r1", active: [], pending: [] } as never);
    vi.spyOn(api, "getSdxRotationPolicies").mockResolvedValue({ room_id: "r1", policies: [] } as never);
    wrap();
    await screen.findByTestId("sdx-roles-empty");
    expect(screen.queryByTestId("sdx-roles-list")).toBeNull();
  });

  it("renders a muted note (not an error) when SDX is off (422)", async () => {
    vi.spyOn(api, "getSdxRoles").mockRejectedValue(
      new ApiError(422, "mode_not_enabled", "SDX is not enabled on this deployment"),
    );
    vi.spyOn(api, "getSdxRotationPolicies").mockRejectedValue(
      new ApiError(422, "mode_not_enabled", "SDX is not enabled on this deployment"),
    );
    wrap();
    const note = await screen.findByTestId("sdx-roles-note");
    expect(note.textContent).toContain("SDX is not enabled");
  });

  it("U21: with members, assignment is a picker, not an ID text field", async () => {
    const user = userEvent.setup();
    const assignSpy = vi.spyOn(api, "assignSdxRole").mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxRoles").mockResolvedValue(roster);
    vi.spyOn(api, "getSdxRotationPolicies").mockResolvedValue(policies);
    wrap({ members: [{ agent_id: "a-9", handle: "scout-9" }] });
    const picker = await screen.findByTestId("sdx-role-agent");
    expect(picker.tagName).toBe("SELECT");
    expect(screen.getByTestId("sdx-role-assign").textContent).toMatch(/operator intervention/);
    await user.selectOptions(picker, "a-9");
    await user.click(screen.getByTestId("action-assign-role"));
    expect(assignSpy).toHaveBeenCalledWith("r1", expect.objectContaining({ agent_id: "a-9" }));
  });

  it("assigns a role: gated on agent_id, sends agent_id + role_key", async () => {
    const user = userEvent.setup();
    const assignSpy = vi.spyOn(api, "assignSdxRole").mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxRoles").mockResolvedValue(roster);
    vi.spyOn(api, "getSdxRotationPolicies").mockResolvedValue(policies);
    wrap();
    await screen.findByTestId("sdx-role-assign");
    const btn = screen.getByTestId("action-assign-role") as HTMLButtonElement;
    expect(btn.disabled).toBe(true); // no agent_id yet
    await user.type(screen.getByTestId("sdx-role-agent"), "agent-z");
    await user.selectOptions(screen.getByTestId("sdx-role-key"), "scout");
    expect((screen.getByTestId("action-assign-role") as HTMLButtonElement).disabled).toBe(false);
    await user.click(screen.getByTestId("action-assign-role"));
    expect(assignSpy).toHaveBeenCalledWith("r1", { agent_id: "agent-z", role_key: "scout" });
  });

  it("shows an error and does not crash when assign fails", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "assignSdxRole").mockRejectedValue(
      new ApiError(409, "role_conflict", "dissenter already held (max 1)"),
    );
    vi.spyOn(api, "getSdxRoles").mockResolvedValue(roster);
    vi.spyOn(api, "getSdxRotationPolicies").mockResolvedValue(policies);
    wrap();
    await screen.findByTestId("sdx-role-assign");
    await user.type(screen.getByTestId("sdx-role-agent"), "agent-z");
    await user.click(screen.getByTestId("action-assign-role"));
    const err = await screen.findByTestId("sdx-role-assign-error");
    expect(err.textContent).toContain("already held");
  });

  it("ends an active role: gated on reason, sends the assignment id + reason", async () => {
    const user = userEvent.setup();
    const endSpy = vi.spyOn(api, "endSdxRole").mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxRoles").mockResolvedValue(roster);
    vi.spyOn(api, "getSdxRotationPolicies").mockResolvedValue(policies);
    wrap();
    await screen.findByTestId("sdx-role-a1");
    const endBtn = screen.getByTestId("action-end-role-a1") as HTMLButtonElement;
    expect(endBtn.disabled).toBe(true); // no reason yet
    await user.type(screen.getByTestId("sdx-role-end-reason-a1"), "session ended");
    expect((screen.getByTestId("action-end-role-a1") as HTMLButtonElement).disabled).toBe(false);
    await user.click(screen.getByTestId("action-end-role-a1"));
    expect(endSpy).toHaveBeenCalledWith("r1", "a1", { reason: "session ended" });
  });

  it("renders approved rotation policies and approves a new version", async () => {
    const user = userEvent.setup();
    const approveSpy = vi
      .spyOn(api, "approveSdxRotationPolicy")
      .mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxRoles").mockResolvedValue(roster);
    vi.spyOn(api, "getSdxRotationPolicies")
      .mockResolvedValueOnce(policies)
      .mockResolvedValueOnce(policies);
    wrap();
    await screen.findByTestId("sdx-rotation-policies");
    expect(screen.getByTestId("sdx-rotation-policy-p1").textContent).toContain("dissenter");
    expect(screen.getByTestId("sdx-rotation-policy-p1").textContent).toContain("v2");
    // default selector is least_represented; approve with no seed
    await user.click(screen.getByTestId("action-approve-rotation-policy"));
    expect(approveSpy).toHaveBeenCalledWith("r1", {
      role_key: "dissenter",
      rule: { selector: "least_represented" },
    });
  });

  it("includes a seed in the rotation rule when one is typed", async () => {
    const user = userEvent.setup();
    const approveSpy = vi.spyOn(api, "approveSdxRotationPolicy").mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxRoles").mockResolvedValue(roster);
    vi.spyOn(api, "getSdxRotationPolicies").mockResolvedValue({ room_id: "r1", policies: [] } as never);
    wrap();
    await screen.findByTestId("sdx-role-policy-approve");
    await user.selectOptions(screen.getByTestId("sdx-pol-role"), "scout");
    await user.type(screen.getByTestId("sdx-pol-seed"), "tiebreak-9");
    await user.click(screen.getByTestId("action-approve-rotation-policy"));
    expect(approveSpy).toHaveBeenCalledWith("r1", {
      role_key: "scout",
      rule: { selector: "least_represented", seed: "tiebreak-9" },
    });
  });
});
