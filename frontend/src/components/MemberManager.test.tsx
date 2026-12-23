import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemberManager, MemberRemove } from "./MemberManager";
import { api } from "../api/client";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return { qc, ...render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>) };
}

const agents = [
  { id: "a1", handle: "h1", display_name: "h1" },
  { id: "a2", handle: "h2", display_name: "h2" },
] as never[];

describe("MemberManager", () => {
  it("locks the add form while the room is running", () => {
    wrap(<MemberManager roomId="r1" status="paused" />);
    expect(screen.queryByTestId("member-add-open")).toBeNull();
    expect(screen.getByTestId("member-locked")).toBeTruthy();
    expect(screen.getByTestId("member-tools").getAttribute("data-idle")).toBe("0");
  });

  it("idle room: opens the form, loads agents, adds a member", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    const addMember = vi.spyOn(api, "addMember").mockResolvedValue({});
    wrap(<MemberManager roomId="r1" status="idle" />);
    expect(screen.getByTestId("member-tools").getAttribute("data-idle")).toBe("1");

    await userEvent.click(screen.getByTestId("member-add-open"));
    const form = await screen.findByTestId("member-add-form");
    const selects = form.querySelectorAll("select");
    await userEvent.selectOptions(selects[0], "a2");
    await userEvent.selectOptions(selects[1], "auditor");
    await userEvent.type(screen.getByTestId("member-stance-input"), "skeptical");
    await userEvent.click(screen.getByTestId("member-add-submit"));

    await vi.waitFor(() =>
      expect(addMember).toHaveBeenCalledWith("r1", {
        agent_id: "a2",
        role: "auditor",
        stance: "skeptical",
        muted: false,
      }),
    );
    expect(screen.queryByTestId("member-add-form")).toBeNull(); // form closes on success
  });

  it("empty stance is sent as null", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    const addMember = vi.spyOn(api, "addMember").mockResolvedValue({});
    wrap(<MemberManager roomId="r1" status="idle" />);
    await userEvent.click(screen.getByTestId("member-add-open"));
    const form = await screen.findByTestId("member-add-form");
    await userEvent.selectOptions(form.querySelectorAll("select")[0], "a1");
    await userEvent.click(screen.getByTestId("member-add-submit"));
    await vi.waitFor(() =>
      expect(addMember).toHaveBeenCalledWith("r1", {
        agent_id: "a1",
        role: "investigator", // default role
        stance: null,
        muted: false,
      }),
    );
  });

  it("surfaces a composition error and keeps the form open", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    vi.spyOn(api, "addMember").mockRejectedValue(
      new Error("POST /api/rooms/r1/members -> 422 (composition_invalid)"),
    );
    wrap(<MemberManager roomId="r1" status="idle" />);
    await userEvent.click(screen.getByTestId("member-add-open"));
    const form = await screen.findByTestId("member-add-form");
    await userEvent.selectOptions(form.querySelectorAll("select")[0], "a1");
    await userEvent.click(screen.getByTestId("member-add-submit"));
    const err = await screen.findByTestId("member-error");
    expect(err).toHaveTextContent("composition_invalid");
    expect(screen.queryByTestId("member-add-form")).not.toBeNull(); // still open
  });

  it("submit is disabled until an agent is chosen", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    wrap(<MemberManager roomId="r1" status="idle" />);
    await userEvent.click(screen.getByTestId("member-add-open"));
    await screen.findByTestId("member-add-form");
    expect(screen.getByTestId("member-add-submit")).toBeDisabled();
  });

  it("cancel returns to the closed state", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue(agents);
    wrap(<MemberManager roomId="r1" status="idle" />);
    await userEvent.click(screen.getByTestId("member-add-open"));
    await screen.findByTestId("member-add-form");
    await userEvent.click(screen.getByTestId("member-add-cancel"));
    expect(screen.queryByTestId("member-add-form")).toBeNull();
    expect(screen.getByTestId("member-add-open")).toBeTruthy();
  });
});

describe("MemberRemove", () => {
  it("renders nothing when the room is not idle", () => {
    const { qc } = wrap(<MemberRemove roomId="r1" agentId="a1" idle={false} />);
    void qc;
    expect(screen.queryByTestId("member-remove-a1")).toBeNull();
  });

  it("removes a member and invalidates the room query", async () => {
    const removeMember = vi.spyOn(api, "removeMember").mockResolvedValue({});
    const { qc } = wrap(<MemberRemove roomId="r1" agentId="a1" idle />);
    await userEvent.click(screen.getByTestId("member-remove-a1"));
    await vi.waitFor(() => expect(removeMember).toHaveBeenCalledWith("r1", "a1"));
    await vi.waitFor(() =>
      expect(qc.getQueriesData({ queryKey: ["room", "r1"] })).toHaveLength(0),
    );
  });

  it("surfaces a remove failure", async () => {
    vi.spyOn(api, "removeMember").mockRejectedValue(new Error("POST /api/rooms/r1/members -> 409"));
    wrap(<MemberRemove roomId="r1" agentId="a1" idle />);
    await userEvent.click(screen.getByTestId("member-remove-a1"));
    expect(await screen.findByRole("alert")).toHaveTextContent("409");
  });
});
