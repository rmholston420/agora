/**
 * Typed API client (spec §16). Loopback API at same-origin /api (Vite proxy → 8400).
 * Server state lives in TanStack Query; this module only does transport.
 *
 * Request/response shapes come from the generated OpenAPI types
 * (`generated/openapi.d.ts` — `components.schemas.*`), so a backend contract
 * change surfaces here as a type error at build time, not a runtime crash.
 */
import type { components } from "./generated/openapi";
import type { HealthStatus, VersionInfo } from "../lib/types";

type Schemas = components["schemas"];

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

async function postJson<TReq, TRes>(
  path: string,
  body: TReq,
  signal?: AbortSignal,
): Promise<TRes> {
  const r = await fetch(path, {
    method: "POST",
    signal,
    headers: { "content-type": "application/json", accept: "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) {
    let code: string | null = null;
    let detail: string | null = null;
    try {
      const body = (await r.json()) as { code?: string; detail?: unknown };
      code = body.code ?? null;
      detail = body.detail != null ? JSON.stringify(body.detail) : null;
    } catch {
      detail = null;
    }
    throw new ApiError(r.status, code, `POST ${path} -> ${r.status}${detail ? ` (${detail})` : ""}`);
  }
  return (await r.json()) as TRes;
}

function query(path: string, params: Record<string, string | number | undefined>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined) qs.set(k, String(v));
  }
  const s = qs.toString();
  return s ? `${path}?${s}` : path;
}

export interface RoomEventPage {
  room_id: string;
  events: unknown[];
  next_after_seq: number | null;
  has_more: boolean;
}

export const api = {
  health: (signal?: AbortSignal) => getJson<HealthStatus>("/health", signal),
  version: (signal?: AbortSignal) => getJson<VersionInfo>("/api/version", signal),

  // --- rooms ---
  listRooms: (signal?: AbortSignal) => getJson<Schemas["RoomDetail"][]>("/api/rooms", signal),
  getRoom: (roomId: string, signal?: AbortSignal) =>
    getJson<Schemas["RoomDetail"]>(`/api/rooms/${encodeURIComponent(roomId)}`, signal),
  createRoom: (body: Schemas["RoomCreate"], signal?: AbortSignal) =>
    postJson<Schemas["RoomCreate"], Schemas["RoomDetail"]>("/api/rooms", body, signal),
  startRun: (roomId: string, body: Schemas["RunStart"], signal?: AbortSignal) =>
    postJson<Schemas["RunStart"], Schemas["RunOut"]>(`/api/rooms/${encodeURIComponent(roomId)}/runs`, body, signal),
  /** Bounded REST replay (§16.3) — the resync fetch the stream driver uses. */
  roomEvents: (
    roomId: string,
    opts: { afterSeq?: number; limit?: number; signal?: AbortSignal },
  ) =>
    getJson<RoomEventPage>(
      query(`/api/rooms/${encodeURIComponent(roomId)}/events`, {
        after_seq: opts.afterSeq,
        limit: opts.limit,
      }),
      opts.signal,
    ),
  submitFrame: (roomId: string, signal?: AbortSignal) =>
    postJson<null, unknown>(`/api/rooms/${encodeURIComponent(roomId)}/frame`, null, signal),
  addMember: (roomId: string, body: Schemas["RoomMemberIn"], signal?: AbortSignal) =>
    postJson<Schemas["RoomMemberIn"], unknown>(`/api/rooms/${encodeURIComponent(roomId)}/members`, body, signal),
  roomCommand: (roomId: string, command: string, signal?: AbortSignal) =>
    postJson<null, unknown>(
      `/api/rooms/${encodeURIComponent(roomId)}/commands/${encodeURIComponent(command)}`,
      null,
      signal,
    ),
};
