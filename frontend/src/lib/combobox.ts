/**
 * Bounded-options helper for `<select>`s backed by large, unbounded lists.
 *
 * The backend returns the full agent/profile list (already cached client-side),
 * but rendering all ~20k rows as `<option>`s makes a native select janky/slow
 * to open (production polish P1). The fix: show a bounded default and let a
 * search field narrow to the rest. A real handle/name search returns few rows,
 * so the search path is uncapped (it's the escape hatch for "any" agent).
 *
 * Pure — no React: unit-testable, reused by RoomWizard + AgentDetail.
 */

/** How many options to render before the operator types a search. */
export const OPTION_CAP = 100;

/**
 * Filter `items` by a case-insensitive substring of `match(item)`. When `query`
 * is empty, return the first `cap` items (bounded default). When non-empty,
 * return ALL matches (search is the escape hatch).
 */
export function filteredCapped<T>(
  items: T[],
  query: string,
  match: (item: T) => string,
  cap: number = OPTION_CAP,
): T[] {
  const q = query.trim().toLowerCase();
  if (!q) return items.slice(0, cap);
  return items.filter((it) => match(it).toLowerCase().includes(q));
}
