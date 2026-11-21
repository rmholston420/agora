/**
 * Control availability + budget bars (T4.5, §15 / §17.3).
 * Pins the enabled/disabled decisions and the operator-facing disabled
 * reasons against the spec's command preconditions (commands.py mirrors).
 */
import { describe, expect, it } from "vitest";
import { budgetBar, controlAvailability, type ControlState } from "./controls";

const base = (over: Partial<ControlState> = {}): ControlState => ({
  status: "idle",
  hasRun: false,
  held: false,
  ...over,
});

describe("controlAvailability", () => {
  it("idle room with no run: nothing enabled, with reasons", () => {
    const a = controlAvailability(base());
    expect(a.pause.enabled).toBe(false);
    expect(a.step.enabled).toBe(false);
    expect(a.resume.enabled).toBe(false);
    expect(a.stop.enabled).toBe(false);
    expect(a.pause.reason).toBe("no active run");
    expect(a.stop.reason).toBe("no active run");
    expect(a.resume.reason).toBe("room is not paused");
  });

  it("running room: pause + stop enabled, step/resume disabled", () => {
    const a = controlAvailability(base({ status: "running", hasRun: true }));
    expect(a.pause.enabled).toBe(true);
    expect(a.pause.reason).toBeNull();
    expect(a.stop.enabled).toBe(true);
    expect(a.stop.reason).toBeNull();
    expect(a.step.enabled).toBe(false);
    expect(a.step.reason).toBe("room is not paused");
    expect(a.resume.enabled).toBe(false);
    expect(a.resume.reason).toBe("room is not paused");
  });

  it("paused room: step + resume enabled, pause disabled", () => {
    const a = controlAvailability(base({ status: "paused", hasRun: true }));
    expect(a.step.enabled).toBe(true);
    expect(a.step.reason).toBeNull();
    expect(a.resume.enabled).toBe(true);
    expect(a.resume.reason).toBeNull();
    expect(a.pause.enabled).toBe(false);
    expect(a.pause.reason).toBe("already paused");
    expect(a.stop.enabled).toBe(true);
  });

  it("stepping room: pause + stop enabled, step disabled (in flight)", () => {
    const a = controlAvailability(base({ status: "stepping", hasRun: true }));
    expect(a.pause.enabled).toBe(true);
    expect(a.stop.enabled).toBe(true);
    expect(a.step.enabled).toBe(false);
    expect(a.step.reason).toBe("a step is in flight");
    expect(a.resume.enabled).toBe(false);
  });

  it("global hold: pause and resume disabled, with hold reasons", () => {
    const running = controlAvailability(base({ status: "running", hasRun: true, held: true }));
    expect(running.pause.enabled).toBe(false);
    expect(running.pause.reason).toBe("global hold is active");
    const paused = controlAvailability(base({ status: "paused", hasRun: true, held: true }));
    expect(paused.resume.enabled).toBe(false);
    expect(paused.resume.reason).toBe("global hold blocks resume");
    // step + stop remain state-driven (the hold gates scheduling, not these).
    expect(paused.step.enabled).toBe(true);
    expect(paused.stop.enabled).toBe(true);
  });

  it("finished room with a prior run: stop disabled (already finished)", () => {
    const a = controlAvailability(base({ status: "completed", hasRun: true }));
    expect(a.stop.enabled).toBe(false);
    expect(a.stop.reason).toBe("run is already finished");
  });
});

describe("budgetBar", () => {
  it("computes remaining and pct", () => {
    const b = budgetBar("max_activations", 10, 3, 2);
    expect(b.remaining).toBe(5);
    expect(b.pct).toBeCloseTo(0.3);
  });

  it("floors remaining at 0 when spent+reserved exceeds budget", () => {
    const b = budgetBar("max_activations", 4, 3, 3);
    expect(b.remaining).toBe(0);
  });

  it("zero budget: no divide-by-zero, pct 0", () => {
    const b = budgetBar("max_activations", 0, 0, 0);
    expect(b.pct).toBe(0);
    expect(b.remaining).toBe(0);
  });
});
