/**
 * Toast store (P5 visual language): transient action confirmations.
 * Verifies the stack cap, tone, and manual + auto dismissal.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { resetToasts, useToastStore } from "./toasts";

afterEach(() => {
  resetToasts();
  vi.useRealTimers();
});

describe("toast store", () => {
  it("push adds a toast with the given tone (default success)", () => {
    useToastStore.getState().push("“My discussion” created");
    useToastStore.getState().push("Message sent", "error");
    const toasts = useToastStore.getState().toasts;
    expect(toasts.map((t) => t.tone)).toEqual(["success", "error"]);
    expect(toasts[0].message).toBe("“My discussion” created");
    expect(toasts.every((t) => t.id > 0)).toBe(true);
  });

  it("caps the stack at four toasts (oldest dropped)", () => {
    const { push } = useToastStore.getState();
    for (let i = 0; i < 6; i++) push(`toast ${i}`);
    const toasts = useToastStore.getState().toasts;
    expect(toasts).toHaveLength(4);
    expect(toasts.map((t) => t.message)).toEqual(["toast 2", "toast 3", "toast 4", "toast 5"]);
  });

  it("dismiss removes one toast", () => {
    const { push, dismiss } = useToastStore.getState();
    push("one");
    push("two");
    const target = useToastStore.getState().toasts[0].id;
    dismiss(target);
    expect(useToastStore.getState().toasts.map((t) => t.message)).toEqual(["two"]);
  });

  it("auto-dismisses after ~4.2s", () => {
    vi.useFakeTimers();
    useToastStore.getState().push("temporary");
    expect(useToastStore.getState().toasts).toHaveLength(1);
    vi.advanceTimersByTime(4201);
    expect(useToastStore.getState().toasts).toHaveLength(0);
  });
});
