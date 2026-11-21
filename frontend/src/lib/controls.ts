/**
 * Control availability model (T4.5, spec §15 / §17.3).
 *
 * §17.3: "All operator controls must be keyboard accessible, have clear
 * disabled reasons, and show acknowledged server state rather than
 * optimistic pause guarantees." This module is the pure decision for
 * pause/step/resume/stop: given the room status, whether a run exists, and
 * the global hold state, it returns which controls are enabled and WHY the
 * rest are disabled — the rail renders exactly these strings, and the
 * vitest suite pins them against the spec's command preconditions.
 */

export type RoomStatus = "idle" | "running" | "paused" | "stepping" | "completed" | "failed";

export type ControlKind = "pause" | "step" | "resume" | "stop";

export interface ControlState {
  status: RoomStatus;
  hasRun: boolean;
  held: boolean;
}

export interface ControlAvailability {
  kind: ControlKind;
  enabled: boolean;
  /** null when enabled; otherwise the clear disabled reason (§17.3). */
  reason: string | null;
}

const ACTIVE: RoomStatus[] = ["running", "stepping"];

/**
 * Map a room status to the set of enabled controls. The disabled reasons are
 * the operator-facing mirror of the backend preconditions (commands.py):
 *
 * - pause: running or stepping, and not globally held (§15.1)
 * - step:  paused, and no step already in flight (§15.3)
 * - resume: paused, and not globally held (hold blocks resume, §15.2)
 * - stop:  any active state (running/stepping/paused), §15.4
 */
export function controlAvailability(s: ControlState): Record<ControlKind, ControlAvailability> {
  const out = {} as Record<ControlKind, ControlAvailability>;

  out.pause = {
    kind: "pause",
    enabled: ACTIVE.includes(s.status) && !s.held,
    reason: !ACTIVE.includes(s.status)
      ? s.status === "paused"
        ? "already paused"
        : s.hasRun
          ? "run is not active"
          : "no active run"
      : s.held
        ? "global hold is active"
        : null,
  };

  out.step = {
    kind: "step",
    enabled: s.status === "paused",
    reason:
      s.status === "paused" ? null : s.status === "stepping" ? "a step is in flight" : "room is not paused",
  };

  out.resume = {
    kind: "resume",
    enabled: s.status === "paused" && !s.held,
    reason: s.status !== "paused" ? "room is not paused" : s.held ? "global hold blocks resume" : null,
  };

  out.stop = {
    kind: "stop",
    enabled: s.status === "running" || s.status === "stepping" || s.status === "paused",
    reason:
      s.status === "running" || s.status === "stepping" || s.status === "paused"
        ? null
        : s.hasRun
          ? "run is already finished"
          : "no active run",
  };

  return out;
}

/**
 * Budget bar data (§17.2): spent/reserved/remaining for a numeric budget
 * dimension. `remaining` is floored at 0; `pct` is the spent share of the
 * budget for the bar fill (capped at 1).
 */
export interface BudgetBar {
  key: string;
  budget: number;
  spent: number;
  reserved: number;
  remaining: number;
  pct: number;
}

export function budgetBar(key: string, budget: number, spent: number, reserved: number): BudgetBar {
  const remaining = Math.max(0, budget - spent - reserved);
  const pct = budget > 0 ? Math.min(1, spent / budget) : 0;
  return { key, budget, spent, reserved, remaining, pct };
}

/** The known numeric budget dimensions shown as bars; others stay in the raw
 *  JSON (unknown dimensions are still displayed, never dropped). */
export const BUDGET_DIMENSIONS = ["max_activations"] as const;
