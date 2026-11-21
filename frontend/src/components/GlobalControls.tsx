/**
 * Global control (T4.5, spec §15.5 / §17.2 / SEC-9).
 *
 * Persistent global kill + hold-state control. SEC-9: visible from every page
 * (rendered in the App nav shell). The hold is PERSISTENT — a crash midway
 * leaves scheduling blocked, and only the explicit authenticated
 * `clear-hold` command releases it (§15.5). We show the server-acknowledged
 * state (kill generation + hold) rather than an optimistic toggle.
 */
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";

export function GlobalControls() {
  const qc = useQueryClient();
  const [busy, setBusy] = useState<"kill" | "clear" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: gs } = useQuery({
    queryKey: ["global-state"],
    queryFn: ({ signal }) => api.getGlobalState(signal),
    refetchInterval: 5000, // hold/kill is global: poll so a kill in one tab surfaces in the nav
  });

  const held = gs?.scheduling_hold ?? false;
  const gen = gs?.kill_generation ?? 0;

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

  return (
    <span className="global-controls" role="group" aria-label="global controls">
      {held && (
        <span role="status" data-testid="global-hold" className="nav-status hold">
          HOLD · gen {gen}
        </span>
      )}
      <button
        type="button"
        data-testid="global-kill"
        disabled={busy !== null || held}
        title={held ? "hold already active" : "kill all runs and persist a scheduling hold"}
        onClick={() => void act("kill")}
      >
        Kill
      </button>
      <button
        type="button"
        data-testid="global-clear-hold"
        disabled={busy !== null || !held}
        title={held ? "release the scheduling hold" : "no hold to release"}
        onClick={() => void act("clear")}
      >
        Release
      </button>
      {error !== null && (
        <span role="alert" data-testid="global-controls-error">
          {error}
        </span>
      )}
    </span>
  );
}
