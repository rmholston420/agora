/**
 * System settings (§17.1 `/settings/system`): the operator's global system
 * surface — build info (version), GPU thermal/VRAM state (the §17.2 GPU
 * strip data, full view), and the persisted scheduling hold / global kill
 * (§15.5 / SEC-9). This is a read surface plus the two global kill/hold
 * commands; it reuses the same client methods as the nav GlobalControls.
 */
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";

export function SystemSettings() {
  const qc = useQueryClient();
  const [busy, setBusy] = useState<"kill" | "clear" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const version = useQuery({
    queryKey: ["app-version"],
    queryFn: ({ signal }) => api.version(signal),
    staleTime: Infinity,
  });
  const gs = useQuery({
    queryKey: ["global-state"],
    queryFn: ({ signal }) => api.getGlobalState(signal),
    refetchInterval: 5000,
  });
  const gpu = useQuery({
    queryKey: ["gpu"],
    queryFn: ({ signal }) => api.gpuTelemetry({ signal }),
    refetchInterval: 5000,
  });

  const act = async (kind: "kill" | "clear") => {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "kill") await api.globalKill();
      else await api.globalClearHold();
      await qc.invalidateQueries({ queryKey: ["global-state"] });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  };

  const held = gs.data?.scheduling_hold ?? false;
  const thermal = gpu.data?.thermal_hold ?? false;
  const latest = gpu.data?.samples[gpu.data.samples.length - 1];

  return (
    <main className="card" data-testid="system-settings">
      <header className="page-head">
        <div>
          <h1>System settings</h1>
          <p className="page-desc">
            Build information, environment, and operational controls.
          </p>
        </div>
      </header>

      <section aria-label="build">
        <h2>Build</h2>
        {version.data ? (
          <p data-testid="system-version">
            {version.data.name} <code>{version.data.version}</code>
          </p>
        ) : (
          <p className="muted">loading build info…</p>
        )}
      </section>

      <section aria-label="gpu">
        <h2>GPU</h2>
        {gpu.data?.available === false ? (
          <p className="muted" data-testid="system-gpu-unavailable">
            GPU telemetry unavailable (NVML missing).
          </p>
        ) : latest && latest.available ? (
          <dl className="system-gpu" data-testid="system-gpu">
            <div>
              <dt>temperature</dt>
              <dd>{latest.temperature} °C</dd>
            </div>
            <div>
              <dt>utilization</dt>
              <dd>{latest.utilization}%</dd>
            </div>
            <div>
              <dt>memory</dt>
              <dd>
                {latest.used_memory} / {latest.total_memory}
              </dd>
            </div>
            <div>
              <dt>power</dt>
              <dd>
                {latest.power} / {latest.power_limit} W
              </dd>
            </div>
            <div>
              <dt>sm clock</dt>
              <dd>{latest.sm_clock} MHz</dd>
            </div>
            <div>
              <dt>throttle</dt>
              <dd>{latest.throttle_reasons ?? "none"}</dd>
            </div>
          </dl>
        ) : (
          <p className="muted">sampling…</p>
        )}
        {thermal && (
          <p
            role="status"
            data-testid="system-thermal-hold"
            className="nav-status hold"
          >
            THERMAL HOLD active
          </p>
        )}
      </section>

      <section aria-label="scheduling">
        <h2>Scheduling</h2>
        <p data-testid="system-hold" role="status">
          {gs.isPending || gs.isError
            ? "Scheduling state unknown — waiting on the server."
            : held
              ? "PERSISTED HOLD — scheduling blocked."
              : "Scheduling enabled."}{" "}
          <span className="muted">
            {gs.isPending || gs.isError
              ? "kill generation unknown"
              : `kill generation ${gs.data?.kill_generation ?? 0}`}
          </span>
        </p>
        {error !== null && (
          <span role="alert" data-testid="system-controls-error">
            {error}
          </span>
        )}
        <button
          type="button"
          data-testid="system-kill"
          disabled={busy !== null || gs.isPending || gs.isError || held}
          title={
            held
              ? "hold already active"
              : "kill all runs and persist a scheduling hold"
          }
          onClick={() => void act("kill")}
        >
          Kill all + hold
        </button>{" "}
        <button
          type="button"
          data-testid="system-clear-hold"
          disabled={busy !== null || gs.isPending || gs.isError || !held}
          title={held ? "release the scheduling hold" : "no hold to release"}
          onClick={() => void act("clear")}
        >
          Release hold
        </button>
      </section>
    </main>
  );
}
