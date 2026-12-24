/**
 * Plain-language vocabulary (GUI redesign P1): the translation helpers are
 * pure — status/mode words, generic terms, relative time, and the card
 * blurb. The raw machine values must always be recoverable (pass-through for
 * unknowns), so nothing can render as "undefined".
 */
import { describe, expect, it } from "vitest";
import { kindTone, MODE_DESCRIPTIONS, plainMode, plainStatus, plainTerm, relativeTime, roomBlurb, stanceTone } from "./plain";

describe("plainStatus", () => {
  it("translates every machine status to a plain word", () => {
    expect(plainStatus("running")).toBe("Discussing");
    expect(plainStatus("paused")).toBe("Paused");
    expect(plainStatus("stepping")).toBe("Working");
    expect(plainStatus("completed")).toBe("Finished");
    expect(plainStatus("failed")).toBe("Had trouble");
    expect(plainStatus("idle")).toBe("Ready");
  });

  it("passes unknown statuses through unchanged", () => {
    expect(plainStatus("mystery")).toBe("mystery");
  });
});

describe("plainMode", () => {
  it("translates the four room modes", () => {
    expect(plainMode("debate")).toBe("Debate");
    expect(plainMode("research")).toBe("Research");
    expect(plainMode("independent")).toBe("Independent");
    expect(plainMode("open_forum")).toBe("Open forum");
  });
  it("passes unknown modes through unchanged", () => {
    expect(plainMode("custom")).toBe("custom");
  });
});

describe("MODE_DESCRIPTIONS", () => {
  it("has a plain-language line for every mode", () => {
    for (const m of ["research", "debate", "independent", "open_forum"]) {
      expect((MODE_DESCRIPTIONS[m] ?? "").trim().length).toBeGreaterThan(10);
    }
  });
});

describe("plainTerm", () => {
  it("translates the P1 rename set", () => {
    expect(plainTerm("Rooms")).toBe("Discussions");
    expect(plainTerm("New room")).toBe("New discussion");
    expect(plainTerm("Agents")).toBe("Participants");
    expect(plainTerm("room")).toBe("discussion");
  });
  it("passes other terms through unchanged", () => {
    expect(plainTerm("Models")).toBe("Models");
  });
});

describe("relativeTime", () => {
  const ago = (ms: number) => new Date(Date.now() - ms).toISOString();
  it("handles empty/invalid input", () => {
    expect(relativeTime(null)).toBe("");
    expect(relativeTime(undefined)).toBe("");
    expect(relativeTime("not-a-date")).toBe("");
  });
  it("buckets minutes/hours/days", () => {
    expect(relativeTime(ago(30_000))).toBe("just now");
    expect(relativeTime(ago(90_000))).toBe("1 minute ago");
    expect(relativeTime(ago(10 * 60_000))).toBe("10 minutes ago");
    expect(relativeTime(ago(3 * 3_600_000))).toBe("3 hours ago");
    expect(relativeTime(ago(26 * 3_600_000))).toBe("yesterday");
    expect(relativeTime(ago(4 * 86_400_000))).toBe("4 days ago");
  });
});

describe("kindTone", () => {
  it("maps every §17.2 post kind to a semantic tone", () => {
    expect(kindTone("finding")).toBe("finding");
    expect(kindTone("synthesis")).toBe("synthesis");
    expect(kindTone("question")).toBe("question");
    expect(kindTone("evidence_request")).toBe("evidence");
    expect(kindTone("objection")).toBe("objection");
    expect(kindTone("operator_note")).toBe("operator");
    expect(kindTone("comment")).toBe("default");
  });
  it("falls back to default for unknown kinds", () => {
    expect(kindTone("mystery")).toBe("default");
  });
});

describe("stanceTone", () => {
  it("classifies free-form stances by keyword", () => {
    expect(stanceTone("Supports the proposal")).toBe("for");
    expect(stanceTone("agree")).toBe("for");
    expect(stanceTone("Opposes on safety grounds")).toBe("against");
    expect(stanceTone("reject")).toBe("against");
    expect(stanceTone("neutral")).toBe("neutral");
    expect(stanceTone("abstain")).toBe("neutral");
  });
  it("never inverts negated stances", () => {
    expect(stanceTone("disagree")).toBe("against");
    expect(stanceTone("I disagree with the framing")).toBe("against");
    expect(stanceTone("unsupported")).toBe("against");
    expect(stanceTone("pro")).toBe("default");
  });
  it("null/empty reads as neutral; unrecognized as default", () => {
    expect(stanceTone(null)).toBe("neutral");
    expect(stanceTone("")).toBe("neutral");
    expect(stanceTone("curious about the cost curve")).toBe("default");
  });
});

describe("roomBlurb", () => {
  it("archived wins over everything", () => {
    expect(roomBlurb("running", "2 minutes ago", true)).toBe("Archived — no longer active");
  });
  it("combines plain status + relative activity", () => {
    expect(roomBlurb("running", "2 minutes ago", false)).toBe("Discussing · last active 2 minutes ago");
    expect(roomBlurb("failed", "1 hour ago", false)).toBe("Had trouble · last active 1 hour ago");
  });
  it("idle with no activity reads as ready", () => {
    expect(roomBlurb("idle", "", false)).toBe("Ready — no activity yet");
  });
  it("non-idle with no activity falls back to the plain status", () => {
    expect(roomBlurb("paused", "", false)).toBe("Paused");
  });
});
