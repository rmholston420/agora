/**
 * Dependency-free windowing math for fixed-height virtualized lists
 * (spec §17.3: "Lists potentially exceeding 200 items are virtualized").
 *
 * Pure — no DOM, no React: the same function drives the component and the
 * acceptance test (5,000 fixture events ⇒ far fewer than 200 rows mounted).
 */
export interface VirtualWindow {
  /** Index of the first mounted row (≥ 0, includes overscan). */
  start: number;
  /** Exclusive index past the last mounted row (≤ total). */
  end: number;
  /** px offset of the first mounted row inside the full-height spacer. */
  offsetY: number;
  /** Full scroll height (total × rowHeight). */
  totalHeight: number;
}

export interface ComputeWindowArgs {
  total: number;
  scrollTop: number;
  viewportHeight: number;
  rowHeight: number;
  /** Extra rows mounted above/below the visible band (default 5). */
  overscan?: number;
}

/**
 * Which rows to mount for a given scroll position. The window always covers
 * the full visible band plus overscan, clamped to [0, total]; the row count
 * is O(viewportHeight / rowHeight + 2·overscan) — independent of `total`.
 */
export function computeWindow(args: ComputeWindowArgs): VirtualWindow {
  const { total, scrollTop, viewportHeight, rowHeight } = args;
  const overscan = args.overscan ?? 5;
  if (total <= 0 || rowHeight <= 0 || viewportHeight <= 0) {
    return { start: 0, end: 0, offsetY: 0, totalHeight: 0 };
  }
  const totalHeight = total * rowHeight;
  const maxScroll = Math.max(0, totalHeight - viewportHeight);
  const clamped = Math.min(Math.max(0, scrollTop), maxScroll);
  const first = Math.floor(clamped / rowHeight);
  const visible = Math.ceil(viewportHeight / rowHeight);
  const start = Math.max(0, first - overscan);
  const end = Math.min(total, first + visible + overscan);
  return { start, end, offsetY: start * rowHeight, totalHeight };
}

/** Number of rows mounted for a window (the acceptance metric). */
export function windowRowCount(win: VirtualWindow): number {
  return win.end - win.start;
}
