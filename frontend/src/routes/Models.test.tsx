/**
 * Models page tests (T7.1 UI, spec §21.5): the capability state must be
 * VISIBLE to the operator. A profile without a usable report is BLOCKED
 * ("no capability report"); a usable report shows the selected mode, the
 * per-test pass/FAIL rows, and the per-mode selection outcome — unsupported
 * modes are reported as unsupported (not failed). A capability run is an
 * authorized-async command: the button posts it and surfaces the 202 durable
 * job reference.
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
import { createElement, type ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { Models } from "./Models";
import { api, type CapabilityReport } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function usableReport(): CapabilityReport {
  return {
    id: "rep-1",
    profile_version_id: "pv-2",
    selected_mode: "json_schema",
    usable: true,
    suite_version: "cap-1",
    server_fingerprint: "llama.cpp-v0.1.2",
    runtime_fingerprint: null,
    tested_at: "2026-11-23T10:00:00Z",
    created_at: "2026-11-23T10:00:00Z",
    test_results: {
      usable: true,
      selected_mode: "json_schema",
      mode_selection: {
        json_schema: "ok",
        tool_call: "ok",
        prompted: "unsupported:no parser",
      },
      fingerprint: {
        endpoint: "http://127.0.0.1:8090",
        model_id: "qwen3.8-27b-code",
        server_fingerprint: "llama.cpp-v0.1.2",
        runtime_settings: { context_window: 196608 },
      },
      tests: {
        structural_compliance: { passed: true, metric: "98/100" },
        repair_recovery: { passed: false, metric: "6/10" },
        tool_selection: { passed: true, metric: null },
      },
    },
  } as never;
}

const blockedProfile = {
  id: "p1",
  name: "weak-model",
  enabled: true,
  current_version: "1",
  current_version_id: "pv-1",
  current_config: { model_id: "small", endpoint: "http://127.0.0.1:8090" },
  latest_capability_report: null,
} as never;

const usableProfile = {
  id: "p2",
  name: "qwen3.8-27b",
  enabled: true,
  current_version: "2",
  current_version_id: "pv-2",
  current_config: { model_id: "qwen3.8-27b-code" },
  latest_capability_report: usableReport(),
} as never;

function wrap(profiles: object[] = []) {
  vi.spyOn(api, "listProfiles").mockResolvedValue(profiles as never);
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  const routes = createElement(
    MemoryRouter,
    null,
    createElement(
      Routes,
      null,
      createElement(Route, { path: "/", element: createElement(Models) }),
    ),
  );
  return { qc, ...render(routes, { wrapper }) };
}

describe("Models", () => {
  it("U01: creates a model profile in the browser with an idempotent call", async () => {
    const create = vi
      .spyOn(api, "createModelProfile")
      .mockResolvedValue({ id: "p9", name: "fake-1" } as never);
    wrap([]);
    fireEvent.change(screen.getByTestId("profile-name"), {
      target: { value: "fake-1" },
    });
    fireEvent.change(screen.getByTestId("profile-model-id"), {
      target: { value: "fake-model" },
    });
    fireEvent.click(screen.getByTestId("create-profile"));
    await waitFor(() =>
      expect(create).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "fake-1",
          model_id: "fake-model",
          output_mode: "chat",
          input_limit: 32000,
        }),
      ),
    );
    expect(
      await screen.findByTestId("create-profile-success"),
    ).toHaveTextContent("fake-1");
  });

  it("U01: a failed profile creation stays visible and preserves input", async () => {
    vi.spyOn(api, "createModelProfile").mockRejectedValue(
      new Error("409: name exists"),
    );
    wrap([]);
    fireEvent.change(screen.getByTestId("profile-name"), {
      target: { value: "dup" },
    });
    fireEvent.change(screen.getByTestId("profile-model-id"), {
      target: { value: "m" },
    });
    fireEvent.click(screen.getByTestId("create-profile"));
    expect(await screen.findByTestId("create-profile-error")).toHaveTextContent(
      "409: name exists",
    );
    expect(screen.getByTestId("profile-name")).toHaveValue("dup");
  });

  it("marks a profile without a report as blocked (no capability report)", async () => {
    wrap([blockedProfile]);
    expect(await screen.findByTestId("profile-p1")).toBeTruthy();
    expect(screen.getByTestId("no-report")).toHaveTextContent(
      "no capability report",
    );
  });

  it("shows the usable report: selected mode, per-test pass/FAIL, unsupported mode", async () => {
    wrap([usableProfile]);
    const row = await screen.findByTestId("profile-p2");
    // The badge shows usable + the selected mode.
    expect(row.textContent).toContain("usable");
    expect(row.textContent).toContain("json_schema");
    // Per-test results render verbatim (pass and FAIL).
    expect(await screen.findByTestId("capability-report")).toBeTruthy();
    expect(
      screen.getByTestId("cap-test-structural_compliance"),
    ).toHaveTextContent("pass");
    expect(screen.getByTestId("cap-test-repair_recovery")).toHaveTextContent(
      "FAIL",
    );
    expect(screen.getByTestId("cap-test-tool_selection")).toHaveTextContent(
      "pass",
    );
    // The unsupported mode is labeled unsupported, not a failure.
    expect(screen.getByText(/unsupported \(no parser\)/)).toBeTruthy();
  });

  it("submits a capability run and surfaces the durable job reference", async () => {
    vi.spyOn(api, "runCapabilityTest").mockResolvedValue({
      accepted: true,
      state: "accepted",
      profile_id: "p1",
      job_ref: "job-123",
      command_id: "cmd-9",
    });
    wrap([blockedProfile]);
    const btn = await screen.findByTestId("run-cap-p1");
    fireEvent.click(btn);
    const accepted = await screen.findByTestId("capability-accepted");
    expect(accepted).toHaveTextContent("job-123");
    expect(accepted).toHaveTextContent("cmd-9");
    await waitFor(() =>
      expect(api.runCapabilityTest).toHaveBeenCalledWith("p1"),
    );
  });

  it("shows an error state when loading profiles fails", async () => {
    vi.spyOn(api, "listProfiles").mockRejectedValue(
      Object.assign(new Error("500"), { status: 500 }),
    );
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: qc }, children);
    const routes = createElement(
      MemoryRouter,
      null,
      createElement(
        Routes,
        null,
        createElement(Route, { path: "/", element: createElement(Models) }),
      ),
    );
    render(routes, { wrapper });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Failed to load model profiles",
    );
  });

  it("paginates: caps the mounted profiles to a page and reveals more on demand (P1)", async () => {
    // 30 profiles > the 25-row page → the tail is hidden behind "Load more".
    const many = Array.from({ length: 30 }, (_, i) => ({
      id: `p${i}`,
      name: `model-${String(i).padStart(2, "0")}`,
      enabled: true,
      current_version: "1",
      current_version_id: `pv-${i}`,
      current_config: { model_id: `m${i}` },
      latest_capability_report: null,
    })) as never[];
    wrap(many);
    // First page: 25 rows mounted, the 30th is not.
    expect(await screen.findByTestId("profile-p0")).toBeTruthy();
    expect(screen.getByTestId("profile-p24")).toBeTruthy();
    expect(screen.queryByTestId("profile-p29")).toBeNull();
    expect(screen.getByTestId("models-count")).toHaveTextContent(
      "showing 25 of 30",
    );
    // "Load more" reveals the remainder.
    fireEvent.click(screen.getByTestId("models-load-more"));
    expect(await screen.findByTestId("profile-p29")).toBeTruthy();
    expect(screen.queryByTestId("models-load-more")).toBeNull();
  });

  // --- ADR-0079: sampling-control verification records ---
  it("shows the empty verifications state (gate stays fail-closed)", async () => {
    vi.spyOn(api, "listVerifications").mockResolvedValue([] as never);
    wrap([blockedProfile]);
    await screen.findByTestId("profile-p1");
    expect(
      await screen.findByTestId("verifications-empty-p1"),
    ).toHaveTextContent("No verification records");
  });

  it("U19: a failed verification fetch is an error, never the empty gate claim", async () => {
    vi.spyOn(api, "listVerifications").mockRejectedValue(new Error("503 down"));
    wrap([blockedProfile]);
    await screen.findByTestId("profile-p1");
    expect(await screen.findByTestId("verifications-error-p1")).toBeTruthy();
    expect(screen.queryByTestId("verifications-empty-p1")).toBeNull();
  });

  it("lists verification records with verdict, lane relevance, and the gate-open badge", async () => {
    vi.spyOn(api, "listVerifications").mockResolvedValue([
      {
        id: "v1",
        profile_version_id: "pv-1",
        control: "temp",
        verdict: "verified",
        reason: "A/B delta 4.2 vs 3.9",
        evidence: {},
        lane: "http://127.0.0.1:8090",
        model: "small",
        run_utc: "20261201",
        created_at: "2026-12-01T12:00:00Z",
        lane_match: true,
      },
      {
        id: "v2",
        profile_version_id: "pv-1",
        control: "top_p",
        verdict: "verified",
        reason: "measured on the wrong lane",
        evidence: {},
        lane: "http://127.0.0.1:9999",
        model: "small",
        run_utc: "20261201",
        created_at: "2026-12-01T12:05:00Z",
        lane_match: false,
      },
    ] as never);
    wrap([blockedProfile]);
    await screen.findByTestId("profile-p1");
    const rows = await screen.findByTestId("verification-rows-p1");
    expect(rows).toBeTruthy();
    // verified on the matching lane → gate-open badge in the summary.
    expect(screen.getByTestId("verifications-p1")).toHaveTextContent(
      "gate open",
    );
    // Row 1: verified + lane ✓. Row 2: relevant-lane ✗ (audit only).
    expect(screen.getByTestId("verification-v1")).toHaveTextContent("temp");
    expect(screen.getByTestId("verification-v1")).toHaveTextContent("✓");
    expect(screen.getByTestId("verification-v2")).toHaveTextContent(
      "✗ http://127.0.0.1:9999",
    );
  });

  it("records a verification from the form and surfaces the receipt", async () => {
    vi.spyOn(api, "listVerifications").mockResolvedValue([] as never);
    vi.spyOn(api, "recordVerification").mockResolvedValue({
      id: "v9",
      profile_version_id: "pv-1",
      control: "temp",
      verdict: "verified",
      reason: "A/B evidence",
      evidence: {},
      lane: "http://127.0.0.1:8090",
      model: "small",
      run_utc: "20261204",
      created_at: "2026-12-04T12:00:00Z",
      lane_match: true,
    });
    wrap([blockedProfile]);
    await screen.findByTestId("profile-p1");
    // lane/model are pre-filled from the version config; control + reason are not.
    expect(screen.getByTestId("verification-lane-p1")).toHaveValue(
      "http://127.0.0.1:8090",
    );
    expect(screen.getByTestId("verification-model-p1")).toHaveValue("small");
    // The button is disabled until the operator fills control + reason.
    expect(screen.getByTestId("verification-record-p1")).toBeDisabled();
    fireEvent.change(screen.getByTestId("verification-control-p1"), {
      target: { value: "temp" },
    });
    fireEvent.change(screen.getByTestId("verification-reason-p1"), {
      target: { value: "A/B evidence" },
    });
    const btn = screen.getByTestId("verification-record-p1");
    expect(btn).toBeEnabled();
    fireEvent.click(btn);
    expect(await screen.findByTestId("verification-done-p1")).toHaveTextContent(
      "v9",
    );
    await waitFor(() =>
      expect(api.recordVerification).toHaveBeenCalledWith(
        "p1",
        expect.objectContaining({
          control: "temp",
          verdict: "verified",
          lane: "http://127.0.0.1:8090",
          model: "small",
        }),
      ),
    );
  });
});
