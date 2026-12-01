/**
 * SDX S4 (T4.7) — the room moderation queue: the case table (target preview,
 * norm key, flagger families, reviewer, same-family flag), the status filter,
 * the case-detail expansion (FULL content even when tombstoned — a tombstone
 * is a projection flag), the operator sanction-ladder action (reason
 * required, spec §14.4), the label-text affordance for L0, the appeal
 * decision, and the flag-off 422 muted note.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { SdxModerationQueue } from "./SdxModerationQueue";
import { api, ApiError, type SdxModerationCase } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function makeCase(over: Partial<SdxModerationCase> = {}): SdxModerationCase {
  return {
    case_id: "c1",
    room_id: "r1",
    target: { kind: "post", id: "deadbeef-0000-0000-0000-000000000001" },
    status: "open",
    opened_by_rule: "flag_quorum",
    norm_key: "hostility",
    reviewer_agent_id: "rev-1",
    same_family_review: false,
    finding: null,
    sanction_level: null,
    appeal_id: null,
    target_preview: {
      kind: "post",
      id: "deadbeef-0000-0000-0000-000000000001",
      author: "agent-9",
      body: "the FULL hostile content, shown even when tombstoned",
    },
    signals: [
      {
        signal_id: "s1",
        target: { kind: "post", id: "deadbeef-0000-0000-0000-000000000001" },
        source_kind: "flag",
        source_ref: "f1",
        norm_key: "hostility",
        severity: "medium",
        details: { flaggers: 2 },
        created_at: "2026-11-30T00:00:00Z",
      },
    ],
    flagger_families: ["beta", "gamma"],
    content_state: {
      labels: [{ text: "hostile" }],
      collapsed: false,
      quarantined: false,
      tombstoned_for_agents: true,
    },
    norms_version: 2,
    norm_keys: ["hostility"],
    actions: [
      {
        action_id: "a1",
        action: "label",
        actor_kind: "steward",
        actor_ref: "steward-1",
        params: { label_text: "hostile" },
        created_at: "2026-11-30T00:00:00Z",
      },
    ],
    appeal: null,
    created_at: "2026-11-30T00:00:00Z",
    ...over,
  } as SdxModerationCase;
}

function wrap() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  return render(createElement(SdxModerationQueue, { roomId: "r1" }), { wrapper });
}

const page = (cases: SdxModerationCase[]) =>
  ({ room_id: "r1", cases, count: cases.length }) as never;

describe("SdxModerationQueue (T4.7)", () => {
  it("renders the case table: status, norm, target, families, reviewer, sanction, appeal", async () => {
    vi.spyOn(api, "getSdxCases").mockResolvedValue(
      page([
        makeCase(),
        makeCase({
          case_id: "c2",
          status: "sanctioned",
          norm_key: null,
          sanction_level: "L3 · suspension",
          same_family_review: true,
          appeal_id: "ap-1",
          appeal: {
            appeal_id: "ap-1",
            agent_id: "agent-9",
            rationale: "this was sarcasm",
            status: "pending",
            decided_by: null,
            decided_at: null,
          },
          target_preview: { kind: "post", id: "c2target", author: null, body: null },
          content_state: null,
          signals: [],
          actions: [],
          flagger_families: [],
        }),
      ]),
    );
    wrap();
    expect(await screen.findByTestId("sdx-cases-count")).toHaveTextContent("2 cases");
    const row1 = screen.getByTestId("sdx-case-c1");
    expect(row1.textContent).toContain("[open]");
    expect(row1.textContent).toContain("hostility");
    expect(row1.textContent).toContain("post deadbeef");
    const row2 = screen.getByTestId("sdx-case-c2");
    expect(row2.textContent).toContain("[sanctioned]");
    expect(row2.textContent).toContain("no-norm");
    expect(row2.textContent).toContain("L3 · suspension");
    expect(row2.textContent).toContain("same-family");
    expect(row2.textContent).toContain("appealed");
  });

  it("shows the empty state for a room with no cases", async () => {
    vi.spyOn(api, "getSdxCases").mockResolvedValue(page([]));
    wrap();
    await screen.findByTestId("sdx-cases-empty");
    expect(screen.queryByTestId("sdx-cases")).toBeNull();
  });

  it("renders a muted note (not an error) when SDX is off (422)", async () => {
    vi.spyOn(api, "getSdxCases").mockRejectedValue(
      new ApiError(422, "validation_error", "SDX is not enabled on this deployment"),
    );
    wrap();
    const note = await screen.findByTestId("sdx-cases-note");
    expect(note.textContent).toContain("SDX is not enabled");
  });

  it("filters by status via the select (query refetches with the filter)", async () => {
    const user = userEvent.setup();
    const fetch = vi
      .spyOn(api, "getSdxCases")
      .mockResolvedValueOnce(page([makeCase()]))
      .mockResolvedValueOnce(page([makeCase({ status: "closed", case_id: "c9" })]));
    wrap();
    await screen.findByTestId("sdx-case-c1");
    await user.selectOptions(screen.getByTestId("sdx-cases-status"), "closed");
    await vi.waitFor(() => expect(fetch).toHaveBeenLastCalledWith("r1", "closed", expect.anything()));
    const row = await screen.findByTestId("sdx-case-c9");
    expect(row.textContent).toContain("[closed]");
    expect(screen.getByTestId("sdx-cases-count")).toHaveTextContent("status closed");
  });

  it("expands the case detail: full target body, flags, finding, signals, action log", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "getSdxCases").mockResolvedValue(
      page([makeCase({ finding: { norm_key: "hostility", violated: true, severity: "medium" } })]),
    );
    wrap();
    await screen.findByTestId("sdx-case-c1");
    await user.click(screen.getByTestId("sdx-case-toggle-c1"));
    const detail = await screen.findByTestId("sdx-case-detail");
    expect(within(detail).getByTestId("sdx-target-body").textContent).toContain(
      "the FULL hostile content",
    );
    expect(within(detail).getByTestId("sdx-target-preview").textContent).toContain("by agent-9");
    expect(within(detail).getByTestId("sdx-content-state").textContent).toContain(
      "tombstoned for agents",
    );
    expect(within(detail).getByTestId("sdx-case-finding").textContent).toContain("violated");
    expect(within(detail).getByTestId("sdx-case-signals").textContent).toContain("flag medium");
    expect(within(detail).getByTestId("sdx-case-signals").textContent).toContain(
      '{"flaggers":2}',
    );
    expect(within(detail).getByTestId("sdx-case-action-log").textContent).toContain(
      "label by steward/steward-1",
    );
    // detail line carries opened_by_rule + reviewer + norms version + families
    expect(detail.textContent).toContain("opened by flag_quorum");
    expect(detail.textContent).toContain("reviewer rev-1");
    expect(detail.textContent).toContain("norms v2");
    expect(detail.textContent).toContain("flagger families: beta, gamma");
  });

  it("applies an operator sanction: reason required, label text for L0, resets on success", async () => {
    const user = userEvent.setup();
    const apply = vi.spyOn(api, "applySdxCaseAction").mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxCases")
      .mockResolvedValueOnce(page([makeCase()]))
      .mockResolvedValueOnce(page([makeCase()]));
    wrap();
    await screen.findByTestId("sdx-case-c1");
    await user.click(screen.getByTestId("sdx-case-toggle-c1"));
    await screen.findByTestId("sdx-action-apply");

    const btn = screen.getByTestId("sdx-action-apply") as HTMLButtonElement;
    expect(btn.disabled).toBe(true); // no action selected

    // no reason -> still disabled
    await user.selectOptions(screen.getByTestId("sdx-action-select"), "cooldown");
    expect((screen.getByTestId("sdx-action-apply") as HTMLButtonElement).disabled).toBe(true);

    // label action shows the label-text input
    await user.selectOptions(screen.getByTestId("sdx-action-select"), "label");
    await user.type(screen.getByTestId("sdx-action-label"), "off-charter");
    await user.type(screen.getByTestId("sdx-action-reason"), "repeated hostilities");
    await user.click(screen.getByTestId("sdx-action-apply"));
    expect(apply).toHaveBeenCalledWith("c1", {
      sanction: "label",
      reason: "repeated hostilities",
      label_text: "off-charter",
      norm_key: "hostility",
    });
    // form resets on success
    expect((screen.getByTestId("sdx-action-apply") as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows an entity error when the action fails and keeps the form", async () => {
    const user = userEvent.setup();
    vi.spyOn(api, "applySdxCaseAction").mockRejectedValue(
      new ApiError(409, "conflict", "case already closed"),
    );
    vi.spyOn(api, "getSdxCases").mockResolvedValue(page([makeCase()]));
    wrap();
    await screen.findByTestId("sdx-case-c1");
    await user.click(screen.getByTestId("sdx-case-toggle-c1"));
    await screen.findByTestId("sdx-action-apply");
    await user.selectOptions(screen.getByTestId("sdx-action-select"), "tombstone");
    await user.type(screen.getByTestId("sdx-action-reason"), "final strike");
    await user.click(screen.getByTestId("sdx-action-apply"));
    expect(await screen.findByTestId("sdx-action-error")).toHaveTextContent("case already closed");
    // form preserved for retry
    expect((screen.getByTestId("sdx-action-reason") as HTMLTextAreaElement).value).toBe(
      "final strike",
    );
  });

  it("decides an appeal (uphold / reverse) via the appeal block", async () => {
    const user = userEvent.setup();
    const decide = vi.spyOn(api, "decideSdxAppeal").mockResolvedValue({ ok: true } as never);
    vi.spyOn(api, "getSdxCases").mockResolvedValue(
      page([
        makeCase({
          status: "appealed",
          appeal_id: "ap-1",
          appeal: {
            appeal_id: "ap-1",
            agent_id: "agent-9",
            rationale: "this was sarcasm",
            status: "pending",
            decided_by: null,
            decided_at: null,
          },
        }),
      ]),
    );
    wrap();
    await screen.findByTestId("sdx-case-c1");
    await user.click(screen.getByTestId("sdx-case-toggle-c1"));
    const appeal = await screen.findByTestId("sdx-case-appeal");
    expect(appeal.textContent).toContain("Appeal by agent-9");
    expect(appeal.textContent).toContain("this was sarcasm");
    const [uphold, reverse] = within(appeal).getAllByRole("button");
    await user.click(uphold);
    expect(decide).toHaveBeenCalledWith("ap-1", { outcome: "upheld" });
    await user.click(reverse);
    expect(decide).toHaveBeenLastCalledWith("ap-1", { outcome: "reversed" });
  });
});
