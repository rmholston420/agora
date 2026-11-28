/**
 * Pure-helper tests for the two production-polish utilities:
 *  - `lib/combobox.filteredCapped` (P1): bounded <option> lists.
 *  - `lib/errors.entityError` (P3): surface real failures, not "not found".
 * Both are dependency-free and unit-testable without the DOM.
 */
import { describe, expect, it } from "vitest";
import { filteredCapped, OPTION_CAP } from "./combobox";
import { entityError, isNotFound } from "./errors";

describe("filteredCapped (P1 bounded options)", () => {
  const items = Array.from({ length: 300 }, (_, i) => ({ id: `a${i}`, label: `agent-${i}` }));
  const match = (x: { label: string }) => x.label;

  it("caps the unsearched default to OPTION_CAP", () => {
    expect(filteredCapped(items, "", match)).toHaveLength(OPTION_CAP);
  });

  it("returns ALL matches when a search is typed (the escape hatch)", () => {
    const q = "agent-1";
    const res = filteredCapped(items, q, match);
    expect(res.length).toBeGreaterThan(OPTION_CAP); // agent-1, agent-10..199, ...
    expect(res.every((x) => x.label.includes(q))).toBe(true);
  });

  it("matches a specific handle down to one row", () => {
    expect(filteredCapped(items, "agent-299", match)).toHaveLength(1);
  });

  it("is case-insensitive", () => {
    const one = [{ id: "1", label: "Inv-1" }];
    expect(filteredCapped(one, "inv-1", match)).toHaveLength(1);
    expect(filteredCapped(one, "INV-1", match)).toHaveLength(1);
  });

  it("returns [] for a non-matching search", () => {
    expect(filteredCapped(items, "zzz-no-such", match)).toHaveLength(0);
  });

  it("honors a custom cap", () => {
    expect(filteredCapped(items, "", match, 7)).toHaveLength(7);
  });
});

describe("entityError (P3 real failure messages)", () => {
  it("keeps the 'not found' framing for a genuine 404", () => {
    const e = Object.assign(new Error("404"), { status: 404 });
    expect(isNotFound(e)).toBe(true);
    expect(entityError(e, "Room")).toBe("Room not found.");
  });

  it("surfaces the real reason for a 500 (not masked as 'not found')", () => {
    const e = Object.assign(new Error("GET /api/rooms/x -> 500: internal error"), { status: 500 });
    expect(isNotFound(e)).toBe(false);
    expect(entityError(e, "Room")).toContain("failed to load");
    expect(entityError(e, "Room")).toContain("internal error");
    expect(entityError(e, "Room")).not.toContain("not found");
  });

  it("surfaces the reason for a network drop (no status)", () => {
    const e = new Error("Failed to fetch");
    expect(isNotFound(e)).toBe(false);
    expect(entityError(e, "Activation")).toContain("Failed to fetch");
  });

  it("handles a non-Error value gracefully", () => {
    expect(entityError(null, "Agent")).toContain("failed to load");
  });
});
