/**
 * Fixed-height virtual list (spec §17.3). Mounts only the rows in the
 * viewport band (plus overscan) via `computeWindow` — 5,000 rows keep far
 * fewer than 200 in the DOM. Dependency-free (no react-window/virtuoso).
 */
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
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
  /** Accessible name for the scroll region. */
  label?: string;
}

export function VirtualList<T>({
  items,
  rowHeight,
  height,
  overscan = 5,
  keyFor,
  renderRow,
  testId,
  label = "Scrollable list",
}: VirtualListProps<T>) {
  const [scrollTop, setScrollTop] = useState(0);
  const [announcement, setAnnouncement] = useState("");
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const raf = useRef<number | null>(null);

  const maxScroll = Math.max(0, items.length * rowHeight - height);
  const firstVisible = Math.min(items.length, Math.floor(scrollTop / rowHeight) + 1);

  // Filter/shrink clamps: never leave the viewport past the last row.
  useEffect(() => {
    if (scrollTop > maxScroll) {
      const clamped = Math.max(0, maxScroll);
      setScrollTop(clamped);
      if (scrollRef.current) scrollRef.current.scrollTop = clamped;
    }
  }, [maxScroll, scrollTop]);

  const scrollToTop = useCallback((next: number) => {
    const clamped = Math.min(maxScroll, Math.max(0, next));
    setScrollTop(clamped);
    if (scrollRef.current) scrollRef.current.scrollTop = clamped;
  }, [maxScroll]);

  const onKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      const steps: Record<string, number> = {
        ArrowDown: rowHeight,
        ArrowUp: -rowHeight,
        PageDown: height,
        PageUp: -height,
      };
      if (e.key === "Home") {
        e.preventDefault();
        scrollToTop(0);
        setAnnouncement(`Row 1 of ${items.length}`);
        return;
      }
      if (e.key === "End") {
        e.preventDefault();
        scrollToTop(maxScroll);
        setAnnouncement(`Row ${Math.floor(maxScroll / rowHeight) + 1} of ${items.length}`);
        return;
      }
      const delta = steps[e.key];
      if (delta !== undefined) {
        e.preventDefault();
        const next = scrollTop + delta;
        scrollToTop(next);
        setAnnouncement(`Row ${Math.min(items.length, Math.max(1, Math.floor(next / rowHeight) + 1))} of ${items.length}`);
      }
    },
    [rowHeight, height, scrollToTop, scrollTop, maxScroll, items.length],
  );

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
    <>
      <div
        data-testid={testId ?? "virtual-list"}
        ref={scrollRef}
        role="region"
        aria-label={`${label}: ${items.length} rows`}
        aria-rowcount={items.length}
        tabIndex={0}
        style={{ height, overflow: "auto", position: "relative" }}
        onScroll={onScroll}
        onKeyDown={onKeyDown}
      >
        <div style={{ height: win.totalHeight, position: "relative" }}>
          <div style={{ position: "absolute", top: win.offsetY, left: 0, right: 0 }}>
            {rows.map((item, i) => {
              const index = win.start + i;
              return (
                <div
                  key={keyFor(item, index)}
                  role="row"
                  aria-rowindex={index + 1}
                  aria-setsize={items.length}
                  aria-posinset={index + 1}
                  style={{ height: rowHeight }}
                >
                  {renderRow(item, index)}
                </div>
              );
            })}
          </div>
        </div>
      </div>
      <span data-testid={`${testId ?? "virtual-list"}-position`} aria-live="polite" className="muted">
        {announcement || `Row ${firstVisible} of ${items.length}`}
      </span>
    </>
  );
}
