/**
 * GlobalControls tests (T4.5, spec §15.5 / §17.2 / SEC-9): the persistent
 * global kill + hold surface. The kill button is disabled while a hold is
 * active (there is nothing left to kill); the release button is enabled only
 * when a hold exists; a failed command surfaces an error and leaves the
 * buttons in a sane state; the server-acknowledged state (kill generation +
 * hold) is displayed, never an optimistic toggle.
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
import { GlobalControls } from "./GlobalControls";
import { api } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const gs = {
  scheduling_hold: false,
  kill_generation: 0,
  thermal_hold: false,
} as const;

type GlobalState = {
  scheduling_hold: boolean;
  kill_generation: number;
  thermal_hold: boolean;
  cancellation_progress?: {
    mode: string;
    per_room: Record<string, { in_flight: number; queued: number }>;
  };
};

function wrap(state: Partial<GlobalState> = gs) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  vi.spyOn(api, "getGlobalState").mockResolvedValue({ ...gs, ...state });
  return render(
    <QueryClientProvider client={qc}>
      <GlobalControls />
    </QueryClientProvider>,
  );
}

describe("GlobalControls", () => {
  it("U08: a failed global-state query shows UNKNOWN, never healthy, and disables actions", async () => {
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    vi.spyOn(api, "getGlobalState").mockRejectedValue(new Error("offline"));
    render(
      <QueryClientProvider client={qc}>
        <GlobalControls />
      </QueryClientProvider>,
    );
    await waitFor(() =>
      expect(screen.getByTestId("global-state-unknown")).toHaveTextContent(
        "GLOBAL STATE UNKNOWN",
      ),
    );
    expect(screen.queryByTestId("global-hold")).toBeNull();
    expect(screen.getByTestId("global-kill")).toBeDisabled();
    expect(screen.getByTestId("global-clear-hold")).toBeDisabled();
  });

  it("shows no hold indicator when not held; Kill enabled, Release disabled", async () => {
    wrap({ scheduling_hold: false, kill_generation: 2 });
    const kill = await screen.findByTestId("global-kill");
    // Actions stay disabled until the state query resolves (U08).
    await waitFor(() => expect(kill).toBeEnabled());
    expect(screen.queryByTestId("global-hold")).toBeNull();
    expect(screen.getByTestId("global-clear-hold")).toBeDisabled();
  });

  it("shows the HOLD indicator with the kill generation when held; Kill disabled, Release enabled", async () => {
    wrap({ scheduling_hold: true, kill_generation: 4 });
    const hold = await screen.findByTestId("global-hold");
    expect(hold).toHaveTextContent("HOLD · gen 4");
    expect(screen.getByTestId("global-kill")).toBeDisabled();
    expect(screen.getByTestId("global-clear-hold")).toBeEnabled();
  });

  it("kill calls api.globalKill and invalidates the state (hold surfaces on refetch)", async () => {
    // Kill flips the hold on the server; the invalidation refetch shows it.
    let held = false;
    wrap();
    vi.spyOn(api, "getGlobalState").mockImplementation(async () => ({
      ...gs,
      scheduling_hold: held,
    }));
    const kill = vi.spyOn(api, "globalKill").mockImplementation(async () => {
      held = true;
      return { kill_generation: 1, hold: true };
    });
    const btn = await screen.findByTestId("global-kill");
    await waitFor(() => expect(btn).toBeEnabled());
    fireEvent.click(btn);
    await waitFor(() => expect(kill).toHaveBeenCalledTimes(1));
    // After the invalidation refetch, the HOLD indicator appears and Kill disables.
    await screen.findByTestId("global-hold");
    expect(screen.getByTestId("global-kill")).toBeDisabled();
  });

  it("release calls api.globalClearHold and clears the hold indicator", async () => {
    let held = true;
    wrap({ scheduling_hold: true, kill_generation: 4 });
    vi.spyOn(api, "getGlobalState").mockImplementation(async () => ({
      ...gs,
      scheduling_hold: held,
      kill_generation: 4,
    }));
    const clear = vi
      .spyOn(api, "globalClearHold")
      .mockImplementation(async () => {
        held = false;
        return { scheduling_hold: false, kill_generation: 4 };
      });
    const btn = await screen.findByTestId("global-clear-hold");
    // Wait for the query to resolve (HOLD visible) so `held` is true and the
    // button is actually enabled before we click.
    await screen.findByTestId("global-hold");
    fireEvent.click(btn);
    await waitFor(() => expect(clear).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.queryByTestId("global-hold")).toBeNull());
  });

  it("a failed kill surfaces an error and re-enables the button", async () => {
    vi.spyOn(api, "globalKill").mockRejectedValue(
      new Error("503: worker unavailable"),
    );
    wrap({ scheduling_hold: false, kill_generation: 0 });
    const btn = await screen.findByTestId("global-kill");
    await waitFor(() => expect(btn).toBeEnabled());
    fireEvent.click(btn);
    expect(
      await screen.findByTestId("global-controls-error"),
    ).toHaveTextContent("503: worker unavailable");
    // Busy cleared: the button is usable again.
    await waitFor(() => expect(btn).toBeEnabled());
  });

  it("shows DRAINING with the in-flight total while cancellation_progress is draining", async () => {
    wrap({
      scheduling_hold: false,
      kill_generation: 0,
      cancellation_progress: {
        mode: "draining",
        per_room: {
          "room-a": { in_flight: 2, queued: 1 },
          "room-b": { in_flight: 0, queued: 3 },
        },
      },
    });
    const drain = await screen.findByTestId("global-cancel-progress");
    // 2 + 1 + 0 + 3 = 6 in flight across rooms.
    expect(drain).toHaveTextContent("DRAINING · 6 in flight");
  });

  it("hides the draining indicator when mode is idle (empty per_room)", async () => {
    wrap({
      scheduling_hold: false,
      kill_generation: 0,
      cancellation_progress: { mode: "idle", per_room: {} },
    });
    await screen.findByTestId("global-kill");
    expect(screen.queryByTestId("global-cancel-progress")).toBeNull();
  });
});
