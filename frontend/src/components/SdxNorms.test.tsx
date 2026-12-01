/**
 * SDX S4 (T4.1) — the room's moderation norms: the latest IMMUTABLE
 * operator-approved version (Markdown + norm keys), the empty state, the
 * 422 flag-off muted note, and the approve-new-version form (draft + catalog
 * key checkboxes; save disabled until both present; success invalidates and
 * closes the form; failure keeps the draft with an error).
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { SdxNorms } from "./SdxNorms";
import { api, ApiError } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(createElement(SdxNorms, { roomId: "r1" }), { wrapper });
}

const approved = {
  room_id: "r1",
  norms: {
    norm_id: "n1",
    version: 2,
    body_md: "# Cite sources. Stay on charter.",
    norm_keys: ["duplicate", "hostility"],
    approved_by_operator_at: "2026-11-30T12:00:00Z",
  },
} as never;

describe("SdxNorms (T4.1)", () => {
  it("renders the approved norms: version badge, keys, Markdown body", async () => {
    vi.spyOn(api, "getSdxNorms").mockResolvedValue(approved);
    wrap();
    await screen.findByTestId("sdx-norms-body");
    expect(screen.getByTestId("sdx-norms-version").textContent).toContain("v2");
    expect(screen.getByTestId("sdx-norms-markdown").textContent).toContain("Cite sources");
    // 2 norm keys listed
    expect(screen.getByTestId("sdx-norms-body").textContent).toContain(
      "2 norm keys: duplicate, hostility",
    );
  });

  it("shows the empty state when no version is approved yet", async () => {
    vi.spyOn(api, "getSdxNorms").mockResolvedValue({ room_id: "r1", norms: null } as never);
    wrap();
    await screen.findByTestId("sdx-norms-empty");
    expect(screen.queryByTestId("sdx-norms-body")).toBeNull();
  });

  it("renders a muted note (not an error) when SDX is off (422)", async () => {
    vi.spyOn(api, "getSdxNorms").mockRejectedValue(
      new ApiError(422, "validation_error", "SDX is not enabled on this deployment"),
    );
    wrap();
    const note = await screen.findByTestId("sdx-norms-note");
    expect(note.textContent).toContain("SDX is not enabled");
  });

  it("opens the approve form, lists the 9 catalog keys, and gates save on draft+keys", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getSdxNorms").mockResolvedValue({ room_id: "r1", norms: null } as never);
    wrap();
    await screen.findByTestId("sdx-norms");
    await user.click(screen.getByTestId("sdx-norms-new"));
    // the full 9-key catalog is selectable
    expect(screen.getAllByTestId("sdx-norms-form").length).toBe(1);
    const keys = within(screen.getByTestId("sdx-norms-keys")).findAllByRole("checkbox");
    await keys;
    expect((await keys).length).toBe(9);
    const btn = screen.getByTestId("sdx-norms-approve") as HTMLButtonElement;
    expect(btn.disabled).toBe(true); // nothing selected
    // draft only -> still disabled
    await user.type(screen.getByTestId("sdx-norms-draft"), "stay on charter");
    expect((screen.getByTestId("sdx-norms-approve") as HTMLButtonElement).disabled).toBe(true);
    // draft + one key -> enabled
    const boxes = await screen.findAllByRole("checkbox");
    await user.click(boxes[3]); // fabricated_citation
    expect((screen.getByTestId("sdx-norms-approve") as HTMLButtonElement).disabled).toBe(false);
  });

  it("approves a new version, sends draft+keys, and closes the form on success", async () => {
    const user = userEvent.setup();
    const approveSpy = vi
      .spyOn(api, "approveSdxNorms")
      .mockResolvedValue({ accepted: true, norm_id: "n2", version: 1, norm_keys: ["hostility"] } as never);
    vi.spyOn(api, "getSdxNorms")
      .mockResolvedValueOnce({ room_id: "r1", norms: null } as never)
      .mockResolvedValueOnce({
        room_id: "r1",
        norms: {
          norm_id: "n2",
          version: 1,
          body_md: "no flooding",
          norm_keys: ["hostility"],
          approved_by_operator_at: null,
        },
      } as never);
    wrap();
    await screen.findByTestId("sdx-norms");
    await user.click(screen.getByTestId("sdx-norms-new"));
    await user.type(await screen.findByTestId("sdx-norms-draft"), "no flooding");
    const boxes = await screen.findAllByRole("checkbox");
    await user.click(boxes[6]); // hostility
    await user.click(screen.getByTestId("sdx-norms-approve"));
    expect(approveSpy).toHaveBeenCalledWith("r1", {
      body_md: "no flooding",
      norm_keys: ["hostility"],
    });
    // form closed, the new v1 renders
    expect(screen.queryByTestId("sdx-norms-form")).toBeNull();
    await screen.findByTestId("sdx-norms-version");
    expect(screen.getByTestId("sdx-norms-version").textContent).toContain("v1");
  });

  it("keeps the draft and shows an error when approval fails", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "approveSdxNorms").mockRejectedValue(
      new ApiError(422, "validation_error", "norm key 'bogus' is not in the catalog"),
    );
    vi.spyOn(api, "getSdxNorms").mockResolvedValue({ room_id: "r1", norms: null } as never);
    wrap();
    await screen.findByTestId("sdx-norms");
    await user.click(screen.getByTestId("sdx-norms-new"));
    await user.type(await screen.findByTestId("sdx-norms-draft"), "my draft");
    const boxes = await screen.findAllByRole("checkbox");
    await user.click(boxes[0]);
    await user.click(screen.getByTestId("sdx-norms-approve"));
    const err = await screen.findByTestId("sdx-norms-error");
    expect(err.textContent).toContain("not in the catalog");
    // draft preserved for retry
    expect((screen.getByTestId("sdx-norms-draft") as HTMLTextAreaElement).value).toBe("my draft");
  });
});
