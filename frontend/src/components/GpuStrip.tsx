/**
 * GPU strip (spec §17.2, §19.2). Persistent in the nav so the operator sees
 * thermal/VRAM/util/power/clock/throttle state (and the unavailable state)
 * from every page. The GPU is a system resource, not a room object, so it
 * polls the global telemetry endpoint rather than a room-scoped route.
 */
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { GpuSampleOut } from "../api/client";

/** 5s poll: the server samples at ~2s, so this stays responsive without load. */
const POLL_MS = 5000;

export function GpuStrip() {
  const { data } = useQuery({
    queryKey: ["gpu"],
    queryFn: ({ signal }) => api.gpuTelemetry({ signal }),
    refetchInterval: POLL_MS,
  });

  if (!data) {
    return (
      <span className="gpu-strip" data-testid="gpu-strip" data-state="loading">
        <span className="muted">GPU —</span>
      </span>
    );
  }

  // §19.2: NVML unavailable → report once, mark telemetry unavailable,
  // disable sampling without crashing. The UI must show the unavailable state.
  if (!data.available) {
    return (
      <span className="gpu-strip" data-testid="gpu-strip" data-state="unavailable" title="GPU telemetry unavailable (NVML missing)">
        <span className="citation-badge citation-badge--unverified">GPU unavailable</span>
      </span>
    );
  }

  const latest = data.samples[data.samples.length - 1];
  if (!latest || !latest.available) {
    return (
      <span className="gpu-strip" data-testid="gpu-strip" data-state="unavailable">
        <span className="citation-badge citation-badge--unverified">GPU unavailable</span>
      </span>
    );
  }
  return <GpuSample latest={latest} hold={data.thermal_hold} />;
}

function GpuSample({ latest, hold }: { latest: GpuSampleOut; hold: boolean }) {
  const throttle = latest.throttle_reasons != null && latest.throttle_reasons !== "" && latest.throttle_reasons !== "0x0";
  const vramPct =
    latest.used_memory != null && latest.total_memory != null && latest.total_memory > 0
      ? Math.round((latest.used_memory / latest.total_memory) * 100)
      : null;
  const tempKind =
    latest.temperature != null && latest.temperature >= 87 ? "unverified" : latest.temperature != null && latest.temperature >= 75 ? "normalized" : "verified";
  return (
    <span
      className="gpu-strip"
      data-testid="gpu-strip"
      data-state={hold ? "thermal-hold" : "ok"}
      data-temp={latest.temperature ?? ""}
      data-util={latest.utilization ?? ""}
      data-power={latest.power ?? ""}
      data-vram-pct={vramPct ?? ""}
      data-throttle={throttle ? "1" : "0"}
      title={latest.throttle_reasons ? `throttle: ${latest.throttle_reasons}` : undefined}
    >
      {hold && (
        <span className="citation-badge citation-badge--unverified" role="status">
          thermal hold
        </span>
      )}
      <span className={`citation-badge citation-badge--${tempKind}`} data-testid="gpu-temp">
        {latest.temperature != null ? `${latest.temperature}°C` : "temp —"}
      </span>
      <span className="muted" data-testid="gpu-util">
        util {latest.utilization != null ? `${latest.utilization}%` : "—"}
      </span>
      <span className="muted" data-testid="gpu-vram">
        vram {vramPct != null ? `${vramPct}%` : "—"}
      </span>
      <span className="muted" data-testid="gpu-power">
        {latest.power != null ? `${latest.power}W` : "—"}
      </span>
      <span className="muted" data-testid="gpu-clock">
        {latest.sm_clock != null ? `${latest.sm_clock}MHz` : "—"}
      </span>
      {throttle && <span className="citation-badge citation-badge--unverified">throttle</span>}
    </span>
  );
}
