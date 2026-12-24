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

  const {
    data: gs,
    isPending,
    isError,
  } = useQuery({
    queryKey: ["global-state"],
    queryFn: ({ signal }) => api.getGlobalState(signal),
    refetchInterval: 5000, // hold/kill is global: poll so a kill in one tab surfaces in the nav
  });

  // U08: unknown is not "not held" — while the query is loading or failed,
  // never present scheduling as healthy or enable hold actions on a guess.
  const unknown = isPending || isError;
  const held = !unknown && (gs?.scheduling_hold ?? false);
  const gen = gs?.kill_generation ?? 0;

  // §16.2 / ADR-0075: live in-flight cancellation view. "draining" = a pause
  // or kill is converging and model calls are running to their next step
  // boundary; "idle" = nothing in flight. Shown only while draining.
  const progress = gs?.cancellation_progress;
  const draining = progress?.mode === "draining";
  const inFlight = draining
    ? Object.values(progress.per_room ?? {}).reduce(
        (sum, c) => sum + (c.in_flight ?? 0) + (c.queued ?? 0),
        0,
      )
    : 0;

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
      {unknown && (
        <span
          role="status"
          data-testid="global-state-unknown"
          className="nav-status hold"
        >
          {isError ? "GLOBAL STATE UNKNOWN" : "LOADING…"}
        </span>
      )}
      {held && (
        <span
          role="status"
          data-testid="global-hold"
          className="nav-status hold"
        >
          HOLD · gen {gen}
        </span>
      )}
      {draining && (
        <span
          role="status"
          data-testid="global-cancel-progress"
          className="nav-status hold"
          title="pause/kill in flight: activations running to their next step boundary"
        >
          DRAINING · {inFlight} in flight
        </span>
      )}
      <button
        type="button"
        data-testid="global-kill"
        disabled={busy !== null || unknown || held}
        title={
          held
            ? "hold already active"
            : "kill all runs and persist a scheduling hold"
        }
        onClick={() => void act("kill")}
      >
        Stop all discussions
      </button>
      {busy !== null || unknown || held ? (
        <span className="muted" data-testid="global-kill-reason">
          {" "}
          ({busy !== null ? "a global action is in flight" : unknown ? "waiting for server state" : "a hold is already active"})
        </span>
      ) : null}
      <button
        type="button"
        data-testid="global-clear-hold"
        disabled={busy !== null || unknown || !held}
        title={held ? "release the scheduling hold" : "no hold to release"}
        onClick={() => void act("clear")}
      >
        Release hold
      </button>
      {busy !== null || unknown || !held ? (
        <span className="muted" data-testid="global-clear-reason">
          {" "}
          ({busy !== null ? "a global action is in flight" : unknown ? "waiting for server state" : "no hold to release — releasing a hold does not restart stopped work"})
        </span>
      ) : null}
      {error !== null && (
        <span role="alert" data-testid="global-controls-error">
          {error}
        </span>
      )}
    </span>
  );
}
