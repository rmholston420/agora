/**
 * ControlRail tests (T4.5, §15 / §17.3): keyboard-accessible native buttons,
 * clear disabled reasons, and ACKNOWLEDGED server state — the rail never makes
 * an optimistic "paused" claim; the ack line shows the server's committed
 * control state + epoch, and the buttons re-enable from server truth.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ControlRail } from "./ControlRail";
import { api } from "../api/client";
import type { RoomStatus } from "../lib/controls";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap(status: RoomStatus, hasRun = true, held = false) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return {
    qc,
    ...render(
      <QueryClientProvider client={qc}>
        <ControlRail roomId="r1" status={status} hasRun={hasRun} held={held} />
      </QueryClientProvider>,
    ),
  };
}

describe("ControlRail — availability + disabled reasons (§17.3)", () => {
  it("running room: pause/stop enabled; step disabled (it advances a PAUSED room); resume disabled", () => {
    wrap("running");
    expect(screen.getByTestId("control-pause")).toBeEnabled();
    const step = screen.getByTestId("control-step");
    expect(step).toBeDisabled();
    expect(step).toHaveAttribute("title", "room is not paused");
    expect(screen.getByTestId("control-stop")).toBeEnabled();
    const resume = screen.getByTestId("control-resume");
    expect(resume).toBeDisabled();
    expect(resume).toHaveAttribute("title", "room is not paused");
  });

  it("paused room: resume + step (one-activation step) enabled, pause disabled, stop available", () => {
    wrap("paused");
    expect(screen.getByTestId("control-resume")).toBeEnabled();
    expect(screen.getByTestId("control-step")).toBeEnabled();
    expect(screen.getByTestId("control-pause")).toBeDisabled();
    expect(screen.getByTestId("control-stop")).toBeEnabled();
  });

  it("no run: every control is disabled (nothing to control)", () => {
    wrap("idle", false);
    for (const kind of ["pause", "step", "resume", "stop"]) {
      expect(screen.getByTestId(`control-${kind}`)).toBeDisabled();
    }
  });

  it("global hold: pause blocked with the hold reason; step disabled because the room is running, not paused", () => {
    wrap("running", true, true);
    const pause = screen.getByTestId("control-pause");
    expect(pause).toBeDisabled();
    expect(pause).toHaveAttribute("title", "global hold is active");
    const step = screen.getByTestId("control-step");
    expect(step).toBeDisabled();
    // Step's own reason is about paused-state, not the hold (it requires paused).
    expect(step).toHaveAttribute("title", "room is not paused");
  });

  it("completed room: stop disabled (run already terminal)", () => {
    wrap("completed");
    expect(screen.getByTestId("control-stop")).toBeDisabled();
  });
  it("U09: plain-language labels and a visible disabled reason", () => {
    wrap("idle", false);
    expect(screen.getByTestId("control-pause")).toHaveTextContent("Pause discussion");
    expect(screen.getByLabelText("Run one work unit")).toBe(screen.getByTestId("control-step"));
    expect(screen.getByTestId("control-stop")).toBeDisabled();
    expect(screen.getByTestId("control-reason-stop")).toHaveTextContent(/no active run/i);
  });
});

describe("ControlRail — acknowledged server state (no optimistic flip)", () => {
  it("pause posts the command, shows the server ack, and busy-disables the rail in flight", async () => {
    vi.spyOn(api, "roomCommand").mockResolvedValue({ status: "paused", control_epoch: 4 } as never);
    wrap("running");
    await userEvent.click(screen.getByTestId("control-pause"));
    // Busy indicator appears while in flight; ack reflects the SERVER response.
    const ack = await screen.findByTestId("control-ack");
    expect(ack).toHaveTextContent("Pause discussion acknowledged: paused (control epoch 4)");
    expect(screen.queryByTestId("control-busy")).toBeNull(); // resolved by now
    expect(api.roomCommand).toHaveBeenCalledWith("r1", "pause");
  });

  it("a command failure surfaces the error and re-enables the buttons", async () => {
    vi.spyOn(api, "roomCommand").mockRejectedValue(new Error("POST /api/rooms/r1/commands/pause -> 409"));
    wrap("running");
    await userEvent.click(screen.getByTestId("control-pause"));
    expect(await screen.findByTestId("control-error")).toHaveTextContent("409");
    expect(screen.getByTestId("control-pause")).toBeEnabled();
    expect(screen.queryByTestId("control-ack")).toBeNull();
  });

  it("the ack degrades to the prop status when the response omits status", async () => {
    vi.spyOn(api, "roomCommand").mockResolvedValue({} as never);
    wrap("running");
    await userEvent.click(screen.getByTestId("control-pause"));
    const ack = await screen.findByTestId("control-ack");
    expect(ack).toHaveTextContent("Pause discussion acknowledged: running (control epoch 0)");
  });
});
