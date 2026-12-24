/**
 * VirtualList component tests (spec §17.3): only the viewport band + overscan
 * is mounted — scrolling mounts the new band and unmounts the old.
 */
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { VirtualList } from "./VirtualList";

afterEach(cleanup);

function renderList(total: number, opts?: { height?: number; rowHeight?: number; overscan?: number }) {
  const items = Array.from({ length: total }, (_, i) => `row-${i}`);
  return render(
    <VirtualList
      items={items}
      rowHeight={opts?.rowHeight ?? 20}
      height={opts?.height ?? 400}
      overscan={opts?.overscan ?? 0}
      keyFor={(it) => it}
      renderRow={(it) => <div data-testid={`row-${it}`}>{it}</div>}
      testId="vlist"
    />,
  );
}

describe("VirtualList", () => {
  it("U18: keyboard navigation moves the window and announces the row", () => {
    renderList(500);
    const list = screen.getByTestId("vlist");
    expect(list.getAttribute("role")).toBe("region");
    expect(list.getAttribute("aria-rowcount")).toBe("500");
    expect(screen.getByTestId("vlist-position")).toHaveTextContent("Row 1 of 500");
    fireEvent.keyDown(list, { key: "End" });
    // maxScroll = 500*20 - 400 = 9600 → first visible row is 481
    expect(screen.getByTestId("vlist-position")).toHaveTextContent("Row 481 of 500");
    expect(screen.getByTestId("row-row-499")).toBeTruthy();
    fireEvent.keyDown(list, { key: "ArrowUp" });
    expect(screen.getByTestId("vlist-position")).toHaveTextContent("Row 480 of 500");
    fireEvent.keyDown(list, { key: "Home" });
    expect(screen.getByTestId("vlist-position")).toHaveTextContent("Row 1 of 500");
  });

  it("mounts only the visible band (20 of 5,000 rows at 400px/20px, no overscan)", () => {
    renderList(5000);
    const rows = screen.getAllByTestId(/^row-/);
    expect(rows).toHaveLength(20);
    expect(screen.getByTestId("row-row-0")).toBeTruthy();
    expect(screen.getByTestId("row-row-19")).toBeTruthy();
    expect(screen.queryByTestId("row-row-20")).toBeNull();
    // The spacer carries the FULL scroll height (total × rowHeight).
    expect(screen.getByTestId("vlist").querySelector("div")?.style.height).toBe("100000px");
  });

  it("a smaller list mounts all its rows", () => {
    renderList(7);
    expect(screen.getAllByTestId(/^row-/)).toHaveLength(7);
  });

  it("an empty list renders an empty window (no rows, zero height)", () => {
    renderList(0);
    expect(screen.queryAllByTestId(/^row-/)).toHaveLength(0);
  });

  it("scrolling mounts the new band and offsets it by the correct translateY", async () => {
    renderList(1000);
    const scroller = screen.getByTestId("vlist");
    // Simulate scrolling 200px down (first = row 10).
    Object.defineProperty(scroller, "scrollTop", { value: 200, configurable: true });
    fireEvent.scroll(scroller);
    // rAF-throttled: flush the animation frame.
    await new Promise((r) => requestAnimationFrame(r));
    await new Promise((r) => requestAnimationFrame(r));
    const rows = screen.getAllByTestId(/^row-/);
    expect(rows.map((r) => r.textContent)).toEqual([
      "row-10", "row-11", "row-12", "row-13", "row-14",
      "row-15", "row-16", "row-17", "row-18", "row-19",
      "row-20", "row-21", "row-22", "row-23", "row-24",
      "row-25", "row-26", "row-27", "row-28", "row-29",
    ]);
    // The mounted block is offset by start × rowHeight.
    const inner = scroller.querySelector("div")?.querySelector("div");
    expect(inner?.style.top).toBe("200px");
  });
});
