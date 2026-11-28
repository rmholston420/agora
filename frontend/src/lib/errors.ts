/**
 * Shared error-message helpers.
 *
 * The API client (`api/client.ts`) throws `ApiError` carrying the HTTP `status`
 * plus a rich `.message` (the server's human `message` + details). Detail pages
 * used to hardcode "<Entity> not found." for ANY query failure, so a 500 or a
 * network drop looked identical to a missing id. These keep the "not found"
 * framing for a genuine 404 (the thing really isn't there) but surface the real
 * reason for everything else.
 */
/** True when the failure is a genuine client 404 (vs. a server/network error). */
export function isNotFound(err: unknown): boolean {
  const e = err as { status?: number } | null;
  return e != null && e.status === 404;
}

/**
 * Human message for a detail page whose entity query failed. A 404 stays
 * "<label> not found."; any other failure surfaces the underlying reason so an
 * operator is not told "not found" when the API actually 500'd.
 */
export function entityError(err: unknown, label: string): string {
  if (isNotFound(err)) return `${label} not found.`;
  const msg = err instanceof Error && err.message ? err.message : "unknown error";
  return `${label} failed to load: ${msg}`;
}
