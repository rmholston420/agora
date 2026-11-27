/**
 * ForumConsole tests (SOC-10 10e, §17.2): the operator surface for an `open_forum`
 * room — forum status + the non-additive scope report (10a), proposals + ballot
 * tally (10b), and the research launch lifecycle + publications (10c/10d).
 *
 * REST stays authoritative: the test mirrors the `Forum` convention — every
 * projection is a mocked `api.*` read, and the live-invalidation path proves a
 * social event refetches without a page reload.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ForumConsole } from "./ForumConsole";
import { api } from "../../api/client";

const MEMBERS = [
  { agent_id: "a1", handle: "inv-a" },
  { agent_id: "a2", handle: "aud-a" },
  { agent_id: "a3", handle: "syn-a" },
];

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap(feed: { event_type: string; id: string }[] = []) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return {
    qc,
    ...render(
      <QueryClientProvider client={qc}>
        <ForumConsole roomId="r1" feed={{ events: feed }} members={MEMBERS} />
      </QueryClientProvider>,
    ),
  };
}

const SUMMARY = {
  room_id: "r1",
  status: "active",
  archived: false,
  renewal_hold_reason: null,
  thread_count: 0,
  session: { session_id: "s1", run_id: "run1" },
} as never;

const SCOPE = {
  room_id: "r1",
  scopes: [
    { scope: "room_social", report: { tokens: { spent: 100, reserved: 0, uncertain: 0 } } },
    { scope: "launch_social", report: { tool_calls: { spent: 2, reserved: 1, uncertain: 0 } } },
  ],
} as never;

describe("ForumConsole — forum status (10a)", () => {
  it("renders status + thread count", async () => {
    vi.spyOn(api, "forumSummary").mockResolvedValue(SUMMARY);
    vi.spyOn(api, "forumRenewal").mockResolvedValue({ room_id: "r1", session: null, can_renew: true, renewal_hold_reason: null, auto_renew: true } as never);
    vi.spyOn(api, "forumScopeReport").mockResolvedValue(SCOPE);
    vi.spyOn(api, "listProposals").mockResolvedValue([]);
    vi.spyOn(api, "listResearchLaunches").mockResolvedValue([]);
    wrap();
    expect(await screen.findByTestId("status-value")).toHaveTextContent("active");
    expect(screen.getByTestId("status-renewal")).toHaveTextContent("may start");
  });
});

describe("ForumConsole — scope report (10a)", () => {
  it("renders each scope row with its resources (never summed)", async () => {
    vi.spyOn(api, "forumSummary").mockResolvedValue(SUMMARY);
    vi.spyOn(api, "forumRenewal").mockResolvedValue({ room_id: "r1", session: null, can_renew: false, renewal_hold_reason: null, auto_renew: false } as never);
    vi.spyOn(api, "forumScopeReport").mockResolvedValue(SCOPE);
    vi.spyOn(api, "listProposals").mockResolvedValue([]);
    vi.spyOn(api, "listResearchLaunches").mockResolvedValue([]);
    wrap();
    expect(await screen.findByTestId("scope-room_social")).toHaveTextContent("100 spent");
    expect(screen.getByTestId("scope-launch_social")).toHaveTextContent("2 spent · 1 reserved");
  });
});

describe("ForumConsole — proposals (10b)", () => {
  it("lists proposals and opens the detail card on click", async () => {
    const proposal = {
      proposal_id: "pr1",
      author_id: "a1",
      current_version: 1,
      state: "draft",
      content: { title: "Add a scope cap", question: "Should we cap tokens?", motivation: "control spend" },
      ballot_id: null,
      active_ballot_id: null,
      revision: 0,
      created_at: "2026-11-26T00:00:00Z",
    } as never;
    vi.spyOn(api, "forumSummary").mockResolvedValue(SUMMARY);
    vi.spyOn(api, "forumRenewal").mockResolvedValue({ room_id: "r1", session: null, can_renew: false, renewal_hold_reason: null, auto_renew: false } as never);
    vi.spyOn(api, "forumScopeReport").mockResolvedValue(SCOPE);
    const listSpy = vi.spyOn(api, "listProposals").mockResolvedValue([proposal]);
    vi.spyOn(api, "listResearchLaunches").mockResolvedValue([]);
    vi.spyOn(api, "getProposal").mockResolvedValue(proposal);
    wrap();
    // The list row shows author · version · state (the title lives in the card).
    const li = await screen.findByTestId("proposal-pr1");
    expect(li).toHaveTextContent("Draft");
    const btn = li.querySelector("button") as HTMLButtonElement;
    await userEvent.click(btn);
    expect(await screen.findByTestId("proposal-card-pr1")).toHaveTextContent("Add a scope cap");
    expect(screen.getByTestId("action-submit")).toBeTruthy();
    expect(listSpy).toHaveBeenCalledTimes(1);
  });
});

describe("ForumConsole — research (10c/10d)", () => {
  it("lists launches and opens the publications panel on click", async () => {
    const launch = { id: "L1", status: "launched", child_room_id: "cr1" } as never;
    const pub = {
      id: "pub1",
      launch_id: "L1",
      artifact_id: "art1",
      origin_post_id: null,
      manifest: { body: "The child's result body text here." },
      manifest_sha256: "deadbeef",
      state: "pending",
      published_post_id: null,
      created_at: "2026-11-26T00:00:00Z",
    } as never;
    vi.spyOn(api, "forumSummary").mockResolvedValue(SUMMARY);
    vi.spyOn(api, "forumRenewal").mockResolvedValue({ room_id: "r1", session: null, can_renew: false, renewal_hold_reason: null, auto_renew: false } as never);
    vi.spyOn(api, "forumScopeReport").mockResolvedValue(SCOPE);
    vi.spyOn(api, "listProposals").mockResolvedValue([]);
    vi.spyOn(api, "listResearchLaunches").mockResolvedValue([launch]);
    vi.spyOn(api, "listPublications").mockResolvedValue([pub]);
    wrap();
    const li = await screen.findByTestId("launch-L1");
    expect(li).toHaveTextContent("Launched");
    await userEvent.click(li.querySelector("button") as HTMLButtonElement);
    expect(await screen.findByTestId("publication-pub1")).toHaveTextContent("Pending");
    expect(screen.getByTestId("action-publish")).toBeTruthy();
  });
});

describe("ForumConsole — live invalidation (§17.3)", () => {
  it("a new social event in the feed refetches the projections (no reload)", async () => {
    vi.spyOn(api, "forumSummary").mockResolvedValue(SUMMARY);
    vi.spyOn(api, "forumRenewal").mockResolvedValue({ room_id: "r1", session: null, can_renew: false, renewal_hold_reason: null, auto_renew: false } as never);
    vi.spyOn(api, "forumScopeReport").mockResolvedValue(SCOPE);
    const listSpy = vi.spyOn(api, "listProposals").mockResolvedValue([]);
    vi.spyOn(api, "listResearchLaunches").mockResolvedValue([]);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <ForumConsole roomId="r1" feed={{ events: [] }} members={MEMBERS} />
      </QueryClientProvider>,
    );
    await screen.findByTestId("proposals-panel");
    expect(listSpy).toHaveBeenCalledTimes(1);

    // A social event in the feed → the effect invalidates the ["social", r1] keys.
    rerender(
      <QueryClientProvider client={qc}>
        <ForumConsole roomId="r1" feed={{ events: [{ event_type: "proposal.created", id: "e1" }] }} members={MEMBERS} />
      </QueryClientProvider>,
    );
    await waitFor(() => expect(listSpy.mock.calls.length).toBeGreaterThan(1));

    // Same event id again → NO double-invalidation (one event → one pass).
    const callsAfterFirst = listSpy.mock.calls.length;
    rerender(
      <QueryClientProvider client={qc}>
        <ForumConsole roomId="r1" feed={{ events: [{ event_type: "proposal.created", id: "e1" }] }} members={MEMBERS} />
      </QueryClientProvider>,
    );
    await new Promise((r) => setTimeout(r, 50));
    expect(listSpy.mock.calls.length).toBe(callsAfterFirst);
  });

  it("a non-invalidating event never refetches the console", async () => {
    vi.spyOn(api, "forumSummary").mockResolvedValue(SUMMARY);
    vi.spyOn(api, "forumRenewal").mockResolvedValue({ room_id: "r1", session: null, can_renew: false, renewal_hold_reason: null, auto_renew: false } as never);
    vi.spyOn(api, "forumScopeReport").mockResolvedValue(SCOPE);
    const listSpy = vi.spyOn(api, "listProposals").mockResolvedValue([]);
    vi.spyOn(api, "listResearchLaunches").mockResolvedValue([]);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <ForumConsole roomId="r1" feed={{ events: [] }} members={MEMBERS} />
      </QueryClientProvider>,
    );
    await screen.findByTestId("proposals-panel");
    rerender(
      <QueryClientProvider client={qc}>
        <ForumConsole roomId="r1" feed={{ events: [{ event_type: "run.phase_changed", id: "e1" }] }} members={MEMBERS} />
      </QueryClientProvider>,
    );
    await new Promise((r) => setTimeout(r, 50));
    expect(listSpy).toHaveBeenCalledTimes(1);
  });
});
