/**
 * ToastHost (P5 visual language): renders the store-managed toast stack with
 * the tone class, the per-toast dismiss button, and renders nothing when the
 * stack is empty. Auto-dismiss is store-managed, so the store is driven
 * directly (and pending timers are stubbed out).
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { createElement } from "react";
import userEvent from "@testing-library/user-event";
import { ToastHost } from "./ToastHost";
import { resetToasts, useToastStore } from "../stores/toasts";

afterEach(() => {
  cleanup();
  resetToasts();
  vi.restoreAllMocks();
});

describe("ToastHost", () => {
  it("renders nothing when there are no toasts", () => {
    const { container } = render(createElement(ToastHost));
    expect(screen.queryByTestId("toast-stack")).toBeNull();
    expect(container.firstChild).toBeNull();
  });

  it("renders each toast with its tone class and message", () => {
    useToastStore.getState().push("Discussion created", "success");
    useToastStore.getState().push("Publish failed", "error");
    render(createElement(ToastHost));
    expect(screen.getByTestId("toast-stack")).toBeInTheDocument();
    const stack = screen.getByTestId("toast-stack");
    expect(stack.className).toContain("toast-stack");
    expect(stack).toHaveAttribute("role", "status");
    expect(stack).toHaveAttribute("aria-live", "polite");
    const items = screen.getAllByTestId(/^toast-\d+$/);
    expect(items).toHaveLength(2);
    expect(items[0].className).toContain("toast-success");
    expect(items[0].textContent).toContain("Discussion created");
    expect(items[1].className).toContain("toast-error");
    expect(items[1].textContent).toContain("Publish failed");
  });

  it("dismisses a toast via its close button", async () => {
    const user = userEvent.setup();
    useToastStore.getState().push("Participant added");
    render(createElement(ToastHost));
    const before = screen.getByTestId("toast-stack");
    const id = (before as HTMLElement).querySelector(".toast")?.getAttribute("data-testid");
    expect(id).not.toBeNull();
    await user.click(screen.getByLabelText("Dismiss notification"));
    expect(screen.queryByTestId("toast-stack")).toBeNull();
  });

  it("caps the visible stack at the four most recent", () => {
    const { push } = useToastStore.getState();
    push("one");
    push("two");
    push("three");
    push("four");
    push("five"); // evicts "one"
    render(createElement(ToastHost));
    const stack = screen.getByTestId("toast-stack");
    expect(stack.textContent).not.toContain("one");
    for (const m of ["two", "three", "four", "five"]) {
      expect(stack.textContent).toContain(m);
    }
  });
});
