import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { GpuStrip } from "./GpuStrip";
import { api } from "../api/client";

afterEach(cleanup);

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const baseSample: import("../api/client").GpuSampleOut = {
  timestamp: "2026-01-01T00:00:00Z",
  device_key: "0",
  temperature: 70,
  utilization: 42,
  used_memory: 10000,
  total_memory: 24000,
  power: 300,
  power_limit: 400,
  sm_clock: 2400,
  throttle_reasons: null as string | null,
  available: true,
};

function mockGpu(samples: typeof baseSample[], extra: Record<string, unknown> = {}) {
  return vi.spyOn(api, "gpuTelemetry").mockResolvedValue({
    available: true,
    since: "",
    sample_count: samples.length,
    samples,
    thermal_hold: false,
    scheduling_hold: false,
    sample_interval_s: 2,
    pause_temp_c: 87,
    resume_temp_c: 80,
    retention_days: 14,
    ...extra,
  } as never);
}

describe("GpuStrip", () => {
  it("shows loading before data", () => {
    vi.spyOn(api, "gpuTelemetry").mockImplementation(() => new Promise(() => {}));
    wrap(<GpuStrip />);
    expect(screen.getByTestId("gpu-strip").getAttribute("data-state")).toBe("loading");
  });

  it("shows unavailable when NVML is missing", async () => {
    mockGpu([], { available: false });
    wrap(<GpuStrip />);
    await vi.waitFor(() =>
      expect(screen.getByTestId("gpu-strip").getAttribute("data-state")).toBe("unavailable"),
    );
    expect(screen.getByTestId("gpu-strip")).toHaveTextContent("GPU unavailable");
  });

  it("shows unavailable when the latest sample is unavailable", async () => {
    mockGpu([{ ...baseSample, available: false }]);
    wrap(<GpuStrip />);
    await vi.waitFor(() =>
      expect(screen.getByTestId("gpu-strip").getAttribute("data-state")).toBe("unavailable"),
    );
  });

  it("renders the latest sample with VRAM percent", async () => {
    mockGpu([{ ...baseSample, temperature: 40 }, { ...baseSample, temperature: 70 }]);
    wrap(<GpuStrip />);
    await vi.waitFor(() => expect(screen.getByTestId("gpu-strip").getAttribute("data-state")).toBe("ok"));
    expect(screen.getByTestId("gpu-temp")).toHaveTextContent("70°C");
    expect(screen.getByTestId("gpu-util")).toHaveTextContent("42%");
    expect(screen.getByTestId("gpu-vram")).toHaveTextContent("42%"); // round(10000/24000)
    expect(screen.getByTestId("gpu-power")).toHaveTextContent("300W");
    expect(screen.getByTestId("gpu-clock")).toHaveTextContent("2400MHz");
  });

  it("marks thermal hold and throttling", async () => {
    mockGpu([{ ...baseSample, temperature: 90, throttle_reasons: "0x1" }], { thermal_hold: true });
    wrap(<GpuStrip />);
    await vi.waitFor(() =>
      expect(screen.getByTestId("gpu-strip").getAttribute("data-state")).toBe("thermal-hold"),
    );
    expect(screen.getByTestId("gpu-strip").getAttribute("data-throttle")).toBe("1");
    expect(screen.getByText("thermal hold")).toBeTruthy();
  });

  it("renders placeholders for null fields", async () => {
    mockGpu([{ ...baseSample, temperature: null, utilization: null, used_memory: null, power: null, sm_clock: null }]);
    wrap(<GpuStrip />);
    await vi.waitFor(() => expect(screen.getByTestId("gpu-strip").getAttribute("data-state")).toBe("ok"));
    expect(screen.getByTestId("gpu-temp")).toHaveTextContent("temp —");
    expect(screen.getByTestId("gpu-util")).toHaveTextContent("—");
    expect(screen.getByTestId("gpu-vram")).toHaveTextContent("—");
  });
});
