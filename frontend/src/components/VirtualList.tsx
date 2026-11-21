/**
 * Fixed-height virtual list (spec §17.3). Mounts only the rows in the
 * viewport band (plus overscan) via `computeWindow` — 5,000 rows keep far
 * fewer than 200 in the DOM. Dependency-free (no react-window/virtuoso).
 */
import { useCallback, useRef, useState, type ReactNode } from "react";
import { computeWindow } from "../lib/virtual";

export interface VirtualListProps<T> {
  items: T[];
  /** Fixed height per row in px (all rows must share it). */
  rowHeight: number;
  /** Fixed height of the scroll container in px. */
  height: number;
  /** Overscan rows (default 5). */
  overscan?: number;
  /** Key per row (dedup-safe). */
  keyFor: (item: T, index: number) => string;
  renderRow: (item: T, index: number) => ReactNode;
  testId?: string;
}

export function VirtualList<T>({
  items,
  rowHeight,
  height,
  overscan = 5,
  keyFor,
  renderRow,
  testId,
}: VirtualListProps<T>) {
  const [scrollTop, setScrollTop] = useState(0);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const raf = useRef<number | null>(null);

  const onScroll = useCallback(() => {
    // rAF-throttle: a fast wheel gesture mounts at most once per frame.
    if (raf.current !== null) return;
    raf.current = requestAnimationFrame(() => {
      raf.current = null;
      setScrollTop(scrollRef.current?.scrollTop ?? 0);
    });
  }, []);

  const win = computeWindow({ total: items.length, scrollTop, viewportHeight: height, rowHeight, overscan });
  const rows = items.slice(win.start, win.end);

  return (
    <div
      data-testid={testId ?? "virtual-list"}
      ref={scrollRef}
      style={{ height, overflow: "auto", position: "relative" }}
      onScroll={onScroll}
    >
      <div style={{ height: win.totalHeight, position: "relative" }}>
        <div style={{ position: "absolute", top: win.offsetY, left: 0, right: 0 }}>
          {rows.map((item, i) => {
            const index = win.start + i;
            return (
              <div key={keyFor(item, index)} style={{ height: rowHeight }}>
                {renderRow(item, index)}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
