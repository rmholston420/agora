/**
 * Virtualization windowing math tests (spec §17.3: "Lists potentially
 * exceeding 200 items are virtualized"). The acceptance metric: 5,000 rows ⇒
 * far fewer than 200 mounted — the window size is O(viewport/rowHeight +
 * 2·overscan), independent of total.
 */
import { describe, expect, it } from "vitest";
import { computeWindow, windowRowCount } from "./virtual";

const base = { total: 5000, scrollTop: 0, viewportHeight: 400, rowHeight: 20, overscan: 5 };

describe("computeWindow", () => {
  it("mounts far fewer than 200 rows for 5,000 items (the §17.3 acceptance)", () => {
    const win = computeWindow(base);
    // Visible band: ceil(400/20) = 20 rows; upper overscan overlaps the
    // viewport at the top (no room above row 0) → end = 20 + 5 = 25.
    expect(windowRowCount(win)).toBeLessThan(200);
    expect(windowRowCount(win)).toBe(25);
    expect(win.start).toBe(0);
    expect(win.offsetY).toBe(0);
    expect(win.totalHeight).toBe(5000 * 20);
  });

  it("the mounted window size is independent of total (500 vs 5,000,000)", () => {
    const small = computeWindow({ ...base, total: 500 });
    const huge = computeWindow({ ...base, total: 5_000_000 });
    expect(windowRowCount(huge)).toBe(windowRowCount(small));
    expect(windowRowCount(huge)).toBeLessThan(200);
  });

  it("mid-scroll: the window is centered on the visible band, clamped at the end", () => {
    const mid = computeWindow({ ...base, scrollTop: 4000 }); // first = 200
    expect(mid.start).toBe(195); // 200 - overscan
    expect(mid.end).toBe(225); // 200 + 20 + 5
    expect(mid.offsetY).toBe(195 * 20);

    // Scrolled to the very bottom: end clamps to total.
    const bottom = computeWindow({ ...base, scrollTop: 999_999_999 });
    expect(bottom.end).toBe(5000);
    expect(bottom.start).toBeLessThan(5000);
  });

  it("a small list shorter than the viewport mounts all rows exactly once", () => {
    const win = computeWindow({ ...base, total: 3, scrollTop: 0 });
    expect(win.start).toBe(0);
    expect(win.end).toBe(3);
    expect(windowRowCount(win)).toBe(3);
  });

  it("overscan defaults to 5 when omitted", () => {
    // Base minus the explicit overscan: the default (5) must reproduce the
    // same mounted count.
    const win = computeWindow({ total: 5000, scrollTop: 0, viewportHeight: 400, rowHeight: 20 });
    expect(windowRowCount(win)).toBe(25); // 20 visible + 5 lower overscan at the top
  });

  it("degenerate inputs (0 rows / 0 height) return an empty window", () => {
    expect(computeWindow({ ...base, total: 0 })).toEqual({ start: 0, end: 0, offsetY: 0, totalHeight: 0 });
    expect(computeWindow({ ...base, viewportHeight: 0 })).toEqual({ start: 0, end: 0, offsetY: 0, totalHeight: 0 });
    expect(computeWindow({ ...base, rowHeight: 0 })).toEqual({ start: 0, end: 0, offsetY: 0, totalHeight: 0 });
  });

  it("negative scroll clamps to the top (no crash, no negative start)", () => {
    const win = computeWindow({ ...base, scrollTop: -500 });
    expect(win.start).toBe(0);
    expect(win.offsetY).toBe(0);
  });
});
