/**
 * Typed API client (spec §16). Loopback API at same-origin /api (Vite proxy → 8400).
 * Server state lives in TanStack Query; this module only does transport.
 */
import type { HealthStatus, VersionInfo } from "../lib/types";

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string | null,
    message: string,
  ) {
    super(message);
  }
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(path, { signal, headers: { accept: "application/json" } });
  if (!r.ok) {
    let code: string | null = null;
    try {
      const body = (await r.json()) as { code?: string };
      code = body.code ?? null;
    } catch {
      code = null;
    }
    throw new ApiError(r.status, code, `GET ${path} -> ${r.status}`);
  }
  return (await r.json()) as T;
}

export const api = {
  health: (signal?: AbortSignal) => getJson<HealthStatus>("/health", signal),
  version: (signal?: AbortSignal) => getJson<VersionInfo>("/api/version", signal),
};
