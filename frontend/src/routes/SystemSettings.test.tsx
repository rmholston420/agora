/**
 * System settings (§17.1 `/settings/system`): build info, the GPU strip data
 * (full view incl. unavailable + thermal-hold states), and the §15.5
 * scheduling-hold / global-kill controls — including the button gating (kill
 * disabled while held, release disabled while not held), the async busy
 * state, and error surfacing.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { SystemSettings } from "./SystemSettings";
import { api, ApiError } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(createElement(SystemSettings), { wrapper });
}

const GPU_OK = {
  available: true,
  since: "2026-12-01T00:00:00Z",
  sample_count: 2,
  samples: [
    {
      timestamp: null,
      device_key: "0",
      temperature: 71,
      utilization: 42,
      used_memory: 21_000,
      total_memory: 32_000,
      power: 380,
      power_limit: 400,
      sm_clock: 2092,
      throttle_reasons: null,
      available: true,
    },
    {
      timestamp: null,
      device_key: "0",
      temperature: 73,
      utilization: 55,
      used_memory: 22_000,
      total_memory: 32_000,
      power: 390,
      power_limit: 400,
      sm_clock: 2100,
      throttle_reasons: "sw_thermal",
      available: true,
    },
  ],
  thermal_hold: false,
  scheduling_hold: false,
  sample_interval_s: 1,
  pause_temp_c: 88,
  resume_temp_c: 78,
  retention_days: 7,
} as never;

describe("SystemSettings", () => {
  it("U08: never announces Scheduling enabled before the global-state query succeeds", async () => {
    vi.spyOn(api, "version").mockResolvedValue({
      name: "agora",
      version: "1.0.0",
    } as never);
    vi.spyOn(api, "getGlobalState").mockRejectedValue(new Error("offline"));
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue(GPU_OK);
    wrap();
    const hold = await screen.findByTestId("system-hold");
    expect(hold.textContent).toContain("Scheduling state unknown");
    expect(hold.textContent).not.toContain("Scheduling enabled");
    expect(
      (screen.getByTestId("system-kill") as HTMLButtonElement).disabled,
    ).toBe(true);
  });

  it("renders build info, the latest GPU sample, and the enabled scheduling state", async () => {
    vi.spyOn(api, "version").mockResolvedValue({
      name: "agora",
      version: "1.0.0",
    } as never);
    vi.spyOn(api, "getGlobalState").mockResolvedValue({
      scheduling_hold: false,
      kill_generation: 7,
      thermal_hold: false,
    } as never);
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue(GPU_OK);
    wrap();
    expect(await screen.findByTestId("system-version")).toHaveTextContent(
      "agora 1.0.0",
    );
    const gpu = await screen.findByTestId("system-gpu");
    // the LATEST sample wins (2nd entry)
    expect(gpu.textContent).toContain("73 °C");
    expect(gpu.textContent).toContain("55%");
    expect(gpu.textContent).toContain("22000 / 32000");
    expect(gpu.textContent).toContain("390 / 400 W");
    expect(gpu.textContent).toContain("2100 MHz");
    expect(gpu.textContent).toContain("sw_thermal");
    expect(screen.getByTestId("system-hold").textContent).toContain(
      "Scheduling enabled.",
    );
    expect(screen.getByTestId("system-hold").textContent).toContain(
      "kill generation 7",
    );
    // button gating: not held -> kill enabled, release disabled
    expect(
      (screen.getByTestId("system-kill") as HTMLButtonElement).disabled,
    ).toBe(false);
    expect(
      (screen.getByTestId("system-clear-hold") as HTMLButtonElement).disabled,
    ).toBe(true);
  });

  it("shows the GPU-unavailable note and the thermal-hold status when set", async () => {
    vi.spyOn(api, "version").mockResolvedValue({
      name: "agora",
      version: "1.0.0",
    } as never);
    vi.spyOn(api, "getGlobalState").mockResolvedValue({
      scheduling_hold: false,
      kill_generation: 0,
      thermal_hold: false,
    } as never);
    // the component reads thermal_hold from the GPU telemetry, not global state
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue({
      available: false,
      since: "2026-12-01T00:00:00Z",
      sample_count: 0,
      samples: [],
      thermal_hold: true,
      scheduling_hold: false,
      sample_interval_s: 1,
      pause_temp_c: 88,
      resume_temp_c: 78,
      retention_days: 7,
    } as never);
    wrap();
    await screen.findByTestId("system-gpu-unavailable");
    expect(await screen.findByTestId("system-thermal-hold")).toHaveTextContent(
      "THERMAL HOLD",
    );
    expect(screen.queryByTestId("system-gpu")).toBeNull();
  });

  it("disables the kill button while a persisted hold is active and shows the held banner", async () => {
    vi.spyOn(api, "version").mockResolvedValue({
      name: "agora",
      version: "1.0.0",
    } as never);
    vi.spyOn(api, "getGlobalState").mockResolvedValue({
      scheduling_hold: true,
      kill_generation: 19,
      thermal_hold: false,
    } as never);
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue(GPU_OK);
    wrap();
    await screen.findByText(/PERSISTED HOLD/); // waits for the global-state query
    expect(screen.getByTestId("system-hold").textContent).toContain(
      "kill generation 19",
    );
    expect(
      (screen.getByTestId("system-kill") as HTMLButtonElement).disabled,
    ).toBe(true);
    expect(
      (screen.getByTestId("system-clear-hold") as HTMLButtonElement).disabled,
    ).toBe(false);
  });

  it("issues a global kill, refetches global state, and surfaces the hold afterwards", async () => {
    const user = userEvent.setup();
    const kill = vi
      .spyOn(api, "globalKill")
      .mockResolvedValue({ ok: true } as never);
    const gs = vi
      .spyOn(api, "getGlobalState")
      .mockResolvedValueOnce({
        scheduling_hold: false,
        kill_generation: 7,
        thermal_hold: false,
      } as never)
      .mockResolvedValue({
        scheduling_hold: true,
        kill_generation: 8,
        thermal_hold: false,
      } as never);
    vi.spyOn(api, "version").mockResolvedValue({
      name: "agora",
      version: "1.0.0",
    } as never);
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue(GPU_OK);
    wrap();
    await screen.findByTestId("system-kill");
    await user.click(screen.getByTestId("system-kill"));
    expect(kill).toHaveBeenCalled();
    await vi.waitFor(() =>
      expect(gs.mock.calls.length).toBeGreaterThanOrEqual(2),
    );
    expect(await screen.findByText(/kill generation 8/)).toBeInTheDocument();
    expect(
      (screen.getByTestId("system-kill") as HTMLButtonElement).disabled,
    ).toBe(true);
  });

  it("releases the hold via clear-hold when held", async () => {
    const user = userEvent.setup();
    const clear = vi
      .spyOn(api, "globalClearHold")
      .mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getGlobalState").mockResolvedValue({
      scheduling_hold: true,
      kill_generation: 12,
      thermal_hold: false,
    } as never);
    vi.spyOn(api, "version").mockResolvedValue({
      name: "agora",
      version: "1.0.0",
    } as never);
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue(GPU_OK);
    wrap();
    await screen.findByTestId("system-clear-hold");
    await user.click(screen.getByTestId("system-clear-hold"));
    expect(clear).toHaveBeenCalled();
  });

  it("keeps the controls usable after an action error (message shown)", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "globalKill").mockRejectedValue(
      new ApiError(503, "unavailable", "worker down"),
    );
    vi.spyOn(api, "getGlobalState").mockResolvedValue({
      scheduling_hold: false,
      kill_generation: 3,
      thermal_hold: false,
    } as never);
    vi.spyOn(api, "version").mockResolvedValue({
      name: "agora",
      version: "1.0.0",
    } as never);
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue(GPU_OK);
    wrap();
    await screen.findByTestId("system-kill");
    await user.click(screen.getByTestId("system-kill"));
    expect(
      await screen.findByTestId("system-controls-error"),
    ).toHaveTextContent("worker down");
    // busy cleared -> the button is usable again
    await vi.waitFor(() =>
      expect(
        (screen.getByTestId("system-kill") as HTMLButtonElement).disabled,
      ).toBe(false),
    );
  });
});
