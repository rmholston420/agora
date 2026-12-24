/**
 * AppErrorBoundary (production polish P4): a render-time throw in any child
 * must not white-screen the app — the boundary catches it, shows the reason
 * with a reload affordance, and recovers on the reload action.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { createElement, Component } from "react";
import userEvent from "@testing-library/user-event";
import { AppErrorBoundary } from "./AppErrorBoundary";

class Boom extends Component<{ msg: string }> {
  render(): never {
    throw new Error(this.props.msg);
  }
}

function mockReload() {
  // jsdom has no reload — stub it on a fresh location object
  const reload = vi.fn();
  Object.defineProperty(window, "location", {
    value: { ...window.location, reload },
    writable: true,
    configurable: true,
  });
  return reload;
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("AppErrorBoundary", () => {
  it("renders children untouched when nothing throws", () => {
    render(createElement(AppErrorBoundary, null, createElement("p", { "data-testid": "child" }, "all good")));
    expect(screen.getByTestId("child")).toHaveTextContent("all good");
    expect(screen.queryByTestId("app-error-boundary")).toBeNull();
  });

  it("catches a render throw and shows the reason with a reload button", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(createElement(AppErrorBoundary, null, createElement(Boom, { msg: "capability report malformed" })));
    const card = screen.getByTestId("app-error-boundary");
    expect(card).toHaveAttribute("role", "alert");
    expect(card.textContent).toContain("Something went wrong");
    expect(card.textContent).toContain("capability report malformed");
    expect(card.textContent).toContain("Committed server data is safe");
    expect(card.textContent).toContain("Unsaved drafts");
    expect(card.textContent).not.toContain("Your data is safe — reloading will recover the session");
  });

  it("recovers in place when the operator clicks Try rendering again", async () => {
    let shouldThrow = true;
    class Flaky extends Component {
      render() {
        if (shouldThrow) throw new Error("transient");
        return createElement("p", { "data-testid": "recovered" }, "back");
      }
    }
    const user = userEvent.setup();
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(createElement(AppErrorBoundary, null, createElement(Flaky)));
    expect(screen.getByTestId("app-error-boundary")).toBeTruthy();
    shouldThrow = false;
    await user.click(screen.getByRole("button", { name: "Try rendering again" }));
    expect(screen.getByTestId("recovered")).toHaveTextContent("back");
    expect(screen.queryByTestId("app-error-boundary")).toBeNull();
  });

  it("reloads the page when the operator clicks Reload", async () => {
    const reload = mockReload();
    const user = userEvent.setup();
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(createElement(AppErrorBoundary, null, createElement(Boom, { msg: "x" })));
    await user.click(screen.getByRole("button", { name: "Reload" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });
});
