/**
 * SDX S3 (T3.x) — dynamics triage: the alert queue with operator triage
 * (acknowledge keeps open; resolve clears + deactivates owned effects), the
 * open-only filter, the 422 flag-off muted note, and the append-only
 * intervention-policy list + approve form (alternating requires a seed).
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { SdxDynamics } from "./SdxDynamics";
import { api, ApiError } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(createElement(SdxDynamics, { roomId: "r1" }), { wrapper });
}

const alerts = {
  room_id: "r1",
  items: [
    {
      id: "al1",
      alert_type: "stall",
      scope_kind: "room",
      scope_id: "r1",
      status: "open",
      recommendation: "consider a nudge",
      metric_snapshot_ids: ["m1"],
      opened_at: "2026-12-01T10:00:00Z",
      closed_at: null,
    },
    {
      id: "al2",
      alert_type: "divergence",
      scope_kind: "room",
      scope_id: "r1",
      status: "resolved",
      recommendation: null,
      metric_snapshot_ids: [],
      opened_at: "2026-11-30T10:00:00Z",
      closed_at: "2026-11-30T12:00:00Z",
    },
  ],
} as never;

const policy = {
  room_id: "r1",
  current_version: 1,
  policies: [
    {
      version: 1,
      rules: { stall_minutes: 20 },
      evaluation_mode: "shadow",
      seed: "",
      approved_by_operator_at: "2026-11-15T00:00:00Z",
    },
  ],
} as never;

describe("SdxDynamics (T3.x)", () => {
  it("renders alerts with type, status, recommendation, and an open count", async () => {
    vi.spyOn(api, "getSdxAlerts").mockResolvedValue(alerts);
    vi.spyOn(api, "getSdxInterventionPolicy").mockResolvedValue(policy);
    wrap();
    const count = await screen.findByTestId("sdx-dynamics-count");
    expect(count.textContent).toContain("1 open alerts");
    const row = screen.getByTestId("sdx-alert-al1");
    expect(row.textContent).toContain("stall");
    expect(row.textContent).toContain("open");
    expect(row.textContent).toContain("consider a nudge");
    // resolved alert has no action buttons
    expect(screen.getByTestId("sdx-alert-al2").textContent).toContain("resolved");
    expect(screen.queryByTestId("action-ack-alert-al2")).toBeNull();
  });

  it("shows the empty state when there are no alerts", async () => {
    vi.spyOn(api, "getSdxAlerts").mockResolvedValue({ room_id: "r1", items: [] } as never);
    vi.spyOn(api, "getSdxInterventionPolicy").mockResolvedValue({ room_id: "r1", current_version: null, policies: [] } as never);
    wrap();
    await screen.findByTestId("sdx-dynamics-empty");
    expect(screen.queryByTestId("sdx-alerts")).toBeNull();
  });

  it("renders a muted note (not an error) when SDX is off (422)", async () => {
    vi.spyOn(api, "getSdxAlerts").mockRejectedValue(
      new ApiError(422, "mode_not_enabled", "SDX is not enabled on this deployment"),
    );
    vi.spyOn(api, "getSdxInterventionPolicy").mockRejectedValue(
      new ApiError(422, "mode_not_enabled", "SDX is not enabled on this deployment"),
    );
    wrap();
    const note = await screen.findByTestId("sdx-dynamics-note");
    expect(note.textContent).toContain("SDX is not enabled");
  });

  it("filters to open-only alerts via the checkbox", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getSdxAlerts").mockResolvedValue(alerts);
    vi.spyOn(api, "getSdxInterventionPolicy").mockResolvedValue(policy);
    wrap();
    await screen.findByTestId("sdx-alerts");
    expect(screen.getByTestId("sdx-alert-al2")).toBeTruthy(); // resolved visible
    await user.click(screen.getByTestId("sdx-alerts-open-only"));
    // after filter, only the open alert remains
    expect(screen.getByTestId("sdx-alert-al1")).toBeTruthy();
    await vi.waitFor(() => expect(screen.queryByTestId("sdx-alert-al2")).toBeNull());
  });

  it("acknowledges an open alert, sending the alert id + action", async () => {
    const user = userEvent.setup();
    const ackSpy = vi.spyOn(api, "ackSdxAlert").mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxAlerts").mockResolvedValue(alerts);
    vi.spyOn(api, "getSdxInterventionPolicy").mockResolvedValue(policy);
    wrap();
    await screen.findByTestId("action-ack-alert-al1");
    await user.click(screen.getByTestId("action-ack-alert-al1"));
    expect(ackSpy).toHaveBeenCalledWith("r1", "al1", "acknowledge");
  });

  it("resolves an open alert, sending action=resolve", async () => {
    const user = userEvent.setup();
    const ackSpy = vi.spyOn(api, "ackSdxAlert").mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxAlerts").mockResolvedValue(alerts);
    vi.spyOn(api, "getSdxInterventionPolicy").mockResolvedValue(policy);
    wrap();
    await screen.findByTestId("action-resolve-alert-al1");
    await user.click(screen.getByTestId("action-resolve-alert-al1"));
    expect(ackSpy).toHaveBeenCalledWith("r1", "al1", "resolve");
  });

  it("renders the intervention policy list + current version", async () => {
    vi.spyOn(api, "getSdxAlerts").mockResolvedValue(alerts);
    vi.spyOn(api, "getSdxInterventionPolicy").mockResolvedValue(policy);
    wrap();
    await screen.findByTestId("sdx-intervention-policies");
    expect(screen.getByTestId("sdx-intervention-policy-v1").textContent).toContain("shadow");
    expect(screen.getByTestId("sdx-dynamics-policy-version").textContent).toContain("v1");
  });

  it("approves a new policy in shadow mode (no seed required)", async () => {
    const user = userEvent.setup();
    const approveSpy = vi.spyOn(api, "approveSdxInterventionPolicy").mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxAlerts").mockResolvedValue(alerts);
    vi.spyOn(api, "getSdxInterventionPolicy").mockResolvedValue(policy);
    wrap();
    await screen.findByTestId("sdx-policy-approve");
    // default mode is shadow
    await user.click(screen.getByTestId("action-approve-intervention-policy"));
    expect(approveSpy).toHaveBeenCalledWith("r1", { rules: {}, evaluation_mode: "shadow", seed: "" });
  });

  it("gates the alternating approve on a seed, and sends the seed", async () => {
    const user = userEvent.setup();
    const approveSpy = vi.spyOn(api, "approveSdxInterventionPolicy").mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxAlerts").mockResolvedValue(alerts);
    vi.spyOn(api, "getSdxInterventionPolicy").mockResolvedValue(policy);
    wrap();
    await screen.findByTestId("sdx-policy-approve");
    await user.selectOptions(screen.getByTestId("sdx-policy-mode"), "alternating");
    const btn = screen.getByTestId("action-approve-intervention-policy") as HTMLButtonElement;
    expect(btn.disabled).toBe(true); // no seed yet
    await user.type(screen.getByTestId("sdx-policy-seed"), "alt-seed");
    expect((screen.getByTestId("action-approve-intervention-policy") as HTMLButtonElement).disabled).toBe(false);
    await user.click(screen.getByTestId("action-approve-intervention-policy"));
    expect(approveSpy).toHaveBeenCalledWith("r1", { rules: {}, evaluation_mode: "alternating", seed: "alt-seed" });
  });
});
