/**
 * RoomWizard tests (T4.2, spec §14.2 / §16.2): the mode → title → members
 * wizard with the LOCAL composition pre-validation (the same issue strings the
 * server gate emits), the create mutation (per-member payload + idempotency),
 * the operator framing step, the run budget + start, and the open-forum
 * branch (no framing phase — ADR-0039).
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
import { RoomWizard } from "./RoomWizard";
import { api } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  localStorage.clear();
});

const agents = [
  {
    id: "a1",
    handle: "inv-1",
    display_name: "Inv 1",
    default_role: "investigator",
  },
  { id: "a2", handle: "aud-1", display_name: "Aud 1", default_role: "auditor" },
  {
    id: "a3",
    handle: "syn-1",
    display_name: "Syn 1",
    default_role: "synthesizer",
  },
  {
    id: "a4",
    handle: "crit-1",
    display_name: "Crit 1",
    default_role: "critic",
  },
  {
    id: "a5",
    handle: "inv-2",
    display_name: "Inv 2",
    default_role: "investigator",
  },
] as never[];

function wrap() {
  vi.spyOn(api, "listAgents").mockResolvedValue(agents);
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: qc }, children);
  const routes = createElement(
    MemoryRouter,
    { initialEntries: ["/rooms/new"] },
    createElement(
      Routes,
      null,
      createElement(Route, {
        path: "/rooms/new",
        element: createElement(RoomWizard),
      }),
    ),
  );
  return { qc, ...render(routes, { wrapper }) };
}

function setSelect(testid: string, value: string) {
  // These are React CONTROLLED selects — a property-set value is invisible to
  // React's state. fireEvent.change dispatches through React's event system so
  // onChange fires with the new value.
  fireEvent.change(screen.getByTestId(testid), { target: { value } });
}

describe("RoomWizard", () => {
  it("starts in research mode with a 3-member scaffold (investigator/auditor/synthesizer)", async () => {
    wrap();
    // Default mode is research.
    expect(await screen.findByTestId("mode-research")).toBeChecked();
    expect(screen.getByTestId("framing-actor")).toHaveTextContent("operator");
    // The research scaffold roles.
    expect(screen.getByTestId("member-role-0")).toHaveValue("investigator");
    expect(screen.getByTestId("member-role-1")).toHaveValue("auditor");
    expect(screen.getByTestId("member-role-2")).toHaveValue("synthesizer");
  });

  it("disables Create until every member has an agent picked (no fake issues)", async () => {
    wrap();
    await screen.findByTestId("member-agent-0");
    // The research scaffold has valid ROLES (1 inv / 1 auditor / 1 synth), so
    // there is no composition-issues list — the gate is purely "pick an agent".
    expect(screen.queryByTestId("composition-issues")).toBeNull();
    expect(screen.getByTestId("create-room")).toBeDisabled();
    // Pick all three agents → Create enables (with a title).
    fireEvent.change(screen.getByTestId("room-title"), {
      target: { value: "T" },
    });
    setSelect("member-agent-0", "a1");
    setSelect("member-agent-1", "a2");
    setSelect("member-agent-2", "a3");
    expect(screen.getByTestId("create-room")).toBeEnabled();
  });

  it("renders a local §14.2 composition issue (critic is debate-only in research)", async () => {
    wrap();
    await screen.findByTestId("member-role-0");
    // Force an illegal role: critic in a research room.
    setSelect("member-role-0", "critic");
    const issues = await screen.findByTestId("composition-issues");
    expect(issues.textContent).toContain("research has no critic role");
    // Create stays disabled while the issue is present.
    expect(screen.getByTestId("create-room")).toBeDisabled();
  });

  it("switching to debate re-scaffolds to 5 members (2 inv / critic / auditor / synth)", async () => {
    wrap();
    await screen.findByTestId("mode-debate");
    fireEvent.click(screen.getByTestId("mode-debate"));
    expect(screen.getByTestId("mode-debate")).toBeChecked();
    // debate scaffold: investigator, investigator, critic, auditor, synthesizer
    const roles = [0, 1, 2, 3, 4].map(
      (i) =>
        (screen.getByTestId(`member-role-${i}`) as HTMLSelectElement).value,
    );
    expect(roles).toEqual([
      "investigator",
      "investigator",
      "critic",
      "auditor",
      "synthesizer",
    ]);
    // The default debate scaffold has no chair, so the framing actor is the
    // operator (a chair would flip it to "moderator").
    expect(screen.getByTestId("framing-actor")).toHaveTextContent("operator");
  });

  it("a valid research composition enables Create and posts the right payload", async () => {
    wrap();
    const create = vi.spyOn(api, "createRoom").mockResolvedValue({
      id: "room-new",
      title: "T",
      mode: "research",
    } as never);
    await screen.findByTestId("member-agent-0");
    fireEvent.change(screen.getByTestId("room-title"), {
      target: { value: "Does X hold?" },
    });
    setSelect("member-agent-0", "a1"); // investigator
    setSelect("member-agent-1", "a2"); // auditor
    setSelect("member-agent-2", "a3"); // synthesizer
    expect(screen.getByTestId("create-room")).toBeEnabled();
    fireEvent.click(screen.getByTestId("create-room"));
    await waitFor(() =>
      expect(create).toHaveBeenCalledWith(
        expect.objectContaining({
          title: "Does X hold?",
          mode: "research",
          members: [
            expect.objectContaining({ agent_id: "a1", role: "investigator" }),
            expect.objectContaining({ agent_id: "a2", role: "auditor" }),
            expect.objectContaining({ agent_id: "a3", role: "synthesizer" }),
          ],
        }),
      ),
    );
    // After creation the framing step appears.
    await screen.findByTestId("frame-objective");
    expect(screen.getByTestId("goto-room")).toHaveAttribute(
      "href",
      "/rooms/room-new",
    );
  });

  it("open_forum skips the framing step (ADR-0039) and goes straight to the run budget", async () => {
    wrap();
    const create = vi.spyOn(api, "createRoom").mockResolvedValue({
      id: "room-forum",
      title: "F",
      mode: "open_forum",
    } as never);
    await screen.findByTestId("mode-open_forum");
    fireEvent.click(screen.getByTestId("mode-open_forum"));
    expect(screen.getByTestId("framing-actor")).toHaveTextContent(
      "none (no framing phase)",
    );
    fireEvent.change(screen.getByTestId("room-title"), {
      target: { value: "Open discussion" },
    });
    // open_forum needs 3 members (any role); pick agents.
    setSelect("member-agent-0", "a1");
    setSelect("member-agent-1", "a2");
    setSelect("member-agent-2", "a3");
    expect(screen.getByTestId("create-room")).toBeEnabled();
    fireEvent.click(screen.getByTestId("create-room"));
    await waitFor(() => expect(create).toHaveBeenCalled());
    // No framing step for a forum — the run budget is straight up.
    await screen.findByTestId("start-run");
    expect(screen.queryByTestId("frame-objective")).toBeNull();
    expect(screen.queryByTestId("submit-frame")).toBeNull();
  });

  it("single-seat opt-in posts single_seat:true with one member (EXP REQ 02)", async () => {
    wrap();
    const create = vi.spyOn(api, "createRoom").mockResolvedValue({
      id: "room-solo",
      title: "Solo",
      mode: "open_forum",
    } as never);
    await screen.findByTestId("mode-open_forum");
    fireEvent.click(screen.getByTestId("mode-open_forum"));
    fireEvent.change(screen.getByTestId("room-title"), {
      target: { value: "Solo discussion" },
    });
    fireEvent.click(screen.getByTestId("single-seat"));
    fireEvent.click(screen.getByTestId("member-remove-2"));
    fireEvent.click(screen.getByTestId("member-remove-1"));
    setSelect("member-agent-0", "a1");
    expect(screen.getByTestId("create-room")).toBeEnabled();
    fireEvent.click(screen.getByTestId("create-room"));
    await waitFor(() => expect(create).toHaveBeenCalled());
    expect(create).toHaveBeenCalledWith(
      expect.objectContaining({ mode: "open_forum", single_seat: true }),
    );
    const payload = create.mock.calls[0]?.[0] as { members: unknown[] };
    expect(payload.members).toHaveLength(1);
  });

  it("gates the run budget behind framing for a research room (start appears only after submit-frame)", async () => {
    wrap();
    const create = vi.spyOn(api, "createRoom").mockResolvedValue({
      id: "room-fr",
      title: "F",
      mode: "research",
    } as never);
    const submitFrame = vi
      .spyOn(api, "submitFrame")
      .mockResolvedValue({ ok: true } as never);
    await screen.findByTestId("member-agent-0");
    fireEvent.change(screen.getByTestId("room-title"), {
      target: { value: "F" },
    });
    setSelect("member-agent-0", "a1");
    setSelect("member-agent-1", "a2");
    setSelect("member-agent-2", "a3");
    fireEvent.click(screen.getByTestId("create-room"));
    await waitFor(() =>
      expect(create).toHaveBeenCalledWith(
        expect.objectContaining({ title: "F", mode: "research" }),
      ),
    );
    // Framing step appears; the run budget is gated behind submit-frame.
    await screen.findByTestId("frame-objective");
    expect(screen.queryByTestId("start-run")).toBeNull();
    // Submit button is disabled without an objective.
    expect(screen.getByTestId("submit-frame")).toBeDisabled();
    fireEvent.change(screen.getByTestId("frame-objective"), {
      target: { value: "Reach a verdict" },
    });
    expect(screen.getByTestId("submit-frame")).toBeEnabled();
    fireEvent.click(screen.getByTestId("submit-frame"));
    await waitFor(() =>
      expect(submitFrame).toHaveBeenCalledWith(
        "room-fr",
        expect.objectContaining({ objective: "Reach a verdict" }),
      ),
    );
    // After framing succeeds, the run budget + start appear.
    await screen.findByTestId("start-run");
  });

  it("U15: member fields and remove actions have row-context accessible names", async () => {
    wrap();
    await screen.findByTestId("member-agent-0");
    expect(screen.getByLabelText("Agent for member 1")).toBeTruthy();
    expect(screen.getByLabelText("Role for member 2")).toBeTruthy();
    expect(screen.getByLabelText("Stance for member 3")).toBeTruthy();
    expect(screen.getByLabelText("Remove member 1")).toBeTruthy();
  });

  it("U04: restores a saved draft (including a created room) on remount", async () => {
    localStorage.setItem(
      "agora:wizard-draft:v1",
      JSON.stringify({
        mode: "research",
        title: "Saved question",
        topic: "",
        members: [{ agentId: "a1", role: "investigator", stance: null }],
        frameObjective: "",
        frameScope: "",
        frameDeliverable: "",
        frameConstraints: "",
        maxActivations: 200,
        autoPhaseExit: true,
        createdRoomId: "room-saved",
        frameSnapshot: null,
      }),
    );
    wrap();
    expect(await screen.findByTestId("draft-restored")).toBeTruthy();
    expect(screen.getByTestId("room-title")).toHaveValue("Saved question");
    expect(screen.getByTestId("goto-room")).toHaveAttribute(
      "href",
      "/rooms/room-saved",
    );
  });

  it("U04: editing a saved goal hides the run section until re-saved", async () => {
    const createRoom = vi
      .spyOn(api, "createRoom")
      .mockResolvedValue({ id: "room-1", title: "Q" } as never);
    const submitFrame = vi
      .spyOn(api, "submitFrame")
      .mockResolvedValue({} as never);
    wrap();
    fireEvent.change(screen.getByTestId("room-title"), {
      target: { value: "Q" },
    });
    await waitFor(() =>
      expect(
        screen.getByTestId("member-agent-0").querySelectorAll("option"),
      ).toHaveLength(6),
    );
    setSelect("member-agent-0", "a1");
    setSelect("member-agent-1", "a2");
    setSelect("member-agent-2", "a3");
    fireEvent.click(screen.getByTestId("create-room"));
    await waitFor(() => expect(createRoom).toHaveBeenCalled());
    fireEvent.change(await screen.findByTestId("frame-objective"), {
      target: { value: "First goal" },
    });
    fireEvent.click(screen.getByTestId("submit-frame"));
    await waitFor(() => expect(submitFrame).toHaveBeenCalled());
    expect(await screen.findByTestId("start-run")).toBeTruthy();
    fireEvent.change(screen.getByTestId("frame-objective"), {
      target: { value: "Changed goal" },
    });
    expect(screen.queryByTestId("start-run")).toBeNull();
    expect(screen.getByTestId("frame-unsaved")).toBeTruthy();
  });

  it("U04: switching mode with picked members asks for confirmation first", async () => {
    wrap();
    await waitFor(() =>
      expect(
        screen.getByTestId("member-agent-0").querySelectorAll("option"),
      ).toHaveLength(6),
    );
    setSelect("member-agent-0", "a1");
    fireEvent.click(screen.getByTestId("mode-debate"));
    expect(screen.getByTestId("mode-change-warning")).toBeTruthy();
    expect(screen.getByTestId("mode-debate")).not.toBeChecked();
    fireEvent.click(screen.getByTestId("confirm-mode-change"));
    expect(screen.getByTestId("mode-debate")).toBeChecked();
    expect(screen.getAllByTestId(/^member-agent-/)).toHaveLength(5);
  });

  it("U02: a generic create failure stays visible and preserves input", async () => {
    wrap();
    vi.spyOn(api, "createRoom").mockRejectedValue(
      Object.assign(new Error("500"), { status: 500 }),
    );
    await screen.findByTestId("member-agent-0");
    fireEvent.change(screen.getByTestId("room-title"), {
      target: { value: "Keep me" },
    });
    setSelect("member-agent-0", "a1");
    setSelect("member-agent-1", "a2");
    setSelect("member-agent-2", "a3");
    fireEvent.click(screen.getByTestId("create-room"));
    const err = await screen.findByTestId("create-error");
    expect(err).toHaveTextContent("server reported an error (500)");
    expect(screen.queryByTestId("composition-issues")).toBeNull();
    expect(screen.getByTestId("room-title")).toHaveValue("Keep me");
  });

  it("U03: server composition issues clear when a member is edited", async () => {
    wrap();
    vi.spyOn(api, "createRoom").mockRejectedValue(
      new Error('422 ({"issues":["server says: duplicate member"]})'),
    );
    await screen.findByTestId("member-agent-0");
    fireEvent.change(screen.getByTestId("room-title"), {
      target: { value: "T" },
    });
    setSelect("member-agent-0", "a1");
    setSelect("member-agent-1", "a2");
    setSelect("member-agent-2", "a3");
    fireEvent.click(screen.getByTestId("create-room"));
    expect(await screen.findByTestId("composition-issues")).toHaveTextContent(
      "duplicate member",
    );
    // A stance edit on the investigator revalidates: the stale server issue
    // disappears and local validation is still clean.
    fireEvent.change(screen.getByTestId("member-stance-0"), {
      target: { value: "skeptical" },
    });
    expect(screen.queryByTestId("composition-issues")).toBeNull();
  });

  it("U02: a frame failure stays visible beside the goal step", async () => {
    wrap();
    vi.spyOn(api, "createRoom").mockResolvedValue({
      id: "room-fe",
      title: "F",
      mode: "research",
    } as never);
    vi.spyOn(api, "submitFrame").mockRejectedValue(
      new TypeError("fetch failed"),
    );
    await screen.findByTestId("member-agent-0");
    fireEvent.change(screen.getByTestId("room-title"), {
      target: { value: "F" },
    });
    setSelect("member-agent-0", "a1");
    setSelect("member-agent-1", "a2");
    setSelect("member-agent-2", "a3");
    fireEvent.click(screen.getByTestId("create-room"));
    await screen.findByTestId("frame-objective");
    fireEvent.change(screen.getByTestId("frame-objective"), {
      target: { value: "Goal" },
    });
    fireEvent.click(screen.getByTestId("submit-frame"));
    const err = await screen.findByTestId("frame-error");
    expect(err).toHaveTextContent("connection failed");
    expect(screen.getByTestId("frame-objective")).toHaveValue("Goal");
  });
});
