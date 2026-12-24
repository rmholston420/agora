/**
 * T4.2 acceptance (client-side): the §14.2 composition mirror must produce the
 * SAME issue set as `backend/.../composition.py::validate_composition` for the
 * canonical valid/invalid shapes (spec §14.2, ADR-0003). This pins the UI
 * pre-validation to the server contract.
 */
import { describe, expect, it } from "vitest";
import { framingActor, validateComposition, type MemberDraft } from "../lib/composition";

const m = (role: MemberDraft["role"], agent = `a-${role}-${Math.random()}`, stance?: string | null): MemberDraft => ({
  agentId: agent,
  role,
  stance: stance ?? null,
});

describe("§14.2 composition mirror (research)", () => {
  it("accepts the minimal 3-member research room", () => {
    expect(validateComposition("research", [m("investigator"), m("auditor"), m("synthesizer")])).toEqual([]);
  });

  it("accepts the maximal 6-member research room (4 investigators)", () => {
    expect(
      validateComposition("research", [
        m("investigator", "i1"),
        m("investigator", "i2"),
        m("investigator", "i3"),
        m("investigator", "i4"),
        m("auditor"),
        m("synthesizer"),
      ]),
    ).toEqual([]);
  });

  it("rejects a missing auditor", () => {
    const issues = validateComposition("research", [m("investigator"), m("synthesizer")]);
    expect(issues).toContain("research requires exactly one auditor (review role)");
  });

  it("rejects a critic in research (debate-only)", () => {
    const issues = validateComposition("research", [m("investigator"), m("critic"), m("auditor"), m("synthesizer")]);
    expect(issues).toContain("research has no critic role (critic is debate-only)");
  });

  it("rejects a chair in research (operator frames)", () => {
    const issues = validateComposition("research", [m("investigator"), m("chair"), m("auditor"), m("synthesizer")]);
    expect(issues).toContain("research has no moderator role (framing is the operator's)");
  });

  it("rejects a duplicate agent", () => {
    const issues = validateComposition("research", [m("investigator", "x"), m("auditor", "x"), m("synthesizer")]);
    expect(issues).toContain("agent x is listed twice");
  });

  it("treats unassigned (empty) agent ids as not-yet-picked, not as duplicates", () => {
    // The wizard renders before any agent is selected: every member's agentId
    // is "". The gate must stay clean — a spurious "agent  is listed twice"
    // would block the wizard on opening (caught by RoomWizard.test.tsx).
    expect(
      validateComposition("research", [
        m("investigator", ""),
        m("auditor", ""),
        m("synthesizer", ""),
      ]),
    ).toEqual([]);
  });
});

describe("§14.2 composition mirror (debate)", () => {
  it("accepts the 5-member debate room", () => {
    expect(
      validateComposition("debate", [
        m("investigator", "i1"),
        m("investigator", "i2"),
        m("critic"),
        m("auditor"),
        m("synthesizer"),
      ]),
    ).toEqual([]);
  });

  it("accepts the 6-member debate room with a chair", () => {
    expect(
      validateComposition("debate", [
        m("investigator", "i1"),
        m("investigator", "i2"),
        m("critic"),
        m("auditor"),
        m("synthesizer"),
        m("chair"),
      ]),
    ).toEqual([]);
  });

  it("requires exactly two investigators", () => {
    const issues = validateComposition("debate", [
      m("investigator", "i1"),
      m("critic"),
      m("auditor"),
      m("synthesizer"),
    ]);
    expect(issues).toContain("debate requires exactly two investigators");
    expect(issues).toContain("debate requires 5-6 members (got 4)");
  });

  it("requires a critic", () => {
    const issues = validateComposition("debate", [
      m("investigator", "i1"),
      m("investigator", "i2"),
      m("auditor"),
      m("synthesizer"),
      m("chair"),
    ]);
    expect(issues).toContain("debate requires exactly one critic");
  });

  it("rejects a stance on a non-investigator", () => {
    const issues = validateComposition("debate", [
      m("investigator", "i1"),
      m("investigator", "i2"),
      m("critic", "c", "pro"),
      m("auditor"),
      m("synthesizer"),
    ]);
    expect(issues).toContain("stance may only be assigned to investigators (got critic)");
  });
});

describe("framing actor (§14.2)", () => {
  it("research always frames via operator", () => {
    expect(framingActor("research", [m("investigator")])).toBe("operator");
  });
  it("debate frames via moderator when a chair is present", () => {
    expect(framingActor("debate", [m("investigator", "i1"), m("chair")])).toBe("moderator");
  });
  it("debate frames via operator with no chair", () => {
    expect(framingActor("debate", [m("investigator", "i1"), m("critic")])).toBe("operator");
  });
  it("open_forum has no framing phase (ADR-0039)", () => {
    expect(framingActor("open_forum", [m("investigator")])).toBe("none (no framing phase)");
  });
});

describe("§14.2 composition mirror (open_forum, ADR-0039)", () => {
  it("accepts the minimal 3-member forum (any role mix)", () => {
    expect(validateComposition("open_forum", [m("investigator"), m("critic"), m("chair")])).toEqual([]);
  });
  it("accepts a 6-member forum with mixed roles", () => {
    expect(
      validateComposition("open_forum", [
        m("investigator"),
        m("investigator"),
        m("critic"),
        m("auditor"),
        m("synthesizer"),
        m("chair"),
      ]),
    ).toEqual([]);
  });
  it("has no mandatory roles (3 investigators is valid)", () => {
    expect(
      validateComposition("open_forum", [m("investigator"), m("investigator"), m("investigator")]),
    ).toEqual([]);
  });
  it("rejects 2 members with the backend issue string", () => {
    expect(validateComposition("open_forum", [m("investigator"), m("critic")])).toEqual([
      "open_forum requires 3-6 members (got 2)",
    ]);
  });
  it("rejects 7 members with the backend issue string", () => {
    const issues = validateComposition("open_forum", [
      m("investigator"),
      m("investigator"),
      m("investigator"),
      m("investigator"),
      m("critic"),
      m("auditor"),
      m("synthesizer"),
    ]);
    expect(issues).toContain("open_forum requires 3-6 members (got 7)");
  });
  it("still enforces no duplicate agents", () => {
    const issues = validateComposition("open_forum", [m("investigator", "x"), m("critic", "x"), m("auditor")]);
    expect(issues).toContain("agent x is listed twice");
  });
  it("single-seat opt-in allows exactly 1 open_forum member (EXP REQ 02)", () => {
    expect(
      validateComposition("open_forum", [m("investigator")], { singleSeat: true }),
    ).toEqual([]);
    expect(validateComposition("open_forum", [m("investigator")])).toEqual([
      "open_forum requires 3-6 members (got 1)",
    ]);
  });
  it("single-seat does not relax other modes or the 6-member ceiling", () => {
    expect(
      validateComposition("research", [m("investigator")], { singleSeat: true }).length,
    ).toBeGreaterThan(0);
    const seven = Array.from({ length: 7 }, (_, i) => m("investigator", `a${i}`));
    expect(
      validateComposition("open_forum", seven, { singleSeat: true }).length,
    ).toBeGreaterThan(0);
  });
});
