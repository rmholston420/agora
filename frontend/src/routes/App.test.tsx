/**
 * App shell tests (T4.2, §16.1): the session bootstrap state machine — booting
 * ("connecting…"), the signed-out sign-in card (prod: bearer token entered once,
 * never stored), and the authenticated nav (rooms/agents/models + the SEC-9
 * global controls + GPU strip). The token is sent only in the POST
 * /api/session header; a rejected token surfaces an error and keeps the card.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AppLayout } from "./App";
import { api } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const gs = { scheduling_hold: false, kill_generation: 0, thermal_hold: false } as const;

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => createElement(QueryClientProvider, { client: qc }, children);
  const outlet = createElement("div", { "data-testid": "outlet" }, "OUTLET");
  const routes = createElement(
    MemoryRouter,
    null,
    createElement(
      Routes,
      null,
      createElement(Route, {
        path: "/",
        element: createElement(AppLayout),
        children: [createElement(Route, { index: true, element: outlet }), createElement(Route, { path: "*", element: outlet })],
      }),
    ),
  );
  return { qc, ...render(routes, { wrapper }) };
}

describe("AppLayout", () => {
  it("shows the booting state until the session resolves", () => {
    vi.spyOn(api, "ensureSession").mockReturnValue(new Promise(() => {})); // never settles
    wrap();
    expect(screen.getByTestId("booting")).toHaveTextContent("connecting");
  });

  it("renders the nav + outlet when the session is already authenticated", async () => {
    vi.spyOn(api, "ensureSession").mockResolvedValue(true);
    vi.spyOn(api, "getGlobalState").mockResolvedValue(gs);
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue([] as never);
    wrap();
    await screen.findByTestId("outlet");
    expect(screen.getByTestId("nav-rooms")).toHaveAttribute("href", "/");
    expect(screen.getByTestId("nav-agents")).toHaveAttribute("href", "/agents");
    expect(screen.getByTestId("nav-models")).toHaveAttribute("href", "/models");
    // SEC-9: the global kill control is in the nav shell (visible on every page).
    expect(screen.getByTestId("global-kill")).toBeTruthy();
  });

  it("shows the sign-in card when unauthenticated", async () => {
    vi.spyOn(api, "ensureSession").mockResolvedValue(false);
    wrap();
    expect(await screen.findByTestId("sign-in")).toBeTruthy();
    // The submit button is disabled with an empty token.
    expect(screen.getByTestId("sign-in-submit")).toBeDisabled();
  });

  it("U10: a bootstrap connection failure shows connection recovery, not sign-in", async () => {
    vi.spyOn(api, "ensureSession").mockRejectedValue(new TypeError("fetch failed"));
    wrap();
    const card = await screen.findByTestId("connection-error");
    expect(card).toHaveTextContent("Cannot reach the server");
    expect(screen.queryByTestId("sign-in")).toBeNull();
  });

  it("U10: retrying the connection recovers into the outlet", async () => {
    const ensure = vi
      .spyOn(api, "ensureSession")
      .mockRejectedValueOnce(new TypeError("fetch failed"))
      .mockResolvedValue(true);
    vi.spyOn(api, "getGlobalState").mockResolvedValue(gs);
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue([] as never);
    wrap();
    await screen.findByTestId("connection-error");
    fireEvent.click(screen.getByTestId("connection-retry"));
    await screen.findByTestId("outlet");
    expect(ensure).toHaveBeenCalledTimes(2);
  });

  it("U14: renders a skip-to-content link into the main landmark", async () => {
    vi.spyOn(api, "ensureSession").mockResolvedValue(true);
    vi.spyOn(api, "getGlobalState").mockResolvedValue(gs);
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue([] as never);
    wrap();
    await screen.findByTestId("outlet");
    const skip = screen.getByTestId("skip-to-content");
    expect(skip.getAttribute("href")).toBe("#main");
    expect(document.getElementById("main")).toBeTruthy();
  });

  it("signs in with the operator token (sent to createSession, never stored)", async () => {
    vi.spyOn(api, "ensureSession").mockResolvedValue(false);
    const createSession = vi.spyOn(api, "createSession").mockResolvedValue(undefined);
    vi.spyOn(api, "inspectSession").mockResolvedValue({ session: true, authenticated: true });
    vi.spyOn(api, "getGlobalState").mockResolvedValue(gs);
    vi.spyOn(api, "gpuTelemetry").mockResolvedValue([] as never);
    wrap();
    const card = await screen.findByTestId("sign-in");
    fireEvent.change(screen.getByTestId("sign-in-token"), { target: { value: "op-token-1" } });
    fireEvent.click(screen.getByTestId("sign-in-submit"));
    // The token went to createSession; the app then renders the outlet.
    await waitFor(() => expect(createSession).toHaveBeenCalledWith(expect.objectContaining({ token: "op-token-1" })));
    await screen.findByTestId("outlet");
    // The card is gone and the nav is in.
    expect(screen.queryByTestId("sign-in")).toBeNull();
    expect(screen.getByTestId("nav-rooms")).toBeTruthy();
    void card;
  });

  it("keeps the sign-in card on a rejected token (error surfaced)", async () => {
    vi.spyOn(api, "ensureSession").mockResolvedValue(false);
    vi.spyOn(api, "createSession").mockRejectedValue(Object.assign(new Error("401"), { status: 401 }));
    wrap();
    await screen.findByTestId("sign-in");
    fireEvent.change(screen.getByTestId("sign-in-token"), { target: { value: "bad-token" } });
    fireEvent.click(screen.getByTestId("sign-in-submit"));
    expect(await screen.findByTestId("sign-in-error")).toBeTruthy();
    // Still signed out — the card remains.
    expect(screen.getByTestId("sign-in")).toBeTruthy();
  });
});
